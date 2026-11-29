"""Duvardaki siyah panoya 'SON TANIK': panoya basılmış/boyanmış gibi, eskitilmiş, lambanın ışığını alan yazı.
Aynı fonksiyon hem kanal kapağında hem intro'da kullanılır (intro'da kaynak görsele bir kez işlenir, kamera ile birlikte hareket eder)."""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FB = os.path.join(HERE, "fonts", "BebasNeue-Regular.ttf")
BOARD = (1275, 690)          # 2560x1440 duvar görselinde panonun merkezi
BOARD_W, BOARD_H = 1080, 620
RED = np.array([186, 40, 34], np.float32)        # sönük, eski kırmızı
CREAM = np.array([222, 212, 192], np.float32)    # eski kâğıt beyazı


def _grunge(w, h, seed=11):
    """İnce aşınma: küçük dağınık boya kalkıkları + hafif genel düzensizlik (alacalı değil)."""
    rng = np.random.default_rng(seed)
    def noise(step, blur):
        a = rng.random((h // step + 1, w // step + 1)).astype(np.float32)
        return np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
                          .filter(ImageFilter.GaussianBlur(blur)), np.float32) / 255
    spots = np.clip((noise(3, 1) - 0.80) * 6, 0, 1)          # küçük kalkıklar (~%8)
    wear = np.clip((noise(40, 20) - 0.62) * 2.2, 0, 1)       # bazı yerlerde hafif solma
    fine = rng.random((h, w)).astype(np.float32)
    m = 1 - 0.85 * spots - 0.35 * wear
    m *= np.where(fine < 0.03, 0.4, 1.0)
    return np.clip(m, 0, 1)


def stamp(img, max_h=None, cy=None):
    """img: 2560x1440 duvar görseli (PIL RGB). Panoya yazı işlenmiş yeni görsel döner."""
    W, H = img.size
    bx, by = BOARD
    mask_son = Image.new("L", (W, H), 0)
    mask_tan = Image.new("L", (W, H), 0)
    if cy is not None:
        by = cy
    # tek satır: SON (kırmızı) TANIK (krem), ikisi aynı boy ve kalınlıkta
    size = 330
    def width(sz):
        f = ImageFont.truetype(FB, sz)
        tr = sz * 0.06
        return f, tr, sum(f.getlength(c) for c in "SON TANIK") + tr * 8
    f, tr, tw = width(size)
    while tw > BOARD_W * 0.84 or (max_h and size * 0.82 > max_h):
        size -= 6
        f, tr, tw = width(size)
    x = bx - tw / 2
    ds, dt = ImageDraw.Draw(mask_son), ImageDraw.Draw(mask_tan)
    for i, c in enumerate("SON TANIK"):
        (ds if i < 3 else dt).text((x, by), c, font=f, fill=255, anchor="lm")
        x += f.getlength(c) + tr
    g = _grunge(W, H)
    src = np.asarray(img, np.float32)
    lum = src.mean(axis=2, keepdims=True)
    lumb = np.asarray(Image.fromarray(lum[..., 0].astype(np.uint8)).filter(ImageFilter.GaussianBlur(60)), np.float32)[..., None]
    light = np.clip(0.55 + lumb / 90.0, 0.55, 1.15)        # lambaya yakın üst kısım daha aydınlık
    tex = np.clip(0.8 + (lum - lumb) / 60.0, 0.6, 1.2)     # panonun kendi dokusu yazıya geçer
    out = src.copy()
    for m_img, col in ((mask_son, RED), (mask_tan, CREAM)):
        m = np.asarray(m_img.filter(ImageFilter.GaussianBlur(1.1)), np.float32)[..., None] / 255.0
        m = m * g[..., None] * 0.93
        c = col[None, None, :] * light * tex
        out = out * (1 - m) + c * m
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
