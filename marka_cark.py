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

    def ghost(img, alpha, dark=0.55):
        arr = np.asarray(img).astype(np.float32)
        arr[..., :3] *= dark
        arr[..., 3] *= alpha
        return Image.fromarray(arr.clip(0, 255).astype(np.uint8))

    def spaced(d, xy, text, font, fill, tr, anchor_center=True):
        w = sum(d.textlength(c, font=font) + tr for c in text) - tr
        x, y = xy
        if anchor_center:
            x -= w / 2
        for c in text:
            d.text((x, y), c, font=font, fill=fill, anchor="lm")
            x += d.textlength(c, font=font) + tr
        return w

    # profil: 800x800; ad önde (SİSTEMİN beyaz, ÇARKI kırmızı, alt alta), arkada büyük, soluk çarklar
    P = 800
    p = bg(P, P, rx=0.55, ry=0.55, strength=0.6)
    gb = ghost(fit(g, (1100, 1100)), 0.55)
    p.alpha_composite(gb, ((P - gb.width) // 2, (P - gb.height) // 2))
    lay = Image.new("RGBA", (P, P), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    f1 = ImageFont.truetype(FB, 140)
    f2 = ImageFont.truetype(FB, 215)
    spaced(d, (P / 2, 310), "SİSTEMİN", f1, WHITE + (255,), 8)
    spaced(d, (P / 2, 478), "ÇARKI", f2, RED + (255,), 10)
    d.rectangle([P / 2 - 60, 592, P / 2 + 60, 597], fill=WHITE + (200,))
    sh = Image.new("RGBA", (P, P), (0, 0, 0, 0))
    sh.putalpha(lay.getchannel("A").filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.9)))
    p.alpha_composite(sh)
    p.alpha_composite(lay)
    p.convert("RGB").save(os.path.join(D, "profil.png"))

    # filigran: 150x150 saydam; içerik küçük ve ortada (YouTube kutuyu sabit boyutta gösterir, boşluk onu küçültür):
    # üstte küçük çark ikonu, altında alt alta SİSTEMİN / ÇARKI; hafif saydam
    S4 = 4
    f = Image.new("RGBA", (150 * S4, 150 * S4), (0, 0, 0, 0))
    ic = fit(g, (52 * S4, 34 * S4))
    f.alpha_composite(ic, ((150 * S4 - ic.width) // 2, 24 * S4))
    d = ImageDraw.Draw(f)
    spaced(d, (75 * S4, 74 * S4), "SİSTEMİN", ImageFont.truetype(FB, 24 * S4), WHITE + (255,), 2 * S4)
    spaced(d, (75 * S4, 100 * S4), "ÇARKI", ImageFont.truetype(FB, 32 * S4), RED + (255,), 2 * S4)
    f = f.resize((150, 150), Image.LANCZOS)
    f.putalpha(f.getchannel("A").point(lambda v: int(v * 0.85)))
    f.save(os.path.join(D, "filigran.png"))

    # kanal kapağı: 2560x1440; ad büyük ve ortada (güvenli alan 1546x423), arkada soluk çarklar, altta ince bilgi satırı
    W, H = 2560, 1440
    b = bg(W, H, cx=0.5, cy=0.5, rx=0.4, ry=0.45, strength=0.6)
    gb = ghost(fit(g, (1500, 1500)), 0.45, dark=0.5)
    b.alpha_composite(gb, ((W - gb.width) // 2 + 380, (H - gb.height) // 2 - 40))
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    font = ImageFont.truetype(FB, 250)
    t1, t2, tr = "SİSTEMİN ", "ÇARKI", 12
    tw = sum(d.textlength(c, font=font) + tr for c in t1 + t2) - tr
    x = (W - tw) / 2
    for i, c in enumerate(t1 + t2):
        d.text((x, H / 2 - 30), c, font=font, fill=(WHITE if i < len(t1) else RED) + (255,), anchor="lm")
        x += d.textlength(c, font=font) + tr
    fs = ImageFont.truetype(FB, 54)
    spaced(d, (W / 2, H / 2 + 168), "HER 2 GÜNDE BİR  ·  12:00", fs, (200, 192, 182, 255), 9)
    d.rectangle([W / 2 - 120, H / 2 + 112, W / 2 + 120, H / 2 + 116], fill=RED + (230,))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.putalpha(lay.getchannel("A").filter(ImageFilter.GaussianBlur(22)).point(lambda v: int(v * 0.85)))
    b.alpha_composite(sh)
    b.alpha_composite(lay)
    b.convert("RGB").save(os.path.join(D, "banner.png"))
    print("ok")


if __name__ == "__main__":
    main()
