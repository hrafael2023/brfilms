#!/usr/bin/env python3
"""Troca a arte de divulgação pelo cartaz de cinema nos pôsteres que vieram do TMDB.

O cartaz principal do TMDB muitas vezes é a arte de divulgação (só o título sobre a foto). O cartaz
de cinema tem o bloco de créditos no pé, logos, prêmios: muito texto miúdo. Este script lê o texto
das imagens com o Vision do macOS (scripts/cartaz_ocr.swift), por isso só roda num Mac.

Para cada filme casado com o TMDB (pôster de qualquer fonte, menos ingresso.com, que já é o cartaz,
e menos os escolhidos à mão), olha os cartazes do filme no TMDB, em português ou sem idioma. Se o
atual não tem texto miúdo e outro tem, troca.
O resultado de cada filme fica em data/cartazes.json, para não conferir de novo.

Com --outras-fontes, confere os pôsteres que vieram de outros sites (IMDb, Letterboxd, MakingOff,
Embaúba, Vertentes): o código do TMDB vem de data/dados.json ou do IMDb.

    python3 scripts/cartazes.py [--desde 1890] [--outras-fontes] [--limite N] [--paralelo 6] [--so-mostrar]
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
from atualizar import TMDB_IMG, gravar_json, imagem_imdb, ler_json, sugestoes, tmdb  # noqa: E402

TMDB_FIND = lambda tt: ((tmdb(f"/find/{tt}", external_source="imdb_id") or {}).get("movie_results") or [{}])[0].get("id")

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


def conferir(fid, p, pasta, tid=None):
    """Devolve o registro do filme: letras do atual e, se houver, o cartaz que deve entrar."""
    tid = tid or p.get("tmdb")
    atual = caminho_tmdb(p["u"]) if p.get("fonte") == "tmdb" else "ATUAL"
    outros = []
    if tid:
        im = tmdb(f"/movie/{tid}/images", include_image_language="pt,null") or {}
        outros = [x for x in im.get("posters", []) if x.get("file_path") and x["file_path"] != atual]
        # português antes de "sem idioma" (a arte sem texto quase nunca é o cartaz); dentro deles, os mais votados
        outros.sort(key=lambda x: (x.get("iso_639_1") != "pt", -(x.get("vote_average") or 0)))
    urls = {x["file_path"]: "https://image.tmdb.org/t/p/w780" + x["file_path"] for x in outros[:MAX_OUTROS]}
    # pôster de outro site: o cartaz principal do IMDb também concorre
    tt = p.get("imdb")
    if tt and p.get("fonte") not in ("tmdb", "imdb"):   # (inclui os escolhidos à mão)
        for c in sugestoes(tt):
            if c.get("id") == tt and c.get("i", {}).get("imageUrl"):
                urls[imagem_imdb(c["i"]["imageUrl"])] = maior(c["i"]["imageUrl"])
    if not urls:
        return {"atual": None, "outros": 0, **({} if tid else {"sem_tmdb": 1})}
    urls = {atual: maior(p["u"])} | urls
    arqs = {}
    for c, u in urls.items():
        destino = os.path.join(pasta, fid + "_" + re.sub(r"[^A-Za-z0-9._-]", "_", c)[-80:])
        if not u.startswith("http"):   # pôster guardado no próprio site (posteres/...)
            if (RAIZ / u).exists():
                arqs[c] = str(RAIZ / u)
            continue
        if baixar(u, destino):
            arqs[c] = destino
    try:
        return avaliar(atual, arqs)
    finally:
        for a in arqs.values():
            if a.startswith(pasta):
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
    ap.add_argument("--outras-fontes", action="store_true", help="pôsteres que não vieram do TMDB")
    ap.add_argument("--manuais", action="store_true", help="pôsteres escolhidos à mão: só sugere, nunca troca")
    ap.add_argument("--so-mostrar", action="store_true", help="confere e lista, sem trocar os pôsteres")
    args = ap.parse_args()
    compilar()

    posteres = ler_json("posteres.json", {})
    manuais = ler_json("posteres-manuais.json", {})
    feitos = ler_json("cartazes.json", {})
    dados = ler_json("dados.json", {})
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
            if isinstance(posteres.get(k), dict) and bool(posteres[k].get("tmdb")) != args.outras_fontes
            and posteres[k].get("u") and posteres[k].get("fonte") != "ingresso" and k not in manuais and k not in feitos][: args.limite]
    if args.manuais:
        fila = []
        for k in ordem:
            m = manuais.get(k) or {}
            if k in feitos or m.get("nenhum") or not m.get("arquivo") or not (RAIZ / m["arquivo"]).exists():
                continue
            d = dados.get(k) or {}
            a = posteres.get(k) if isinstance(posteres.get(k), dict) else {}
            fila.append((k, {"u": m["arquivo"], "fonte": "manual", "tmdb": d.get("tmdb") or a.get("tmdb"), "imdb": d.get("imdb") or a.get("imdb")}))
        fila = fila[: args.limite]
    print(f"{len(fila)} pôsteres para conferir ({len(feitos)} já conferidos)")

    def codigo(k, p):
        """Código do TMDB: o do pôster, o da ficha ou, pelo IMDb, o que o TMDB acha."""
        tid = p.get("tmdb") or (dados.get(k) or {}).get("tmdb")
        tt = p.get("imdb") or (dados.get(k) or {}).get("imdb")
        return tid or (TMDB_FIND(tt) if tt else None)

    pasta = tempfile.mkdtemp(prefix="brfilms-cartazes-")
    n = 0
    with ThreadPoolExecutor(args.paralelo) as ex:
        for (fid, p), reg in zip(fila, ex.map(lambda kv: conferir(kv[0], kv[1], pasta, codigo(*kv)), fila)):
            feitos[fid] = {**reg, "u": p["u"]}
            if args.manuais:
                feitos[fid]["manual"] = 1
            if args.outras_fontes or args.manuais:
                feitos[fid]["antes"] = dict(p)   # o registro inteiro, para poder desfazer
                if reg.get("novo"):
                    feitos[fid]["tmdb"] = codigo(fid, p)
            n += 1
            if reg.get("novo"):
                print(f"  troca: {fid}  {p['u']}  ->  {reg['novo']}  ({reg['letras']} letras)")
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
            if r["novo"].startswith("http"):   # o cartaz do IMDb
                p.update({"u": r["novo"], "fonte": "imdb", "cartaz": 1})
            else:
                p.update({"u": TMDB_IMG + r["novo"], "fonte": "tmdb", "cartaz": 1})
            if r.get("tmdb"):
                p["tmdb"] = r["tmdb"]
            for x in ("pag", "letterboxd", "ingresso", "wiki", "orig"):
                p.pop(x, None)
            r["aplicado"] = 1
    gravar_json("posteres.json", posteres)
    gravar_json("cartazes.json", feitos)
    print(f"{sum(1 for r in trocas.values() if r.get('aplicado'))} pôsteres trocados pelo cartaz de cinema")


if __name__ == "__main__":
    main()
