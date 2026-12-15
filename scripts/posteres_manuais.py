#!/usr/bin/env python3
"""Baixa os pôsteres trocados à mão (data/posteres-manuais.json) para posteres/manual/.

O site grava {"id-do-filme": {"url": "...", "em": "..."}} (ou {"nenhum": true}).
Este script baixa cada URL nova, corta fios escuros nas bordas, converte para WebP (600 px de largura no máximo),
salva como posteres/manual/<id>.webp e completa a entrada com "arquivo" (caminho
servido pelo site) e "de" (a URL baixada). Se a URL mudar, baixa de novo;
arquivos que ninguém usa mais são apagados. Precisa de Pillow.
"""
import io
import json
import sys
import urllib.request
from pathlib import Path

from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
ARQ = RAIZ / "data" / "posteres-manuais.json"
PASTA = RAIZ / "posteres" / "manual"
MAX = 15 * 1024 * 1024


def baixar(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (brfilms; posteres manuais)",
        "Accept": "image/avif,image/webp,image/png,image/jpeg,image/*;q=0.8",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        dados = r.read(MAX + 1)
    if len(dados) > MAX:
        raise ValueError("imagem maior que 15 MB")
    return dados


def aparar(img):
    """Corta faixas escuras finas nas bordas (fio preto de alguns pôsteres do Letterboxd).
    Só corta até 3% de cada lado e só se a faixa for bem mais escura que o resto ao lado."""
    cinza = img.convert("L")
    w, h = cinza.size
    px = cinza.load()
    passo = max(1, min(w, h) // 80)
    col = lambda x: sum(px[x, y] for y in range(0, h, passo)) / len(range(0, h, passo))
    lin = lambda y: sum(px[x, y] for x in range(0, w, passo)) / len(range(0, w, passo))

    def borda(media, n, de_tras):
        limite = max(1, int(n * 0.03))
        idx = (lambda i: n - 1 - i) if de_tras else (lambda i: i)
        k = 0
        while k < limite and media(idx(k)) < 70:
            k += 1
        # só é fio se, logo depois da faixa, a imagem fica bem mais clara
        if not (0 < k < limite and media(idx(k)) - media(idx(k - 1)) > 60):
            return 0
        # leva junto a linha de transição (meio-tom) entre o fio e a imagem
        for _ in range(2):
            if k + 1 < n and media(idx(k + 1)) - media(idx(k)) > 30:
                k += 1
        return k

    esq, dir_ = borda(col, w, False), borda(col, w, True)
    topo, base = borda(lin, h, False), borda(lin, h, True)
    if esq or dir_ or topo or base:
        img = img.crop((esq, topo, w - dir_, h - base))
    return img


def main():
    try:
        posteres = json.loads(ARQ.read_text() or "{}")
    except FileNotFoundError:
        posteres = {}
    PASTA.mkdir(parents=True, exist_ok=True)
    usados, erros = set(), 0
    for fid, e in posteres.items():
        if e.get("nenhum"):
            e.pop("arquivo", None); e.pop("de", None)
            continue
        url = e.get("url", "")
        destino = PASTA / f"{fid}.webp"
        rel = destino.relative_to(RAIZ).as_posix()
        if e.get("arquivo") == rel and e.get("de") == url and destino.exists():
            usados.add(destino.name)
            continue
        try:
            img = Image.open(io.BytesIO(baixar(url)))
            img = aparar(img.convert("RGB"))
            if img.width > 600:
                img = img.resize((600, round(img.height * 600 / img.width)), Image.LANCZOS)
            img.save(destino, "WEBP", quality=82, method=6)
        except Exception as erro:  # noqa: BLE001
            print(f"{fid}: não deu para baixar ({erro}); o site usa a URL direto", file=sys.stderr)
            e.pop("arquivo", None); e.pop("de", None)
            erros += 1
            continue
        e["arquivo"], e["de"] = rel, url
        usados.add(destino.name)
        print(f"{fid}: ok")
    for arq in PASTA.glob("*.webp"):
        if arq.name not in usados:
            arq.unlink()
    ARQ.write_text(json.dumps(dict(sorted(posteres.items())), ensure_ascii=False, indent=1) + "\n")
    print(f"{len(usados)} pôsteres manuais guardados, {erros} com erro.")


if __name__ == "__main__":
    main()
