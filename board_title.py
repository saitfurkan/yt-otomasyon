"""Duvardaki siyah panoya 'SON TANIK': panoya basılmış/boyanmış gibi, eskitilmiş, lambanın ışığını alan yazı.
Aynı fonksiyon hem kanal kapağında hem intro'da kullanılır (intro'da kaynak görsele bir kez işlenir, kamera ile birlikte hareket eder)."""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FB = os.path.join(HERE, "fonts", "BebasNeue-Regular.ttf")
BOARD = (1275, 690)          # 2560x1440 duvar görselinde panonun merkezi
BOARD_W, BOARD_H = 1080, 620
RED = np.array([150, 44, 38], np.float32)        # sönük, eski kırmızı
CREAM = np.array([198, 190, 174], np.float32)    # sönük, eski beyaz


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


TITLE = "MOB&COG"            # kanal adı (1 Aralık 2026; önceden SON TANIK)
TITLE_RED = {4, 5, 6}        # COG kırmızı


def title_layer(img, max_h=None, cy=None):
    """Kanal adı (tek satır, MOB&COG: MOB krem, COG kırmızı; sönük, eskitilmiş, panoya basılmış) ayrı RGBA katman olarak."""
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
        return f, tr, sum(f.getlength(c) for c in TITLE) + tr * (len(TITLE) - 1)
    f, tr, tw = width(size)
    while tw > BOARD_W * 0.84 or (max_h and size * 0.82 > max_h):
        size -= 6
        f, tr, tw = width(size)
    x = bx - tw / 2
    ds, dt = ImageDraw.Draw(mask_son), ImageDraw.Draw(mask_tan)
    for i, c in enumerate(TITLE):
        (ds if i in TITLE_RED else dt).text((x, by), c, font=f, fill=255, anchor="lm")
        x += f.getlength(c) + tr
    g = _grunge(W, H)
    src = np.asarray(img, np.float32)
    lum = src.mean(axis=2, keepdims=True)
    lumb = np.asarray(Image.fromarray(lum[..., 0].astype(np.uint8)).filter(ImageFilter.GaussianBlur(60)), np.float32)[..., None]
    light = np.clip(0.55 + lumb / 90.0, 0.55, 1.15)        # lambaya yakın üst kısım daha aydınlık
    tex = np.clip(0.8 + (lum - lumb) / 60.0, 0.6, 1.2)     # panonun kendi dokusu yazıya geçer
    rgb = np.zeros_like(src)
    alpha = np.zeros(src.shape[:2] + (1,), np.float32)
    for m_img, col in ((mask_son, RED), (mask_tan, CREAM)):
        m = np.asarray(m_img.filter(ImageFilter.GaussianBlur(1.1)), np.float32)[..., None] / 255.0
        m = m * g[..., None] * 0.9
        rgb += col[None, None, :] * light * tex * m
        alpha += m
    alpha = np.clip(alpha, 0, 1)
    rgb = rgb / np.maximum(alpha, 1e-3)
    lay = np.concatenate([np.clip(rgb, 0, 255), alpha * 255], axis=2).astype(np.uint8)
    return Image.fromarray(lay, "RGBA")


def stamp(img, max_h=None, cy=None):
    out = img.convert("RGBA")
    out.alpha_composite(title_layer(img, max_h, cy))
    return out.convert("RGB")


INK = np.array([214, 204, 182], np.float32)       # eski, kemik beyazı damga mürekkebi


