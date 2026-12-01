"""Sistemin Çarkı marka dosyaları: brand/cark/logo.png'den (Blender, saydam) profil resmi, filigran, ikon ve kanal kapağı."""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "brand", "cark")
FB = os.path.join(HERE, "fonts", "BebasNeue-Regular.ttf")
RED, WHITE = (226, 38, 38), (245, 242, 236)


def bg(w, h, cx=0.5, cy=0.5, rx=0.45, ry=0.55, strength=1.0):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.sqrt(((xx - w * cx) / (w * rx)) ** 2 + ((yy - h * cy) / (h * ry)) ** 2)
    g = np.clip(1 - r, 0, 1) ** 2 * strength
    a = np.stack([9 + 44 * g, 8 + 7 * g, 9 + 7 * g], -1)
    a += np.random.default_rng(1).normal(0, 2.2, a.shape)          # çok hafif doku
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")


def fit(im, box):
    im = im.crop(im.getbbox())
    im.thumbnail(box, Image.LANCZOS)
    return im


def main():
    logo = Image.open(os.path.join(D, "logo.png")).convert("RGBA")
    g = logo.crop(logo.getbbox())

    ik = fit(g, (256, 256))
    ik.save(os.path.join(D, "ikon.png"))

    # profil: 800x800, daire içine sığar (YouTube yuvarlak kırpar)
    p = bg(800, 800, rx=0.5, ry=0.5)
    gl = fit(g, (700, 700))
    p.alpha_composite(gl, ((800 - gl.width) // 2, (800 - gl.height) // 2))
    p.convert("RGB").save(os.path.join(D, "profil.png"))

    # filigran: 150x150 saydam
    f = Image.new("RGBA", (150, 150), (0, 0, 0, 0))
    fl = fit(g, (140, 140))
    f.alpha_composite(fl, ((150 - fl.width) // 2, (150 - fl.height) // 2))
    f.save(os.path.join(D, "filigran.png"))

    # kanal kapağı: 2560x1440; yazı ve küçük çark güvenli alanda (1546x423, ortada)
    W, H = 2560, 1440
    b = bg(W, H, cx=0.5, cy=0.5, rx=0.35, ry=0.5, strength=0.8)
    # kenarlarda büyük, karanlık çarklar (TV'de görünür, telefonda kırpılır)
    side = fit(g, (1400, 1400))
    dim = side.copy()
    arr = np.asarray(dim).astype(np.float32)
    arr[..., :3] *= 0.32
    dim = Image.fromarray(arr.astype(np.uint8)).filter(ImageFilter.GaussianBlur(3))
    b.alpha_composite(dim, (-560, 380))
    b.alpha_composite(dim.transpose(Image.FLIP_LEFT_RIGHT), (W - dim.width + 560, -380))
    # orta: ikon + SİSTEMİN ÇARKI
    font = ImageFont.truetype(FB, 230)
    d = ImageDraw.Draw(b)
    t1, t2 = "SİSTEMİN ", "ÇARKI"
    tr = 10
    tw = sum(d.textlength(c, font=font) + tr for c in t1 + t2) - tr
    icon = fit(g, (300, 300))
    total = icon.width + 50 + tw
    x = (W - total) // 2
    cy = H // 2
    b.alpha_composite(icon, (int(x), cy - icon.height // 2))
    x += icon.width + 50
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(txt)
    for i, c in enumerate(t1 + t2):
        td.text((x, cy), c, font=font, fill=(WHITE if i < len(t1) else RED) + (255,), anchor="lm")
        x += td.textlength(c, font=font) + tr
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.putalpha(txt.getchannel("A").filter(ImageFilter.GaussianBlur(18)).point(lambda v: int(v * 0.8)))
    b.alpha_composite(sh)
    b.alpha_composite(txt)
    b.convert("RGB").save(os.path.join(D, "banner.png"))
    print("ok")


if __name__ == "__main__":
    main()
