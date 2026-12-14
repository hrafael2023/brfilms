#!/usr/bin/env python3
"""Liga cada filme do acervo à página dele no Plex local.

Lê PLEX_TOKEN do .env.local (sem mostrar), percorre as bibliotecas de filmes do
servidor em http://127.0.0.1:32400 e grava data/plex.json:
  {"servidor": "<machineIdentifier>", "filmes": {"<id>": <ratingKey>, ...},
   "watch": {"<id>": "<slug do watch.plex.tv>", ...}}
O celular usa o watch.plex.tv (abre o app do Plex); o computador, o app.plex.tv.
Casa pelo IMDb (quando o Plex e o acervo têm) e, senão, por título + ano (±1),
desempatando pela direção. Só roda na máquina onde está o Plex.
"""
import json, os, re, sys, unicodedata, urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PLEX = "http://127.0.0.1:32400"


def token():
    for linha in (RAIZ / ".env.local").read_text().splitlines():
        if linha.startswith("PLEX_TOKEN="):
            return linha.split("=", 1)[1].strip().strip('"').strip("'")
    return os.environ.get("PLEX_TOKEN", "")


def get(caminho, tk):
    sep = "&" if "?" in caminho else "?"
    req = urllib.request.Request(f"{PLEX}{caminho}{sep}X-Plex-Token={tk}", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["MediaContainer"]


def norm(s):
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s.replace("&", " e ")).strip()


def main():
    tk = token()
    if not tk:
        sys.exit("PLEX_TOKEN vazio no .env.local")
    servidor = get("/identity", tk)["machineIdentifier"]
    itens = []
    for sec in get("/library/sections", tk).get("Directory", []):
        if sec.get("type") != "movie":
            continue
        for m in get(f"/library/sections/{sec['key']}/all?includeGuids=1", tk).get("Metadata", []):
            imdb = next((g["id"][7:] for g in m.get("Guid", []) if g["id"].startswith("imdb://")), None)
            arq = ((m.get("Media") or [{}])[0].get("Part") or [{}])[0].get("file", "")
            pasta = arq.replace("\\", "/").split("/")[-2] if "/" in arq.replace("\\", "/") else ""
            mp = re.match(r"^(\d{4}) - (.+?), de (.+)$", pasta) or re.match(r"^\d+\. (.+?) \((\d{4})\), de (.+)$", pasta)
            pasta_ta = None
            if mp:
                a, t = (mp.group(1), mp.group(2)) if mp.re.pattern.startswith("^(\\d{4})") else (mp.group(2), mp.group(1))
                pasta_ta = (norm(t), int(a))
            itens.append({
                "k": int(m["ratingKey"]), "pasta": pasta_ta, "t": [norm(m.get("title")), norm(m.get("originalTitle"))],
                "a": m.get("year"), "imdb": imdb,
                "slug": m.get("slug") if str(m.get("guid", "")).startswith("plex://") else None,
                "d": " ".join(norm(d.get("tag")) for d in m.get("Director", [])),
            })
    print(f"Plex: {len(itens)} filmes em bibliotecas de filmes")

    filmes = json.loads((RAIZ / "data/filmes.json").read_text())
    posteres = json.loads((RAIZ / "data/posteres.json").read_text())
    por_imdb = {i["imdb"]: i for i in itens if i["imdb"]}
    por_titulo = {}
    for i in itens:
        for t in set(filter(None, i["t"])):
            por_titulo.setdefault(t, []).append(i)

    por_pasta = {}
    for i in itens:
        if i["pasta"]:
            por_pasta.setdefault(i["pasta"], []).append(i)

    saida, slugs, usados = {}, {}, set()
    for f in filmes:
        pp = por_pasta.get((norm(f["t"]), f.get("a"))) or []
        achado = pp[0] if len(pp) == 1 else None
        imdb = (posteres.get(f["id"]) or {}).get("imdb")
        if not achado and imdb:
            achado = por_imdb.get(imdb)
        if not achado:
            cands = [i for i in por_titulo.get(norm(f["t"]), []) if not i["a"] or not f.get("a") or abs(i["a"] - f["a"]) <= 1]
            if len(cands) > 1:
                sobren = [w for d in f.get("d", []) for w in norm(d).split() if len(w) > 2]
                com_dir = [i for i in cands if any(w in i["d"] for w in sobren)]
                cands = com_dir or cands
            if len(cands) == 1 or (cands and len({c["k"] for c in cands}) == 1):
                achado = cands[0]
        if achado and achado["k"] not in usados:
            saida[f["id"]] = achado["k"]
            if achado["slug"]:
                slugs[f["id"]] = achado["slug"]
            usados.add(achado["k"])

    (RAIZ / "data/plex.json").write_text(json.dumps({"servidor": servidor, "filmes": saida, "watch": slugs}, ensure_ascii=False, sort_keys=True, indent=0))
    print(f"ligados: {len(saida)} de {len(filmes)} filmes ({len(slugs)} com página no watch.plex.tv); Plex sem par: {len(itens) - len(usados)}")


if __name__ == "__main__":
    main()
