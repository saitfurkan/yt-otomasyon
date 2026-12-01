"""MOB&COG marka dosyaları: brand/cark/logo.png'den (Blender, saydam) profil resmi, filigran, ikon ve kanal kapağı."""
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
    def word(d, cx, cy, font, tr, parts):
        w = sum(d.textlength(c, font=font) + tr for txt, _ in parts for c in txt) - tr
        x = cx - w / 2
        for txt, col in parts:
            for c in txt:
                d.text((x, cy), c, font=font, fill=col, anchor="lm")
                x += d.textlength(c, font=font) + tr
        return w

    MARK = [("MOB", WHITE + (255,)), ("&", (170, 160, 150, 255)), ("COG", RED + (255,))]
    word(d, P / 2, P / 2 - 10, ImageFont.truetype(FB, 180), 5, MARK)
    d.rectangle([P / 2 - 50, P / 2 + 90, P / 2 + 50, P / 2 + 95], fill=WHITE + (200,))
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
    word(d, 75 * S4, 86 * S4, ImageFont.truetype(FB, 40 * S4), 2 * S4, MARK)
    f = f.resize((150, 150), Image.LANCZOS)
    f.putalpha(f.getchannel("A").point(lambda v: int(v * 0.85)))
    f.save(os.path.join(D, "filigran.png"))

    # kanal kapağı: profilden farklı; arka plan dosya duvarı (kanalın ilk kapağındaki duvar), koyu ve sönük.
    # Ortadaki güvenli alanda (1546x423): solda renkli küçük çarklar, sağında MOB&COG ve ince bilgi satırı.
    W, H = 2560, 1440
    wall = os.path.join(HERE, "brand", "intro", "kapak_K1_ham.jpg")
    if os.path.exists(wall):
        wi = Image.open(wall).convert("RGB").resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(3))
        arr = np.asarray(wi).astype(np.float32)
        gray = arr.mean(-1, keepdims=True)
        arr = (arr * 0.55 + gray * 0.45) * 0.42                         # sönük ve karanlık
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        band = np.exp(-((yy - H / 2) / (H * 0.17)) ** 2)[..., None]     # yazının arkası daha koyu bant
        vig = np.clip(1.25 - np.sqrt(((xx - W / 2) / (W * 0.6)) ** 2 + ((yy - H / 2) / (H * 0.65)) ** 2), 0.25, 1)[..., None]
        arr = arr * vig * (1 - 0.6 * band)
        b = Image.fromarray(arr.clip(0, 255).astype(np.uint8)).convert("RGBA")
    else:
        b = bg(W, H)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    font = ImageFont.truetype(FB, 230)
    tw = sum(d.textlength(c, font=font) + 12 for c in "MOB&COG") - 12
    icon = fit(g, (330, 230))
    gap = 60
    x0 = (W - (icon.width + gap + tw)) / 2
    lay.alpha_composite(icon, (int(x0), int(H / 2 - icon.height / 2 - 10)))
    tx = x0 + icon.width + gap
    word(d, tx + tw / 2, H / 2 - 40, font, 12, MARK)
    d.rectangle([tx, H / 2 + 72, tx + 90, H / 2 + 77], fill=RED + (255,))
    fs = ImageFont.truetype(FB, 50)
    x = tx + 120
    for c in "HER 2 GÜNDE BİR  ·  12:00":
        d.text((x, H / 2 + 75), c, font=fs, fill=(205, 198, 188, 255), anchor="lm")
        x += d.textlength(c, font=fs) + 8
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.putalpha(lay.getchannel("A").filter(ImageFilter.GaussianBlur(22)).point(lambda v: int(v * 0.9)))
    b.alpha_composite(sh)
    b.alpha_composite(lay)
    b.convert("RGB").save(os.path.join(D, "banner.png"))
    print("ok")


if __name__ == "__main__":
    main()
