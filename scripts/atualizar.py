#!/usr/bin/env python3
"""Lê a planilha de filmes, encontra as novidades e procura pôsteres e dados.

1. Baixa a aba "Full List" da planilha em CSV e gera data/filmes.json.
2. Para cada filme sem pôster, procura nesta ordem:
   0. ingresso.com, só o pôster (o acervo mais correto; catálogo em
      data/ingresso.json, feito por scripts/ingresso.py). A ficha continua
      vindo do TMDB/IMDb, abaixo.
   a. TMDB (precisa da chave TMDB_API_KEY): busca por título e ano e só aceita
      filme com o Brasil entre os países de produção. Guarda pôster, sinopse,
      título original e os códigos TMDB/IMDb.
   b. IMDb (sugestões de título, sem chave): só aceita se o TMDB confirmar que o
      filme é brasileiro ou, quando o TMDB não conhece o filme, se o título for
      quase igual e o ano bater.
   Todos os filmes da coleção são brasileiros: casar com filme estrangeiro é erro.
3. Grava data/posteres.json, data/dados.json (sinopse etc.) e
   data/atualizacao.json (resumo: filmes novos, removidos, pôsteres achados).
   Os não encontrados vão para data/posteres-falhas.json e são tentados de novo
   depois de 30 dias.

Pôsteres trocados à mão (data/posteres-manuais.json) têm prioridade e são
tratados por scripts/posteres_manuais.py.

A chave do TMDB vem da variável TMDB_API_KEY ou do arquivo .env.local
(TMDB_API_KEY=...). Aceita a "API Key" (v3) ou o "API Read Access Token" (v4).

Uso:
    python3 scripts/atualizar.py              # tudo
    python3 scripts/atualizar.py --limite 300 # no máximo 300 buscas novas
    python3 scripts/atualizar.py --sem-busca  # só a planilha
    python3 scripts/atualizar.py --refazer    # procura de novo todos os pôsteres automáticos
"""
import argparse
import csv
import io
import html as html_mod
import json
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "data"
PLANILHA = "1SHkJJYqFDblKCFQUvKrxj-LmaW4rUn1YEQaY5I_VTAc"
ABA = "2076682460"  # Full List
CSV_URL = f"https://docs.google.com/spreadsheets/d/{PLANILHA}/export?format=csv&gid={ABA}"
UA = "brfilms/1.0 (catalogo pessoal; https://github.com/hrafael2023/brfilms)"
TMDB = "https://api.themoviedb.org/3"
TMDB_IMG = "https://image.tmdb.org/t/p/w342"
TIPOS_IMDB = {"movie", "short", "tvMovie", "video", "tvSpecial", "tvShort", "documentary"}


# ---------------------------------------------------------------- utilidades
def norm(s):
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def slug(s):
    return norm(s).replace(" ", "-")[:70].strip("-")


