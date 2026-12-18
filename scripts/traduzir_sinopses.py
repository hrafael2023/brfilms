"""Sinopses do Plex que chegam em inglês viram português.

O botão "Atualizar pelo Plex" da ficha grava em data/dados-plex.json a sinopse que o Plex tem,
e às vezes ela está em inglês (quando o filme não tem sinopse em português no TMDB). Este script
acha essas sinopses e as traduz com o Claude (secret ANTHROPIC_API_KEY, o mesmo das coleções).
O texto original fica guardado em "sin_en".

Roda na Action "Dados do Plex", antes de refazer as páginas. Sem a chave, só avisa e sai.

    python3 scripts/traduzir_sinopses.py            # traduz e grava
    python3 scripts/traduzir_sinopses.py --listar   # só mostra quais estão em inglês
"""
import json
import os
import re
import sys
from pathlib import Path

ARQ = Path(__file__).resolve().parent.parent / "data" / "dados-plex.json"
MODELO = "claude-opus-5-5"

EN = set("the and of a to in his her is with who their on for an by from that as at he she they this was are be after when into its".split())
PT = set("o os as e de do da dos das um uma que em no na nos nas para com por se sua seu ao é".split())


def em_ingles(texto):
    palavras = re.findall(r"[a-zà-ú']+", (texto or "").lower())
    en, pt = sum(p in EN for p in palavras), sum(p in PT for p in palavras)
    return en >= 3 and en > pt


def traduzir(texto):
    import anthropic
    r = anthropic.Anthropic().messages.create(
        model=MODELO,
        max_tokens=1500,
        system=("Você traduz sinopses de filmes brasileiros do inglês para o português do Brasil. "
                "Traduza com fidelidade, em português natural, sem acrescentar nem tirar informação. "
                "Mantenha os nomes próprios e os títulos de filmes como estão. "
                "Responda só com a tradução, sem aspas e sem comentários."),
        messages=[{"role": "user", "content": texto}],
    )
    return "".join(b.text for b in r.content if b.type == "text").strip()


def gravar(dados):
    ARQ.write_text(json.dumps(dados, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    dados = json.loads(ARQ.read_text(encoding="utf-8"))
    faltam = [fid for fid, x in dados.items() if em_ingles(x.get("sin"))]
    if "--listar" in sys.argv:
        for fid in faltam:
            print(fid, "|", dados[fid]["sin"][:100])
        print(f"{len(faltam)} sinopse(s) em inglês")
        return 0
    if not faltam:
        print("Nenhuma sinopse em inglês.")
        return 0
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print(f"{len(faltam)} sinopse(s) em inglês, mas falta o secret ANTHROPIC_API_KEY: ficam como estão.")
        return 0
    feitas = 0
    for fid in faltam:
        try:
            pt = traduzir(dados[fid]["sin"])
        except Exception as e:   # uma falha não para as outras
            print(f"{fid}: não traduziu ({e.__class__.__name__})")
            continue
        if not pt or em_ingles(pt):
            print(f"{fid}: a tradução não veio em português; fica como está")
            continue
        dados[fid]["sin_en"] = dados[fid]["sin"]
        dados[fid]["sin"] = pt
        feitas += 1
        print(f"{fid}: traduzida")
    if feitas:
        gravar(dados)
    print(f"{feitas} de {len(faltam)} traduzida(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
