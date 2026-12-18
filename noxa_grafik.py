"""NOXA görsel dili (Furkan, 2 Aralık: "Türkçe kanalın kopyası olmasın, premium olsun").

MOB&COG'un soruşturma duvarı estetiği (kâğıt, kırmızı ip, çıkartma kartlar, Bebas Neue) yerine NOXA'nın kendi dili:
  * Renk: neredeyse siyah (#0C0C0E), kırık beyaz, gri ve TEK vurgu rengi kırmızı (#C8161E): kanal logosuyla aynı.
  * Yazı: Montserrat (başlık), NoxaMono (dosya etiketi, tarih, koordinat, rol). Her grafiğin sol üstünde kırmızı kare +
    mono "kicker" etiketi (NETWORK, ROUTE, EXHIBIT...) ve ince bir çizgi: istihbarat dosyası / veri terminali havası.
  * Hareket: keskin, kısa, hızlanıp yavaşlayan girişler; çizgiler çizilerek belirir; yazılar daktilo gibi akar.
  * Kişiler: siyah-beyaz, daire içinde portre ve ince halka (ağ grafiği); tanıtımda adı kişinin ARKASINDA dev harflerle
    (dergi kapağı düzeni).
Bütün fonksiyonlar grafik.py'deki karşılıklarıyla aynı imzayı taşır; grafik.py Noxa'da buraya yönlenir."""
import math
import os
import random
import subprocess

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
except ImportError:
    Image = ImageDraw = ImageFilter = ImageFont = ImageOps = None

HERE = os.path.dirname(os.path.abspath(__file__))
FD = os.path.join(HERE, "fonts")
FPS = 30
BG = (12, 12, 14)
WHITE = (242, 242, 244)
GREY = (150, 150, 158)
DIM = (66, 66, 74)
RED = (200, 22, 30)
_FC = {}


def F(sz, w="Bold"):
    key = ("m", w, int(sz))
    if key not in _FC:
        _FC[key] = ImageFont.truetype(os.path.join(FD, f"Montserrat-{w}.ttf"), max(6, int(sz)))
    return _FC[key]


def M(sz, bold=False):
    key = ("mono", bold, int(sz))
    if key not in _FC:
        _FC[key] = ImageFont.truetype(os.path.join(FD, "NoxaMono-Bold.ttf" if bold else "NoxaMono.ttf"), max(6, int(sz)))
    return _FC[key]


def ease(p):
    p = min(1.0, max(0.0, p))
    return 1 - (1 - p) ** 3


def ease_io(p):
    p = min(1.0, max(0.0, p))
    return 3 * p * p - 2 * p * p * p


def A(c, a):
    return tuple(c[:3]) + (int(max(0, min(255, a))),)


def pipe(W, H, out):
    return subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", out],
                            stdin=subprocess.PIPE)


def fade(img, t, dur, fin=0.3, fout=0.4):
    a = min(1.0, t / fin) * min(1.0, max(0.0, (dur - t) / fout))
    if a < 1:
        img.putalpha(img.split()[3].point(lambda x, a=a: int(x * a)))
    return img


def spaced(d, xy, text, font, fill, track=0.0, anchor="la"):
    """Harf aralıklı yazı (tracking). anchor: la (sol), ra (sağ), ma (orta)."""
    x, y = xy
    ws = [font.getlength(c) for c in text]
    tw = sum(ws) + track * max(0, len(text) - 1)
    if anchor[0] == "r":
        x -= tw
    elif anchor[0] == "m":
        x -= tw / 2
    for c, w in zip(text, ws):
        d.text((x, y), c, font=font, fill=fill)
        x += w + track
    return tw


def typed(text, t, t0, cps=38):
    n = int(max(0.0, t - t0) * cps)
    return text[:n]


_BGC = {}


