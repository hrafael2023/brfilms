#!/usr/bin/env python3
"""Gera catalogo/index.html e numeros/index.html a partir de index.html.

O site é uma página só: a home (/) e o catálogo (/catalogo/) usam o mesmo HTML e
o mesmo JS; a classe pg-home ou pg-catalogo vem do endereço. Para o GitHub Pages
servir /catalogo/, esta cópia ganha <base href="../"> (os caminhos continuam
relativos à raiz). Rode depois de mudar o index.html; o atualizar.py também roda.
"""
from pathlib import Path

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


if __name__ == "__main__":
    print("páginas atualizadas" if gerar() else "páginas já estavam em dia")
