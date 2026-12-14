#!/usr/bin/env python3
"""Lê a planilha de filmes e procura os pôsteres.

1. Baixa a aba "Full List" da planilha em CSV e gera data/filmes.json.
2. Para cada filme sem pôster, procura no IMDb (sugestões de título, sem chave)
   e guarda em data/posteres.json. Os não encontrados vão para
   data/posteres-falhas.json e são tentados de novo depois de 30 dias.

Pôsteres trocados à mão (data/posteres-manuais.json) têm prioridade e
são tratados por scripts/posteres_manuais.py.

Uso:
    python3 scripts/atualizar.py              # tudo
    python3 scripts/atualizar.py --limite 300 # no máximo 300 buscas novas
    python3 scripts/atualizar.py --sem-busca  # só a planilha
"""
import argparse
import csv
import io
import json
import re
import sys
import time
import unicodedata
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
TIPOS_OK = {"movie", "short", "tvMovie", "video", "tvSpecial", "tvShort", "musicVideo", "tvMiniSeries", "documentary"}


def norm(s):
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def slug(s):
    return norm(s).replace(" ", "-")[:70].strip("-")


def minutos(d):
    p = [int(x) for x in re.findall(r"\d+", d or "")]
    if len(p) == 3:
        return round(p[0] * 60 + p[1] + p[2] / 60, 1)
    if len(p) == 2:
        return round(p[0] + p[1] / 60, 1)
    return None


def baixar(url, tentativas=3):
    for t in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.5"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except Exception:  # noqa: BLE001
            if t == tentativas - 1:
                raise
            time.sleep(2 * (t + 1))


def ler_planilha():
    texto = baixar(CSV_URL).decode("utf-8")
    linhas = list(csv.reader(io.StringIO(texto)))
    cab = [c.strip().upper() for c in linhas[0]]
    i_ano, i_tit, i_dur, i_res = (cab.index(c) for c in ("ANO", "TITLE", "DURATION", "RESOLUTION"))
    i_dirs = [i for i, c in enumerate(cab) if c.startswith("DIRECTOR")]
    filmes, usados = [], {}
    for l in linhas[1:]:
        l += [""] * (len(cab) - len(l))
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
        filmes.append({"id": fid, "t": titulo, "a": ano, "d": dirs, "m": minutos(l[i_dur]), "dur": l[i_dur].strip(), "r": l[i_res].strip()})
    filmes.sort(key=lambda f: (f["a"] or 9999, norm(f["t"])))
    return filmes