def panel(W, H, alpha=236, grid=True):
    """Tam ekran koyu zemin: hafif nokta ızgarası + kenar karartma (önbellekli)."""
    key = (W, H, alpha, grid)
    if key in _BGC:
        return _BGC[key].copy()
    k = W / 1920
    im = Image.new("RGBA", (W, H), A(BG, alpha))
    d = ImageDraw.Draw(im)
    if grid:
        step = int(48 * k)
        for y in range(step // 2, H, step):
            for x in range(step // 2, W, step):
                d.point((x, y), fill=A(DIM, 120))
    v = Image.new("L", (W, H), 0)
    ImageDraw.Draw(v).ellipse([-W * 0.2, -H * 0.3, W * 1.2, H * 1.3], fill=255)
    v = v.filter(ImageFilter.GaussianBlur(W / 9)).point(lambda x: 255 - x)
    dark = Image.new("RGBA", (W, H), (4, 4, 5, 0))
    dark.putalpha(v.point(lambda x: int(x * 0.55)))
    im.alpha_composite(dark)
    _BGC[key] = im
    return im.copy()


def corners(d, box, k, a=255, L=28, w=2):
    x0, y0, x1, y1 = box
    L, w = L * k, max(1, int(w * k))
    for (x, y, sx, sy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        d.line([x, y, x + sx * L, y], fill=A(WHITE, a * 0.55), width=w)
        d.line([x, y, x, y + sy * L], fill=A(WHITE, a * 0.55), width=w)


def header(d, W, k, kicker, title, t, a=255):
    """Sol üst: kırmızı kare + mono etiket, altında başlık; altında soldan sağa çizilen ince çizgi."""
    x, y = 110 * k, 92 * k
    p = ease(t / 0.45)
    sq = 16 * k
    d.rectangle([x, y + 4 * k, x + sq, y + 4 * k + sq], fill=A(RED, a))
    spaced(d, (x + sq + 16 * k, y), kicker.upper(), M(22 * k, True), A(GREY, a * p), track=5 * k)
    if title:
        tt = title.upper()
        f = F(54 * k, "ExtraBold")
        while f.getlength(tt) > W - 240 * k and f.size > 26:
            f = F(f.size - 2, "ExtraBold")
        d.text((x, y + 40 * k), tt, font=f, fill=A(WHITE, a * ease((t - 0.1) / 0.4)))
    ly = y + (120 if title else 44) * k
    d.line([x, ly, x + (W - 2 * x) * ease((t - 0.15) / 0.8), ly], fill=A(DIM, a), width=max(1, int(2 * k)))
    return ly


def footer(d, W, H, k, text, a=255):
    """Sağ alt köşe: NOXA ■ + mono dosya etiketi (ince, dikkat çekmeyen)."""
    spaced(d, (W - 110 * k, H - 70 * k), text.upper(), M(18 * k), A(DIM, a), track=3 * k, anchor="ra")


def wrap(text, font, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and font.getlength(cur + " " + w) > maxw:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines


def fmt(n):
    return f"{int(round(n)):,}"


# ------------------------------------------------------------------ SAYAÇ
def render_counter(value, unit, W, H, out, dur=3.6):
    """Ortada keskin, hızla yükselen rakam; üstünde mono etiket, altında kırmızı birim; arkada yatay koyu bant."""
    k = W / 1920
    start = value * 0.82
    band = Image.new("L", (W, H), 0)
    ImageDraw.Draw(band).rectangle([0, H * 0.27, W, H * 0.63], fill=200)
    band = band.filter(ImageFilter.GaussianBlur(60 * k))
    base = Image.new("RGBA", (W, H), A(BG, 0))
    base.putalpha(band)
    pp = pipe(W, H, out)
    cy = H * 0.43
    for fr in range(int(dur * FPS)):
        t = fr / FPS
        p = ease(t / 1.2)
        val = start + (value - start) * p
        img = base.copy()
        d = ImageDraw.Draw(img)
        txt = fmt(val)
        f = F(176 * k, "ExtraBold")
        tw = f.getlength(txt)
        ya = (1 - ease(t / 0.35)) * 26 * k
        d.text((W / 2, cy + ya), txt, font=f, fill=A(WHITE, 255 * ease(t / 0.25)), anchor="mm")
        kick = "FIGURE" if not unit else ("AMOUNT" if any(c in unit for c in ("DOLLAR", "EURO", "POUND", "REAIS", "PESO", "LIRA", "YEN", "YUAN", "RUBLE", "RUPEE")) else "COUNT")
        spaced(d, (W / 2, cy - 132 * k), "■  " + kick, M(22 * k, True), A(GREY, 255 * ease((t - 0.05) / 0.3)), track=6 * k, anchor="ma")
        lw = tw * 0.5 * ease((t - 0.15) / 0.7)
        d.rectangle([W / 2 - lw, cy + 98 * k, W / 2 + lw, cy + 103 * k], fill=A(RED, 255))
        if unit:
            spaced(d, (W / 2, cy + 122 * k), unit.upper(), M(34 * k, True), A(RED, 255 * ease((t - 0.3) / 0.4)), track=9 * k, anchor="ma")
        pp.stdin.write(fade(img, t, dur, 0.2, 0.35).tobytes())
    pp.stdin.close()
    pp.wait()
    return out


# ------------------------------------------------------------------ DAMGA (tarih · yer)
def render_stamp(text, W, H, out, dur=4.0):
    """Sol üstte konum künyesi: kırmızı kare, YER (Montserrat), altında tarih ve koordinat (mono, daktilo)."""
    k = W / 1920
    parts = [p.strip() for p in text.split("·")] if "·" in text else [text]
    place, date = (parts[0], parts[1]) if len(parts) > 1 else ("", parts[0])
    coord = ""
    if place:
        try:
            import harita
            ll = harita.locate(place.title())
            if ll:
                la, lo = ll
                coord = f"{abs(la):.2f}°{'N' if la >= 0 else 'S'}   {abs(lo):.2f}°{'E' if lo >= 0 else 'W'}"
        except Exception:
            coord = ""
    pp = pipe(W, H, out)
    x, y = 110 * k, 96 * k
    sh = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sh).rectangle([0, 0, W * 0.5, H * 0.36], fill=170)
    sh = sh.filter(ImageFilter.GaussianBlur(90 * k))
    base = Image.new("RGBA", (W, H), A(BG, 0))
    base.putalpha(sh)
    for fr in range(int(dur * FPS)):
        t = fr / FPS
        img = base.copy()
        d = ImageDraw.Draw(img)
        hh = (150 if place else 70) * k * ease(t / 0.35)
        d.rectangle([x, y, x + 4 * k, y + hh], fill=A(RED, 255))
        xx = x + 26 * k
        if place:
            fp = F(58 * k, "ExtraBold")
            vis = typed(place.upper(), t, 0.1, 30)
            d.text((xx, y - 6 * k), vis, font=fp, fill=A(WHITE, 255))
            spaced(d, (xx, y + 72 * k), typed(date.upper(), t, 0.45, 34), M(26 * k, True), A(GREY, 255), track=3 * k)
            if coord:
                spaced(d, (xx, y + 110 * k), typed(coord, t, 0.8, 40), M(22 * k), A(RED, 230), track=2 * k)
        else:
            spaced(d, (xx, y + 4 * k), typed(date.upper(), t, 0.1, 30), M(40 * k, True), A(WHITE, 255), track=4 * k)
        pp.stdin.write(fade(img, t, dur, 0.15, 0.45).tobytes())
    pp.stdin.close()
    pp.wait()
    return out


# ------------------------------------------------------------------ AKIŞ (ŞEMA)
def _split(s):
    a, _, b = s.partition(":")
    return a.strip(), b.strip()


def render_flow(title, items, appear, dur, W, H, out):
    """Numaralı adımlar: keskin köşeli ince çerçeveli kutular, aralarında çizilerek uzayan çizgi ve akan kırmızı nokta."""
    k = W / 1920
    n = len(items)
    appear = (list(appear) + [appear[-1] if appear else 0.8] * n)[:n]
    rows = 1 if n <= 4 else 2
    per = math.ceil(n / rows)
    gx = 70 * k
    bw = min(380 * k, (W - 220 * k - gx * (per - 1)) / per)
    bh = 170 * k
    top = H * 0.40 if rows == 1 else H * 0.30
    pos = []
    for i in range(n):
        r, c = divmod(i, per)
        if r == 1:
            c = per - 1 - c                                  # yılan düzeni: ikinci satır sağdan sola
        cnt = per
        x0 = (W - (cnt * bw + (cnt - 1) * gx)) / 2 + c * (bw + gx)
        y0 = top + r * (bh + 120 * k)
        pos.append((x0, y0))
    pp = pipe(W, H, out)
    for fr in range(int(dur * FPS)):
        t = fr / FPS
        img = panel(W, H)
        d = ImageDraw.Draw(img)
        header(d, W, k, "PROCESS", title, t)
        for i in range(1, n):
            p = ease((t - appear[i] + 0.35) / 0.45)
            if p <= 0:
                continue
            (xa, ya), (xb, yb) = pos[i - 1], pos[i]
            if abs(ya - yb) < 1:
                if xb > xa:
                    a0, a1 = (xa + bw, ya + bh / 2), (xb, yb + bh / 2)
                else:
                    a0, a1 = (xa, ya + bh / 2), (xb + bw, yb + bh / 2)
            else:
                a0, a1 = (xa + bw / 2, ya + bh), (xb + bw / 2, yb)
            xe, ye = a0[0] + (a1[0] - a0[0]) * p, a0[1] + (a1[1] - a0[1]) * p
            d.line([a0, (xe, ye)], fill=A(GREY, 220), width=max(1, int(2 * k)))
            if p > 0.95:
                ang = math.atan2(a1[1] - a0[1], a1[0] - a0[0])
                L = 14 * k
                d.line([(xe - L * math.cos(ang - 0.6), ye - L * math.sin(ang - 0.6)), (xe, ye),
                        (xe - L * math.cos(ang + 0.6), ye - L * math.sin(ang + 0.6))], fill=A(GREY, 240), width=max(1, int(2 * k)))
        # akan nokta: son adımdan sonra baştan sona dolaşır
        if n > 1 and t > appear[-1] + 0.5:
            u = ((t - appear[-1] - 0.5) / 0.9) % (n - 1)
            j, fr_ = int(u), u - int(u)
            (xa, ya), (xb, yb) = pos[j], pos[j + 1]
            cx = xa + bw / 2 + (xb - xa) * ease_io(fr_)
            cy = ya + bh / 2 + (yb - ya) * ease_io(fr_)
            r = 7 * k
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=A(RED, 255))
        for i, (x0, y0) in enumerate(pos):
            p = ease((t - appear[i]) / 0.4)
            if p <= 0:
                continue
            hot = i == n - 1
            a = 255 * p
            yo = (1 - p) * 18 * k
            d.rectangle([x0, y0 + yo, x0 + bw, y0 + bh + yo], fill=A((18, 18, 22), 235 * p),
                        outline=A(RED if hot else WHITE, a * (1 if hot else 0.8)), width=max(1, int(2 * k)))
            spaced(d, (x0 + 20 * k, y0 + 18 * k + yo), f"{i + 1:02d}", M(22 * k, True), A(RED, a), track=2 * k)
            lab, sub = _split(items[i])
            f = F(36 * k, "Bold")
            lines = wrap(lab.upper(), f, bw - 40 * k)
            while len(lines) > 2 and f.size > 18:
                f = F(f.size - 2, "Bold")
                lines = wrap(lab.upper(), f, bw - 40 * k)
            yy = y0 + 58 * k + yo
            for ln in lines[:2]:
                d.text((x0 + 20 * k, yy), ln, font=f, fill=A(WHITE, a))
                yy += f.size * 1.12
            if sub:
                fs = M(20 * k)
                for ln in wrap(sub, fs, bw - 40 * k)[:2]:
                    d.text((x0 + 20 * k, yy + 6 * k), ln, font=fs, fill=A(GREY, a))
                    yy += fs.size * 1.3
        footer(d, W, H, k, f"NOXA  ·  {n} STEPS")
        pp.stdin.write(fade(img, t, dur).tobytes())
    pp.stdin.close()
    pp.wait()
    return out


# ------------------------------------------------------------------ AĞ (BAĞ PANOSU)
def _portrait(photo, sz, seed=0):
    """Siyah-beyaz, daire içinde portre; fotoğraf yoksa mono baş harfli boş daire."""
    m = Image.new("L", (sz, sz), 0)
    ImageDraw.Draw(m).ellipse([0, 0, sz - 1, sz - 1], fill=255)
    if photo:
        try:
            im = Image.open(photo).convert("RGB")
            w, h = im.size
            s = min(w, h)
            im = im.crop(((w - s) // 2, max(0, (h - s) // 5), (w - s) // 2 + s, max(0, (h - s) // 5) + s)).resize((sz, sz), Image.LANCZOS)
            im = ImageOps.autocontrast(im.convert("L"), cutoff=1).convert("RGBA")
            im.putalpha(m)
            return im
        except Exception:
            pass
    im = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse([0, 0, sz - 1, sz - 1], fill=A((24, 24, 28), 255))
    return im


def render_board(title, items, appear, dur, W, H, out, photos=None):
    """Ağ grafiği: ilk kişi merkezde (çekirdek), diğerleri çevresinde; portreler halkası çizilerek belirir, bağlantılar
    ince çizgiyle uzar, ilişki etiketi çizginin ortasında mono yazıyla durur."""
    import grafik as _g
    photos = photos or {}
    k = W / 1920
    people, links = _g.parse_board(items)
    n = len(people)
    if n < 2:
        raise ValueError("panoda en az 2 kişi olmalı")
    appear = (list(appear) + [appear[-1] if appear else 1.0] * n)[:n]
    cx, cy = W / 2, H * 0.56
    if n <= 3:
        step = W * 0.26
        pos = [(cx + (i - (n - 1) / 2) * step, cy) for i in range(n)]
        sz = int(190 * k)
    else:
        sz = int((150 if n <= 6 else 118) * k)
        R = H * (0.27 if n <= 6 else 0.30)
        pos = [(cx, cy)] + [(cx + R * 1.75 * math.cos(-math.pi / 2 + 2 * math.pi * j / (n - 1)),
                             cy + R * math.sin(-math.pi / 2 + 2 * math.pi * j / (n - 1))) for j in range(n - 1)]
    names = [p for p, _ in people]
    idx = {nm.lower(): i for i, nm in enumerate(names)}
    ports = [_portrait(photos.get(nm), sz if i else int(sz * 1.15), i) for i, (nm, _) in enumerate(people)]
    edges = []
    for a, b, lab in links:
        ia, ib = idx.get(a.lower()), idx.get(b.lower())
        if ia is not None and ib is not None:
            edges.append((ia, ib, lab))
    if not edges and n > 3:                                  # bağ yazılmadıysa merkez herkese bağlı
        edges = [(0, j, "") for j in range(1, n)]
    pp = pipe(W, H, out)
    for fr in range(int(dur * FPS)):
        t = fr / FPS
        img = panel(W, H)
        d = ImageDraw.Draw(img)
        header(d, W, k, "NETWORK", title, t)
        for ia, ib, lab in edges:
            t0 = max(appear[ia], appear[ib])
            p = ease((t - t0) / 0.5)
            if p <= 0:
                continue
            (xa, ya), (xb, yb) = pos[ia], pos[ib]
            ra = (ports[ia].width / 2 + 10 * k)
            rb = (ports[ib].width / 2 + 10 * k)
            L = math.hypot(xb - xa, yb - ya) or 1
            ux, uy = (xb - xa) / L, (yb - ya) / L
            s0 = (xa + ux * ra, ya + uy * ra)
            s1 = (xb - ux * rb, yb - uy * rb)
            e = (s0[0] + (s1[0] - s0[0]) * p, s0[1] + (s1[1] - s0[1]) * p)
            d.line([s0, e], fill=A(RED if ia == 0 else GREY, 230), width=max(1, int(2 * k)))
            if lab and p > 0.9:
                mx, my = (s0[0] + s1[0]) / 2, (s0[1] + s1[1]) / 2
                if abs(s1[0] - s0[0]) < 40 * k:                # dikey bağ: etiket çizginin sağına
                    mx += (M(18 * k, True).getlength(lab.upper()) + 18 * k) / 2 + 12 * k
                fl = M(18 * k, True)
                tw = fl.getlength(lab.upper()) + 18 * k
                d.rectangle([mx - tw / 2, my - 15 * k, mx + tw / 2, my + 15 * k], fill=A(BG, 245), outline=A(DIM, 255))
                d.text((mx, my), lab.upper(), font=fl, fill=A(WHITE, 255 * ease((t - t0 - 0.4) / 0.3)), anchor="mm")
        for i, ((x, y), (nm, role)) in enumerate(zip(pos, people)):
            p = ease((t - appear[i]) / 0.45)
            if p <= 0:
                continue
            pr = ports[i]
            r = pr.width / 2
            sc = 0.9 + 0.1 * p
            im = pr.resize((max(2, int(pr.width * sc)), max(2, int(pr.height * sc))), Image.LANCZOS)
            im.putalpha(im.split()[3].point(lambda v, p=p: int(v * p)))
            img.alpha_composite(im, (int(x - im.width / 2), int(y - im.height / 2)))
            rr = r + 8 * k
            d.arc([x - rr, y - rr, x + rr, y + rr], -90, -90 + 360 * ease((t - appear[i]) / 0.7),
                  fill=A(RED if i == 0 else WHITE, 255), width=max(2, int(3 * k)))
            fn = F((30 if i == 0 else 24) * k, "Bold")
            fr_ = M(19 * k)
            rl = wrap(role.upper(), fr_, 300 * k)[:2] if role else []
            above = i > 0 and y < cy - 20 * k                # merkezin üstündeki düğümde yazı çemberin ÜSTÜNE
            if above:
                yb = y - rr - 14 * k
                for li, ln in enumerate(reversed(rl)):
                    d.text((x, yb - li * 24 * k), ln, font=fr_, fill=A(GREY, 255 * p), anchor="md")
                d.text((x, yb - len(rl) * 24 * k - 6 * k), nm.upper(), font=fn, fill=A(WHITE, 255 * p), anchor="md")
            else:
                d.text((x, y + rr + 14 * k), nm.upper(), font=fn, fill=A(WHITE, 255 * p), anchor="ma")
                for li, ln in enumerate(rl):
                    d.text((x, y + rr + 14 * k + fn.size * 1.25 + li * 24 * k), ln, font=fr_, fill=A(RED if i == 0 else GREY, 255 * p), anchor="ma")
        footer(d, W, H, k, f"NOXA  ·  {n} NODES")
        pp.stdin.write(fade(img, t, dur).tobytes())
    pp.stdin.close()
    pp.wait()
    return out


# ------------------------------------------------------------------ BELGE (EXHIBIT)
def render_document(title, lines, appear, dur, W, H, out):
    """Delil kartı: koyu ekranda ince çerçeveli 'EXHIBIT' paneli; satırlar daktilo gibi yazılır, '*' ile başlayan
    önemli satırın arkasından kırmızı vurgu bandı geçer. Kamera çok yavaş yaklaşır."""
    k = W / 1920
    rows = [(ln[1:].strip(), True) if ln.strip().startswith("*") else (ln.strip(), False) for ln in lines if ln.strip()]
    n = len(rows)
    appear = (list(appear) + [appear[-1] if appear else 0.8] * n)[:n]
    pw, x0 = W * 0.64, W * 0.18
    f = F(38 * k, "Medium")
    fh = F(40 * k, "Bold")
    wrapped = [wrap(tx, fh if hot else f, pw - 120 * k) for tx, hot in rows]
    lh = 56 * k
    ph = 150 * k + sum(len(w) for w in wrapped) * lh + (n - 1) * 22 * k
    y0 = max(H * 0.26, (H - ph) / 2 + 40 * k)
    exhibit = f"EXHIBIT {random.Random(title).randint(3, 47):02d}"
    pp = pipe(W, H, out)
    for fr in range(int(dur * FPS)):
        t = fr / FPS
        img = panel(W, H)
        d = ImageDraw.Draw(img)
        p = ease(t / 0.5)
        box = (x0, y0, x0 + pw, y0 + ph)
        d.rectangle(box, fill=A((17, 17, 20), 240 * p), outline=A(DIM, 255 * p), width=max(1, int(2 * k)))
        corners(d, (box[0] - 14 * k, box[1] - 14 * k, box[2] + 14 * k, box[3] + 14 * k), k, 255 * p)
        d.rectangle([x0, y0, x0 + pw, y0 + 64 * k], fill=A((24, 24, 28), 255 * p))
        d.rectangle([x0 + 28 * k, y0 + 24 * k, x0 + 44 * k, y0 + 40 * k], fill=A(RED, 255 * p))
        spaced(d, (x0 + 62 * k, y0 + 20 * k), exhibit, M(22 * k, True), A(WHITE, 255 * p), track=5 * k)
        tt = title.upper()
        ft = M(20 * k)
        while ft.getlength(tt) > pw * 0.55 and ft.size > 10:
            ft = M(ft.size - 1)
        d.text((x0 + pw - 28 * k, y0 + 22 * k), tt, font=ft, fill=A(GREY, 255 * p), anchor="ra")
        yy = y0 + 104 * k
        for i, ((tx, hot), wl) in enumerate(zip(rows, wrapped)):
            if t < appear[i] - 0.2:
                break
            full = " ".join(wl)
            shown = typed(full, t, appear[i] - 0.2, 55)
            used = 0
            for ln in wl:
                part = shown[used:used + len(ln)]
                used += len(ln) + 1
                if hot:
                    hp = ease((t - appear[i] - 0.1) / 0.6)
                    wv = (fh.getlength(ln)) * hp
                    d.rectangle([x0 + 52 * k, yy - 4 * k, x0 + 64 * k + wv, yy + 48 * k], fill=A(RED, 210))
                d.text((x0 + 58 * k, yy), part, font=fh if hot else f, fill=A(WHITE if hot else (210, 210, 216), 255))
                yy += lh
            yy += 22 * k
        footer(d, W, H, k, "NOXA  ·  SOURCE DOCUMENT")
        pp.stdin.write(fade(img, t, dur).tobytes())
    pp.stdin.close()
    pp.wait()
    return out


# ------------------------------------------------------------------ ZAMAN ÇİZELGESİ
def render_timeline(title, items, appear, dur, W, H, out):
    """Yatay ince çizgi; yıllar sırayla belirir, kırmızı oynatma imleci son olaya doğru ilerler."""
    k = W / 1920
    ev = []
    for it in items:
        y, _, e = it.partition(":")
        ev.append((y.strip(), e.strip()))
    n = len(ev)
    appear = (list(appear) + [appear[-1] if appear else 0.8] * n)[:n]
    x0, x1 = 170 * k, W - 170 * k
    ly = H * 0.55
    xs = [x0 + (x1 - x0) * (i + 0.5) / n for i in range(n)]
    pp = pipe(W, H, out)
    for fr in range(int(dur * FPS)):
        t = fr / FPS
        img = panel(W, H)
        d = ImageDraw.Draw(img)
        header(d, W, k, "TIMELINE", title, t)
        d.line([x0, ly, x0 + (x1 - x0) * ease(t / 0.8), ly], fill=A(DIM, 255), width=max(1, int(2 * k)))
        cur = -1
        for i in range(n):
            if t >= appear[i]:
                cur = i
        if cur >= 0:
            prev = xs[cur - 1] if cur > 0 else x0
            hx = prev + (xs[cur] - prev) * ease((t - appear[cur]) / 0.5)
            d.line([x0, ly, hx, ly], fill=A(RED, 255), width=max(2, int(4 * k)))
        for i, ((yr, e), x) in enumerate(zip(ev, xs)):
            p = ease((t - appear[i]) / 0.45)
            if p <= 0:
                d.line([x, ly - 8 * k, x, ly + 8 * k], fill=A(DIM, 255), width=max(1, int(2 * k)))
                continue
            now = i == cur
            r = (10 if now else 7) * k
            d.ellipse([x - r, ly - r, x + r, ly + r], fill=A(RED if now else WHITE, 255 * p))
            up = i % 2 == 0
            fy = F((64 if now else 52) * k, "ExtraBold")
            yt = ly - 60 * k if up else ly + 34 * k
            d.text((x, yt + (1 - p) * 14 * k * (1 if up else -1)), yr, font=fy,
                   fill=A(WHITE if now else (205, 205, 212), 255 * p), anchor="mb" if up else "ma")
            fe = M(19 * k)
            lines = wrap(e.upper(), fe, (x1 - x0) / n - 20 * k)[:3]
            for li, ln in enumerate(lines):
                yy = (ly - 60 * k - fy.size - 14 * k - (len(lines) - li) * 26 * k) if up else (ly + 34 * k + fy.size + 16 * k + li * 26 * k)
                d.text((x, yy), ln, font=fe, fill=A(RED if now else GREY, 255 * ease((t - appear[i] - 0.2) / 0.4)), anchor="ma")
        footer(d, W, H, k, "NOXA  ·  CHRONOLOGY")
        pp.stdin.write(fade(img, t, dur).tobytes())
    pp.stdin.close()
    pp.wait()
    return out


# ------------------------------------------------------------------ ALINTI
def render_quote(who, lines, appear, dur, W, H, out):
    """Sol hizalı büyük alıntı: kırmızı tırnak, kelime kelime beliren beyaz metin, altında mono kaynak satırı."""
    k = W / 1920
    q = " ".join(lines).strip().strip('"“”')
    f = F(62 * k, "Bold")
    maxw = W * 0.68
    ls = wrap(q, f, maxw)
    while len(ls) > 5 and f.size > 30:
        f = F(f.size - 4, "Bold")
        ls = wrap(q, f, maxw)
    words_total = len(q.split())
    rate = max(3.0, words_total / max(1.5, dur - 1.6))
    x0 = W * 0.16
    th = len(ls) * f.size * 1.22
    y0 = (H - th) / 2 - 10 * k
    t0 = appear[0] if appear else 0.3
    pp = pipe(W, H, out)
    for fr in range(int(dur * FPS)):
        t = fr / FPS
        img = panel(W, H, 228)
        d = ImageDraw.Draw(img)
        p = ease(t / 0.4)
        d.text((x0 - 20 * k, y0 - 140 * k), "“", font=F(240 * k, "ExtraBold"), fill=A(RED, 255 * p))
        shown = int(max(0.0, t - t0) * rate)
        cnt = 0
        yy = y0
        for ln in ls:
            x = x0
            for w in ln.split():
                a = 255 if cnt < shown else (90 if cnt < shown + 1 else 38)
                d.text((x, yy), w, font=f, fill=A(WHITE, a * p))
                x += f.getlength(w + " ")
                cnt += 1
            yy += f.size * 1.22
        d.line([x0, yy + 24 * k, x0 + 60 * k * ease((t - 0.3) / 0.4), yy + 24 * k], fill=A(RED, 255), width=max(2, int(3 * k)))
        spaced(d, (x0 + 80 * k, yy + 12 * k), who.upper(), M(24 * k, True), A(GREY, 255 * ease((t - 0.4) / 0.4)), track=4 * k)
        footer(d, W, H, k, "NOXA  ·  ON THE RECORD")
        pp.stdin.write(fade(img, t, dur).tobytes())
    pp.stdin.close()
    pp.wait()
    return out


# ------------------------------------------------------------------ KİŞİ TANITIMI
def render_person(photo, cut, name, role, dur, W, H, out):
    """Dergi kapağı düzeni: koyu zeminde soyadı dev, soluk harflerle arkada; önde siyah-beyaz kişi (arka planı
    silinmiş) yavaşça yaklaşır; solda ad (beyaz) ve rol (kırmızı mono). Kesik yoksa daire portre."""
    k = W / 1920
    nm = name.strip()
    last = nm.split()[-1].upper() if nm.split() else nm.upper()
    subj = None
    if cut and os.path.exists(cut):
        try:
            subj = Image.open(cut).convert("RGBA")
            g = ImageOps.autocontrast(subj.convert("L"), cutoff=1)
            subj = Image.merge("RGBA", (g, g, g, subj.split()[3]))
            s = H * 0.86 / subj.height
            subj = subj.resize((int(subj.width * s), int(subj.height * s)), Image.LANCZOS)
        except Exception:
            subj = None
    port = None if subj is not None else _portrait(photo, int(420 * k))
    bgname = F(300 * k, "ExtraBold")
    while bgname.getlength(last) > W * 0.95 and bgname.size > 60:
        bgname = F(bgname.size - 10, "ExtraBold")
    pp = pipe(W, H, out)
    for fr in range(int(dur * FPS)):
        t = fr / FPS
        img = panel(W, H, 250)
        d = ImageDraw.Draw(img)
        z = 1.0 + 0.05 * ease_io(t / dur)
        # arkadaki dev soyadı: soldan sağa yavaşça kayar
        dx = -30 * k * ease_io(t / dur)
        d.text((W * 0.62 + dx, H * 0.48), last, font=bgname, fill=A((34, 34, 40), 255 * ease(t / 0.5)), anchor="mm")
        if subj is not None:
            sw, sh = int(subj.width * z), int(subj.height * z)
            im = subj.resize((sw, sh), Image.BILINEAR)
            im.putalpha(im.split()[3].point(lambda v, a=ease(t / 0.4): int(v * a)))
            img.alpha_composite(im, (int(W * 0.66 - sw / 2), int(H - sh + 20 * k)))
        else:
            r = port.width / 2 * z
            im = port.resize((int(2 * r), int(2 * r)), Image.BILINEAR)
            im.putalpha(im.split()[3].point(lambda v, a=ease(t / 0.4): int(v * a)))
            cx, cy = W * 0.66, H * 0.5
            img.alpha_composite(im, (int(cx - r), int(cy - r)))
            rr = r + 12 * k
            d.arc([cx - rr, cy - rr, cx + rr, cy + rr], -90, -90 + 360 * ease(t / 0.9), fill=A(RED, 255), width=max(2, int(3 * k)))
        x = 130 * k
        p = ease((t - 0.2) / 0.45)
        d.rectangle([x, H * 0.62, x + 18 * k, H * 0.62 + 18 * k], fill=A(RED, 255 * p))
        spaced(d, (x + 34 * k, H * 0.62 - 4 * k), "SUBJECT", M(22 * k, True), A(GREY, 255 * p), track=6 * k)
        fn = F(74 * k, "ExtraBold")
        lines = wrap(nm.upper(), fn, W * 0.42)
        yy = H * 0.62 + 40 * k
        for ln in lines[:2]:
            d.text((x, yy + (1 - p) * 20 * k), ln, font=fn, fill=A(WHITE, 255 * p))
            yy += fn.size * 1.05
        if role:
            fr_ = M(26 * k, True)
            for ln in wrap(role.upper(), fr_, W * 0.40)[:2]:
                spaced(d, (x, yy + 14 * k), typed(ln, t, 0.55, 45), fr_, A(RED, 255), track=2 * k)
                yy += 36 * k
        pp.stdin.write(fade(img, t, dur, 0.25, 0.4).tobytes())
    pp.stdin.close()
    pp.wait()
    return out


# ------------------------------------------------------------------ BÖLÜM KARTI
def render_chapter(num, title, W, H, out, dur=2.6):
    """Bölüm geçişi: siyah ekranda kırmızı mono 'CHAPTER 02', altında başlık; ince çizgi açılır, kapanır."""
    k = W / 1920
    pp = pipe(W, H, out)
    for fr in range(int(dur * FPS)):
        t = fr / FPS
        img = Image.new("RGBA", (W, H), A(BG, 255))
        d = ImageDraw.Draw(img)
        p = ease((t - 0.1) / 0.5)
        spaced(d, (W / 2, H * 0.40), f"CHAPTER {num:02d}", M(28 * k, True), A(RED, 255 * p), track=10 * k, anchor="ma")
        f = F(86 * k, "ExtraBold")
        tt = title.upper()
        while f.getlength(tt) > W * 0.8 and f.size > 30:
            f = F(f.size - 4, "ExtraBold")
        d.text((W / 2, H * 0.47 + (1 - ease((t - 0.25) / 0.5)) * 24 * k), tt, font=f,
               fill=A(WHITE, 255 * ease((t - 0.25) / 0.5)), anchor="ma")
        lw = 120 * k * ease((t - 0.4) / 0.6)
        d.line([W / 2 - lw, H * 0.61, W / 2 + lw, H * 0.61], fill=A(DIM, 255), width=max(1, int(2 * k)))
        pp.stdin.write(fade(img, t, dur, 0.2, 0.45).tobytes())
    pp.stdin.close()
    pp.wait()
    return out


# ------------------------------------------------------------------ YER / NESNE KARTI
def render_thing_sticker(photo, label, dur, W, H, out, side="right", seed=0):
    """Anlatılan yer/kurum/nesnenin gerçek fotoğrafı: vizörlü (köşe işaretli) ince çerçeveli kart yandan kayarak gelir;
    üstünde kırmızı kare + ad, altında mono referans satırı. Eğim, polaroid ve ok yok (MOB&COG'dan farklı)."""
    from PIL import ImageEnhance
    k = W / 1920
    im = Image.open(photo).convert("RGB")
    tw_, th_ = int(600 * k), int(380 * k)
    r = max(tw_ / im.width, th_ / im.height)
    im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
    im = im.crop(((im.width - tw_) // 2, (im.height - th_) // 2, (im.width - tw_) // 2 + tw_, (im.height - th_) // 2 + th_))
    im = ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(0.55)).enhance(1.12).convert("RGBA")
    lab = label.upper()[:30]
    sgn = 1 if side == "right" else -1
    ref = f"REF {random.Random(label).randint(100, 999)}  ·  {'VISUAL RECORD'}"
    pp = pipe(W, H, out)
    for fr in range(int(dur * FPS)):
        t = fr / FPS
        e_in = ease(t / 0.4)
        e_out = ease((t - (dur - 0.4)) / 0.4) if t > dur - 0.4 else 0.0
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        home = W - tw_ - int(120 * k) if sgn > 0 else int(120 * k)
        x = int(home + sgn * (1 - e_in + e_out) * 90 * k)
        y = int(H * 0.5 - th_ / 2 - 30 * k)
        a = 255 * e_in * (1 - e_out)
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rectangle([x - 40 * k, y - 90 * k, x + tw_ + 40 * k, y + th_ + 70 * k], fill=(6, 6, 8, int(a * 0.55)))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(40 * k)))
        ph = im.copy()
        ph.putalpha(int(a))
        img.alpha_composite(ph, (x, y))
        d = ImageDraw.Draw(img)
        d.rectangle([x, y, x + tw_, y + th_], outline=A(WHITE, a * 0.9), width=max(1, int(2 * k)))
        corners(d, (x - 16 * k, y - 16 * k, x + tw_ + 16 * k, y + th_ + 16 * k), k, a)
        d.rectangle([x, y - 58 * k, x + 18 * k, y - 40 * k], fill=A(RED, a))
        d.text((x + 32 * k, y - 66 * k), typed(lab, t, 0.3, 36), font=F(34 * k, "ExtraBold"), fill=A(WHITE, a))
        spaced(d, (x, y + th_ + 26 * k), ref, M(18 * k), A(GREY, a), track=3 * k)
        pp.stdin.write(img.tobytes())
    pp.stdin.close()
    pp.wait()
    return out


# ------------------------------------------------------------------ KİŞİ (tekrar anıldığında): alt köşe künyesi
def render_person_sticker(photo, cut, name, dur, W, H, out):
    """Kişi yeniden anıldığında sol altta küçük künye: daire portre + kırmızı halka + ad (dikkati dağıtmadan)."""
    k = W / 1920
    sz = int(150 * k)
    port = _portrait(photo, sz)
    pp = pipe(W, H, out)
    for fr in range(int(dur * FPS)):
        t = fr / FPS
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        p = ease(t / 0.35) * (1 - ease((t - (dur - 0.35)) / 0.35))
        x, y = 110 * k, 110 * k
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rectangle([0, 0, W * 0.45, y + sz + 90 * k], fill=(6, 6, 8, int(150 * p)))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(50 * k)))
        pr = port.copy()
        pr.putalpha(pr.split()[3].point(lambda v, p=p: int(v * p)))
        img.alpha_composite(pr, (int(x), int(y)))
        d = ImageDraw.Draw(img)
        cx, cy, rr = x + sz / 2, y + sz / 2, sz / 2 + 7 * k
        d.arc([cx - rr, cy - rr, cx + rr, cy + rr], -90, -90 + 360 * ease(t / 0.6), fill=A(RED, 255 * p), width=max(2, int(3 * k)))
        d.text((x + sz + 30 * k, cy - 34 * k), name.upper(), font=F(40 * k, "ExtraBold"), fill=A(WHITE, 255 * p))
        spaced(d, (x + sz + 30 * k, cy + 18 * k), "■ ON FILE", M(20 * k, True), A(RED, 255 * p), track=4 * k)
        pp.stdin.write(img.tobytes())
    pp.stdin.close()
    pp.wait()
    return out
