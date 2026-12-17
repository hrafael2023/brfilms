#!/usr/bin/env python3
"""Troca a arte de divulgação pelo cartaz de cinema nos pôsteres que vieram do TMDB.

O cartaz principal do TMDB muitas vezes é a arte de divulgação (só o título sobre a foto). O cartaz
de cinema tem o bloco de créditos no pé, logos, prêmios: muito texto miúdo. Este script lê o texto
das imagens com o Vision do macOS (scripts/cartaz_ocr.swift), por isso só roda num Mac.

Para cada filme casado com o TMDB (pôster de qualquer fonte, menos ingresso.com, que já é o cartaz,
e menos os escolhidos à mão), olha os cartazes do filme no TMDB, em português ou sem idioma. Se o
atual não tem texto miúdo e outro tem, troca.
O resultado de cada filme fica em data/cartazes.json, para não conferir de novo.

    python3 scripts/cartazes.py [--desde 1890] [--limite N] [--paralelo 6] [--so-mostrar]
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from atualizar import TMDB_IMG, gravar_json, ler_json, tmdb  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
OCR = Path(tempfile.gettempdir()) / "brfilms-cartaz-ocr"
MIN_LETRAS = 50       # o cartaz de cinema passa de 100 letras miúdas; a arte de divulgação fica em 0
MAX_OUTROS = 8


def compilar():
    fonte = RAIZ / "scripts" / "cartaz_ocr.swift"
    if not OCR.exists() or OCR.stat().st_mtime < fonte.stat().st_mtime:
        subprocess.run(["swiftc", "-O", str(fonte), "-o", str(OCR)], check=True)


def ler_texto(arquivos):
    """{arquivo: letras miúdas} lendo várias imagens num processo só."""
    if not arquivos:
        return {}
    r = subprocess.run([str(OCR), *arquivos], capture_output=True, text=True, timeout=900)
    saida = {}
    for linha in r.stdout.splitlines():
        partes = linha.split("\t")
        if len(partes) == 4:
            saida[partes[0]] = int(partes[2])
    return saida


def baixar(url, destino):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (brfilms)"})
        with urllib.request.urlopen(req, timeout=30) as r, open(destino, "wb") as f:
            f.write(r.read())
        return True
    except Exception:
        return False


def caminho_tmdb(u):
    return "/" + u.rsplit("/", 1)[-1]


def maior(u):
    """O mesmo pôster num tamanho em que o texto miúdo dá para ler."""
    u = u.replace("/t/p/w342/", "/t/p/w780/").replace("/t/p/w500/", "/t/p/w780/")
    return re.sub(r"\._V1_.*\.jpg$", "._V1_QL80_UX780_.jpg", u)


def conferir(fid, p, pasta):
    """Devolve o registro do filme: letras do atual e, se houver, o cartaz que deve entrar."""
    tid = p.get("tmdb")
    atual = caminho_tmdb(p["u"]) if p.get("fonte") == "tmdb" else "ATUAL"
    im = tmdb(f"/movie/{tid}/images", include_image_language="pt,null") or {}
    outros = [x for x in im.get("posters", []) if x.get("file_path") and x["file_path"] != atual]
    # português antes de "sem idioma" (a arte sem texto quase nunca é o cartaz); dentro deles, os mais votados
    outros.sort(key=lambda x: (x.get("iso_639_1") != "pt", -(x.get("vote_average") or 0)))
    outros = outros[:MAX_OUTROS]
    if not outros:
        return {"atual": None, "outros": 0}
    arqs = {}
    urls = {atual: maior(p["u"])} | {x["file_path"]: "https://image.tmdb.org/t/p/w780" + x["file_path"] for x in outros}
    for c, u in urls.items():
        destino = os.path.join(pasta, fid + "_" + c.strip("/"))
        if baixar(u, destino):
            arqs[c] = destino
    try:
        return avaliar(atual, arqs)
    finally:
        for a in arqs.values():
            os.remove(a)


def avaliar(atual, arqs):
    if atual not in arqs:
        return {"erro": "não baixou o atual"}
    notas = ler_texto([arqs[atual]])
    reg = {"atual": notas.get(arqs[atual], 0), "outros": len(arqs) - 1}
    if reg["atual"] >= MIN_LETRAS:
        return reg   # já é cartaz de cinema
    notas = ler_texto([arqs[c] for c in arqs if c != atual])
    melhor = max(((notas.get(arqs[c], 0), c) for c in arqs if c != atual), default=(0, None))
    if melhor[0] >= MIN_LETRAS:
        reg["novo"], reg["letras"] = melhor[1], melhor[0]
    return reg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limite", type=int, default=100000)
    ap.add_argument("--paralelo", type=int, default=6)
    ap.add_argument("--desde", type=int, default=0, help="posição no catálogo já conferida à mão")
    ap.add_argument("--so-mostrar", action="store_true", help="confere e lista, sem trocar os pôsteres")
    args = ap.parse_args()
    compilar()

    posteres = ler_json("posteres.json", {})
    manuais = ler_json("posteres-manuais.json", {})
    feitos = ler_json("cartazes.json", {})
    # mesma ordem do catálogo do site ("últimos adicionados"); --desde N pula os N primeiros, já conferidos à mão
    filmes = ler_json("filmes.json", [])
    norm_t = lambda t: re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().lower()).strip()
    filmes.sort(key=lambda f: norm_t(f["t"]))
    filmes.sort(key=lambda f: -(f.get("a") or 0))
    filmes.sort(key=lambda f: f.get("e") or "", reverse=True)
    if args.desde:
        print(f"começa depois de: {filmes[args.desde - 1]['id']} ({args.desde} de {len(filmes)})")
    ordem = [f["id"] for f in filmes[args.desde:]]
    fila = [(k, posteres[k]) for k in ordem
            if isinstance(posteres.get(k), dict) and posteres[k].get("tmdb") and posteres[k].get("u")
            and posteres[k].get("fonte") != "ingresso" and k not in manuais and k not in feitos][: args.limite]
    print(f"{len(fila)} pôsteres do TMDB para conferir ({len(feitos)} já conferidos)")

    pasta = tempfile.mkdtemp(prefix="brfilms-cartazes-")
    n = 0
    with ThreadPoolExecutor(args.paralelo) as ex:
        for (fid, p), reg in zip(fila, ex.map(lambda kv: conferir(kv[0], kv[1], pasta), fila)):
            feitos[fid] = {**reg, "u": p["u"]}
            n += 1
            if reg.get("novo"):
                print(f"  troca: {fid}  {p['u']}  ->  {TMDB_IMG}{reg['novo']}  ({reg['letras']} letras)")
            if n % 50 == 0:
                print(f"  {n}/{len(fila)}")
                gravar_json("cartazes.json", feitos)
    gravar_json("cartazes.json", feitos)

    trocas = {k: r for k, r in feitos.items() if r.get("novo") and not r.get("aplicado")}
    if args.so_mostrar:
        print(f"{len(trocas)} trocas encontradas (não aplicadas)")
        return
    for k, r in trocas.items():
        p = posteres.get(k)
        if p and p.get("u") == r["u"] and k not in manuais:
            p.update({"u": TMDB_IMG + r["novo"], "fonte": "tmdb", "cartaz": 1})
            for x in ("pag", "letterboxd", "ingresso", "wiki"):
                p.pop(x, None)
            r["aplicado"] = 1
    gravar_json("posteres.json", posteres)
    gravar_json("cartazes.json", feitos)
    print(f"{sum(1 for r in trocas.values() if r.get('aplicado'))} pôsteres trocados pelo cartaz de cinema")


if __name__ == "__main__":
    main()