def parecido(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    # "Blá Blá Blá" = "Blablablá": compara também sem espaços
    return max(SequenceMatcher(None, a, b).ratio(), SequenceMatcher(None, a.replace(" ", ""), b.replace(" ", "")).ratio())


def aceita(f, sim, y):
    """Título parecido o bastante para o ano: ano exato tolera mais diferença no título."""
    if not f["a"] or not y:
        return sim >= 0.9
    dif = abs(y - f["a"])
    return (dif == 0 and sim >= 0.7) or (dif <= 2 and sim >= 0.85)


def minutos(d):
    p = [int(x) for x in re.findall(r"\d+", d or "")]
    if len(p) == 3:
        return round(p[0] * 60 + p[1] + p[2] / 60, 1)
    if len(p) == 2:
        return round(p[0] + p[1] / 60, 1)
    return None


def chave_tmdb():
    if os.environ.get("TMDB_API_KEY"):
        return os.environ["TMDB_API_KEY"].strip()
    env = RAIZ / ".env.local"
    if env.exists():
        for linha in env.read_text().splitlines():
            if linha.strip().startswith("TMDB_API_KEY="):
                return linha.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


CHAVE = chave_tmdb()


def baixar(url, cabecalhos=None, tentativas=4):
    for t in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.5", **(cabecalhos or {})})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 404):
                raise
            if t == tentativas - 1:
                raise
            time.sleep(int(e.headers.get("Retry-After", 0) or 0) or 2 * (t + 1))
        except Exception:  # noqa: BLE001
            if t == tentativas - 1:
                raise
            time.sleep(2 * (t + 1))


def ler_json(nome, padrao):
    try:
        return json.loads((DADOS / nome).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return padrao


def gravar_json(nome, dados, compacto=False):
    txt = json.dumps(dados, ensure_ascii=False, separators=(",", ":") if compacto else None,
                     indent=None if compacto else 1, sort_keys=not compacto)
    (DADOS / nome).write_text(txt + "\n")


# ---------------------------------------------------------------- planilha
def ler_planilha():
    texto = baixar(CSV_URL).decode("utf-8")
    linhas = list(csv.reader(io.StringIO(texto)))
    cab = [c.strip().upper() for c in linhas[0]]
    i_ano, i_tit, i_dur, i_res = (cab.index(c) for c in ("ANO", "TITLE", "DURATION", "RESOLUTION"))
    i_dirs = [i for i, c in enumerate(cab) if c.startswith("DIRECTOR")]
    i_merge = cab.index("MERGE") if "MERGE" in cab else None   # coluna M: filme em vários arquivos (tempos já somados)
    filmes, usados = [], {}
    for l in linhas[1:]:
        l += [""] * (len(cab) - len(l))
        # acentos às vezes vêm decompostos (letra + acento): "Júlio" e "Júlio" viram o mesmo nome
        l = [unicodedata.normalize("NFC", re.sub(r"\s+", " ", c)).strip() for c in l]
        titulo = l[i_tit].strip()
        if not titulo:
            continue
        ano = int(l[i_ano]) if l[i_ano].strip().isdigit() else None
        dirs = [l[i].strip() for i in i_dirs if l[i].strip()]
        base = slug(f"{titulo} {ano or ''}") or "filme"
        fid = base
        if fid in usados:  # mesmo título e ano: diferencia pelo diretor
            fid = f"{base}-{slug(dirs[0] if dirs else '')}" or base
            n = 2
            while fid in usados:
                fid = f"{base}-{n}"
                n += 1
        usados[fid] = True
        f = {"id": fid, "t": titulo, "a": ano, "d": dirs, "m": minutos(l[i_dur]), "dur": l[i_dur].strip(), "r": l[i_res].strip()}
        if i_merge is not None and l[i_merge].upper() == "TRUE":
            f["mg"] = True   # o plex.py liga ao primeiro arquivo
        filmes.append(f)
    filmes.sort(key=lambda f: (f["a"] or 9999, norm(f["t"])))
    return filmes


# ---------------------------------------------------------------- TMDB
_trava = threading.Lock()
_ultimo = [0.0]


def tmdb(caminho, **params):
    if not CHAVE:
        return None
    cab = {"Accept": "application/json"}
    if CHAVE.startswith("eyJ"):  # token v4
        cab["Authorization"] = f"Bearer {CHAVE}"
    else:
        params["api_key"] = CHAVE
    url = f"{TMDB}{caminho}?{urllib.parse.urlencode(params)}"
    with _trava:  # no máximo ~25 pedidos por segundo
        espera = _ultimo[0] + 0.04 - time.time()
        if espera > 0:
            time.sleep(espera)
        _ultimo[0] = time.time()
    try:
        return json.loads(baixar(url, cab))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            sys.exit("O TMDB recusou a chave (TMDB_API_KEY).")
        return None
    except Exception:  # noqa: BLE001
        return None


_detalhes = {}


def tmdb_detalhes(tid):
    if tid not in _detalhes:
        _detalhes[tid] = tmdb(f"/movie/{tid}", language="pt-BR", append_to_response="external_ids,images,credits",
                              include_image_language="pt,en,null") or {}
    return _detalhes[tid]


VERSAO_DADOS = 2  # sobe quando a ficha passa a guardar campos novos (a segunda passada completa)


def pessoas(crew, *funcoes):
    vistos = []
    for c in crew:
        if c.get("job") in funcoes and c.get("name") not in vistos:
            vistos.append(c["name"])
    return vistos or None


def ficha_tmdb(det):
    """Campos que entram no detalhe do filme."""
    ext = det.get("external_ids") or {}
    cred = det.get("credits") or {}
    crew = cred.get("crew") or []
    elenco = [[c["name"], c.get("character") or ""] for c in sorted(cred.get("cast") or [], key=lambda c: c.get("order", 99))[:6]]
    d = {
        "v": VERSAO_DADOS,
        "tmdb": det["id"],
        "imdb": ext.get("imdb_id") or det.get("imdb_id"),
        "wd": ext.get("wikidata_id"),
        "sin": (det.get("overview") or "").strip(),
        "to": det.get("original_title"),
        "tit": det.get("title"),
        "y": ano_de(det.get("release_date")),
        "gen": [g["name"] for g in det.get("genres") or []],
        "elenco": elenco,
        "rot": pessoas(crew, "Screenplay", "Writer", "Story", "Novel", "Adaptation"),
        "fot": pessoas(crew, "Director of Photography", "Cinematography"),
        "mon": pessoas(crew, "Editor"),
        "mus": pessoas(crew, "Original Music Composer", "Music", "Composer"),
        "prod": [c["name"] for c in det.get("production_companies") or []][:4],
    }
    return {k: v for k, v in d.items() if v}


def brasileiro(det):
    paises = {p.get("iso_3166_1") for p in det.get("production_countries", [])} | set(det.get("origin_country", []))
    return "BR" in paises


def ano_de(data):
    return int(data[:4]) if data and data[:4].isdigit() else None


def nota_ano(f, y):
    if not f["a"] or not y:
        return 0.5
    dif = abs(y - f["a"])
    return {0: 1.0, 1: 0.85, 2: 0.6}.get(dif, 0)


def poster_de(det):
    """Só cartaz em português (ou sem idioma marcado). Devolve (caminho, só_estrangeiro):
    só_estrangeiro = o TMDB tem cartaz, mas todos em outro idioma (inglês etc.)."""
    galeria = [p for p in (det.get("images") or {}).get("posters", []) if p.get("file_path")]
    # vários cartazes: o principal do TMDB em português (o oficial, de cinema, em geral) e, se não houver,
    # o mais bem votado; a resolução só desempata (cartaz alternativo em alta não passa na frente do oficial)
    melhor = lambda ps: sorted(ps, key=lambda p: (-(p.get("vote_average") or 0), -(p.get("vote_count") or 0),
                                                  -(p.get("width") or 0)))[0]["file_path"]
    principal = next((p for p in galeria if p["file_path"] == det.get("poster_path")), None)
    if principal and principal.get("iso_639_1") == "pt":
        return principal["file_path"], False
    pt = [p for p in galeria if p.get("iso_639_1") == "pt"]
    if pt:
        return melhor(pt), False
    if principal and not principal.get("iso_639_1"):
        return principal["file_path"], False
    sem_idioma = [p for p in galeria if not p.get("iso_639_1")]
    if sem_idioma:
        return melhor(sem_idioma), False
    return None, bool(galeria or det.get("poster_path"))


# Ligações com o TMDB conferidas e recusadas (outro filme com o mesmo título):
# data/tmdb-errados.json {"id-do-filme": [ids do TMDB que não são ele]}. A busca não casa com elas.
_ERRADOS = None


def tmdb_errados(fid):
    global _ERRADOS
    if _ERRADOS is None:
        _ERRADOS = ler_json("tmdb-errados.json", {})
    return set(_ERRADOS.get(fid, []))


def procurar_tmdb(f):
    """Devolve (resultado ou None, dados do filme brasileiro casado ou None)."""
    vistos, cands = set(tmdb_errados(f["id"])), []
    buscas = [dict(query=f["t"], year=f["a"])] if f["a"] else []
    buscas.append(dict(query=f["t"]))
    for b in buscas:
        r = tmdb("/search/movie", language="pt-BR", include_adult="true", **{k: v for k, v in b.items() if v})
        for c in (r or {}).get("results", []):
            if c["id"] in vistos:
                continue
            vistos.add(c["id"])
            sim = max(parecido(f["t"], c.get("title")), parecido(f["t"], c.get("original_title")))
            na = nota_ano(f, ano_de(c.get("release_date")))
            if na and aceita(f, sim, ano_de(c.get("release_date"))):
                cands.append((na * (0.5 + 0.5 * sim), c))
        if any(n >= 0.9 for n, _ in cands):
            break
    for n, c in sorted(cands, key=lambda x: -x[0])[:4]:
        det = tmdb_detalhes(c["id"])
        if not det or not brasileiro(det):
            continue
        dados = ficha_tmdb(det)
        caminho, estrangeiro = poster_de(det)
        if caminho:
            return {"u": TMDB_IMG + caminho, "fonte": "tmdb", "tmdb": det["id"], "imdb": dados.get("imdb"),
                    "tit": det.get("title"), "y": dados.get("y"), "conf": round(n, 2)}, dados, False
        return None, dados, estrangeiro
    return None, None, False


def pais_pelo_imdb(tt):
    """'BR', 'outro' ou None (TMDB não conhece o filme)."""
    r = tmdb(f"/find/{tt}", external_source="imdb_id")
    if not r or not CHAVE:
        return None
    lst = r.get("movie_results") or r.get("tv_results") or []
    if not lst:
        return None
    det = tmdb_detalhes(lst[0]["id"]) if r.get("movie_results") else {}
    if not det:
        return None
    return "BR" if brasileiro(det) else "outro"


def tmdb_pelo_imdb(tt):
    """Detalhes do TMDB de um filme brasileiro achado pelo código do IMDb (ou None)."""
    r = tmdb(f"/find/{tt}", external_source="imdb_id")
    lst = (r or {}).get("movie_results") or []
    if not lst:
        return None
    det = tmdb_detalhes(lst[0]["id"])
    return det if det and brasileiro(det) else None


# ---------------------------------------------------------------- IMDb
def imagem_imdb(url):
    # o IMDb serve redimensionado trocando o sufixo: ._V1_.jpg → ._V1_QL75_UX380_.jpg
    return re.sub(r"\._V1_.*\.jpg$", "._V1_QL75_UX380_.jpg", url)


def sugestoes(q):
    q = norm(q)[:60]
    if not q:
        return []
    url = f"https://v3.sg.media-imdb.com/suggestion/x/{urllib.parse.quote(q)}.json?includeVideos=0"
    try:
        return json.loads(baixar(url)).get("d", [])
    except Exception:  # noqa: BLE001
        return []


def procurar_imdb(f, imdb_conhecido=None):
    if imdb_conhecido:  # o TMDB já disse qual é o filme (brasileiro), só falta a imagem
        for c in sugestoes(imdb_conhecido):
            if c.get("id") == imdb_conhecido and c.get("i", {}).get("imageUrl"):
                return {"u": imagem_imdb(c["i"]["imageUrl"]), "fonte": "imdb", "imdb": c["id"], "tit": c.get("l"), "y": c.get("y"), "conf": 1.0}
    cands, vistos = [], set()
    for q in (f["t"], f"{f['t']} {f['a'] or ''}"):
        for c in sugestoes(q):
            if c.get("id") in vistos or not str(c.get("id", "")).startswith("tt") or not c.get("i", {}).get("imageUrl"):
                continue
            vistos.add(c["id"])
            if c.get("qid") and c["qid"] not in TIPOS_IMDB:
                continue
            sim = parecido(f["t"], c.get("l"))
            na = nota_ano(f, c.get("y"))
            if na and aceita(f, sim, c.get("y")):
                cands.append((na * (0.5 + 0.5 * sim), sim, c))
        if any(n >= 0.9 for n, _, _ in cands):
            break
    for n, sim, c in sorted(cands, key=lambda x: -x[0])[:3]:
        pais = pais_pelo_imdb(c["id"])
        if pais == "outro":
            continue  # filme estrangeiro: errado
        if pais is None and not (sim >= 0.9 and nota_ano(f, c.get("y")) >= 0.85):
            continue  # sem como confirmar o país: só aceita se for quase idêntico
        return {"u": imagem_imdb(c["i"]["imageUrl"]), "fonte": "imdb", "imdb": c["id"], "tit": c.get("l"), "y": c.get("y"),
                "conf": round(n * (1 if pais == "BR" else 0.8), 2)}
    return None


INGRESSO_API = "https://api-content.ingresso.com/v0/events/url-key/{}/partnership/home"


def procurar_ingresso(f):
    """Pelo endereço do filme no site: o cartaz do ingresso.com (filmes lançados ou relançados em cinema).
    Só aceita filme brasileiro, de título igual, e do mesmo ano (±1) ou do mesmo diretor."""
    base = slug(f["t"])
    for chave in dict.fromkeys([base, f"{base}-{f['a']}" if f["a"] else base]):
        try:
            d = json.loads(baixar(INGRESSO_API.format(chave), {"Accept": "application/json"}, tentativas=2))
        except Exception:  # noqa: BLE001  (404: não há página com esse endereço)
            continue
        if "brasil" not in norm(d.get("countryOrigin")):
            continue
        if max(parecido(f["t"], d.get("title")), parecido(f["t"], d.get("originalTitle"))) < 0.9:
            continue
        anos = {d.get("releaseYear")} | {int(str((d.get("premiereDate") or {}).get("year") or 0) or 0)}
        ano_ok = f["a"] and any(a and abs(a - f["a"]) <= 1 for a in anos)
        diretores = [x.strip() for x in re.split(r",| e ", d.get("director") or "") if x.strip()]
        dir_ok = any(parecido(a, b) >= 0.85 for a in f["d"] for b in diretores)
        if not (ano_ok or dir_ok):
            continue
        img = next((i["url"] for i in d.get("images") or [] if i.get("type") == "PosterPortrait"), None)
        if img:
            return {"u": img, "fonte": "ingresso", "ingresso": d.get("urlKey"), "tit": d.get("title"),
                    "y": d.get("releaseYear"), "conf": 1.0 if ano_ok and dir_ok else 0.9}
    return None


LETTERBOXD = "https://letterboxd.com"
UA_NAVEGADOR = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def procurar_letterboxd(f, dados):
    """Quarta opção: o cartaz do Letterboxd. Chega ao filme pelo código do TMDB/IMDb (quando já
    sabemos) ou pelo endereço do título (a busca do site é bloqueada para robôs). Só filme
    brasileiro; pelo título, também o ano (±1) ou o diretor. Pede a imagem no maior tamanho."""
    caminhos = []
    if (dados or {}).get("tmdb"):
        caminhos.append((f"/tmdb/{dados['tmdb']}/", True))
    if (dados or {}).get("imdb"):
        caminhos.append((f"/imdb/{dados['imdb']}/", True))
    base = slug(f["t"])
    caminhos += [(f"/film/{base}/", False)] + ([(f"/film/{base}-{f['a']}/", False)] if f["a"] else [])
    for caminho, pelo_codigo in caminhos:
        try:
            html = baixar(LETTERBOXD + caminho, {"User-Agent": UA_NAVEGADOR}, tentativas=2).decode("utf-8", "ignore")
        except Exception:  # noqa: BLE001
            continue
        if "/films/country/brazil/" not in html:
            continue
        img = re.search(r'"image":"(https://a\.ltrbxd\.com/resized/film-poster/[^"]+)"', html)
        if not img:
            continue
        tit = re.search(r'<meta property="og:title" content="([^"]*?)(?: \((\d{4})\))?"', html)
        ano = int(tit.group(2)) if tit and tit.group(2) else None
        if not pelo_codigo:
            diretores = {slug(d) for d in f["d"]}
            dir_ok = any(d in diretores for d in re.findall(r'href="/director/([^/"]+)/"', html))
            ano_ok = bool(f["a"] and ano and abs(ano - f["a"]) <= 1)
            if not (dir_ok or ano_ok):
                continue
        u = re.sub(r"-0-\d+-0-\d+-crop", "-0-2000-0-3000-crop", img.group(1))   # o maior tamanho que houver
        m = re.search(r'letterboxd\.com/film/([^/"]+)/', html)
        return {"u": u, "fonte": "letterboxd", "letterboxd": m.group(1) if m else None,
                "tit": html_mod.unescape(tit.group(1)) if tit else None, "y": ano, "conf": 1.0 if pelo_codigo else 0.9}
    return None


_CATALOGO_INGRESSO = None


def cartaz_ingresso(f):
    """Primeira opção de PÔSTER: o cartaz do ingresso.com (o acervo mais correto).
    Procura no catálogo guardado por scripts/ingresso.py e, se não achar, tenta o endereço
    do filme no site. A ficha não vem daqui: continua vindo do TMDB/IMDb."""
    global _CATALOGO_INGRESSO
    import ingresso
    if _CATALOGO_INGRESSO is None:
        cat = ler_json("ingresso.json", {})
        _CATALOGO_INGRESSO = (cat.get("img_ok", {}), *ingresso.indice(cat))
    img_ok, itens, por_palavra = _CATALOGO_INGRESSO
    for r in (ingresso.casar(f, itens, por_palavra), procurar_ingresso(f)):
        # só vale se o cartaz abre (muitos endereços antigos do ingresso.com dão 404)
        if r and (img_ok[r["u"]] if r["u"] in img_ok else ingresso.imagem_existe(r["u"])):
            return r
    return None


def procurar(f):
    """Pôster: ingresso.com primeiro; depois TMDB, IMDb e Letterboxd.
    Dados (ficha, códigos TMDB/IMDb): sempre do TMDB/IMDb."""
    ing = cartaz_ingresso(f)
    r, dados = procurar_dados_e_poster(f)
    if ing:
        for k in ("tmdb", "imdb"):
            if (r or {}).get(k) or (dados or {}).get(k):
                ing[k] = (r or {}).get(k) or dados[k]
        return ing, dados
    return r, dados


def procurar_dados_e_poster(f):
    r, dados, estrangeiro = procurar_tmdb(f)
    # o TMDB só tem cartaz em outro idioma: o do IMDb costuma ser o mesmo, então vai direto ao ingresso.com
    if not r and not estrangeiro:
        r = procurar_imdb(f, (dados or {}).get("imdb"))
        if r and not dados and r.get("imdb") and CHAVE:
            det = tmdb_pelo_imdb(r["imdb"])  # pôster do IMDb, dados do TMDB
            if det:
                dados = ficha_tmdb(det)
                caminho, _ = poster_de(det)   # o TMDB tem o cartaz em português? então fica com ele
                if caminho:
                    r = {**r, "u": TMDB_IMG + caminho, "fonte": "tmdb", "tmdb": det["id"]}
    if not r:
        r = procurar_letterboxd(f, dados)
    return r, dados


def completar(fid, poster, dado):
    """Segunda passada: busca de novo a ficha no TMDB para filmes já casados."""
    tid = (dado or {}).get("tmdb") or (poster or {}).get("tmdb")
    if tid:
        det = tmdb_detalhes(tid)
        return ficha_tmdb(det) if det and det.get("id") else None
    tt = (dado or {}).get("imdb") or (poster or {}).get("imdb")
    if tt:
        det = tmdb_pelo_imdb(tt)
        return ficha_tmdb(det) if det else None
    return None


# ---------------------------------------------------------------- principal
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limite", type=int, default=100000)
    ap.add_argument("--sem-busca", action="store_true")
    ap.add_argument("--refazer", action="store_true", help="procura de novo todos os pôsteres automáticos")
    ap.add_argument("--paralelo", type=int, default=6)
    ap.add_argument("--falhas", action="store_true", help="tenta já de novo os filmes sem pôster (sem esperar 30 dias)")
    ap.add_argument("--completar-dados", action="store_true", help="atualiza a ficha (elenco, equipe…) dos filmes já casados")
    args = ap.parse_args()

    antes = {f["id"] for f in ler_json("filmes.json", [])}
    filmes = ler_planilha()
    ids = {f["id"] for f in filmes}
    novos = [f for f in filmes if f["id"] not in antes]
    removidos = len(antes - ids) if antes else 0
    # data e hora em que cada filme apareceu na planilha pela primeira vez ("últimos adicionados":
    # o mais recente primeiro). Os mais antigos guardam só a data (AAAA-MM-DD), que ordena antes.
    entradas = ler_json("entradas.json", {})
    agora_e = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for f in filmes:
        entradas.setdefault(f["id"], agora_e)
        f["e"] = entradas[f["id"]]
    gravar_json("entradas.json", {k: v for k, v in entradas.items() if k in ids})
    gravar_json("filmes.json", filmes, compacto=True)
    print(f"{len(filmes)} filmes na planilha ({len(novos) if antes else len(filmes)} novos, {removidos} removidos).")
    if not CHAVE:
        print("Aviso: sem TMDB_API_KEY; procurando só no IMDb, sem conferir o país.", file=sys.stderr)

    posteres = {} if args.refazer else ler_json("posteres.json", {})
    dados = ler_json("dados.json", {})
    falhas = {} if args.refazer or args.falhas else ler_json("posteres-falhas.json", {})
    posteres = {k: v for k, v in posteres.items() if k in ids}
    dados = {k: v for k, v in dados.items() if k in ids}
    falhas = {k: v for k, v in falhas.items() if k in ids}
    agora = datetime.now(timezone.utc)
    achados = 0

    if not args.sem_busca:
        def vencida(k):
            try:
                return agora - datetime.fromisoformat(falhas[k]) > timedelta(days=30)
            except Exception:  # noqa: BLE001
                return True

        fila = [f for f in filmes if f["id"] not in posteres and (f["id"] not in falhas or vencida(f["id"]))][: args.limite]
        print(f"Procurando {len(fila)} pôsteres (ingresso.com, TMDB, IMDb e Letterboxd)…", flush=True)
        with ThreadPoolExecutor(args.paralelo) as ex:
            for i, (f, (r, d)) in enumerate(zip(fila, ex.map(procurar, fila)), 1):
                if d:
                    dados[f["id"]] = d
                if r:
                    posteres[f["id"]] = r
                    falhas.pop(f["id"], None)
                    achados += 1
                else:
                    falhas[f["id"]] = agora.isoformat(timespec="seconds")
                if i % 250 == 0:
                    print(f"  {i}/{len(fila)} ({achados} achados)", flush=True)
                    gravar_json("posteres.json", posteres)
                    gravar_json("posteres-falhas.json", falhas)
                    gravar_json("dados.json", dados)
        gravar_json("posteres.json", posteres)
        gravar_json("posteres-falhas.json", falhas)
        gravar_json("dados.json", dados)

        # filmes novos no ingresso.com: o cartaz de lá passa na frente do pôster que o filme já tinha
        try:
            import ingresso
            ingresso.aplicar(ingresso.varrer(ler_json("ingresso.json", {})))
            posteres = ler_json("posteres.json", {})
            falhas = ler_json("posteres-falhas.json", {})
        except Exception as e:  # noqa: BLE001  (o ingresso.com fora do ar não impede o resto)
            print(f"Aviso: ingresso.com não respondeu ({e}).", file=sys.stderr)

    # completa a ficha dos filmes casados que ainda não têm todos os campos
    if CHAVE and (not args.sem_busca or args.completar_dados):
        faltam = [k for k in ids if (k in posteres or k in dados) and (dados.get(k) or {}).get("v", 0) < VERSAO_DADOS]
        if faltam:
            print(f"Completando a ficha de {len(faltam)} filmes…", flush=True)
            with ThreadPoolExecutor(args.paralelo) as ex:
                for i, (k, d) in enumerate(zip(faltam, ex.map(lambda k: completar(k, posteres.get(k), dados.get(k)), faltam)), 1):
                    if d:
                        dados[k] = d
                    else:
                        dados.setdefault(k, {})["v"] = VERSAO_DADOS  # não há no TMDB: não tenta de novo
                    if i % 250 == 0:
                        print(f"  fichas {i}/{len(faltam)}", flush=True)
                        gravar_json("dados.json", dados)
            gravar_json("dados.json", dados)

    # gênero vai junto com o filme (o catálogo filtra por ele sem carregar dados.json)
    dados_plex = ler_json("dados-plex.json", {})
    for f in filmes:
        g = (dados.get(f["id"]) or {}).get("gen") or (dados_plex.get(f["id"]) or {}).get("gen")
        if g:
            f["g"] = g
        else:
            f.pop("g", None)
    gravar_json("filmes.json", filmes, compacto=True)

    fontes = {}
    for v in posteres.values():
        fontes[v.get("fonte", "imdb")] = fontes.get(v.get("fonte", "imdb"), 0) + 1
    resumo = {
        "em": agora.isoformat(timespec="seconds"),
        "total": len(filmes),
        "novos": [f["id"] for f in novos] if antes else [],
        "removidos": removidos,
        "posteres_achados": achados,
        "com_poster": len(posteres),
        "fontes": fontes,
    }
    atual = ler_json("atualizacao.json", {})
    # só regrava quando algo mudou, para não gerar commit à toa
    if {k: v for k, v in atual.items() if k != "em"} != {k: v for k, v in resumo.items() if k != "em"}:
        gravar_json("atualizacao.json", resumo)
    print(f"Pôsteres achados agora: {achados}. Com pôster: {len(posteres)}/{len(filmes)} {fontes}.")


if __name__ == "__main__":
    import paginas  # catalogo/index.html sempre igual ao index.html
    paginas.gerar()
    r = main()
    paginas.gerar_filmes()   # página de cada filme (filme/<id>/), com os dados novos
    paginas.gerar_colecoes()   # coleções (colecoes/ e o bloco da home): pôsteres e números atualizados
    paginas.gerar()   # a home pode ter mudado: catalogo/ e numeros/ acompanham
    sys.exit(r)
