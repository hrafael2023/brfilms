#!/usr/bin/env python3
"""Fix Match automático para os filmes que o Plex não reconheceu (guid local:// ou agente "none").

Para cada item sem correspondência, procura no catálogo do Plex com o título e o ano da
planilha (o Plex sozinho busca pelo nome da pasta, "2010 Vampiro Carioca, De ...", e erra),
confere o diretor de cada candidato em metadata.provider.plex.tv e classifica:

  certo     título igual, ano a no máximo 1 de distância e diretor em comum
  provavel  título igual e mesmo ano, mas o candidato não informa diretor
  duvidoso  o melhor candidato não bate o suficiente (só no relatório, nunca aplicado)

Uso:
  python3 scripts/plex_match.py              # só procura; grava data/plex-match.json (não muda nada no Plex)
  python3 scripts/plex_match.py --aplicar    # aplica os "certo" já gravados em data/plex-match.json
  python3 scripts/plex_match.py --aplicar --provaveis   # aplica também os "provavel"
"""
import json, re, sys, time, unicodedata, urllib.parse, urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "data" / "plex-match.json"
LOCAL = "http://127.0.0.1:32400"
PROVEDOR = "https://metadata.provider.plex.tv"
SECAO = "9"


def token():
    for linha in (RAIZ / ".env.local").read_text().splitlines():
        if linha.startswith("PLEX_TOKEN="):
            return linha.split("=", 1)[1].strip()
    sys.exit("PLEX_TOKEN não está no .env.local")


TK = token()


def pede(url, metodo="GET", tentativas=4):
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(f"{url}{sep}X-Plex-Token={TK}", method=metodo, headers={"Accept": "application/json"})
    for i in range(tentativas):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                corpo = r.read()
                return json.loads(corpo) if corpo.strip().startswith(b"{") else {}
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return {}
            if e.code == 429 or e.code >= 500:
                time.sleep(15 * (i + 1)); continue
            raise
        except Exception:
            time.sleep(5 * (i + 1))
    return {}


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " e ")
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    s = re.sub(r"^(o|a|os|as|the|um|uma) ", "", s)
    return s


def mesmo_titulo(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return False
    if a == b:
        return True
    # subtítulo: "Glauber o Filme" x "Glauber o Filme Labirinto do Brasil"
    curto, longo = sorted((a, b), key=len)
    resto = longo[len(curto):].strip()
    # "Cosmococa 2" não é "Cosmococa": sobra só número (ou parte/episódio) = outra obra
    if re.fullmatch(r"(parte |part |ep |episodio )?[0-9ivx]+", resto):
        return False
    return len(curto) >= 8 and longo.startswith(curto + " ")


def nomes(lista):
    out = set()
    for n in lista:
        partes = norm(n).split()
        if partes:
            out.add(" ".join(partes))
            out.add(partes[-1])  # sobrenome
    return out


def diretor_bate(nossos, deles):
    if not deles:
        return None
    a, b = nomes(nossos), nomes(deles)
    return bool(a & b)


def procurar():
    filmes = {f["id"]: f for f in json.loads((RAIZ / "data" / "filmes.json").read_text())}
    plex = json.loads((RAIZ / "data" / "plex.json").read_text())
    por_chave = {str(k): i for i, k in plex["filmes"].items()}
    itens = pede(f"{LOCAL}/library/sections/{SECAO}/all")["MediaContainer"]["Metadata"]
    # o Plex junta dois itens com o mesmo match num só (como versões): não reusa um match que já existe
    usados = {x.get("guid") for x in itens if x.get("guid", "").startswith("plex://")}
    alvos = [x for x in itens if not x.get("guid", "").startswith("plex://") and por_chave.get(str(x["ratingKey"])) in filmes]
    print(f"{len(alvos)} itens sem correspondência ligados a filmes do catálogo", flush=True)
    feito, guardados = {}, []
    if SAIDA.exists():
        anteriores = json.loads(SAIDA.read_text())["itens"]
        feito = {r["chave"]: r for r in anteriores}
        # o histórico dos matches aplicados ou desfeitos fica (o plex.py usa para ligar os filmes)
        guardados = [r for r in anteriores if r.get("aplicado") or r.get("desfeito")]
    res, cache_det = list(guardados), {}
    ja = {r["chave"] for r in guardados}
    for n, x in enumerate(alvos, 1):
        k = str(x["ratingKey"])
        if k in ja:
            continue
        if k in feito:
            res.append(feito[k]); continue
        f = filmes[por_chave[k]]
        q = urllib.parse.urlencode({"manual": 1, "title": f["t"], "year": f["a"], "agent": "tv.plex.agents.movie", "language": "pt-BR"})
        cands = pede(f"{LOCAL}/library/metadata/{k}/matches?{q}").get("MediaContainer", {}).get("SearchResult", [])
        melhor = None
        for c in cands[:8]:
            if not mesmo_titulo(f["t"], c.get("name")) or c["guid"] in usados:
                continue
            dano = abs((c.get("year") or 0) - f["a"])
            if dano > 1:
                continue
            gid = c["guid"].rsplit("/", 1)[-1]
            if gid not in cache_det:
                m = pede(f"{PROVEDOR}/library/metadata/{gid}").get("MediaContainer", {}).get("Metadata", [{}])[0]
                cache_det[gid] = {"diretores": [d.get("tag") for d in m.get("Director", [])], "slug": m.get("slug"), "titulo": m.get("title")}
                time.sleep(0.3)
            det = cache_det[gid]
            dir_ok = diretor_bate(f["d"], det["diretores"])
            if dir_ok is False:
                continue
            nivel = "certo" if dir_ok else ("provavel" if dano == 0 else None)
            if not nivel:
                continue
            melhor = {"guid": c["guid"], "nome": c.get("name"), "ano": c.get("year"), "diretores": det["diretores"], "slug": det["slug"], "nivel": nivel}
            if nivel == "certo":
                break
        if melhor:
            usados.add(melhor["guid"])
        r = {"chave": k, "id": f["id"], "titulo": f["t"], "ano": f["a"], "diretores": f["d"], "plex_titulo": x.get("title"),
             "melhor": melhor, "nivel": melhor["nivel"] if melhor else "duvidoso",
             "primeiro": ({"nome": cands[0].get("name"), "ano": cands[0].get("year")} if cands else None)}
        res.append(r)
        if n % 25 == 0:
            grava(res)
            print(f"{n}/{len(alvos)}", flush=True)
    grava(res)
    from collections import Counter
    print(Counter(r["nivel"] for r in res))


def grava(res):
    SAIDA.write_text(json.dumps({"itens": res}, ensure_ascii=False, indent=1))


def aplicar(provaveis):
    res = json.loads(SAIDA.read_text())["itens"]
    niveis = {"certo", "provavel"} if provaveis else {"certo"}
    ok = 0
    for r in res:
        if r["nivel"] not in niveis or r.get("aplicado"):
            continue
        m = r["melhor"]
        q = urllib.parse.urlencode({"guid": m["guid"], "name": m["nome"], "year": m["ano"] or ""})
        pede(f"{LOCAL}/library/metadata/{r['chave']}/match?{q}", metodo="PUT")
        r["aplicado"] = True; ok += 1
        if ok % 25 == 0:
            grava(res); print(ok, flush=True)
        time.sleep(0.5)
    grava(res)
    print(f"{ok} matches aplicados")


if __name__ == "__main__":
    if "--aplicar" in sys.argv:
        aplicar("--provaveis" in sys.argv)
    else:
        procurar()