def ler_json(nome, padrao):
    try:
        return json.loads((DADOS / nome).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return padrao


def gravar_json(nome, dados, compacto=False):
    txt = json.dumps(dados, ensure_ascii=False, separators=(",", ":") if compacto else None, indent=None if compacto else 1, sort_keys=not compacto)
    (DADOS / nome).write_text(txt + "\n")


def imagem_pequena(url):
    # IMDb serve redimensionado trocando o sufixo: ._V1_.jpg → ._V1_QL75_UX380_.jpg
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


def nota(f, c):
    """Quão provável é que o resultado c do IMDb seja o filme f (0 = descarta)."""
    if not c.get("i", {}).get("imageUrl") or not str(c.get("id", "")).startswith("tt"):
        return 0
    if c.get("qid") and c["qid"] not in TIPOS_OK:
        return 0
    y = c.get("y")
    if f["a"] and y:
        dif = abs(y - f["a"])
        if dif > 2:
            return 0
        pa = {0: 1.0, 1: 0.8, 2: 0.5}[dif]
    elif f["a"]:
        pa = 0.3
    else:
        pa = 0.6
    sim = SequenceMatcher(None, norm(f["t"]), norm(c.get("l", ""))).ratio()
    # títulos diferentes (ex.: tradução em inglês) ficam de fora: melhor sem pôster que com o errado
    return pa * (0.55 + 0.45 * sim) if sim >= 0.6 else 0


def wikipedia(f):
    """Imagem principal do verbete do filme na Wikipédia (pt, depois en)."""
    alvo = norm(f["t"])
    for lingua, palavra in (("pt", "filme"), ("en", "film")):
        q = f'{f["t"]} {palavra} {f["a"] or ""}'
        url = (f"https://{lingua}.wikipedia.org/w/api.php?action=query&format=json&generator=search&gsrlimit=5"
               f"&gsrsearch={urllib.parse.quote(q)}&prop=pageimages|extracts&exintro=1&explaintext=1&exchars=600"
               f"&piprop=thumbnail&pithumbsize=500")
        try:
            paginas = json.loads(baixar(url, tentativas=4)).get("query", {}).get("pages", {}).values()
        except Exception:  # noqa: BLE001
            return "erro"  # limite de acessos: tenta de novo na próxima rodada
        time.sleep(0.4)
        for pg in sorted(paginas, key=lambda x: x.get("index", 99)):
            img = pg.get("thumbnail", {}).get("source")
            if not img or re.search(r"\.svg|logo|flag|bandeira", img, re.I):
                continue
            titulo = norm(re.sub(r"\(.*?\)", "", pg.get("title", "")))
            texto = norm(pg.get("extract", ""))
            if SequenceMatcher(None, alvo, titulo).ratio() < 0.85:
                continue
            if f["a"] and str(f["a"]) not in texto:
                continue
            if not re.search(r"\b(filme|film|documentario|documentary|curta|longa)\b", texto):
                continue
            return {"u": img, "wiki": f'{lingua}:{pg["title"]}', "tit": pg["title"], "conf": 0.7}
    return None


def procurar_imdb(f):
    melhores = []
    for q in (f["t"], f"{f['t']} {f['a'] or ''}"):
        for c in sugestoes(q):
            n = nota(f, c)
            if n:
                melhores.append((n, c))
        if melhores and max(m[0] for m in melhores) >= 0.75:
            break
    if not melhores:
        return None
    n, c = max(melhores, key=lambda m: m[0])
    if n < 0.45:
        return None
    return {"u": imagem_pequena(c["i"]["imageUrl"]), "imdb": c["id"], "tit": c.get("l"), "y": c.get("y"), "conf": round(n, 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limite", type=int, default=100000)
    ap.add_argument("--sem-busca", action="store_true")
    ap.add_argument("--paralelo", type=int, default=6)
    args = ap.parse_args()

    filmes = ler_planilha()
    gravar_json("filmes.json", filmes, compacto=True)
    print(f"{len(filmes)} filmes na planilha.")
    if args.sem_busca:
        return

    posteres = ler_json("posteres.json", {})
    falhas = ler_json("posteres-falhas.json", {})
    agora = datetime.now(timezone.utc)
    ids = {f["id"] for f in filmes}
    posteres = {k: v for k, v in posteres.items() if k in ids}
    falhas = {k: v for k, v in falhas.items() if k in ids}

    def vencida(k):
        try:
            return agora - datetime.fromisoformat(falhas[k]) > timedelta(days=30)
        except Exception:  # noqa: BLE001
            return True

    fila = [f for f in filmes if f["id"] not in posteres and (f["id"] not in falhas or vencida(f["id"]))][: args.limite]
    print(f"Procurando {len(fila)} pôsteres no IMDb…")
    achados, sem = 0, []
    with ThreadPoolExecutor(args.paralelo) as ex:
        for i, (f, r) in enumerate(zip(fila, ex.map(procurar_imdb, fila)), 1):
            if r:
                posteres[f["id"]] = r
                falhas.pop(f["id"], None)
                achados += 1
            else:
                sem.append(f)
            if i % 250 == 0:
                print(f"  IMDb {i}/{len(fila)} ({achados} achados)", flush=True)
                gravar_json("posteres.json", posteres)
    gravar_json("posteres.json", posteres)
    # a Wikipédia limita acessos: uma busca por vez, com pausa
    print(f"Procurando {len(sem)} na Wikipédia…", flush=True)
    for i, f in enumerate(sem, 1):
        r = wikipedia(f)
        if r == "erro":
            continue
        if r:
            posteres[f["id"]] = r
            falhas.pop(f["id"], None)
            achados += 1
        else:
            falhas[f["id"]] = agora.isoformat(timespec="seconds")
        if i % 250 == 0:
            print(f"  Wikipédia {i}/{len(sem)} ({achados} achados)", flush=True)
            gravar_json("posteres.json", posteres)
            gravar_json("posteres-falhas.json", falhas)
    gravar_json("posteres.json", posteres)
    gravar_json("posteres-falhas.json", falhas)
    print(f"Achados agora: {achados}. Com pôster: {len(posteres)}/{len(filmes)}.")


if __name__ == "__main__":
    sys.exit(main())