def stamp_layer(img, cy=None, max_w=0.86, angle=-4.0, seed=5):
    """Lastik damga: çift çerçeve içinde 'SON TANIK', hafif eğik, mürekkebi yer yer tutmamış. Panonun ışığını ve dokusunu
    alır. Dönüş: (RGBA katman, merkez) — kaynak görselle aynı boyutta."""
    W, H = img.size
    bx, by = BOARD[0], (cy if cy is not None else BOARD[1])
    size = 250
    while True:
        f = ImageFont.truetype(FB, size)
        tr = size * 0.07
        tw = sum(f.getlength(c) for c in "SON TANIK") + tr * 8
        bw, bh = tw + size * 0.55, size * 1.18
        if bw <= BOARD_W * max_w or size < 80:
            break
        size -= 6
    S = int(max(bw, bh) * 1.3)
    m = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(m)
    x0, y0 = (S - bw) / 2, (S - bh) / 2
    lw = max(6, int(size * 0.045))
    d.rectangle([x0, y0, x0 + bw, y0 + bh], outline=255, width=lw)                       # dış çerçeve
    g_ = lw * 2.2
    d.rectangle([x0 + g_, y0 + g_, x0 + bw - g_, y0 + bh - g_], outline=255, width=max(3, lw // 2))   # iç ince çerçeve
    x = (S - tw) / 2
    for c in "SON TANIK":
        d.text((x, S / 2 + size * 0.03), c, font=f, fill=255, anchor="lm")
        x += f.getlength(c) + tr
    m = m.rotate(angle, resample=Image.BICUBIC)
    # mürekkep: kenarlar hafif dağınık, iç kısımda tutmayan noktalar ve bir yanı daha soluk (eşit bastırılmamış)
    rng = np.random.default_rng(seed)
    a = np.asarray(m.filter(ImageFilter.GaussianBlur(1.3)), np.float32) / 255
    def noise(step, blur):
        n = rng.random((S // step + 1, S // step + 1)).astype(np.float32)
        return np.asarray(Image.fromarray((n * 255).astype(np.uint8)).resize((S, S), Image.BICUBIC)
                          .filter(ImageFilter.GaussianBlur(blur)), np.float32) / 255
    speck = np.clip((noise(2, 0.6) - 0.70) * 5, 0, 1)
    blot = np.clip((noise(30, 14) - 0.55) * 2.5, 0, 1)
    side = np.linspace(1.0, 0.72, S, dtype=np.float32)[None, :]          # sağ taraf daha az bastırılmış
    edge = np.clip((a - 0.25) * 1.8 + (noise(4, 1) - 0.5) * 0.5, 0, 1)
    alpha = edge * (1 - 0.9 * speck) * (1 - 0.45 * blot) * side * 0.95
    # panonun ışığı ve dokusu
    left, top = int(bx - S / 2), int(by - S / 2)
    reg = np.asarray(img.crop((left, top, left + S, top + S)), np.float32)
    lum = reg.mean(axis=2, keepdims=True)
    lumb = np.asarray(Image.fromarray(lum[..., 0].astype(np.uint8)).filter(ImageFilter.GaussianBlur(50)), np.float32)[..., None]
    light = np.clip(0.6 + lumb / 95.0, 0.6, 1.12)
    tex = np.clip(0.85 + (lum - lumb) / 70.0, 0.7, 1.15)
    col = INK[None, None, :] * light * tex
    lay = np.concatenate([np.clip(col, 0, 255), (alpha * 255)[..., None]], axis=2).astype(np.uint8)
    L = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    L.alpha_composite(Image.fromarray(lay, "RGBA"), (left, top))
    return L


def stamped(img, cy=None, max_w=0.86):
    out = img.convert("RGBA")
    out.alpha_composite(stamp_layer(img, cy, max_w))
    return out.convert("RGB")


SON_COL = np.array([172, 46, 40], np.float32)      # sönük kırmızı
TAN_COL = np.array([222, 214, 198], np.float32)    # sönük beyaz

FONTLAR = {        # ad: (dosya, değişken kalınlık ya da None, harf aralığı oranı)
    "1": ("Anton-Regular.ttf", None, 0.04),
    "2": ("AbrilFatface-Regular.ttf", None, 0.03),
    "3": ("Montserrat.ttf", [900], 0.02),
    "4": ("PlayfairDisplay.ttf", [900], 0.02),
    "5": ("BlackOpsOne-Regular.ttf", None, 0.03),
    "6": ("Oswald.ttf", [700], 0.05),
}


def ink_title_layer(img, font_key="1", cy=None, max_w=0.82, seed=5):
    """Panoya basılmış iki renkli 'SON TANIK': çerçevesiz, düz, tam ortada; mürekkep dokusu ve panonun ışığı."""
    fn, var, trr = FONTLAR[font_key]
    path = os.path.join(HERE, "fonts", fn)
    W, H = img.size
    bx, by = BOARD[0], (cy if cy is not None else BOARD[1])
    size = 300
    while True:
        f = ImageFont.truetype(path, size)
        if var:
            try:
                f.set_variation_by_axes(var)
            except Exception:
                pass
        tr = size * trr
        tw = sum(f.getlength(c) for c in "SON TANIK") + tr * 8
        if tw <= BOARD_W * max_w or size < 60:
            break
        size -= 6
    S_w, S_h = int(tw * 1.2), int(size * 2)
    ms, mt = Image.new("L", (S_w, S_h), 0), Image.new("L", (S_w, S_h), 0)
    x = (S_w - tw) / 2
    for i, c in enumerate("SON TANIK"):
        ImageDraw.Draw(ms if i < 3 else mt).text((x, S_h / 2), c, font=f, fill=255, anchor="lm")
        x += f.getlength(c) + tr
    rng = np.random.default_rng(seed)
    def noise(step, blur):
        n = rng.random((S_h // step + 1, S_w // step + 1)).astype(np.float32)
        return np.asarray(Image.fromarray((n * 255).astype(np.uint8)).resize((S_w, S_h), Image.BICUBIC)
                          .filter(ImageFilter.GaussianBlur(blur)), np.float32) / 255
    speck = np.clip((noise(2, 0.6) - 0.74) * 5, 0, 1)
    blot = np.clip((noise(30, 14) - 0.58) * 2.5, 0, 1)
    left, top = int(bx - S_w / 2), int(by - S_h / 2)
    reg = np.asarray(img.crop((left, top, left + S_w, top + S_h)), np.float32)
    lum = reg.mean(axis=2, keepdims=True)
    lumb = np.asarray(Image.fromarray(lum[..., 0].astype(np.uint8)).filter(ImageFilter.GaussianBlur(50)), np.float32)[..., None]
    light = np.clip(0.62 + lumb / 95.0, 0.62, 1.1)
    tex = np.clip(0.86 + (lum - lumb) / 70.0, 0.72, 1.12)
    rgb = np.zeros((S_h, S_w, 3), np.float32)
    alpha = np.zeros((S_h, S_w), np.float32)
    for m, col in ((ms, SON_COL), (mt, TAN_COL)):
        a = np.asarray(m.filter(ImageFilter.GaussianBlur(1.0)), np.float32) / 255
        a = a * (1 - 0.85 * speck) * (1 - 0.35 * blot) * 0.95
        rgb += col[None, None, :] * a[..., None]
        alpha += a
    alpha = np.clip(alpha, 0, 1)
    rgb = np.where(alpha[..., None] > 0, rgb / np.maximum(alpha[..., None], 1e-3), 0) * light * tex
    lay = np.concatenate([np.clip(rgb, 0, 255), (alpha * 255)[..., None]], axis=2).astype(np.uint8)
    L = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    L.alpha_composite(Image.fromarray(lay, "RGBA"), (left, top))
    return L
