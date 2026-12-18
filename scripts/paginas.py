#!/usr/bin/env python3
"""Gera catalogo/index.html e numeros/index.html a partir de index.html.

O site é uma página só: a home (/) e o catálogo (/catalogo/) usam o mesmo HTML e
o mesmo JS; a classe pg-home ou pg-catalogo vem do endereço. Para o GitHub Pages
servir /catalogo/, esta cópia ganha <base href="../"> (os caminhos continuam
relativos à raiz). Rode depois de mudar o index.html; o atualizar.py também roda.
"""
import html as H
import json, re
from pathlib import Path
from urllib.parse import quote

RAIZ = Path(__file__).resolve().parent.parent


SITE = "https://hrafael2023.github.io/brfilms/"
# título e descrição de cada página (para o navegador e o compartilhamento, Open Graph)
PAGINAS = {
    "catalogo": ("Catálogo · brfilms",
                 "Todos os filmes do acervo, com filtros de ano, direção, gênero e metragem."),
    "numeros": ("Números · brfilms",
                "O acervo em gráficos: filmes por ano e por década, metragens e os diretores com mais filmes."),
}
TITULO_HOME = "brfilms · Filmografia Brasileira"
DESCRICAO_HOME = "Um acervo de mais de 5 mil filmes brasileiros, de 1910 a hoje: longas, médias e curtas-metragens, com busca por título, diretor e ano."


def gerar():
    return any([gerar_uma(nome) for nome in PAGINAS])


def gerar_uma(nome):
    html = (RAIZ / "index.html").read_text()
    copia = html.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<base href="../">', 1)
    titulo, descricao = PAGINAS[nome]
    for velho, novo in ((f"<title>{TITULO_HOME}</title>", f"<title>{titulo}</title>"),
                        (f'content="{TITULO_HOME}"', f'content="{titulo}"'),
                        (f'content="{DESCRICAO_HOME}"', f'content="{descricao}"'),
                        (f'href="{SITE}"', f'href="{SITE}{nome}/"'),
                        (f'og:url" content="{SITE}"', f'og:url" content="{SITE}{nome}/"')):
        assert velho in copia, velho
        copia = copia.replace(velho, novo)
    copia = copia.replace("<!doctype html>", "<!doctype html>\n<!-- gerado por scripts/paginas.py a partir de index.html: não edite aqui -->", 1)
    destino = RAIZ / nome / "index.html"
    destino.parent.mkdir(exist_ok=True)
    if not destino.exists() or destino.read_text() != copia:
        destino.write_text(copia)
        return True
    return False


# ---------- página de cada filme: filme/<id>/ ----------
# Página estática (como /selo/<slug>/ no brstamps): é o link do botão Compartilhar, com o
# pôster na prévia. Usa os mesmos dados da ficha. Regerada pelo atualizar.py.
NOME_METRAGEM = {"curta": "Curta", "media": "Média", "longa": "Longa"}


def _ler(nome, padrao):
    arq = RAIZ / "data" / nome
    return json.loads(arq.read_text()) if arq.exists() else padrao


def _metragem(m):
    return "" if m is None else "curta" if m <= 15 else "media" if m <= 70 else "longa"


def _duracao(m):
    t = round(m)
    return f"{t // 60}h{t % 60:02d}" if t >= 60 else f"{t} min"


def _poster(fid, auto, manuais):
    """(caminho para a página, URL absoluta para a prévia) — mesma regra do poster() do app.js."""
    m = manuais.get(fid)
    if m:
        if m.get("nenhum"):
            return None, None
        src = m.get("arquivo") or m.get("url")
    else:
        src = (auto.get(fid) or {}).get("u")
    if not src:
        return None, None
    src = src.replace("/t/p/w342/", "/t/p/w500/").replace("_UX380_", "_UX600_")
    return src, src if src.startswith("http") else SITE + src


