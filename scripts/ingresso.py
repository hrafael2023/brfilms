#!/usr/bin/env python3
"""Pôsteres do ingresso.com: o acervo mais correto (cartaz oficial de lançamento).

O ingresso.com entra só com o PÔSTER. Ficha, sinopse, elenco e os códigos
TMDB/IMDb continuam vindo do TMDB e do IMDb (scripts/atualizar.py).

1. varrer: lê os filmes do ingresso.com pelo número (api-content.ingresso.com/
   v0/events/<id>) e guarda em data/ingresso.json só os brasileiros com cartaz.
   Da segunda vez em diante continua de onde parou (filmes novos).
2. aplicar: para cada filme da planilha, procura no catálogo guardado um filme
   brasileiro de título igual (ou o título original) e do mesmo diretor (ou do
   mesmo ano ±1, quando o ingresso.com não diz o diretor). Achou: o cartaz do ingresso.com passa a ser o pôster
   automático do filme (data/posteres.json), guardando os códigos TMDB/IMDb que
   já existiam. Pôsteres trocados à mão (posteres-manuais.json) continuam valendo.

Uso:
    python3 scripts/ingresso.py              # varre o que falta e aplica
    python3 scripts/ingresso.py --tudo       # varre de novo do número 1
    python3 scripts/ingresso.py --so-aplicar # só aplica o catálogo já guardado
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from atualizar import gravar_json, ler_json, norm, parecido  # noqa: E402

API = "https://api-content.ingresso.com/v0/events/{}"
PROXIMOS = "https://api-content.ingresso.com/v0/events/coming-soon/partnership/home"
EM_CARTAZ = "https://api-content.ingresso.com/v0/templates/nowplaying/1?partnership=home"
UA = "Mozilla/5.0 (brfilms; catalogo pessoal de filmes brasileiros)"
FOLGA = 1500   # números vazios seguidos depois do último filme conhecido


def pedir(url):
    """JSON da API; None quando o número não existe (204/404)."""
    for t in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                corpo = r.read()
                return json.loads(corpo) if r.status == 200 and corpo else None
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(int(e.headers.get("Retry-After", 0) or 0) or 3 * (t + 1))
        except Exception:  # noqa: BLE001
            time.sleep(3 * (t + 1))
    raise RuntimeError(f"sem resposta: {url}")


def resumo(d):
    """Só o que serve para casar e mostrar o cartaz."""
    img = next((i["url"] for i in d.get("images") or [] if i.get("type") == "PosterPortrait" and i.get("url")), None)
    if not img or "brasil" not in norm(d.get("countryOrigin")):
        return None
    anos = sorted({a for a in (d.get("releaseYear"), int(str((d.get("premiereDate") or {}).get("year") or 0) or 0)) if a})
    return {"k": d.get("urlKey"), "t": d.get("title"), "to": d.get("originalTitle"), "a": anos,
            "d": d.get("directors") or d.get("director") or "", "img": img}


def vitrine():
    """Números dos filmes que o ingresso.com mostra hoje (próximos lançamentos e em cartaz):
    são relidos a cada rodada, porque o cartaz e os dados costumam chegar depois."""
    ids = set()
    for url in (PROXIMOS, EM_CARTAZ):
        try:
            d = pedir(url)
        except RuntimeError:
            continue
        itens = d if isinstance(d, list) else (d or {}).get("items") or []
        for x in itens:
            x = x.get("event", x) if isinstance(x, dict) else {}
            if str(x.get("id", "")).isdigit():
                ids.add(int(x["id"]))
    return ids


def varrer(cat, do_zero=False, paralelo=4):
    filmes = {} if do_zero else cat.get("filmes", {})
    inicio = 1 if do_zero else cat.get("ate", 0) + 1
    vistos = vitrine()
    fim = max(max(vistos, default=0), cat.get("ultimo", 0)) + FOLGA
    numeros = sorted(set(range(inicio, fim + 1)) | {i for i in vistos if i < inicio})
    print(f"ingresso.com: lendo {len(numeros)} números (de {inicio} a {fim}, mais os da vitrine)…", flush=True)

    def um(i):
        try:
            return i, pedir(API.format(i))
        except RuntimeError:
            return i, "erro"

    ultimo, erros = cat.get("ultimo", 0), []
    with ThreadPoolExecutor(paralelo) as ex:
        for n, (i, d) in enumerate(ex.map(um, numeros), 1):
            if d == "erro":
                erros.append(i)
            elif d:
                ultimo = max(ultimo, i)
                r = resumo(d)
                if r:
                    filmes[str(i)] = r
                else:
                    filmes.pop(str(i), None)
            if n % 2000 == 0:
                print(f"  {i}/{fim}: {len(filmes)} filmes brasileiros com cartaz", flush=True)
                gravar_json("ingresso.json", {"ate": min(i, ultimo), "ultimo": ultimo, "filmes": filmes, "img_ok": cat.get("img_ok", {})})
    # "ate" = até onde não precisa ler de novo: para no último número com filme (os vazios depois
    # dele podem ganhar filme) e antes do primeiro número que deu erro
    ate = min([ultimo] + [e - 1 for e in erros if e >= inicio])
    cat = {"ate": max(ate, inicio - 1), "ultimo": ultimo, "filmes": filmes, "img_ok": cat.get("img_ok", {})}
    gravar_json("ingresso.json", cat)
    print(f"ingresso.com: {len(filmes)} filmes brasileiros com cartaz (último número com filme: {ultimo}"
          + (f"; {len(erros)} números sem resposta, tentados de novo na próxima" if erros else "") + ")")
    return cat


def diretores(s):
    return [x.strip() for x in re.split(r"[,;&\n]| e ", s or "") if x.strip()]


def mesmo_diretor(a, b):
    """Nome parecido ou o mesmo sobrenome ("Cacá Diegues" = "Carlos Diegues", "Marão" = "Marcelo Fabri Marão")."""
    if parecido(a, b) >= 0.85:
        return True
    sa, sb = norm(a).split(), norm(b).split()
    return bool(sa and sb) and sa[-1] == sb[-1] and len(sa[-1]) >= 4


def indice(cat):
    """Catálogo pronto para casar: filmes por palavra do título (para não comparar tudo com tudo)."""
    itens = list(cat.get("filmes", {}).values())
    por_palavra = {}
    for i, x in enumerate(itens):
        for t in (x["t"], x["to"]):
            for p in set(norm(t).split()):
                if len(p) >= 3:
                    por_palavra.setdefault(p, set()).add(i)
    return itens, por_palavra


def casar(f, itens, por_palavra):
    """O cartaz do ingresso.com para o filme f, ou None. Mesmas regras de antes:
    título igual (≥ 0,9) e o mesmo diretor; sem diretor no ingresso.com, o ano ±1."""
    palavras = [p for p in norm(f["t"]).split() if len(p) >= 3]
    cands = set().union(*(por_palavra.get(p, set()) for p in palavras)) if palavras else set(range(len(itens)))
    melhor = None
    for i in cands:
        x = itens[i]
        sim = max(parecido(f["t"], x["t"]), parecido(f["t"], x["to"]))
        if sim < 0.9:
            continue
        ano_ok = bool(f.get("a")) and any(abs(a - f["a"]) <= 1 for a in x["a"])
        dirs = diretores(x["d"])
        dir_ok = any(mesmo_diretor(a, b) for a in f.get("d") or [] for b in dirs)
        # só o ano não basta quando o ingresso.com diz que o diretor é outro (Desvio, Hamlet, Maria…)
        if not (dir_ok or (ano_ok and not dirs)):
            continue
        nota = sim + ano_ok + dir_ok
        if not melhor or nota > melhor[0]:
            melhor = (nota, x, ano_ok and dir_ok)
    if not melhor:
        return None
    _, x, ambos = melhor
    return {"u": x["img"], "fonte": "ingresso", "ingresso": x["k"], "tit": x["t"],
            "y": x["a"][0] if x["a"] else None, "conf": 1.0 if ambos else 0.9}


def imagem_existe(url):
    """O cartaz abre? (≈10% dos endereços do ingresso.com dão 404)"""
    for t in range(3):
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                tam = r.headers.get("Content-Length")
                return r.status == 200 and (not tam or int(tam) > 2000)
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                return False
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2 * (t + 1))
    return None   # sem resposta: confere de novo na próxima


def conferir_imagens(cat, urls, paralelo=6):
    """Guarda em cat["img_ok"] se cada cartaz abre; só confere os que ainda não sabe."""
    ok = cat.setdefault("img_ok", {})
    falta = sorted({u for u in urls if u not in ok})
    if falta:
        print(f"ingresso.com: conferindo {len(falta)} cartazes…", flush=True)
        with ThreadPoolExecutor(paralelo) as ex:
            for u, r in zip(falta, ex.map(imagem_existe, falta)):
                if r is not None:
                    ok[u] = r
        gravar_json("ingresso.json", cat)
    return ok


def aplicar(cat):
    filmes = ler_json("filmes.json", [])
    posteres = ler_json("posteres.json", {})
    manuais = ler_json("posteres-manuais.json", {})
    falhas = ler_json("posteres-falhas.json", {})
    itens, por_palavra = indice(cat)
    achados = {f["id"]: r for f in filmes if (r := casar(f, itens, por_palavra))}
    antigos = [v["u"] for v in posteres.values() if v.get("fonte") == "ingresso"]
    img_ok = conferir_imagens(cat, [r["u"] for r in achados.values()] + antigos)
    # pôster do ingresso.com que saiu do ar: sai daqui, e o atualizar.py procura outro nas outras fontes
    quebrados = [k for k, v in posteres.items() if v.get("fonte") == "ingresso" and img_ok.get(v["u"]) is False]
    for k in quebrados:
        del posteres[k]
        falhas.pop(k, None)
    trocados, novos, iguais, com_manual, sem_imagem = [], [], 0, [], 0
    for f in filmes:
        r = achados.get(f["id"])
        if not r:
            continue
        if not img_ok.get(r["u"], True):
            sem_imagem += 1
            continue
        antes = posteres.get(f["id"])
        if antes and antes.get("fonte") == "ingresso" and antes.get("u") == r["u"]:
            iguais += 1
            continue
        # guarda os códigos que ligam o filme ao TMDB/IMDb (a ficha continua vindo de lá)
        for k in ("tmdb", "imdb"):
            if (antes or {}).get(k):
                r[k] = antes[k]
        posteres[f["id"]] = r
        falhas.pop(f["id"], None)
        (trocados if antes else novos).append(f["id"])
        if f["id"] in manuais:
            com_manual.append(f["id"])
    gravar_json("posteres.json", posteres)
    gravar_json("posteres-falhas.json", falhas)
    print(f"ingresso.com: {len(trocados)} pôsteres trocados, {len(novos)} filmes ganharam pôster, {iguais} já eram do ingresso.com"
          f" ({sem_imagem} casados mas com o cartaz fora do ar no ingresso.com).")
    if quebrados:
        print(f"  {len(quebrados)} pôsteres do ingresso.com saíram do ar e serão procurados de novo nas outras fontes.")
    if com_manual:
        print(f"  {len(com_manual)} deles têm pôster trocado à mão, que continua valendo: {', '.join(com_manual)}")
    return trocados, novos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tudo", action="store_true", help="varre de novo do número 1")
    ap.add_argument("--so-aplicar", action="store_true", help="não consulta o ingresso.com, só aplica o catálogo guardado")
    ap.add_argument("--paralelo", type=int, default=4)
    args = ap.parse_args()
    cat = ler_json("ingresso.json", {})
    if not args.so_aplicar:
        cat = varrer(cat, args.tudo, args.paralelo)
    aplicar(cat)


if __name__ == "__main__":
    main()
