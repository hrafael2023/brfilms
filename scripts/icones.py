#!/usr/bin/env python3
"""Gera os ícones do app instalável (PWA) a partir do logo P&B (assets/logo-pb.svg).

Fundo #111 de ponta a ponta; o "olho" branco com a pupila recortada fica no centro.
- icone-192/512: o olho ocupa 78% da largura (propósito "any");
- icone-maskable-192/512: o olho ocupa 60%, dentro da zona segura de 80% do Android;
- apple-touch-icon (180).
"""
from pathlib import Path
from PIL import Image, ImageDraw

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / "assets" / "icones"
FUNDO, BRANCO = (17, 17, 17), (255, 255, 255)


def quad(p0, p1, p2, n=80):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in (i / n for i in range(n + 1))]


def icone(lado, largura_olho):
    S = 4  # supersampling
    L = lado * S
    im = Image.new("RGB", (L, L), FUNDO)
    d = ImageDraw.Draw(im)
    # coordenadas do SVG (viewBox 48x30): olho de x=5 a 43, centro (24, 15)
    esc = largura_olho * L / 38
    ox, oy = L / 2 - 24 * esc, L / 2 - 15 * esc
    P = lambda x, y: (ox + x * esc, oy + y * esc)
    olho = quad(P(5, 15), P(24, -6), P(43, 15)) + quad(P(43, 15), P(24, 36), P(5, 15))[1:]
    d.polygon(olho, fill=BRANCO)
    # pupila: círculo r=6.5 com uma fatia aberta para a direita (de -15.4° a +15.4°)
    cx, cy = P(24, 15)
    r = 6.5 * esc
    d.pieslice([cx - r, cy - r, cx + r, cy + r], start=15.4, end=360 - 15.4, fill=FUNDO)
    return im.resize((lado, lado), Image.LANCZOS)


def main():
    PASTA.mkdir(parents=True, exist_ok=True)
    for lado in (192, 512):
        icone(lado, .78).save(PASTA / f"icone-{lado}.png", optimize=True)
        icone(lado, .60).save(PASTA / f"icone-maskable-{lado}.png", optimize=True)
    icone(180, .70).save(PASTA / "apple-touch-icon.png", optimize=True)
    print("ícones gerados em", PASTA.relative_to(RAIZ))


if __name__ == "__main__":
    main()