def gerar_filmes():
    base = (RAIZ / "index.html").read_text()
    topo = re.search(r'<header class="topo">.*?</header>', base, re.S).group(0)
    topo = re.sub(r'\s*<button type="button" class="icone-btn" id="atualizar-abre".*?</button>', "", topo, flags=re.S)
    css = re.search(r'assets/estilo\.css\?v=\d+', base).group(0)
    comum = re.search(r'assets/comum\.js\?v=\d+', base).group(0)
    gaveta = re.search(r'<dialog class="gaveta" id="ajustes".*?</dialog>', base, re.S).group(0)
    tema = re.search(r'<script>\(function\(\)\{try\{if\(localStorage\.getItem\("brfilms-tema"\).*?</script>', base).group(0)
    comp = re.search(r'<div class="compartilha">.*?</div>\s*</div>', base, re.S).group(0)
    filmes, auto, manuais, extras = (_ler("filmes.json", []), _ler("posteres.json", {}),
                                     _ler("posteres-manuais.json", {}), _ler("dados.json", {}))
    # dados trazidos do Plex pelo botão da ficha: completam o que o TMDB não tem
    for fid, dp in _ler("dados-plex.json", {}).items():
        x = extras.setdefault(fid, {})
        for k, v in dp.items():
            if k != "em" and v and not x.get(k):
                x[k] = v
    e = lambda x: H.escape(str(x), quote=True)
    pasta = RAIZ / "filme"
    ids, mudou = set(), 0
    for f in filmes:
        fid, t, a = f["id"], f["t"], f.get("a")
        ids.add(fid)
        x = extras.get(fid) or {}
        ad = auto.get(fid) or {}
        src, og = _poster(fid, auto, manuais)
        k = _metragem(f.get("m"))
        diretores = f.get("d") or []
        link = lambda q, v, txt: f'<a href="catalogo/?{q}={quote(str(v))}">{e(txt)}</a>'
        dados = [("Direção", ", ".join(link("diretor", d, d) for d in diretores) or "—")]
        if x.get("to") and x["to"].strip().lower() != t.strip().lower():
            dados.append(("Título original", f"<i>{e(x['to'])}</i>"))
        dados += [("Ano", link("ano", a, a) if a else "—"),
                  ("Duração", f'{_duracao(f["m"])} <span style="color:var(--muted)">({e(f.get("dur", ""))})</span>' if f.get("m") is not None else "—"),
                  ("Metragem", link("metragem", k, NOME_METRAGEM[k] + "-metragem") if k else "—"),
                  ("Resolução", e(f.get("r") or "—"))]
        if x.get("gen"):
            dados.append(("Gêneros", ", ".join(link("genero", g, g) for g in x["gen"])))
        if x.get("elenco"):
            dados.append(("Elenco", ", ".join(e(n) + (f' <span class="papel">({e(p)})</span>' if p else "") for n, p in x["elenco"])))
        for chave, rot in (("rot", "Roteiro"), ("fot", "Fotografia"), ("mon", "Montagem"), ("mus", "Música"), ("prod", "Produção")):
            if x.get(chave):
                dados.append((rot, ", ".join(e(n) for n in x[chave])))
        links = []
        tmdb, imdb = x.get("tmdb") or ad.get("tmdb"), x.get("imdb") or ad.get("imdb")
        if tmdb: links.append(f'<a class="passo" target="_blank" rel="noopener" href="https://www.themoviedb.org/movie/{tmdb}">TMDB ↗</a>')
        if imdb: links.append(f'<a class="passo" target="_blank" rel="noopener" href="https://www.imdb.com/title/{e(imdb)}/">IMDb ↗</a>')
        if x.get("wd"): links.append(f'<a class="passo" target="_blank" rel="noopener" href="https://www.wikidata.org/wiki/{e(x["wd"])}">Wikidata ↗</a>')
        poster = (f'<div class="poster" data-t="{e(t)}" data-a="{e(a or "")}"><img src="{e(src)}" alt="Pôster de {e(t)}" decoding="async" fetchpriority="high"></div>'
                  if src else f'<div class="poster falta"><b>{e(t)}</b><span>{e(a or "")}</span></div>')
        titulo = f"{t} ({a})" if a else t
        partes = [f"Filme de {' e '.join(diretores)}" if diretores else "Filme brasileiro",
                  str(a) if a else "", f"{NOME_METRAGEM[k].lower()}-metragem" if k else ""]
        desc = ", ".join(p for p in partes if p) + "."
        if x.get("sin"):
            sin = x["sin"].strip()
            desc += " " + (sin if len(sin) <= 220 else sin[:217].rsplit(" ", 1)[0] + "…")
        url = f"{SITE}filme/{fid}/"
        img_og = og or SITE + "assets/og.jpg"
        pagina = f"""<!doctype html>
<!-- gerado por scripts/paginas.py: não edite aqui -->
<html lang="pt-BR" class="pg-filme">
<head>
<meta charset="utf-8">
<base href="../../">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(titulo)} · brfilms</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="video.movie">
<meta property="og:site_name" content="brfilms">
<meta property="og:locale" content="pt_BR">
<meta property="og:url" content="{url}">
<meta property="og:title" content="{e(titulo)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{e(img_og)}">
<meta property="og:image:alt" content="{e('Pôster de ' + t if og else 'brfilms')}">
<meta name="twitter:card" content="{'summary' if og else 'summary_large_image'}">
<link rel="icon" href="assets/logo-pb.svg" type="image/svg+xml">
{tema}
<link rel="manifest" href="manifest.webmanifest">
<link rel="apple-touch-icon" href="assets/icones/apple-touch-icon.png">
<meta name="theme-color" content="#ffffff">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=DM+Sans:opsz,wght@9..40,400..700&display=swap">
<link rel="stylesheet" href="{css}">
</head>
<body>
{topo}

<main class="wrap">
  <a class="voltar" href="catalogo/#{e(fid)}">← Ver no catálogo</a>
  <article class="filme-pagina" data-id="{e(fid)}">
    <div class="filme-pagina-img">{poster}</div>
    <div class="filme-pagina-corpo">
      <p class="rotulo">{e(a or "Ano desconhecido")}</p>
      <h1>{e(t)}</h1>
      <div class="ficha-acoes">
        {comp}
        <span class="ficha-links">{"".join(links)}</span>
      </div>
      <div class="assistir-lugar"></div>
      {f'<p class="sinopse">{e(x["sin"])}</p>' if x.get("sin") else ""}
      <dl class="ficha-dados">{"".join(f"<dt>{k_}</dt><dd>{v}</dd>" for k_, v in dados)}</dl>
    </div>
  </article>
</main>
{gaveta}
<script src="{comum}"></script>
<script src="assets/filme.js?v=2"></script>
</body>
</html>
"""
        arq = pasta / fid / "index.html"
        if not arq.exists() or arq.read_text() != pagina:
            arq.parent.mkdir(parents=True, exist_ok=True)
            arq.write_text(pagina)
            mudou += 1
    # filmes que saíram da planilha: a página sai junto
    if pasta.exists():
        for d in pasta.iterdir():
            if d.is_dir() and d.name not in ids:
                for x in d.iterdir():
                    x.unlink()
                d.rmdir()
                mudou += 1
    return mudou


def gerar_colecoes():
    import colecoes
    auto, manuais = _ler("posteres.json", {}), _ler("posteres-manuais.json", {})
    return colecoes.gerar((RAIZ / "index.html").read_text(), lambda fid: _poster(fid, auto, manuais), _ler("filmes.json", []))


if __name__ == "__main__":
    print(f"páginas de coleções: {gerar_colecoes()} gravadas/removidas")   # antes: mexe na home (index.html)
    print("páginas atualizadas" if gerar() else "páginas já estavam em dia")
    print(f"páginas de filme: {gerar_filmes()} gravadas/removidas")
