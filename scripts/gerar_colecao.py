#!/usr/bin/env python3
"""
Monta uma coleção a partir de um pedido em linguagem natural (roda no GitHub Action
"Coleção com IA", disparado pelo /admin/ do site). Mesmo esquema do brstamps.

    python3 scripts/gerar_colecao.py --pedido "cinema novo nos anos 60" --ref abc123 --saida /tmp/res

O Claude recebe um resumo do catálogo (anos, gêneros, metragens, diretores) e devolve só
FILTROS + título, descrição e aviso. Quem escolhe os filmes é este script, sempre do mesmo
jeito, a partir de data/filmes.json e data/dados.json (sinopse, elenco e equipe do TMDB).

Com --modo textos (botão "Sugerir textos com IA"), recebe os filmes escolhidos
(--filmes id1,id2,...) e devolve título, descrição e texto de abertura.

Grava <saida>/resultados/<ref>.json. Em caso de erro, grava o mesmo arquivo com status
"erro" e acrescenta o ref e o motivo em <saida>/resultados/falhas.json.
A chave vem de ANTHROPIC_API_KEY (secret do repositório).
"""

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Literal

RAIZ = Path(__file__).resolve().parent.parent
MODELO = "claude-opus-5-5"
FUNCOES = {"elenco": "elenco", "rot": "roteiro", "fot": "fotografia", "mon": "montagem", "mus": "música", "prod": "produção"}


def norm(t):
    t = unicodedata.normalize("NFD", str(t or ""))
    return "".join(c for c in t if unicodedata.category(c) != "Mn").lower()


def metragem(m):
    return "" if m is None else "curta" if m <= 15 else "media" if m <= 70 else "longa"


def carrega():
    filmes = json.loads((RAIZ / "data" / "filmes.json").read_text(encoding="utf-8"))
    dados = json.loads((RAIZ / "data" / "dados.json").read_text(encoding="utf-8"))
    for f in filmes:
        x = dados.get(f["id"]) or {}
        f["_x"] = x
        f["_k"] = metragem(f.get("m"))
        f["_gen"] = list(dict.fromkeys((f.get("g") or []) + (x.get("gen") or [])))
        pessoas = {}
        for d in f.get("d") or []:
            pessoas.setdefault(norm(d), d)
        for chave in FUNCOES:
            for p in x.get(chave) or []:
                nome = p[0] if isinstance(p, list) else p
                if nome:
                    pessoas.setdefault(norm(nome), nome)
        f["_pessoas"] = pessoas
        f["_texto"] = norm(" ".join([f["t"], x.get("to") or "", x.get("sin") or ""]))
    return filmes


# ------------------------------------------------------------------ resumo do catálogo
def resumo_catalogo(filmes):
    def lista(cont, minimo=1):
        return "\n".join(f"- {v} ({n})" for v, n in sorted(cont.items(), key=lambda x: (-x[1], x[0].lower())) if n >= minimo)

    anos = [f["a"] for f in filmes if f.get("a")]
    decadas = Counter(f"{a // 10 * 10}s" for a in anos)
    diretores = Counter(d for f in filmes for d in f.get("d") or [])
    return f"""Catálogo: {len(filmes)} filmes brasileiros, de {min(anos)} a {max(anos)}.

Filmes por década:
{lista(decadas)}

Metragem: longa (mais de 70 min) {sum(f['_k'] == 'longa' for f in filmes)}, média (15 a 70 min) {sum(f['_k'] == 'media' for f in filmes)}, curta (até 15 min) {sum(f['_k'] == 'curta' for f in filmes)}.

Gêneros (do TMDB; nem todo filme tem):
{lista(Counter(g for f in filmes for g in f['_gen']))}

Diretores com 2 filmes ou mais (há {len(diretores)} diretores no total; outros nomes também valem, se existirem no catálogo):
{lista(diretores, 2)}
"""


# ------------------------------------------------------------------ Claude
SISTEMA = """Você monta coleções para o brfilms, o catálogo de um acervo pessoal de filmes \
brasileiros (longas, médias e curtas, do cinema mudo aos dias de hoje). Converta o pedido do \
usuário em FILTROS sobre o catálogo descrito abaixo. Você não escolhe filmes: um programa aplica os filtros.

Como o programa aplica os filtros (todos combinados com E):
- ano_de / ano_ate: limites de ano; 0 = sem limite. "Década de 70" = 1970 a 1979.
- metragem: "todas", "longa", "media" ou "curta" (pode ser uma lista; vazia = todas).
- PESSOAS: o filme entra se tiver QUALQUER uma destas pessoas na direção (diretores) ou, \
em pessoas, em qualquer função (direção, elenco, roteiro, fotografia, montagem, música, produção).
  * diretores: nomes de quem dirigiu. Use a grafia da lista quando o nome estiver lá.
  * pessoas: nomes de atores, roteiristas, fotógrafos, produtores etc. Use quando o pedido \
falar de alguém que não seja só diretor (ex.: "filmes que Fulano produziu ou dirigiu" → pessoas).
  Se diretores e pessoas estiverem vazios, não há filtro de pessoas.
- ASSUNTO: o filme entra se tiver QUALQUER um dos gêneros OU contiver QUALQUER uma das \
palavras (no título, no título original ou na sinopse, sem diferenciar acentos). Se gêneros \
e palavras estiverem vazios, não há filtro de assunto.
  * generos: só nomes EXATOS da lista de gêneros.
  * palavras: termos em português que aparecem em títulos e sinopses (nomes próprios, \
lugares, assuntos). Use radicais curtos quando ajudar ("cangac", "sertão", "futebol").
- quantidade: número máximo de filmes (em ordem cronológica); 0 = todos.

Também escreva, em português do Brasil e sem inventar fatos:
- titulo: nome curto da coleção (até 5 palavras).
- descricao: uma frase de até 20 palavras.
- aviso: vazio, ou uma frase curta se o pedido for ambíguo, se algo pedido não existir \
no catálogo, ou se os filtros forem uma aproximação (por exemplo, quando a produção só é \
conhecida para parte dos filmes).

CATÁLOGO
"""


