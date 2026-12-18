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


# filmes em vários arquivos (coluna MERGE da planilha): quando o Plex os mostra como itens
# separados, o link vai para o item do primeiro arquivo da pasta, em ordem natural
# (parte 1de2, (1), Ep. 01, S01E01, 1_4, CD1, pt01...). Exceções sem número no nome:
PRIMEIRO = {
    "imagens do inconsciente": "em busca do espaco cotidiano",   # a série começa por ele
}


def ordem_natural(nome):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", norm(nome))]


def primeiro_arquivo(itens):
    todos = [(a, i) for i in itens for a in i["arqs"]]
    if not todos:
        return None
    t = itens[0]["pasta"][0]
    for chave, trecho in PRIMEIRO.items():
        if t.startswith(chave):
            for a, i in todos:
                if trecho in norm(a):
                    return i
    return min(todos, key=lambda x: ordem_natural(x[0]))[1]


def validar_slugs(slugs):
    """Só fica o slug cuja página no watch.plex.tv existe: muito filme casado no Plex
    (Érebo, O Bolão...) tem slug mas a página dá 404, e o link quebra no celular.
    As respostas ficam guardadas em data/plex-watch-ok.json para não refazer tudo."""
    import time, urllib.request, urllib.error
    cache_arq = RAIZ / "data/plex-watch-ok.json"
    cache = json.loads(cache_arq.read_text()) if cache_arq.exists() else {}

    def testa(slug):
        """True/False; None se não deu para saber. Devagar: o watch.plex.tv devolve 429 se apressar."""
        req = urllib.request.Request(f"https://watch.plex.tv/movie/{slug}",
                                     headers={"User-Agent": "Mozilla/5.0 (brfilms)"})
        for espera in (0, 30, 60, 120):
            time.sleep(espera or 1)
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    return r.status == 200
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return False
                if e.code != 429:
                    return None
            except Exception:
                return None
        return None

    falta = sorted({s for s in slugs.values() if s not in cache})
    if os.environ.get("BRFILMS_SO_CACHE"):
        falta = []   # usa só o que já foi conferido (rodada rápida)
    for i, slug in enumerate(falta, 1):
        ok = testa(slug)
        if ok is not None:
            cache[slug] = ok
        if i % 100 == 0:
            cache_arq.write_text(json.dumps(cache, sort_keys=True, indent=0))
            print(f"  watch.plex.tv: {i}/{len(falta)}", flush=True)
    cache_arq.write_text(json.dumps(cache, sort_keys=True, indent=0))
    desconhecidos = [s for s in slugs.values() if s not in cache]
    # o que não deu para conferir fica como estava (melhor um link a mais do que perder os bons)
    validos = {k: v for k, v in slugs.items() if cache.get(v, True)}
    print(f"watch.plex.tv: {len(validos)} de {len(slugs)} slugs com página ({len(desconhecidos)} sem resposta)")
    return validos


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
            arqs = [pt.get("file", "") for md in m.get("Media") or [] for pt in md.get("Part") or []]
            arq = arqs[0] if arqs else ""
            pasta = arq.replace("\\", "/").split("/")[-2] if "/" in arq.replace("\\", "/") else ""
            mp = re.match(r"^(\d{4}) - (.+?), de (.+)$", pasta) or re.match(r"^\d+\. (.+?) \((\d{4})(?:-\d{4})?\), de (.+)$", pasta)
            pasta_ta = None
            if mp:
                a, t = (mp.group(1), mp.group(2)) if mp.re.pattern.startswith("^(\\d{4})") else (mp.group(2), mp.group(1))
                pasta_ta = (norm(t), int(a))
            # nome do arquivo "Diretor - Título (ano)" ou "Título (ano-ano)": coletâneas como o Projeto Thomaz Farkas
            arq_ta = []
            for a in arqs:
                ma = re.match(r"^(?:.+? - )?(.+?) \((\d{4})(?:-(\d{4}))?\)\.\w+$", a.replace("\\", "/").split("/")[-1])
                if ma:
                    t_arq = norm(ma.group(1)).replace(" ", "")   # sem espaços: "In_Merica" no arquivo = "In’Merica" no catálogo
                    arq_ta += [(t_arq, int(ma.group(2)))] + ([(t_arq, int(ma.group(3)))] if ma.group(3) else [])
            itens.append({
                "k": int(m["ratingKey"]), "pasta": pasta_ta, "arq_ta": arq_ta, "pnome": pasta, "arqs": [a.replace("\\", "/").split("/")[-1] for a in arqs], "t": [norm(m.get("title")), norm(m.get("originalTitle"))],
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

    por_arquivo = {}
    for i in itens:
        for ta in i["arq_ta"]:
            por_arquivo.setdefault(ta, []).append(i)

    # itens que o Fix Match automático (plex_match.py) ligou: o título no Plex passa a ser o do catálogo dele
    por_k = {i["k"]: i for i in itens}
    arq_match = RAIZ / "data/plex-match.json"
    do_match = {r["id"]: por_k.get(int(r["chave"])) for r in (json.loads(arq_match.read_text())["itens"] if arq_match.exists() else []) if r.get("aplicado")}

    saida, slugs, usados = {}, {}, set()
    for f in filmes:
        pp = por_pasta.get((norm(f["t"]), f.get("a"))) or []
        if len({i["pnome"] for i in pp}) > 1:   # mesmo título e ano em pastas diferentes: desempata pela direção da pasta
            sobren = [w for d in f.get("d", []) for w in norm(d).split() if len(w) > 2]
            pp = [i for i in pp if any(w in norm(i["pnome"].rsplit(", de ", 1)[-1]) for w in sobren)]
        # filme em vários arquivos (MERGE na planilha) que o Plex mostra como vários itens: vai para o do primeiro arquivo
        achado = pp[0] if len(pp) == 1 else None
        if f.get("mg") and pp and len({i["pnome"] for i in pp}) == 1:
            achado = primeiro_arquivo(pp)
        if not achado:
            achado = do_match.get(f["id"])
        imdb = (posteres.get(f["id"]) or {}).get("imdb")
        if not achado and imdb:
            achado = por_imdb.get(imdb)
        if not achado:
            pa = por_arquivo.get((norm(f["t"]).replace(" ", ""), f.get("a"))) or []
            if len({i["k"] for i in pa}) == 1:
                achado = pa[0]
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

    slugs = validar_slugs(slugs)
    (RAIZ / "data/plex.json").write_text(json.dumps({"servidor": servidor, "filmes": saida, "watch": slugs}, ensure_ascii=False, sort_keys=True, indent=0))
    print(f"ligados: {len(saida)} de {len(filmes)} filmes ({len(slugs)} com página no watch.plex.tv); Plex sem par: {len(itens) - len(usados)}")


if __name__ == "__main__":
    main()
