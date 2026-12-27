#!/usr/bin/env python3
"""Coleções: gera colecoes/index.html e colecoes/<nome>/index.html.

Cada coleção é um arquivo conteudo/colecoes/<nome>.md (como no brstamps):

    ---
    titulo: Thomaz Farkas
    data: 2026-12-18
    descricao: Uma frase.
    capa: viramundo-1965          (id do filme; opcional)
                                  (ou uma lista de até 3 ids: 1º no centro do
                                   thumbnail, 2º à esquerda, 3º à direita)
    pedido: o pedido feito à IA   (opcional; o /admin/ usa para "Refazer busca")
    filmes:
      - memoria-do-cangaco-1964
      - viramundo-1965
    ---
    Texto de abertura em Markdown simples (parágrafos, **negrito**, *itálico*, [links](url)).

O /admin/ grava esses arquivos pela API do GitHub; a Action "Páginas das coleções"
roda o paginas.py e publica. Localmente, o paginas.py também gera tudo.
"""
import html as H
import json, re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA_MD = RAIZ / "conteudo" / "colecoes"
SITE = "https://hrafael2023.github.io/brfilms/"
e = lambda x: H.escape(str(x), quote=True)


def ler_md(arq):
    texto = arq.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", texto, re.S)
    meta, chave = {}, None
    for linha in (m.group(1) if m else "").splitlines():
        item = re.match(r"^\s*-\s+(.*)$", linha)
        if item and chave:
            if not isinstance(meta.get(chave), list):
                meta[chave] = []
            meta[chave].append(item.group(1).strip())
        elif ":" in linha:
            chave, valor = (p.strip() for p in linha.split(":", 1))
            chave = chave.lower()
            meta[chave] = valor
    meta["slug"] = arq.stem
    filmes = meta.get("filmes") or []
    meta["filmes"] = filmes if isinstance(filmes, list) else [x for x in re.split(r"[,\s]+", filmes) if x]
    return meta, (m.group(2) if m else texto).strip()