def chama(sistema, mensagem, formato, cache=False):
    import anthropic
    r = anthropic.Anthropic().beta.messages.parse(
        model=MODELO,
        max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low"},
        system=[{"type": "text", "text": sistema, **({"cache_control": {"type": "ephemeral"}} if cache else {})}],
        messages=[{"role": "user", "content": mensagem}],
        output_format=formato,
    )
    if r.stop_reason == "refusal":
        raise RuntimeError("O modelo recusou o pedido. Tente reformular.")
    if r.stop_reason == "max_tokens" or r.parsed_output is None:
        raise RuntimeError("A resposta do modelo veio incompleta. Tente de novo.")
    return r.parsed_output.model_dump()


def pede_filtros(pedido, filmes):
    from pydantic import BaseModel

    class Filtros(BaseModel):
        ano_de: int
        ano_ate: int
        metragem: List[Literal["longa", "media", "curta"]]
        diretores: List[str]
        pessoas: List[str]
        generos: List[str]
        palavras: List[str]
        quantidade: int

    class Resposta(BaseModel):
        filtros: Filtros
        titulo: str
        descricao: str
        aviso: str

    return chama(SISTEMA + resumo_catalogo(filmes), f"Pedido: {pedido}", Resposta, cache=True)


SISTEMA_TEXTOS = """Você escreve para o brfilms, o catálogo de um acervo pessoal de filmes \
brasileiros. Escreva em português do Brasil, tom claro e sóbrio. Use SOMENTE as informações \
fornecidas sobre os filmes; não invente fatos, datas, prêmios ou números.
- titulo: curto (até 5 palavras).
- descricao: uma frase de até 20 palavras.
- texto: 1 ou 2 parágrafos curtos de apresentação, em Markdown simples (sem títulos)."""

MAX_FILMES_TEXTOS = 200


def linha_filme(f):
    x = f["_x"]
    sin = (x.get("sin") or "")[:220]
    extra = []
    if x.get("prod"):
        extra.append("produção: " + ", ".join(x["prod"][:4]))
    return (f'{f.get("a") or "s/ano"} | {f["t"]} | direção: {", ".join(f.get("d") or []) or "—"} | '
            f'{f["_k"] or "?"}-metragem' + (f" | {' | '.join(extra)}" if extra else "") + (f" | {sin}" if sin else ""))


def pede_textos(pedido, ids, filmes):
    from pydantic import BaseModel

    class Textos(BaseModel):
        titulo: str
        descricao: str
        texto: str

    por_id = {f["id"]: f for f in filmes}
    escolhidos = sorted((por_id[i] for i in ids if i in por_id), key=lambda f: (f.get("a") or 9999, f["t"]))
    if not escolhidos:
        raise RuntimeError("Selecione alguns filmes antes de pedir os textos.")
    return chama(SISTEMA_TEXTOS,
                 f"Ideia da coleção: {pedido or '(não informada)'}\n\n{len(escolhidos)} filmes escolhidos "
                 f"(ano | título | direção | metragem | produção | sinopse):\n"
                 + "\n".join(linha_filme(f) for f in escolhidos[:MAX_FILMES_TEXTOS]), Textos)


# ------------------------------------------------------------------ filtros (determinístico)
def valida(filtros, filmes):
    """Mantém só gêneros que existem no catálogo e pessoas que aparecem em algum filme."""
    descartados = []
    generos = {norm(g): g for f in filmes for g in f["_gen"]}
    ok = []
    for g in filtros.get("generos") or []:
        if norm(g) in generos:
            ok.append(generos[norm(g)])
        else:
            descartados.append(f"gênero: {g}")
    filtros["generos"] = ok
    todas = {k for f in filmes for k in f["_pessoas"]}
    diretores = {norm(d) for f in filmes for d in f.get("d") or []}
    for chave, base in (("diretores", diretores), ("pessoas", todas)):
        ok = []
        for p in filtros.get(chave) or []:
            if norm(p) in base or any(norm(p) in n for n in base if len(norm(p)) >= 6):
                ok.append(p)
            else:
                descartados.append(f"{'direção' if chave == 'diretores' else 'pessoa'}: {p}")
        filtros[chave] = ok
    filtros["palavras"] = [p for p in (filtros.get("palavras") or []) if p.strip()]
    return filtros, descartados


