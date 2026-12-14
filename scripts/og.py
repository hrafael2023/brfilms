#!/usr/bin/env python3
"""Imagem de compartilhamento (Open Graph, 1200 × 630) do brfilms: assets/og.jpg.

Como no brstamps, sem texto (o título vai no og:title): a logo à esquerda e uma fila
de cartazes de clássicos do acervo. Precisa do Pillow. Rode de novo para trocar os
cartazes (a lista CLASSICOS) ou depois de mudar a logo.
"""
import io
import json
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

RAIZ = Path(__file__).resolve().parent.parent
L, A = 1200, 630
FUNDO = (244, 243, 239)
CLASSICOS = ["deus-e-o-diabo-na-terra-do-sol-1964", "limite-1931", "vidas-secas-1963",
             "terra-em-transe-1967", "o-bandido-da-luz-vermelha-1968", "cidade-de-deus-2002"]


def logo(larg):
    """A logo preta e branca (assets/logo-pb.svg), desenhada 4× maior e reduzida."""
    k, w, h = 4, 48, 30
    esc = larg * k / w
    im = Image.new("RGBA", (int(w * esc), int(h * esc)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, im.width - 1, im.height - 1], radius=int(2 * esc), fill="#111")
    # losango: duas curvas quadráticas de (5,15) a (43,15), controles em y=-6 e y=36
    pts = []
    for ctrl in (-6, 36):
        for i in range(101):
            t = i / 100
            x = (1 - t) ** 2 * 5 + 2 * (1 - t) * t * 24 + t ** 2 * 43
            y = (1 - t) ** 2 * 15 + 2 * (1 - t) * t * ctrl + t ** 2 * 15
            pts.append((x * esc, y * esc))
        if ctrl == -6:
            pts.reverse()
    d.polygon(pts, fill="#fff")
    r = 6.5 * esc
    d.pieslice([24 * esc - r, 15 * esc - r, 24 * esc + r, 15 * esc + r], 16, 344, fill="#111")
    return im.resize((larg, int(larg * h / w)), Image.LANCZOS)


def cartaz(url, alto):
    req = urllib.request.Request(url, headers={"User-Agent": "brfilms-og"})
    im = Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=20).read())).convert("RGB")
    return im.resize((round(alto * im.width / im.height), alto), Image.LANCZOS)


def gerar():
    posteres = json.loads((RAIZ / "data/posteres.json").read_text())
    manuais = json.loads((RAIZ / "data/posteres-manuais.json").read_text())
    base = Image.new("RGB", (L, A), FUNDO)
    lg = logo(200)
    base.paste(lg, (70, (A - lg.height) // 2), lg)
    alto, espaco, x0 = 290, 18, 300
    ims = []
    for fid in CLASSICOS:
        m = manuais.get(fid) or {}
        u = (f"https://hrafael2023.github.io/brfilms/{m['arquivo']}" if m.get("arquivo") else None) or (posteres.get(fid) or {}).get("u")
        if u:
            try:
                ims.append(cartaz(u, alto))
            except Exception as e:  # um cartaz que não baixa não impede os outros
                print("sem cartaz:", fid, e)
    ims = ims[:4]
    total = sum(im.width for im in ims) + espaco * (len(ims) - 1)
    x, y = x0 + (L - 60 - x0 - total) // 2, (A - alto) // 2   # fila centrada à direita da logo
    for im in ims:
        sombra = Image.new("RGBA", (im.width + 40, im.height + 40), (0, 0, 0, 0))
        ImageDraw.Draw(sombra).rectangle([20, 26, im.width + 20, im.height + 26], fill=(0, 0, 0, 60))
        sombra = sombra.filter(ImageFilter.GaussianBlur(10))
        base.paste(sombra, (x - 20, y - 20), sombra)
        base.paste(im, (x, y))
        x += im.width + espaco
    destino = RAIZ / "assets/og.jpg"
    base.save(destino, quality=86, optimize=True, progressive=True)
    print(f"{destino.relative_to(RAIZ)}: {len(ims)} cartazes")


if __name__ == "__main__":
    gerar()