def md(texto):
    """Markdown simples: parágrafos, negrito, itálico e links."""
    partes = []
    for bloco in re.split(r"\n\s*\n", texto.strip()):
        t = e(bloco.strip()).replace("\n", " ")
        t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+|[a-z0-9/#?=&._-]+)\)", r'<a href="\2">\1</a>', t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        t = re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<i>\1</i>", t)
        if t:
            partes.append(f"<p>{t}</p>")
    return "\n".join(partes)


def carregar():
    if not PASTA_MD.exists():
        return []
    cols = [ler_md(a) for a in sorted(PASTA_MD.glob("*.md"))]
    # mais recente primeiro: pela data e, no mesmo dia, pela hora em que foi criada (criada:, gravada pelo /admin/)
    cols.sort(key=lambda c: (c[0].get("data", ""), c[0].get("criada", ""), c[0]["slug"]), reverse=True)
    return cols


def _metragem(m):
    return "" if m is None else "curta" if m <= 15 else "media" if m <= 70 else "longa"


def gerar(base_html, poster_de, filmes):
    """base_html: index.html (topo, css, scripts); poster_de(fid) -> (src, og) como no paginas.py."""
    por_id = {f["id"]: f for f in filmes}
    topo = re.search(r'<header class="topo">.*?</header>', base_html, re.S).group(0)
    topo = re.sub(r'\s*<button type="button" class="icone-btn" id="atualizar-abre".*?</button>', "", topo, flags=re.S)
    topo = topo.replace('data-pg="colecoes"', 'data-pg="colecoes" aria-current="page"')
    css = re.search(r'assets/estilo\.css\?v=\d+', base_html).group(0)
    comum = re.search(r'assets/comum\.js\?v=\d+', base_html).group(0)
    gaveta = re.search(r'<dialog class="gaveta" id="ajustes".*?</dialog>', base_html, re.S).group(0)
    # página de uma coleção: as mesmas janelas da home (ficha, editor de pôster, Plex) e o app.js,
    # para o clique num filme abrir a ficha com Anterior/Próximo entre os filmes da coleção
    dialogos = re.search(r'<dialog class="gaveta" id="ajustes".*</dialog>', base_html, re.S).group(0)
    app = re.search(r'assets/app\.js\?v=\d+', base_html).group(0)
    tema = re.search(r'<script>\(function\(\)\{try\{if\(localStorage\.getItem\("brfilms-tema"\).*?</script>', base_html).group(0)

    def pagina(base, titulo, desc, url, og, corpo, ficha=False):
        return f"""<!doctype html>
<!-- gerado por scripts/colecoes.py (paginas.py): não edite aqui -->
<html lang="pt-BR" class="pg-colecoes">
<head>
<meta charset="utf-8">
<base href="{base}">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(titulo)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="brfilms">
<meta property="og:locale" content="pt_BR">
<meta property="og:url" content="{url}">
<meta property="og:title" content="{e(titulo)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{e(og or SITE + 'assets/og.jpg')}">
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
{corpo}
</main>
{dialogos if ficha else gaveta}
<script src="{comum}"></script>{f'{chr(10)}<script src="{app}"></script>' if ficha else ''}
</body>
</html>
"""

    def img(fid, carregar="lazy"):
        f = por_id[fid]
        src, _ = poster_de(fid)
        if src:
            return f'<div class="poster" data-t="{e(f["t"])}" data-a="{e(f.get("a") or "")}"><img src="{e(src)}" alt="" loading="{carregar}" decoding="async"></div>'
        return f'<div class="poster falta"><b>{e(f["t"])}</b><span>{e(f.get("a") or "")}</span></div>'

    cols, mudou, nomes = [], 0, set()
    for meta, corpo_md in carregar():
        ids = [i for i in meta["filmes"] if i in por_id]
        faltam = [i for i in meta["filmes"] if i not in por_id]
        if faltam:
            print(f"coleção {meta['slug']}: filmes que não estão no catálogo: {', '.join(faltam)}")
        if not ids:
            continue
        ids.sort(key=lambda i: (por_id[i].get("a") or 9999, por_id[i]["t"]))
        escolhidas = []
        for i in (meta.get("capa") if isinstance(meta.get("capa"), list) else [meta.get("capa")]):
            if i in ids and i not in escolhidas:
                escolhidas.append(i)
        escolhidas = escolhidas[:3]
        meta["_capas"] = escolhidas
        capa = escolhidas[0] if escolhidas else next((i for i in ids if poster_de(i)[0]), ids[0])
        cols.append((meta, corpo_md, ids, capa))

    def gravar(caminho, html):
        nonlocal mudou
        caminho.parent.mkdir(parents=True, exist_ok=True)
        if not caminho.exists() or caminho.read_text() != html:
            caminho.write_text(html)
            mudou += 1

    # ---------- página de cada coleção
    for meta, corpo_md, ids, capa in cols:
        nomes.add(meta["slug"])
        fs = [por_id[i] for i in ids]
        minutos = sum(f.get("m") or 0 for f in fs)
        anos = [f["a"] for f in fs if f.get("a")]
        dirs = {d for f in fs for d in f.get("d") or []}
        k = [_metragem(f.get("m")) for f in fs]
        nums = [(len(fs), "Filmes", f"{k.count('longa')} longas, {k.count('media')} médias, {k.count('curta')} curtas"),
                (f"{min(anos)}–{max(anos)}" if anos and min(anos) != max(anos) else (anos[0] if anos else "—"), "Período", f"{len(set(anos))} anos diferentes"),
                (len(dirs), "Diretores" if len(dirs) != 1 else "Diretor", ", ".join(sorted(dirs)[:3]) + ("…" if len(dirs) > 3 else "")),
                (f"{minutos / 60:.0f}".replace(".", ",") if minutos >= 60 else f"{minutos:.0f} min", "Horas" if minutos >= 60 else "Duração", "de cinema, somando todos")]
        numeros = "".join(f'<div class="num"><b>{e(a)}</b><span>{e(b)}</span><small>{e(c)}</small></div>' for a, b, c in nums)
        cartoes = "".join(f"""
    <a class="filme" href="filme/{e(f['id'])}/" data-id="{e(f['id'])}">
      {img(f['id'])}
      <span class="filme-t">{e(f['t'])}</span>
      <span class="filme-m">{e(' · '.join(str(x) for x in [f.get('a'), ', '.join((f.get('d') or [])[:2])] if x))}</span>
    </a>""" for f in fs)
        texto = md(corpo_md) if corpo_md else ""
        titulo = meta.get("titulo") or meta["slug"]
        desc = meta.get("descricao") or f"{len(fs)} filmes do acervo do brfilms."
        corpo = f"""  <a class="voltar" href="colecoes/">← Coleções</a>
  <section class="capa">
    <p class="rotulo">Coleção</p>
    <h1 class="h1-frase">{e(titulo)}</h1>
    <p class="sub">{e(meta.get('descricao', ''))}</p>
  </section>
  <section class="numeros" aria-label="Números da coleção">{numeros}</section>
  {f'<div class="texto-colecao">{texto}</div>' if texto else ''}
  <section class="grade grade-colecao">{cartoes}
  </section>"""
        _, og = poster_de(capa)
        gravar(RAIZ / "colecoes" / meta["slug"] / "index.html",
               pagina("../../", f"{titulo} · Coleções · brfilms", desc, f"{SITE}colecoes/{meta['slug']}/", og, corpo, ficha=True))

    # ---------- lista de coleções
    cards = []
    for meta, _, ids, capa in cols:
        # na pilha: 1º à esquerda, 2º à direita, 3º atrás. As capas escolhidas no /admin/
        # (2ª e 3ª) vêm primeiro; o resto é completado com os outros filmes que têm pôster
        extras = [i for i in meta.get("_capas", [])[1:]]
        outros = (extras + [i for i in ids if i != capa and i not in extras and poster_de(i)[0]])[:3]
        cards.append(f"""
    <li><a class="colecao" href="colecoes/{e(meta['slug'])}/">
      <span class="colecao-capa">{img(capa, 'eager' if len(cards) < 3 else 'lazy')}<span class="colecao-pilha">{''.join(img(i) for i in outros)}</span></span>
      <span class="colecao-info">
        <span class="colecao-titulo">{e(meta.get('titulo') or meta['slug'])}</span>
        <span class="colecao-n">{len(ids)} filmes</span>
        {f'<span class="colecao-desc">{e(meta["descricao"])}</span>' if meta.get('descricao') else ''}
      </span>
    </a></li>""")
    corpo = f"""  <section class="capa">
    <p class="rotulo">Coleções</p>
    <h1 class="h1-frase">Coleções</h1>
    <p class="sub">Recortes do acervo por realizador, tema ou época.</p>
  </section>
  {f'<ul class="colecoes">{"".join(cards)}</ul>' if cards else '<p class="sub">Nenhuma coleção ainda.</p>'}"""
    gravar(RAIZ / "colecoes" / "index.html",
           pagina("../", "Coleções · brfilms", "Recortes do acervo do brfilms por realizador, tema ou época.", f"{SITE}colecoes/", None, corpo))

    # ---------- home: as 3 coleções mais recentes, como no brstamps
    home = RAIZ / "index.html"
    h = home.read_text()
    ini, fim = "<!-- coleções:início (gerado por scripts/colecoes.py) -->", "<!-- coleções:fim -->"
    if ini in h and fim in h:
        bloco = (f"""
  <section class="so-home bloco-colecoes">
    <div class="secao-topo">
      <h2 class="secao-titulo">Coleções</h2>
      <a class="secao-link" href="colecoes/">Ver todas →</a>
    </div>
    <ul class="colecoes">{"".join(cards[:3])}</ul>
  </section>
  """ if cards else "\n  ")
        a, resto = h.split(ini, 1)
        novo = a + ini + bloco + fim + resto.split(fim, 1)[1]
        if novo != h:
            home.write_text(novo)
            mudou += 1

    # coleções apagadas: a página sai junto
    pasta = RAIZ / "colecoes"
    for d in pasta.iterdir():
        if d.is_dir() and d.name not in nomes:
            for x in d.iterdir():
                x.unlink()
            d.rmdir()
            mudou += 1
    return mudou