def aplica(filtros, filmes):
    f = filtros
    gens = set(f["generos"])
    palavras = [norm(p) for p in f["palavras"]]
    dirs = [norm(d) for d in f["diretores"]]
    pessoas = [norm(p) for p in f["pessoas"]]
    tem_assunto = bool(gens or palavras)
    tem_pessoa = bool(dirs or pessoas)
    met = set(f["metragem"] or [])

    def casa(nome, lista):
        return any(n == nome or (len(n) >= 6 and n in nome) for n in lista)

    saida = []
    for x in filmes:
        a = x.get("a") or 0
        if f["ano_de"] and (not a or a < f["ano_de"]):
            continue
        if f["ano_ate"] and (not a or a > f["ano_ate"]):
            continue
        if met and x["_k"] not in met:
            continue
        if tem_pessoa:
            ok = any(casa(norm(d), dirs) for d in x.get("d") or []) or any(casa(k, pessoas) for k in x["_pessoas"])
            if not ok:
                continue
        if tem_assunto:
            if not (gens & set(x["_gen"]) or any(p in x["_texto"] for p in palavras)):
                continue
        saida.append(x)
    saida.sort(key=lambda x: (x.get("a") or 9999, x["t"]))
    if f["quantidade"]:
        saida = saida[:f["quantidade"]]
    return saida


def grava(arq, dado):
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(dado, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pedido", default="")
    ap.add_argument("--modo", default="filtros", choices=["filtros", "textos", ""])
    ap.add_argument("--filmes", default="", help="ids separados por vírgula (modo textos)")
    ap.add_argument("--ref", required=True)
    ap.add_argument("--saida", required=True, type=Path, help="pasta do branch de resultados")
    a = ap.parse_args()
    pasta = a.saida / "resultados"
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    modo = a.modo or "filtros"
    base = {"ref": a.ref, "pedido": a.pedido, "criado": agora, "modo": modo}
    try:
        pedido = a.pedido.strip()
        if len(pedido) > 500:
            raise RuntimeError("Pedido longo demais (máximo 500 caracteres).")
        filmes = carrega()
        if modo == "textos":
            ids = [x.strip() for x in a.filmes.split(",") if x.strip()]
            txt = pede_textos(pedido, ids, filmes)
            grava(pasta / f"{a.ref}.json", {**base, "status": "ok", **txt})
            print("Textos:", txt["titulo"])
            return
        if not pedido:
            raise RuntimeError("Pedido vazio.")
        resp = pede_filtros(pedido, filmes)
        filtros, descartados = valida(resp["filtros"], filmes)
        escolhidos = aplica(filtros, filmes)
        aviso = resp["aviso"].strip()
        if descartados:
            aviso = (aviso + " " if aviso else "") + "Ignorados por não existirem no catálogo: " + ", ".join(descartados) + "."
        if not escolhidos:
            aviso = (aviso + " " if aviso else "") + "Nenhum filme atende a esses filtros."
        grava(pasta / f"{a.ref}.json", {
            **base, "status": "ok", "titulo": resp["titulo"], "descricao": resp["descricao"],
            "aviso": aviso, "filtros": filtros, "total": len(escolhidos),
            "ids": [x["id"] for x in escolhidos],
        })
        print(f"{len(escolhidos)} filmes. Filtros: {json.dumps(filtros, ensure_ascii=False)}")
    except Exception as e:  # registra a falha para o /admin/ mostrar
        motivo = str(e) or type(e).__name__
        if "Could not resolve authentication" in motivo:
            motivo = "Chave da API ausente: cadastre o secret ANTHROPIC_API_KEY no repositório."
        try:
            import anthropic
            if isinstance(e, anthropic.AuthenticationError):
                motivo = "Chave da API inválida ou ausente (secret ANTHROPIC_API_KEY)."
            elif isinstance(e, anthropic.RateLimitError):
                motivo = "Limite de uso da API atingido. Tente de novo em alguns minutos."
            elif isinstance(e, anthropic.APIStatusError):
                motivo = f"Erro da API da Anthropic ({e.status_code}): {e.message}"
        except ImportError:
            pass
        grava(pasta / f"{a.ref}.json", {**base, "status": "erro", "motivo": motivo})
        arq_falhas = pasta / "falhas.json"
        falhas = json.loads(arq_falhas.read_text(encoding="utf-8")) if arq_falhas.exists() else []
        falhas.append({"ref": a.ref, "pedido": a.pedido, "criado": agora, "motivo": motivo})
        grava(arq_falhas, falhas)
        print("FALHA:", motivo, file=sys.stderr)


if __name__ == "__main__":
    main()
