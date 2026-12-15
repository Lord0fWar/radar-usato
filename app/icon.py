"""Disegna l'icona (radar) con Pillow: niente file binari da distribuire."""


def draw_icon(size: int = 64, paused: bool = False):
    from PIL import Image, ImageDraw
    s = size * 4                                   # supercampionamento per bordi lisci
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = s // 16
    d.ellipse([pad, pad, s - pad, s - pad], fill=(110, 118, 130, 255) if paused else (43, 68, 214, 255))
    if paused:                                     # due barre = pausa
        w, h = s // 9, s // 3
        for x in (s // 2 - w * 1.6, s // 2 + w * 0.6):
            d.rectangle([x, s // 2 - h // 2, x + w, s // 2 + h // 2], fill=(255, 255, 255, 255))
    else:
        r = s * 0.29
        c = s / 2
        d.ellipse([c - r, c - r, c + r, c + r], outline=(255, 255, 255, 255), width=max(2, s // 22))
        d.line([c, c, c + r * 1.5, c - r * 1.1], fill=(255, 176, 0, 255), width=max(3, s // 14))
        d.ellipse([c - s // 28, c - s // 28, c + s // 28, c + s // 28], fill=(255, 255, 255, 255))
    return img.resize((size, size), Image.LANCZOS)
