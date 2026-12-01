"""MOB&COG kanal kapağı seçenekleri (2560x1440, yazı ortadaki güvenli alanda). Zamanlama/bilgi satırı yok."""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "brand", "cark")
FB = os.path.join(HERE, "fonts", "BebasNeue-Regular.ttf")
RED, WHITE, GR = (226, 38, 38), (245, 242, 236), (170, 160, 150)
W, H = 2560, 1440
MARK = [("MOB", WHITE), ("&", GR), ("COG", RED)]
logo = Image.open(os.path.join(D, "logo.png")).convert("RGBA")
g = logo.crop(logo.getbbox())


def fit(im, box):
    im = im.copy()
    im.thumbnail(box, Image.LANCZOS)
    return im


def word(lay, cx, cy, size, tr=14):
    d = ImageDraw.Draw(lay)
    f = ImageFont.truetype(FB, size)
    w = sum(d.textlength(c, font=f) + tr for t, _ in MARK for c in t) - tr
    x = cx - w / 2
    for t, col in MARK:
        for c in t:
            d.text((x, cy), c, font=f, fill=col + (255,), anchor="lm")
            x += d.textlength(c, font=f) + tr
    return w


def finish(base, lay, name):
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.putalpha(lay.getchannel("A").filter(ImageFilter.GaussianBlur(24)).point(lambda v: int(v * 0.9)))
    base.alpha_composite(sh)
    base.alpha_composite(lay)
    rng = np.random.default_rng(2)
    a = np.asarray(base.convert("RGB")).astype(np.float32) + rng.normal(0, 3, (H, W, 1))
    Image.fromarray(a.clip(0, 255).astype(np.uint8)).save(os.path.join(D, name))


yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

# A: tamamen sade; simsiyah, ortada büyük MOB&COG ve altında ince kırmızı çizgi
glow = np.clip(1 - np.sqrt(((xx - W / 2) / (W * 0.35)) ** 2 + ((yy - H / 2) / (H * 0.3)) ** 2), 0, 1) ** 2
A = Image.fromarray(np.stack([8 + 18 * glow, 8 + 8 * glow, 9 + 8 * glow], -1).clip(0, 255).astype(np.uint8)).convert("RGBA")
lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
word(lay, W / 2, H / 2 - 10, 300)
ImageDraw.Draw(lay).rectangle([W / 2 - 110, H / 2 + 135, W / 2 + 110, H / 2 + 140], fill=RED + (255,))
finish(A, lay, "kapak_A.png")

# B: sağda büyük, ışık alan eskitilmiş çarklar (kesik kadraj), solda MOB&COG; çarklar karanlığa karışır
B = Image.fromarray(np.full((H, W, 3), 9, np.uint8)).convert("RGBA")
big = fit(g, (1900, 1900))
B.alpha_composite(big, (W - big.width + 700, (H - big.height) // 2 + 60))
fade = np.clip((xx - W * 0.45) / (W * 0.25), 0, 1)                  # soldan sağa çarkları karanlıktan çıkar
dark = np.asarray(B).astype(np.float32)
dark[..., :3] = dark[..., :3] * (0.15 + 0.85 * fade[..., None])
B = Image.fromarray(dark.clip(0, 255).astype(np.uint8))
lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
word(lay, W * 0.355, H / 2 - 10, 250)
finish(B, lay, "kapak_B.png")

# C: kırmızı çarkın yakın planı tüm zemini kaplar (bulanık, koyu), ortada MOB&COG
C = Image.fromarray(np.full((H, W, 3), 8, np.uint8)).convert("RGBA")
huge = fit(g, (4200, 4200))
C.alpha_composite(huge, ((W - huge.width) // 2, (H - huge.height) // 2))
c = np.asarray(C.filter(ImageFilter.GaussianBlur(10))).astype(np.float32)
band = np.exp(-((yy - H / 2) / (H * 0.22)) ** 2)
c[..., :3] = c[..., :3] * 0.45 * (1 - 0.55 * band[..., None])
C = Image.fromarray(c.clip(0, 255).astype(np.uint8))
lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
word(lay, W / 2, H / 2 - 10, 300)
finish(C, lay, "kapak_C.png")
print("ok")
