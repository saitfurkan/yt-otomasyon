"""Hareketli grafikler: anlatımda önemli bir rakam ya da tarih-yer geçtiği anda ekrana gelen kısa animasyonlar.
- SAYAÇ: "40 milyon dolar" söylenirken 34.000.000'dan 40.000.000'a hızla yükselen büyük rakam + birim.
- DAMGA: "19 Şubat 2013, New York" söylenirken sol altta daktilo gibi yazılan dosya damgası.
Kareler Pillow ile şeffaf (alfa kanallı) kısa videolar olarak çizilir ve ana videonun üstüne bindirilir."""
import math
import os
import re
import subprocess

try:
    from PIL import Image, ImageEnhance, ImageDraw, ImageFilter, ImageFont
except ImportError:
    Image = ImageEnhance = ImageDraw = ImageFilter = ImageFont = None

HERE = os.path.dirname(os.path.abspath(__file__))
import sys as _sys
_sys.path.insert(0, HERE)
import kanal
EN = kanal.LANG == "en"
FB = os.path.join(HERE, "fonts", "BebasNeue-Regular.ttf")
FPS = 30
RED = (214, 52, 44)
CREAM = (244, 238, 226)
AYLAR = ["ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık"]
CARPAN = {"bin": 10 ** 3, "milyon": 10 ** 6, "milyar": 10 ** 9}
PARA = {"dolar": "DOLAR", "dolarlık": "DOLAR", "euro": "EURO", "euroluk": "EURO", "lira": "LİRA", "liralık": "LİRA",
        "tl": "TL", "sterlin": "STERLİN", "dirhem": "DİRHEM", "riyal": "RİYAL", "ruble": "RUBLE"}
ADET = ("kasa", "işlem", "ülke", "kişi", "hesap", "kart", "atm", "çekim", "kurban", "mağdur", "şube", "araç", "ton", "kilo",
        "tane", "ev", "şirket", "banka", "dosya", "sanık", "şüpheli", "yıl", "gün", "saat", "dakika", "kez")


def _low(w):
    if EN:
        return w.lower().strip(".,;:!?…\"'()")
    return w.lower().replace("I", "ı").replace("İ", "i").strip(".,;:!?…\"'()")


def _up(s):
    if EN:
        return s.upper()
    return s.replace("i", "İ").replace("ı", "I").upper()


def _num(tok):
    """'40' -> 40, '2,4' -> 2.4, '36.000' -> 36000, '7.491' -> 7491. Ek almışsa ('2013'te') kökü alır."""
    m = re.match(r"^(\d{1,3}(?:\.\d{3})+|\d+(?:,\d+)?)", tok)
    if not m:
        return None
    s = m.group(1)
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        return float(s.replace(".", ""))
    return float(s.replace(",", "."))


def _tr(n):
    """Türkçe binlik ayırıcı: 40000000 -> 40.000.000 (İngilizcede 40,000,000)"""
    if EN:
        return f"{int(round(n)):,}"
    return f"{int(round(n)):,}".replace(",", ".")


def detect(words, times, min_gap=9.0, max_counters=12, max_stamps=6):
    """Altyazı kelimelerinden (rakamlı) olayları bulur: [(tür, başlangıç_sn, veri)]."""
    ev = []
    n = len(words)
    if EN:
        import dil
        ev = dil.detect(words, times)
        words = []                                      # Türkçe tarama atlanır, seyreltme aynen uygulanır
    for i, w in enumerate(words):
        v = _num(w)
        if v is None:
            continue
        nxt = [_low(x) for x in words[i + 1:i + 4]]
        # tarih: [gün] Ay yıl  -> damga
        if 1000 <= v <= 2100 and re.fullmatch(r"\d{4}\W*", w.strip(".,;:")) and i > 0 and _low(words[i - 1]) in AYLAR:
            day = words[i - 2] if i > 1 and re.fullmatch(r"\d{1,2}", words[i - 2]) else ""
            label = " ".join(x for x in (day, _up(words[i - 1].strip(".,()")), re.match(r"\d{4}", w).group(0)) if x)
            place = []
            if w.endswith(","):
                for x in words[i + 1:i + 4]:
                    if x[:1].isupper():
                        place.append(x.strip(".,;:"))
                        if x.endswith((".", ",", ";")):
                            break
                    else:
                        break
            t0 = times[i - 2][0] if day else times[i - 1][0]
            txt = (_up(" ".join(place)) + "  ·  " if place else "") + label
            ev.append(("damga", t0, {"text": txt}))
            continue
        if nxt and nxt[0] in AYLAR:
            continue                                     # "19 Şubat" -> damga tarafı halleder
        mult, unit, j = 1, "", 0
        if nxt and nxt[0] in CARPAN:
            mult = CARPAN[nxt[0]]
            j = 1
        pk = next((k for k in sorted(PARA, key=len, reverse=True) if len(nxt) > j and nxt[j].startswith(k)), None)
        if pk:
            unit = PARA[pk]
        elif len(nxt) > j:
            kok = next((a for a in ADET if nxt[j].startswith(a)), "")
            unit = _up(kok)
        value = v * mult
        if 1900 <= v <= 2100 and mult == 1 and unit not in PARA.values():
            continue                                     # büyük ihtimalle yıl
        if unit in ("YIL", "GÜN", "SAAT", "DAKİKA", "KEZ"):
            continue
        # sadece büyük ve anlamlı rakamlar: para (1000+), milyon/milyar ya da birimli 1000+ adet
        para = unit in PARA.values()
        if not ((para and value >= 1000) or mult >= 10 ** 6 or (unit and value >= 1000)):
            continue
        ev.append(("sayac", times[i][0], {"value": value, "unit": unit, "decimals": 0}))
    # seyrelt: aynı türden olaylar arasında en az min_gap, toplam sınır
    out, last = [], {"sayac": -1e9, "damga": -1e9}
    cnt = {"sayac": 0, "damga": 0}
    lim = {"sayac": max_counters, "damga": max_stamps}
    seen = set()
    for kind, t, d in sorted(ev, key=lambda e: e[1]):
        key = (kind, d.get("value"), d.get("unit"), d.get("text"))
        if key in seen:
            continue                                     # aynı rakam/tarih ikinci kez gösterilmez
        seen.add(key)
        if t - last[kind] < min_gap or cnt[kind] >= lim[kind]:
            continue
        if any(abs(t - o[1]) < 3.0 for o in out):        # iki grafik üst üste binmesin
            continue
        out.append((kind, t, d))
        last[kind] = t
        cnt[kind] += 1
    return out


def _ease(p):
    return 1 - (1 - min(1.0, max(0.0, p))) ** 3


def _shadowed(W, H, draw_fn, blur):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(lay))
    sh = lay.split()[3].filter(ImageFilter.GaussianBlur(blur)).point(lambda a: int(a * 0.85))
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.paste((0, 0, 0, 255), (0, 0), sh)
    out.alpha_composite(lay)
    return out


_HALO = {}


def _halo(W, H, k):
    """Rakamın arkasına yumuşak koyu bir ışık lekesi: hareketli/karışık görüntünün üstünde de okunur kalsın."""
    if (W, H) not in _HALO:
        m = Image.new("L", (W, H), 0)
        ImageDraw.Draw(m).ellipse([W * 0.27, H * 0.40 - 170 * k, W * 0.73, H * 0.40 + 230 * k], fill=150)
        m = m.filter(ImageFilter.GaussianBlur(90 * k))
        h = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        h.putalpha(m)
        _HALO[(W, H)] = h
    return _HALO[(W, H)]


def render_counter(value, unit, W, H, out, dur=3.6):
    """Ortada büyük, hızla yükselen rakam (değerin %85'inden başlar), altında kırmızı birim; yumuşak giriş/çıkış."""
    k = W / 1920
    start = value * 0.85
    big = ImageFont.truetype(FB, int(190 * k))
    small = ImageFont.truetype(FB, int(70 * k))
    frames = int(dur * FPS)
    pipe = subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", out],
                            stdin=subprocess.PIPE)
    for f in range(frames):
        t = f / FPS
        p = _ease(t / 1.1)
        val = start + (value - start) * p
        a = min(1.0, t / 0.25) * min(1.0, (dur - t) / 0.35)
        sc = 1.0 + 0.06 * (1 - _ease(t / 0.35))
        txt = _tr(val)

        def draw(d, txt=txt, sc=sc):
            fb = ImageFont.truetype(FB, int(190 * k * sc))
            cy = H * 0.40
            d.text((W / 2, cy), txt, font=fb, fill=CREAM + (255,), anchor="mm")
            if unit:
                d.text((W / 2, cy + 145 * k * sc), unit, font=small, fill=RED + (255,), anchor="mm")
            wline = 0.5 * fb.getlength(txt) * min(1.0, t / 0.6)
            d.rectangle([W / 2 - wline, cy + 82 * k, W / 2 + wline, cy + 88 * k], fill=RED + (255,))
        img = _shadowed(W, H, draw, 18 * k)
        img = Image.alpha_composite(_halo(W, H, k), img)
        if a < 1:
            img.putalpha(img.split()[3].point(lambda x, a=a: int(x * a)))
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


def render_stamp(text, W, H, out, dur=4.0):
    """Dosya damgası (140journos tarzı): sağda, siyah zemine yakın, büyük harfli kısa bilgi bloğu. Harfler önce rastgele
    karakterler olarak akar, soldan sağa doğru doğru harfe 'çözülür'; yanında ince kırmızı çizgi."""
    import random
    k = W / 1920
    parts = [p.strip() for p in text.split("·")] if "·" in text else [text]
    lines = [_up(p) for p in parts if p]
    fonts = [ImageFont.truetype(FB, int((70 if i == 0 else 54) * k)) for i in range(len(lines))]
    rnd = random.Random(len(text))
    pool = "ABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZ0123456789#/"
    frames = int(dur * FPS)
    pipe = _pipe(W, H, out)
    xr = W - 110 * k
    y0 = H * 0.34
    for f in range(frames):
        t = f / FPS
        a = min(1.0, t / 0.2) * min(1.0, (dur - t) / 0.45)
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))

        def draw(d, t=t):
            y = y0
            for li, (ln, fo) in enumerate(zip(lines, fonts)):
                start = 0.15 + li * 0.25
                done = int(len(ln) * min(1.0, max(0.0, (t - start) / 0.75)))
                vis = ""
                for ci, ch in enumerate(ln):
                    if ci < done or ch == " ":
                        vis += ch
                    elif t >= start + ci * 0.012:
                        vis += rnd.choice(pool)
                d.text((xr, y), vis, font=fo, fill=(CREAM if li == 0 else (210, 205, 196)) + (255,), anchor="ra")
                y += fo.size * 1.12
            hgt = (y - y0) * min(1.0, t / 0.3)
            d.rectangle([xr + 26 * k, y0 + 6 * k, xr + 33 * k, max(y0 + 6 * k, y0 + hgt)], fill=RED + (255,))
        img = _shadowed(W, H, draw, 14 * k)
        if a < 1:
            img.putalpha(img.split()[3].point(lambda x, a=a: int(x * a)))
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


def build(events, W, H, workdir):
    """Olayları çizer; dönüş: [(dosya, başlangıç_sn)]"""
    os.makedirs(workdir, exist_ok=True)
    res = []
    for n, (kind, t, d) in enumerate(events):
        p = os.path.join(workdir, f"g{n}.mov")
        try:
            if kind == "sayac":
                render_counter(d["value"], d["unit"], W, H, p)
            else:
                render_stamp(d["text"], W, H, p)
            res.append((p, max(0.0, t - 0.15)))
        except Exception as e:
            print("grafik çizilemedi:", e)
    return res


def overlay_args(clips):
    """ffmpeg girdileri ve filtre: 0:v üstüne sırayla bindirme. Dönüş: (ek_girdiler, filtre_parçası, çıkış_etiketi)."""
    ins, fc, last = [], [], "[0:v]"
    for i, (p, t) in enumerate(clips, start=1):
        ins += ["-itsoffset", f"{t:.3f}", "-i", p]
        lab = f"[g{i}]"
        fc.append(f"{last}[{i + 1}:v]overlay=0:0:eof_action=pass{lab}")
        last = lab
    return ins, fc, last


# ------------------------------------------------------------------ şema: akış ve piramit
FS = os.path.join(HERE, "fonts", "Oswald.ttf")


def _split_label(s):
    s = s.strip()
    for sep in (":", ","):
        if sep in s:
            a, b = s.split(sep, 1)
            return a.strip(), b.strip()
    return s, ""


def _panel(W, H, k, a):
    """Arka planı karartan yarı saydam cam panel: alttaki gerçek yer/arşiv görüntüsü canlı kalır, üstteki şema net okunur."""
    m = Image.new("L", (W, H), int(172 * a))
    return Image.merge("RGBA", (Image.new("L", (W, H), 8), Image.new("L", (W, H), 10), Image.new("L", (W, H), 14), m))


def _box(d, cx, cy, bw, bh, label, sub, k, p, hot):
    """Düğüm kutusu; p: 0..1 görünme oranı (ölçek+saydamlık)."""
    if p <= 0:
        return
    s = 0.85 + 0.15 * _ease(p)
    a = int(255 * min(1.0, p * 1.6))
    w, h = bw * s, bh * s
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    d.rounded_rectangle([x0, y0, x1, y1], radius=14 * k, fill=(20, 20, 24, int(a * 0.92)),
                        outline=(RED if hot else CREAM) + (a,), width=max(2, int(4 * k)))
    f1 = ImageFont.truetype(FB, int(54 * k * s))
    f2 = ImageFont.truetype(FS, int(28 * k * s))
    t = _up(label)
    while f1.getlength(t) > w - 30 * k and f1.size > 20:
        f1 = ImageFont.truetype(FB, f1.size - 2)
    if sub:
        d.text((cx, cy - 14 * k * s), t, font=f1, fill=CREAM + (a,), anchor="mm")
        d.text((cx, cy + 30 * k * s), sub, font=f2, fill=(RED[0], RED[1] + 40, RED[2] + 30, a), anchor="mm")
    else:
        d.text((cx, cy), t, font=f1, fill=CREAM + (a,), anchor="mm")


def _arrow(d, p0, p1, prog, k, a=255):
    if prog <= 0:
        return
    x0, y0 = p0
    x1, y1 = p1
    xe, ye = x0 + (x1 - x0) * prog, y0 + (y1 - y0) * prog
    d.line([x0, y0, xe, ye], fill=RED + (a,), width=max(3, int(6 * k)))
    if prog > 0.15:
        ang = math.atan2(ye - y0, xe - x0)
        L = 22 * k
        pts = [(xe, ye), (xe - L * math.cos(ang - 0.45), ye - L * math.sin(ang - 0.45)),
               (xe - L * math.cos(ang + 0.45), ye - L * math.sin(ang + 0.45))]
        d.polygon(pts, fill=RED + (a,))


def _edge(c0, c1, bw, bh):
    """İki kutu merkezi arasındaki oku kutu kenarlarından başlatıp bitirir."""
    (x0, y0), (x1, y1) = c0, c1
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy) or 1
    ux, uy = dx / L, dy / L
    tx = (bw / 2 + 12) / abs(ux) if abs(ux) > 1e-6 else 1e9
    ty = (bh / 2 + 12) / abs(uy) if abs(uy) > 1e-6 else 1e9
    m = min(tx, ty)
    return (x0 + ux * m, y0 + uy * m), (x1 - ux * m, y1 - uy * m)


def _pipe(W, H, out):
    return subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", out],
                            stdin=subprocess.PIPE)


def render_flow(title, items, appear, dur, W, H, out):
    """Akış şeması: düğümler sırayla belirir, aralarındaki oklar çizilir, sonra bir 'para' noktası yol boyunca akar.
    items: ["Oyuncu", "Kiralık hesap: öğrenci", ...]; appear: her düğümün görünme saniyesi (klibe göre)."""
    k = W / 1920
    n = len(items)
    rows = 1 if n <= 4 else 2
    per = math.ceil(n / rows)
    top, bot = H * (0.22 if title else 0.16), H * 0.72
    bh = 120 * k
    gap = 110 * k
    bw = min(420 * k, (W - 200 * k - gap * (per - 1)) / per)
    cs = []
    for i in range(n):
        r, c = divmod(i, per)
        if r == 1:
            c = per - 1 - c                      # yılan düzeni: alt satır sağdan sola
        cnt = per
        x = W / 2 + (c - (cnt - 1) / 2) * (bw + gap)
        y = (top + bot) / 2 if rows == 1 else (top + (bot - top) * (0.22 if r == 0 else 0.78))
        cs.append((x, y))
    labels = [_split_label(s) for s in items]
    ft = ImageFont.truetype(FB, int(60 * k))
    pipe = _pipe(W, H, out)
    for f in range(int(dur * FPS)):
        t = f / FPS
        a = min(1.0, t / 0.4) * min(1.0, (dur - t) / 0.5)
        img = _panel(W, H, k, a)
        d = ImageDraw.Draw(img)
        if title:
            d.text((W / 2, H * 0.11), _up(title), font=ft, fill=CREAM + (int(255 * a),), anchor="mm")
            d.rectangle([W / 2 - 60 * k, H * 0.11 + 40 * k, W / 2 + 60 * k, H * 0.11 + 45 * k], fill=RED + (int(255 * a),))
        for i in range(1, n):
            p0, p1 = _edge(cs[i - 1], cs[i], bw, bh)
            prog = (t - (appear[i] - 0.5)) / 0.5
            _arrow(d, p0, p1, min(1.0, prog), k, int(255 * a))
        last = max([i for i in range(n) if t >= appear[i]] or [-1])
        for i in range(n):
            _box(d, cs[i][0], cs[i][1], bw, bh, labels[i][0], labels[i][1], k, (t - appear[i]) / 0.35 * a, i == last)
        # para akışı: son düğüm de belirdikten sonra yol boyunca kayan kırmızı nokta
        if n > 1 and t > appear[-1] + 0.4:
            segs = [_edge(cs[i - 1], cs[i], bw, bh) for i in range(1, n)]
            u = ((t - appear[-1] - 0.4) / 0.9) % len(segs)
            j, fr = int(u), u - int(u)
            (x0, y0), (x1, y1) = segs[j]
            x, y = x0 + (x1 - x0) * fr, y0 + (y1 - y0) * fr
            r = 11 * k
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 210, 120, int(255 * a)))
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


def render_vs(title, left_items, right_items, appear_l, appear_r, dur, W, H, out):
    """Karşılaştırma şeması: iki panel yan yana (sol kırmızı/iddia, sağ krem/gerçek), ortada 'VS' rozeti;
    her satır kendi appear anında belirir. left_items[0]/right_items[0] o tarafın başlığıdır, gerisi madde
    satırları. 16 Aralık (Furkan: "hazır şablon kullanma, yeni bir şeyler çıkar"): mevcut akış/zaman/belge
    şablonlarına ek, iddia-vs-gerçek, önce-vs-sonra gibi iki-taraflı karşılaştırmalar için yeni şablon türü."""
    k = W / 1920
    top = H * (0.22 if title else 0.14)
    cx_l, cx_r = W * 0.27, W * 0.73
    pw = W * 0.40
    ft = ImageFont.truetype(FB, int(60 * k))
    fh = ImageFont.truetype(FB, int(50 * k))
    fb_ = ImageFont.truetype(FS, int(34 * k))
    row_h = 68 * k
    pipe = _pipe(W, H, out)
    for f in range(int(dur * FPS)):
        t = f / FPS
        a = min(1.0, t / 0.4) * min(1.0, (dur - t) / 0.5)
        img = _panel(W, H, k, a)
        d = ImageDraw.Draw(img)
        if title:
            d.text((W / 2, H * 0.08), _up(title), font=ft, fill=CREAM + (int(255 * a),), anchor="mm")
        d.line([W / 2, top - 10 * k, W / 2, H * 0.88], fill=(90, 90, 96, int(160 * a)), width=max(2, int(3 * k)))
        rr = 56 * k
        d.ellipse([W / 2 - rr, H * 0.5 - rr, W / 2 + rr, H * 0.5 + rr], fill=(20, 20, 24, int(235 * a)),
                  outline=RED + (int(255 * a),), width=max(3, int(5 * k)))
        d.text((W / 2, H * 0.5), "VS", font=fh, fill=RED + (int(255 * a),), anchor="mm")
        for side, cx, its, app, col in ((0, cx_l, left_items, appear_l, RED), (1, cx_r, right_items, appear_r, (190, 190, 182))):
            if not its:
                continue
            head, body = its[0], its[1:]
            hp = min(1.0, max(0.0, (t - app[0]) / 0.4)) if app else 1.0
            ha = int(255 * hp * a)
            d.text((cx, top), _up(head), font=fh, fill=col + (ha,), anchor="mm")
            d.rectangle([cx - 70 * k, top + 34 * k, cx + 70 * k, top + 39 * k], fill=col + (ha,))
            y0 = top + 80 * k
            for j, lab in enumerate(body):
                ai = min(j + 1, len(app) - 1) if app else 0
                p = min(1.0, max(0.0, (t - app[ai]) / 0.35)) if app else 1.0
                if p <= 0:
                    continue
                yy = y0 + j * row_h
                xo = (1 - _ease(p)) * (-40 * k if side == 0 else 40 * k)
                aa = int(255 * p * a)
                xx = cx - pw / 2 + xo if side == 0 else cx + pw / 2 + xo
                d.text((xx, yy), lab, font=fb_, fill=CREAM + (aa,), anchor=("l" if side == 0 else "r") + "m")
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


def render_pyramid(title, items, appear, dur, W, H, out):
    """Piramit: items yukarıdan aşağıya (tepe = en üst katman). Katmanlar konuşma sırasına göre belirir."""
    k = W / 1920
    n = len(items)
    top, bot = H * (0.20 if title else 0.13), H * 0.74
    lh = (bot - top) / n
    labels = [_split_label(s) for s in items]
    ft = ImageFont.truetype(FB, int(60 * k))
    pipe = _pipe(W, H, out)
    for f in range(int(dur * FPS)):
        t = f / FPS
        a = min(1.0, t / 0.4) * min(1.0, (dur - t) / 0.5)
        img = _panel(W, H, k, a)
        d = ImageDraw.Draw(img)
        if title:
            d.text((W / 2, H * 0.10), _up(title), font=ft, fill=CREAM + (int(255 * a),), anchor="mm")
        last = max([i for i in range(n) if t >= appear[i]] or [-1])
        for i in range(n):
            p = (t - appear[i]) / 0.45 * a
            if p <= 0:
                continue
            pe = _ease(min(1.0, p))
            y0, y1 = top + i * lh + 6 * k, top + (i + 1) * lh - 6 * k
            w0 = W * 0.10 + (W * 0.62) * (i / n)          # üst kenar genişliği
            w1 = W * 0.10 + (W * 0.62) * ((i + 1) / n)
            off = (1 - pe) * 40 * k
            aa = int(255 * min(1.0, p))
            hot = i == last
            poly = [(W / 2 - w0 / 2, y0 + off), (W / 2 + w0 / 2, y0 + off), (W / 2 + w1 / 2, y1 + off), (W / 2 - w1 / 2, y1 + off)]
            d.polygon(poly, fill=((120, 30, 26) if hot else (34, 34, 40)) + (int(aa * 0.95),), outline=CREAM + (aa,))
            f1 = ImageFont.truetype(FB, int(min(52 * k, lh * 0.42)))
            f2 = ImageFont.truetype(FS, int(min(26 * k, lh * 0.22)))
            cy = (y0 + y1) / 2 + off
            lab, sub = labels[i]
            if sub:
                d.text((W / 2, cy - lh * 0.12), _up(lab), font=f1, fill=CREAM + (aa,), anchor="mm")
                d.text((W / 2, cy + lh * 0.22), sub, font=f2, fill=(235, 200, 190, aa), anchor="mm")
            else:
                d.text((W / 2, cy), _up(lab), font=f1, fill=CREAM + (aa,), anchor="mm")
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


SEMA_RE = re.compile(
    r"\[\s*(ŞEMA|SEMA|PİRAMİT|PIRAMIT|HARİTA|HARITA|BELGE|ZAMAN|BAĞ|BAG|İFADE|IFADE|KARŞILAŞTIR|KARSILASTIR|VS)"
    r"\s*:\s*([^\]]+)\]", re.I)


def parse_tag(kind, body):
    """'Başlık | A > B > C' -> ('akis'|'piramit', başlık, [A, B, C])"""
    title, rest = (body.split("|", 1) if "|" in body else ("", body))
    ku = kind.upper()
    if ku.startswith("İ") or ku.startswith("IF"):        # ifade kartı: [İFADE: kim | "söz"]
        return "ifade", title.strip(), [x.strip() for x in rest.split("|") if x.strip()][:3]
    if ku.startswith("KAR") or ku == "VS":
        # karşılaştırma: [KARŞILAŞTIR: Başlık | İDDİA > madde1 > madde2 | GERÇEK > madde1 > madde2]
        parts = [x.strip() for x in rest.split("|") if x.strip()]
        l_items = [x.strip() for x in re.split(r"\s*>\s*", parts[0])] if parts else []
        r_items = [x.strip() for x in re.split(r"\s*>\s*", parts[1])] if len(parts) > 1 else []
        items = [f"L:{x}" for x in l_items if x][:9] + [f"R:{x}" for x in r_items if x][:9]
        return "vs", title.strip(), items
    if ku.startswith("BA"):                             # bağlantı panosu: kişiler ve "A - B: ilişki" satırları | ile ayrılır
        return "bag", title.strip(), [x.strip() for x in rest.split("|") if x.strip()][:14]
    if ku.startswith("B"):                              # belge satırları | ile ayrılır, * vurgulu satır
        return "belge", title.strip(), [x.strip() for x in rest.split("|") if x.strip()][:8]
    items = [x.strip() for x in re.split(r"\s*>\s*", rest) if x.strip()]
    kind = {"P": "piramit", "H": "harita", "Z": "zaman"}.get(ku[0], "akis")
    return kind, title.strip(), items[:8]


def _norm(w):
    if EN:
        return re.sub(r"[^a-z0-9]", "", w.lower())
    return re.sub(r"[^a-zçğıöşü0-9]", "", w.lower().replace("I", "ı").replace("İ", "i"))


def appear_times(items, words, times, t0, t1, kind):
    """Her düğümün adı konuşmada geçtiği an belirsin; bulunamazsa paragraf içine eşit yayılır, sıra korunur."""
    n = len(items)
    span = max(1.0, t1 - t0)
    even = [t0 + 0.6 + (span - 2.0) * i / max(1, n) for i in range(n)]
    if kind == "piramit":
        even = list(reversed(even))                     # varsayılan: tabandan tepeye
    found = []
    idx = [i for i, (s, e) in enumerate(times) if t0 - 0.2 <= s <= t1]
    for it in items:
        lab = _split_label(it.lstrip("*"))[0]
        keys = [_norm(x)[:5] for x in lab.split() if len(_norm(x)) >= 3][:3]
        hit = None
        for i in idx:
            nw = _norm(words[i])
            if keys and any(nw.startswith(kk) for kk in keys):
                hit = times[i][0]
                break
        found.append(hit)
    out = []
    for i in range(n):
        out.append(found[i] if found[i] is not None else even[i])
    # akışta sıra bozulmasın (oklar sırayla çizilir)
    if kind in ("akis", "harita", "zaman", "belge"):
        for i in range(1, n):
            out[i] = max(out[i], out[i - 1] + 0.7)
    return [min(max(t0 + 0.3, x), t1 - 1.0) for x in out]


# ------------------------------------------------------------------ belge (iddianame/rapor) ve zaman çizelgesi
FSERIF = os.path.join(HERE, "fonts", "Montserrat.ttf")
for _c in ("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf"):
    if os.path.exists(_c):
        FSERIF = _c
        break


def _paper(w, h, seed=3):
    import random
    rnd = random.Random(seed)
    img = Image.new("RGB", (w, h), (236, 231, 218))
    px = img.load()
    for _ in range(w * h // 60):
        x, y = rnd.randrange(w), rnd.randrange(h)
        v = rnd.randint(-14, 8)
        r, g, b = px[x, y]
        px[x, y] = (r + v, g + v, b + v)
    return img.filter(ImageFilter.GaussianBlur(0.6)).convert("RGBA")


FDOC = os.path.join(HERE, "fonts", "LiberationSerif-Regular.ttf")
FDOCB = os.path.join(HERE, "fonts", "LiberationSerif-Bold.ttf")
FDOCI = os.path.join(HERE, "fonts", "LiberationSerif-Italic.ttf")


def _desk(W, H, seed=5):
    """Karanlık masa: koyu, sıcak tonlu, hafif dokulu ve bulanık; kenarlar kararır."""
    import numpy as np
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((xx - W * 0.5) / (W * 0.62)) ** 2 + ((yy - H * 0.45) / (H * 0.7)) ** 2)
    light = np.clip(1.15 - r, 0, 1) ** 1.6
    n = rng.normal(0, 1, (H // 8 + 1, W // 8 + 1)).astype(np.float32)
    n = np.asarray(Image.fromarray(((n + 3) * 40).clip(0, 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)).astype(np.float32) / 255
    base = 10 + 34 * light + 6 * (n - 0.5)
    img = np.stack([base * 1.0, base * 0.82, base * 0.68], -1)
    return Image.fromarray(img.clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(6)).convert("RGBA")


def _sheet(pw, ph, k, seed=3):
    """Gerçek kâğıt: kirli beyaz, ince lif dokusu, ortadan katlanma izi, kenarlarda hafif sararma."""
    import numpy as np
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    fib = rng.normal(0, 1, (ph, pw)).astype(np.float32)
    fib = np.asarray(Image.fromarray(((fib + 3) * 40).clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))).astype(np.float32) / 255
    edge = np.minimum(np.minimum(xx, pw - xx), np.minimum(yy, ph - yy)) / (60 * k)
    yel = np.clip(1 - edge, 0, 1) ** 2
    fold = np.exp(-((yy - ph * 0.38) / (3.5 * k)) ** 2) * 0.06 - np.exp(-((yy - ph * 0.38 - 6 * k) / (14 * k)) ** 2) * 0.035
    v = 0.955 + 0.03 * (fib - 0.5) - fold
    r = (228 * v - 14 * yel)
    g = (222 * v - 22 * yel)
    b = (208 * v - 40 * yel)
    return Image.fromarray(np.stack([r, g, b], -1).clip(0, 255).astype(np.uint8)).convert("RGBA")


def render_document(title, lines, appear, dur, W, H, out):
    """Belge: karanlık masada, ışık altında duran gerçekçi bir sayfa. Kamera hafif açılı bakar ve yavaşça yaklaşır;
    satırlar sırayla belirir, '*' ile işaretli satır söylendiği anda fosforlu kalemle çizilir ve kamera o satıra
    odaklanır (alan derinliği: sayfanın gerisi hafif bulanık). Belgesellerdeki kanıt çekimi gibi.
    title: belgenin kaynağı (ör. 'Bakırköy Cumhuriyet Başsavcılığı iddianamesi'), lines: satırlar."""
    import cv2
    import numpy as np
    k = W / 1920
    S = 2                                         # kâğıt yüksek çözünürlükte çizilir, perspektifle küçülür
    pw = int(1250 * k * S)
    fh = ImageFont.truetype(FDOCB, int(40 * k * S))
    fs = ImageFont.truetype(FDOC, int(24 * k * S))
    fl = ImageFont.truetype(FDOC, int(37 * k * S))
    flb = ImageFont.truetype(FDOCB, int(37 * k * S))
    mx = int(110 * k * S)
    items = [(l.startswith("*"), l.lstrip("*").strip()) for l in lines]
    wrapped = []
    for hi, t in items:
        cur, rows = "", []
        f = flb if hi else fl
        for w in t.split():
            if f.getlength((cur + " " + w).strip()) > pw - 2 * mx and cur:
                rows.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip()
        rows.append(cur)
        wrapped.append((hi, rows))
    lh = int(58 * k * S)
    head = int(230 * k * S) if title else int(110 * k * S)
    ph = max(int(pw * 0.52), head + sum(len(r) * lh + int(22 * k * S) for _, r in wrapped) + int(160 * k * S))
    sheet = _sheet(pw, ph, k * S)
    # başlık bloğu: kaynak adı, ince çift çizgi, sağda küçük 'SAYFA' etiketi yok (uydurma numara yok)
    d0 = ImageDraw.Draw(sheet)
    y = int(95 * k * S)
    if title:
        d0.text((pw / 2, y), _up(title), font=fh, fill=(28, 26, 24, 255), anchor="mt")
        y += int(66 * k * S)
        d0.line([mx, y, pw - mx, y], fill=(40, 38, 36, 255), width=max(2, int(2 * k * S)))
        d0.line([mx, y + int(8 * k * S), pw - mx, y + int(8 * k * S)], fill=(40, 38, 36, 255), width=max(1, int(1 * k * S)))
        y += int(60 * k * S)
    pos = []                                      # her satırın kâğıttaki y'si
    for hi, rows in wrapped:
        ys = []
        for r in rows:
            ys.append(y)
            y += lh
        pos.append(ys)
        y += int(22 * k * S)
    # sabit katmanlar
    desk = _desk(W, H)
    # sayfanın ekrandaki yeri (perspektif: üst kenar biraz dar, sayfa hafif eğik)
    base_w = W * 0.56
    scale0 = base_w / pw
    hot = [i for i, (hi, _) in enumerate(wrapped) if hi]
    hot_i = hot[0] if hot else None
    t_hot = appear[hot_i] if (hot_i is not None and hot_i < len(appear)) else None
    pipe = _pipe(W, H, out)
    rng = np.random.default_rng(7)
    for f in range(int(dur * FPS)):
        t = f / FPS
        a = min(1.0, t / 0.4) * min(1.0, (dur - t) / 0.5)
        pg = sheet.copy()
        d = ImageDraw.Draw(pg, "RGBA")
        for i, (hi, rows) in enumerate(wrapped):
            ti = appear[i] if i < len(appear) else appear[-1]
            al = _ease((t - (ti - 0.35)) / 0.45)
            if al <= 0:
                continue
            for j, r in enumerate(rows):
                yy = pos[i][j]
                if hi:
                    hp = _ease((t - ti) / 0.8)
                    if hp > 0:                       # fosforlu kalem: düzensiz kenarlı, çarpım etkili sarı
                        f_ = flb
                        wl = f_.getlength(r) * hp
                        jit = [int(v) for v in rng.integers(-3, 4, 4) * k * S * 0.5]
                        d.polygon([(mx - 8 * k * S + jit[0], yy - 2 * k * S), (mx + wl + 6 * k * S, yy - 5 * k * S + jit[1]),
                                   (mx + wl + 4 * k * S, yy + 46 * k * S + jit[2]), (mx - 6 * k * S, yy + 48 * k * S + jit[3])],
                                  fill=(255, 222, 60, 150))
                d.text((mx, yy), r, font=flb if hi else fl, fill=(22, 21, 20, int(255 * al)) if hi else (48, 46, 44, int(235 * al)))
        # kamera: yavaş yaklaşma; işaretli satır gelince o satıra kayıp yaklaşır
        zp = t / dur
        focus_y = ph * 0.45
        zoom = 1.0 + 0.06 * zp
        if t_hot is not None:
            q = _ease((t - t_hot + 0.2) / 1.2)
            focus_y = ph * 0.45 + (pos[hot_i][0] - ph * 0.45) * q
            zoom += 0.38 * q
        sc = scale0 * zoom
        cx, cy = W / 2, H * 0.5
        tilt = (0.10 - 0.03 * zp) * pw * sc        # üst kenar daralması (perspektif)
        rot = math.radians(-2.0 + 1.0 * zp)
        enter = (1 - _ease(t / 0.7)) * 120 * k
        corners = np.float32([[0, 0], [pw, 0], [pw, ph], [0, ph]])
        hw, hh = pw * sc / 2, ph * sc / 2
        oy = (ph / 2 - focus_y) * sc
        dst = [(-hw + tilt, -hh), (hw - tilt, -hh), (hw, hh), (-hw, hh)]
        dst = np.float32([(cx + x * math.cos(rot) - (y + oy) * math.sin(rot),
                           cy + enter + x * math.sin(rot) + (y + oy) * math.cos(rot)) for x, y in dst])
        M = cv2.getPerspectiveTransform(corners, dst)
        pa = np.asarray(pg)
        warped = cv2.warpPerspective(pa, M, (W, H), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        wimg = Image.fromarray(warped, "RGBA")
        # gölge
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sh.putalpha(wimg.split()[3].filter(ImageFilter.GaussianBlur(26 * k)).point(lambda v: int(v * 0.8)))
        frame = desk.copy()
        frame.alpha_composite(sh, (int(14 * k), int(28 * k)))
        frame.alpha_composite(wimg)
        fa = np.asarray(frame).astype(np.float32)
        # ışık: üstten sıcak lamba, kenarlara doğru düşer; odak dışı alan hafif bulanık
        if f == 0:
            yy_, xx_ = np.mgrid[0:H, 0:W].astype(np.float32)
            lamp = np.clip(1.05 - 0.75 * np.sqrt(((xx_ - W * 0.5) / (W * 0.55)) ** 2 + ((yy_ - H * 0.42) / (H * 0.62)) ** 2), 0.3, 0.98)
            lamp = np.stack([lamp, lamp * 0.97, lamp * 0.9], -1)
            dof = np.clip(np.abs(yy_ - H * 0.5) / (H * 0.5), 0, 1)[..., None]
        rgb = fa[..., :3] * lamp
        blur = cv2.GaussianBlur(rgb, (0, 0), 3.2 * k)
        rgb = rgb * (1 - dof * 0.85) + blur * (dof * 0.85)
        rgb += rng.normal(0, 3.0, rgb.shape[:2])[..., None]
        out_a = np.full((H, W, 1), 255 * a, np.float32)
        img = np.concatenate([rgb.clip(0, 255), out_a], -1).astype(np.uint8)
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


def render_timeline(title, items, appear, dur, W, H, out):
    """Zaman çizelgesi: yatay çizgi soldan sağa uzar, her tarih söylendiği anda işaretlenir; altında kısa olay.
    items: ["2019: Site açılıyor", "2022: İlk operasyon", ...]"""
    k = W / 1920
    n = len(items)
    labs = [_split_label(s) for s in items]
    xL, xR, yL = 160 * k, W - 160 * k, H * 0.47
    xs = [xL + (xR - xL) * (i + 0.5) / n for i in range(n)]
    fd = ImageFont.truetype(FB, int(72 * k))
    fe = ImageFont.truetype(FS, int(30 * k))
    ft = ImageFont.truetype(FB, int(60 * k))
    pipe = _pipe(W, H, out)
    for f in range(int(dur * FPS)):
        t = f / FPS
        a = min(1.0, t / 0.4) * min(1.0, (dur - t) / 0.5)
        A = int(255 * a)
        img = _panel(W, H, k, a)
        d = ImageDraw.Draw(img)
        if title:
            d.text((W / 2, H * 0.14), _up(title), font=ft, fill=CREAM + (A,), anchor="mm")
        reach = xL + (xR - xL) * min(1.0, max([(t - appear[i] + 0.4) / 0.4 * (i + 0.5) / n if t >= appear[i] - 0.4 else 0
                                               for i in range(n)] + [0.02]))
        d.line([xL, yL, xR, yL], fill=(70, 70, 78, A), width=max(2, int(4 * k)))
        d.line([xL, yL, reach, yL], fill=RED + (A,), width=max(3, int(7 * k)))
        for i in range(n):
            p = (t - appear[i]) / 0.35
            if p <= 0:
                continue
            pa = int(A * min(1.0, p))
            r = (12 + 6 * (1 - _ease(p))) * k
            hot = all(t < appear[j] for j in range(i + 1, n))
            d.ellipse([xs[i] - r, yL - r, xs[i] + r, yL + r], fill=(RED if hot else CREAM) + (pa,))
            up = i % 2 == 0
            date, ev = labs[i]
            d.text((xs[i], yL + (-70 if up else 70) * k), _up(date), font=fd, fill=(RED if hot else CREAM) + (pa,), anchor="mm")
            # olay metni iki satıra kadar
            words, rows, cur = ev.split(), [], ""
            for w in words:
                if fe.getlength((cur + " " + w).strip()) > (xR - xL) / n - 20 * k and cur:
                    rows.append(cur)
                    cur = w
                else:
                    cur = (cur + " " + w).strip()
            if cur:
                rows.append(cur)
            for j, row in enumerate(rows[:3]):
                yy = yL + ((-140 - 38 * (len(rows[:3]) - 1 - j)) if up else (140 + 38 * j)) * k
                d.text((xs[i], yy), row, font=fe, fill=(215, 210, 200, pa), anchor="mm")
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


# ------------------------------------------------------------------ bağlantı panosu (kişiler ve aralarındaki ilişkiler)
def _silhouette(sz, k):
    im = Image.new("RGBA", (sz, sz), (38, 40, 46, 255))
    d = ImageDraw.Draw(im)
    d.ellipse([sz * 0.33, sz * 0.16, sz * 0.67, sz * 0.52], fill=(16, 17, 20, 255))
    d.ellipse([sz * 0.14, sz * 0.56, sz * 0.86, sz * 1.25], fill=(16, 17, 20, 255))
    f = ImageFont.truetype(FB, int(sz * 0.3))
    d.text((sz * 0.5, sz * 0.36), "?", font=f, fill=(90, 92, 100, 255), anchor="mm")
    return im


def _sticker(photo, sz, k, seed):
    """Çıkartma gibi kesilmiş kişi kartı: kalın beyaz kenar, hafif eğik, gölgeli."""
    import random
    rnd = random.Random(seed)
    if photo:
        try:
            im = Image.open(photo).convert("RGB")
            w, h = im.size
            s = min(w, h)
            im = im.crop(((w - s) // 2, max(0, (h - s) // 4), (w - s) // 2 + s, max(0, (h - s) // 4) + s)).resize((sz, sz), Image.LANCZOS)
            im = im.convert("L").convert("RGBA")                       # arşiv hissi: siyah-beyaz
        except Exception:
            im = _silhouette(sz, k)
    else:
        im = _silhouette(sz, k)
    b = int(14 * k)
    card = Image.new("RGBA", (sz + 2 * b, sz + 2 * b), (238, 234, 224, 255))
    m = Image.new("L", (sz, sz), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, sz - 1, sz - 1], radius=int(sz * 0.08), fill=255)
    card.paste(im, (b, b), m)
    mask = Image.new("L", card.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, card.width - 1, card.height - 1], radius=int(sz * 0.12), fill=255)
    card.putalpha(mask)
    return card.rotate(rnd.uniform(-5, 5), expand=True, resample=Image.BICUBIC)


def parse_board(items):
    """['Ad: rol', 'A - B: ilişki'] -> kişiler [(ad, rol)], bağlar [(a, b, etiket)]"""
    people, links = [], []
    for it in items:
        head, _, lab = it.partition(":")
        if re.search(r"\s[-–]\s", head):
            a, b = [x.strip() for x in re.split(r"\s[-–]\s", head, 1)]
            links.append((a, b, lab.strip()))
        else:
            people.append((head.strip(), lab.strip()))
    return people, links


def render_board(title, items, appear, dur, W, H, out, photos=None):
    """Bağlantı panosu: kişi kartları (fotoğrafı varsa kesilmiş fotoğraf, yoksa silüet) koyu panoya tek tek yapıştırılır,
    aralarına kırmızı ip gerilir ve ilişki yazılır. appear: kişilerin görünme saniyeleri (sırayla)."""
    photos = photos or {}
    k = W / 1920
    people, links = parse_board(items)
    n = len(people)
    if n < 2:
        raise ValueError("panoda en az 2 kişi olmalı")
    appear = (list(appear) + [appear[-1] if appear else 1.0] * n)[:n]
    sz = int((230 if n <= 3 else 165) * k)
    # yerleşim: 2-3 kişi tek sıra; 4-6 kişi iki sıra, alt sıra yarım adım kaydırılmış (ipler isimlerin üstünden geçmesin)
    cols = n if n <= 3 else math.ceil(n / 2)
    step = W * 0.70 / max(1, cols)
    pos = []
    for i in range(n):
        r, c = (0, i) if n <= 3 else divmod(i, cols)
        cnt = cols if (n <= 3 or r == 0) else n - cols
        x = W / 2 + (c - (cnt - 1) / 2) * step + (step / 2 if r == 1 and cnt == cols else 0)
        y = H * (0.47 if n <= 3 else (0.29 if r == 0 else 0.67))
        pos.append((x, y))
    sx = W / 2 - (min(p[0] for p in pos) + max(p[0] for p in pos)) / 2
    pos = [(x + sx, y) for x, y in pos]
    cards = [_sticker(photos.get(nm), sz, k, i) for i, (nm, _) in enumerate(people)]
    idx = {nm.lower(): i for i, (nm, _) in enumerate(people)}
    L = []
    for a, b, lab in links:
        ia, ib = idx.get(a.lower()), idx.get(b.lower())
        if ia is not None and ib is not None:
            L.append((ia, ib, lab))
    fn = ImageFont.truetype(FB, int(44 * k))
    fr = ImageFont.truetype(FS, int(24 * k))
    fl = ImageFont.truetype(FB, int(30 * k))
    ft = ImageFont.truetype(FB, int(60 * k))
    # pano zemini: yarı saydam koyu cam doku (alttaki gerçek görüntü seçilmeye devam eder)
    base_rgb = Image.effect_noise((W // 4, H // 4), 18).resize((W, H)).convert("RGB")
    base_rgb = Image.blend(Image.new("RGB", (W, H), (14, 14, 18)), base_rgb, 0.10)
    pipe = _pipe(W, H, out)
    for f in range(int(dur * FPS)):
        t = f / FPS
        a = min(1.0, t / 0.4) * min(1.0, (dur - t) / 0.5)
        img = base_rgb.copy().convert("RGBA")
        img.putalpha(int(184 * a))
        d = ImageDraw.Draw(img)
        if title:
            d.text((W / 2, H * 0.09), _up(title), font=ft, fill=CREAM + (255,), anchor="mm")
        # ipler (her iki kişi de göründükten sonra çizilir)
        for ia, ib, lab in L:
            t0 = max(appear[ia], appear[ib]) + 0.3
            p = _ease((t - t0) / 0.7)
            if p <= 0:
                continue
            (x0, y0), (x1, y1) = pos[ia], pos[ib]
            xe, ye = x0 + (x1 - x0) * p, y0 + (y1 - y0) * p
            d.line([x0, y0, xe, ye], fill=(196, 40, 34, 255), width=max(3, int(5 * k)))
            if p >= 1 and lab:
                mx, my = (x0 + x1) / 2, (y0 + y1) / 2
                tw = fl.getlength(_up(lab)) + 24 * k
                d.rectangle([mx - tw / 2, my - 22 * k, mx + tw / 2, my + 22 * k], fill=(196, 40, 34, 255))
                d.text((mx, my), _up(lab), font=fl, fill=CREAM + (255,), anchor="mm")
        # kartlar (yapıştırma: hafif büyükten oturur)
        for i, (nm, rol) in enumerate(people):
            p = (t - appear[i]) / 0.3
            if p <= 0:
                continue
            s = 1.12 - 0.12 * _ease(min(1.0, p))
            cd = cards[i].resize((int(cards[i].width * s), int(cards[i].height * s)), Image.BICUBIC)
            x, y = pos[i]
            sh = Image.new("RGBA", cd.size, (0, 0, 0, 0))
            sh.putalpha(cd.split()[3].filter(ImageFilter.GaussianBlur(10 * k)).point(lambda v: int(v * 0.6)))
            img.alpha_composite(sh, (int(x - cd.width / 2 + 10 * k), int(y - cd.height / 2 + 14 * k)))
            img.alpha_composite(cd, (int(x - cd.width / 2), int(y - cd.height / 2)))
            d = ImageDraw.Draw(img)
            d.ellipse([x - 9 * k, y - cd.height / 2 - 4 * k, x + 9 * k, y - cd.height / 2 + 14 * k], fill=(196, 40, 34, 255))
            ty = y + cd.height / 2 + 30 * k
            d.text((x, ty), _up(nm), font=fn, fill=CREAM + (255,), anchor="mm")
            if rol:
                d.text((x, ty + 38 * k), rol, font=fr, fill=(205, 198, 186, 255), anchor="mm")
        if a < 1:
            img.putalpha(img.split()[3].point(lambda v, a=a: int(v * a)))
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


def render_quote(who, lines, appear, dur, W, H, out):
    """İfade kartı: belgesel 'ses kaydı / ifade tutanağı' anı. Karanlık, sinematik zemin; solda ince kırmızı dikey
    çizgi; söz kelime kelime yumuşakça (hafif yukarı kayarak) belirir; altında küçük harf aralıklı kimlik satırı ve
    söylenen kelimelerle oynayan ince ses dalgası. Ortadaki ifade dışında hiçbir süs yok."""
    import numpy as np
    k = W / 1920
    text = " ".join(l.strip().strip('"“”') for l in lines)
    fq = ImageFont.truetype(FDOCI, int(84 * k))
    fw = ImageFont.truetype(FB, int(40 * k))
    words = text.split()
    rows, cur = [], ""
    for w in words:
        if fq.getlength((cur + " " + w).strip()) > W * 0.6 and cur:
            rows.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    rows.append(cur)
    t0 = appear[0] if appear else 0.4
    per = max(0.12, min(0.32, (dur - t0 - 1.5) / max(1, len(words))))
    lh = 108 * k
    x0 = W * 0.2
    y0 = H * 0.47 - len(rows) * lh / 2
    # zemin: koyu, merkezde çok hafif sıcak ışık, film grenli
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    g = np.clip(1.1 - np.sqrt(((xx - W * 0.45) / (W * 0.6)) ** 2 + ((yy - H * 0.48) / (H * 0.6)) ** 2), 0, 1) ** 1.8
    bg = np.stack([9 + 22 * g, 9 + 17 * g, 11 + 14 * g], -1)
    rng = np.random.default_rng(11)
    who_u = _up(who)
    pipe = _pipe(W, H, out)
    for f in range(int(dur * FPS)):
        t = f / FPS
        a = min(1.0, t / 0.4) * min(1.0, (dur - t) / 0.5)
        base = (bg + rng.normal(0, 2.2, bg.shape[:2])[..., None]).clip(0, 255).astype(np.uint8)
        img = Image.fromarray(base).convert("RGBA")
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        # kırmızı dikey çizgi: yukarıdan aşağı uzar
        lp = _ease(t / 0.6)
        d.rectangle([x0 - 46 * k, y0 - 10 * k, x0 - 40 * k, y0 - 10 * k + (len(rows) * lh + 10 * k) * lp], fill=RED + (255,))
        n = 0
        for i, r in enumerate(rows):
            x = x0
            for w in r.split():
                p = _ease((t - (t0 + n * per)) / 0.45)
                if p > 0:
                    d.text((x, y0 + i * lh + (1 - p) * 14 * k), w, font=fq, fill=CREAM + (int(255 * p),))
                x += fq.getlength(w + " ")
                n += 1
        ty = y0 + len(rows) * lh + 34 * k
        pw_ = _ease((t - (t0 + len(words) * per * 0.6)) / 0.6)
        if pw_ > 0:
            xx_ = x0
            for c in "— " + who_u:
                d.text((xx_, ty), c, font=fw, fill=(200, 192, 180, int(230 * pw_)))
                xx_ += fw.getlength(c) + 4 * k
        # ses dalgası: konuşulan kelimeyle titreşir, sonra durulur
        speaking = t0 <= t <= t0 + len(words) * per
        wx0, wy = x0, y0 - 70 * k
        for j in range(36):
            amp = (0.2 + 0.8 * abs(math.sin(j * 1.7 + t * 9) * math.sin(j * 0.6 + t * 4))) * (1.0 if speaking else 0.12) * 30 * k + 2 * k
            xj = wx0 + j * 14 * k
            d.rounded_rectangle([xj, wy - amp, xj + 6 * k, wy + amp], radius=3 * k, fill=(RED if speaking and j % 9 == 4 else (170, 162, 152)) + (int(200 * a),))
        img.alpha_composite(lay)
        if a < 1:
            img.putalpha(int(255 * a))
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


def render_person(photo, cut, name, role, dur, W, H, out):
    """Kişi tanıtımı (3-5 sn): koyu, dokulu kendi zeminimiz; sağda arka planı silinmiş kişi (siyah-beyaz, hafif sıcak
    ton, kalın beyaz kontur, gölge) yavaşça yaklaşır (Ken Burns); solda ad ve rol kayarak gelir. Arka planı
    silinemeyen fotoğraf kenarlı kart olarak gösterilir."""
    import numpy as np
    k = W / 1920
    rng = np.random.default_rng(4)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    glow = np.clip(1 - np.sqrt(((xx - W * 0.68) / (W * 0.42)) ** 2 + ((yy - H * 0.5) / (H * 0.6)) ** 2), 0, 1) ** 2
    tex = rng.normal(0, 1, (H // 6 + 1, W // 6 + 1)).astype(np.float32)
    tex = np.asarray(Image.fromarray(((tex + 3) * 40).clip(0, 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)).astype(np.float32) / 255
    base = 10 + 6 * (tex - 0.5)
    bg = np.stack([base + 70 * glow, base + 12 * glow, base + 12 * glow], -1)
    # çizgisel doku: ince yatay tarama çizgileri (arşiv ekranı hissi)
    bg *= (1 - 0.06 * (np.sin(yy * 0.9) > 0.6))[..., None]
    BG = Image.fromarray(bg.clip(0, 255).astype(np.uint8)).convert("RGBA")
    # kişi katmanı
    if cut:
        p = Image.open(cut).convert("RGBA")
        ph = int(H * 0.86)
        p = p.resize((int(p.width * ph / p.height), ph), Image.LANCZOS)
        a = p.getchannel("A")
        stroke = a.filter(ImageFilter.MaxFilter(int(9 * k) | 1)).filter(ImageFilter.MaxFilter(int(9 * k) | 1))
        lay = Image.new("RGBA", p.size, (0, 0, 0, 0))
        lay.paste((245, 242, 236, 255), (0, 0), stroke)
    else:
        sz = int(H * 0.56)
        p = _sticker(photo, sz, k * 1.6, seed=1)
        lay = Image.new("RGBA", p.size, (0, 0, 0, 0))
    # renk: siyah-beyaz + gölgelerde soğuk, ışıkta sıcak (duotone), kontrast
    arr = np.asarray(p).astype(np.float32)
    l = arr[..., :3].mean(-1, keepdims=True) / 255
    l = np.clip((l - 0.5) * 1.15 + 0.5, 0, 1)
    duo = (1 - l) * np.array([18, 20, 26]) + l * np.array([236, 226, 210])
    arr[..., :3] = duo
    p = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
    lay.alpha_composite(p)
    sh = Image.new("RGBA", lay.size, (0, 0, 0, 0))
    sh.putalpha(lay.getchannel("A").filter(ImageFilter.GaussianBlur(22 * k)).point(lambda v: int(v * 0.85)))
    fn = ImageFont.truetype(FB, int(118 * k))
    fr_ = ImageFont.truetype(FB, int(44 * k))
    pipe = _pipe(W, H, out)
    for f in range(int(dur * FPS)):
        t = f / FPS
        a_ = min(1.0, t / 0.3) * min(1.0, (dur - t) / 0.35)
        img = BG.copy()
        z = 1.0 + 0.07 * (t / dur)                                  # Ken Burns: yavaş yaklaşma + hafif kayma
        lw, lh = int(lay.width * z), int(lay.height * z)
        L = lay.resize((lw, lh), Image.BICUBIC)
        S = sh.resize((lw, lh), Image.BICUBIC)
        x = int(W * 0.70 - lw / 2 - 30 * k * (t / dur))
        y = int(H - lh + 40 * k) if cut else int(H / 2 - lh / 2)
        img.alpha_composite(S, (x + int(16 * k), y + int(20 * k)))
        img.alpha_composite(L, (x, y))
        d = ImageDraw.Draw(img)
        e = _ease((t - 0.15) / 0.5)
        tx = int(W * 0.08 - (1 - e) * 60 * k)
        A = int(255 * e)
        d.rectangle([tx, H * 0.5 - 92 * k, tx + 8 * k, H * 0.5 + 60 * k], fill=RED + (A,))
        d.text((tx + 34 * k, H * 0.5 - 36 * k), _up(name), font=fn, fill=CREAM + (A,), anchor="lm")
        if role:
            e2 = _ease((t - 0.45) / 0.5)
            d.text((tx + 36 * k, H * 0.5 + 40 * k), _up(role), font=fr_, fill=(214, 120, 110, int(255 * e2)), anchor="lm")
        arr = np.asarray(img).astype(np.float32)
        arr[..., :3] += rng.normal(0, 3.0, (H, W, 1))
        arr[..., 3] = 255 * a_
        pipe.stdin.write(arr.clip(0, 255).astype(np.uint8).tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


def _typed(text, t, t0, cps=22):
    """Daktilo efekti: t0 anından sonra saniyede cps harf."""
    n = int(max(0.0, t - t0) * cps)
    return text[:max(0, min(len(text), n))]


def _hand_circle(d, box, prog, k, a=255, seed=0):
    """Fosforlu kalemle elle çizilmiş gibi kırmızı daire: prog 0->1 arası çizilir, uçlar hafif üst üste biner."""
    if prog <= 0:
        return
    import random
    rnd = random.Random(seed)
    x0, y0, x1, y1 = box
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    start = rnd.uniform(-2.4, -1.6)
    span = 2 * math.pi * 1.08 * min(1.0, prog)
    wob = [rnd.uniform(-0.035, 0.035) for _ in range(4)]
    pts = []
    steps = max(8, int(90 * min(1.0, prog)))
    for i in range(steps + 1):
        th = start + span * i / steps
        r = 1 + wob[0] * math.sin(2 * th) + wob[1] * math.cos(3 * th) + 0.03 * i / steps
        pts.append((cx + rx * r * math.cos(th), cy + ry * r * math.sin(th)))
    d.line(pts, fill=RED + (a,), width=max(4, int(8 * k)), joint="curve")


def render_person_sticker(photo, cut, name, dur, W, H, out):
    """Görüntünün ÜSTÜNE çıkartma: arka planı silinmiş kişi (kalın beyaz kontur, gölge, hafif eğik) sağdan kayarak
    gelir, altında adı yazan koyu etiket; arka plan saydam, alttaki görüntü akmaya devam eder."""
    import numpy as np
    k = W / 1920
    if cut:
        p = Image.open(cut).convert("RGBA")
        ph = int(H * 0.56)
        p = p.resize((max(1, int(p.width * ph / p.height)), ph), Image.LANCZOS)
        arr = np.asarray(p).astype(np.float32)
        l = arr[..., :3].mean(-1, keepdims=True) / 255
        l = np.clip((l - 0.5) * 1.15 + 0.5, 0, 1)
        arr[..., :3] = (1 - l) * np.array([18, 18, 22]) + l * np.array([240, 232, 220])
        p = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
        st = p.getchannel("A").filter(ImageFilter.MaxFilter(int(11 * k) | 1)).filter(ImageFilter.MaxFilter(int(9 * k) | 1))
        card = Image.new("RGBA", p.size, (0, 0, 0, 0))
        card.paste((246, 243, 236, 255), (0, 0), st)
        card.alpha_composite(p)
    else:
        card = _sticker(photo, int(H * 0.34), k * 1.3, seed=7)
    card = card.rotate(-4, expand=True, resample=Image.BICUBIC)
    sh = Image.new("RGBA", card.size, (0, 0, 0, 0))
    sh.putalpha(card.getchannel("A").filter(ImageFilter.GaussianBlur(16 * k)).point(lambda v: int(v * 0.8)))
    fn = ImageFont.truetype(FB, int(46 * k))
    tag_w = int(ImageDraw.Draw(card).textlength(_up(name), font=fn) + 50 * k)
    pipe = _pipe(W, H, out)
    for f in range(int(dur * FPS)):
        t = f / FPS
        e_in = _ease(t / 0.45)
        e_out = _ease((t - (dur - 0.45)) / 0.45) if t > dur - 0.45 else 0.0
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        x = int(W - card.width - 70 * k + (1 - e_in) * (card.width + 120 * k) + e_out * (card.width + 120 * k))
        y = int(H - card.height - 110 * k)
        img.alpha_composite(sh, (x + int(14 * k), y + int(18 * k)))
        img.alpha_composite(card, (x, y))
        d = ImageDraw.Draw(img)
        tx, ty = x + card.width // 2 - tag_w // 2, y + card.height - int(10 * k)
        A = int(255 * min(1.0, max(0.0, (t - 0.3) / 0.3)) * (1 - e_out))
        d.rectangle([tx, ty, tx + tag_w, ty + int(64 * k)], fill=(12, 12, 14, int(A * 0.92)))
        d.rectangle([tx, ty, tx + int(6 * k), ty + int(64 * k)], fill=RED + (A,))
        d.text((tx + 22 * k, ty + 32 * k), _typed(_up(name), t, 0.4), font=fn, fill=CREAM + (A,), anchor="lm")
        # üzerine çizim (ana prompt, 2 Aralık): yüzün etrafına elle kırmızı daire
        pad = 26 * k
        _hand_circle(d, (x + card.width * 0.14 - pad, y - pad, x + card.width * 0.86 + pad, y + card.height * 0.48), (t - 0.55) / 0.6, k,
                     int(235 * (1 - e_out)), seed=len(name))
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


def render_thing_sticker(photo, label, dur, W, H, out, side="right", seed=0):
    """Anlatılan şeyin (yer, kurum, nesne, marka) gerçek fotoğrafı: renkli, kalın beyaz kenarlı, hafif eğik
    polaroid çıkartma, görüntünün üstüne yandan kayarak gelir; altında adı yazan koyu etiket. Arka plan saydam."""
    import random
    import numpy as np
    k = W / 1920
    rnd = random.Random(seed)
    im = Image.open(photo).convert("RGB")
    tw_, th_ = int(560 * k), int(400 * k)
    r = max(tw_ / im.width, th_ / im.height)
    im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
    im = im.crop(((im.width - tw_) // 2, (im.height - th_) // 2, (im.width - tw_) // 2 + tw_, (im.height - th_) // 2 + th_))
    im = ImageEnhance.Color(im).enhance(0.85)
    b = int(16 * k)
    card = Image.new("RGBA", (tw_ + 2 * b, th_ + 2 * b + int(10 * k)), (244, 241, 234, 255))
    card.paste(im, (b, b))
    m = Image.new("L", card.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, card.width - 1, card.height - 1], radius=int(14 * k), fill=255)
    card.putalpha(m)
    card = card.rotate(rnd.uniform(-5, 5), expand=True, resample=Image.BICUBIC)
    sh = Image.new("RGBA", card.size, (0, 0, 0, 0))
    sh.putalpha(card.getchannel("A").filter(ImageFilter.GaussianBlur(16 * k)).point(lambda v: int(v * 0.8)))
    fn = ImageFont.truetype(FB, int(44 * k))
    lab = _up(label)[:28]
    tag_w = int(ImageDraw.Draw(card).textlength(lab, font=fn) + 50 * k)
    pipe = _pipe(W, H, out)
    sgn = 1 if side == "right" else -1
    for f in range(int(dur * FPS)):
        t = f / FPS
        e_in = _ease(t / 0.45)
        e_out = _ease((t - (dur - 0.45)) / 0.45) if t > dur - 0.45 else 0.0
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        home = W - card.width - int(80 * k) if sgn > 0 else int(80 * k)
        off = (1 - e_in + e_out) * (card.width + 140 * k)
        x = int(home + sgn * off)
        y = int(H * 0.5 - card.height / 2 - 40 * k)
        img.alpha_composite(sh, (x + int(14 * k), y + int(18 * k)))
        img.alpha_composite(card, (x, y))
        d = ImageDraw.Draw(img)
        # üzerine çizim (ana prompt, 2 Aralık): görselin yanından ok çıkar, ucunda daktiloyla adı yazılır
        A = int(255 * (1 - e_out))
        ay = y + card.height * 0.5
        ax0 = x - 12 * k if sgn > 0 else x + card.width + 12 * k
        ax1 = ax0 - sgn * 170 * k
        _arrow(d, (ax0, ay), (ax1, ay + 40 * k), _ease((t - 0.45) / 0.35), k, A)
        if t > 0.75:
            tx = ax1 - tag_w - 14 * k if sgn > 0 else ax1 + 14 * k
            ty = ay + 40 * k - 31 * k
            d.rectangle([tx, ty, tx + tag_w, ty + int(62 * k)], fill=(12, 12, 14, int(A * 0.92)))
            d.rectangle([tx, ty, tx + int(6 * k), ty + int(62 * k)], fill=RED + (A,))
            d.text((tx + 22 * k, ty + 31 * k), _typed(lab, t, 0.8), font=fn, fill=CREAM + (A,), anchor="lm")
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


def render_visual_callout(badge, step_a, step_b, dur, W, H, out, side="left"):
    """Sadece Enes tarzı görsel destekleyici mini-şema katmanı (saydam arka plan).
    Alttaki gerçek yer/kişi fotoğrafını veya sahneyi kapatmadan:
    1) İnce editoryal kırmızı köşe kadrajı çizer,
    2) Üst köşede kategori rozeti + daktiloyla açılan 2 adımlı mini sebep->sonuç / bilgi şeması ([A] -> [B]) bindirir.
    Alt altyazı alanını (%72 altı) tamamen boş bırakır."""
    k = W / 1920
    fb_badge = ImageFont.truetype(FB, int(30 * k))
    fb_node = ImageFont.truetype(FB, int(40 * k))
    fs_sub = ImageFont.truetype(FS, int(26 * k))

    la, sa = _split_label(step_a)
    lb, sb = _split_label(step_b) if step_b else ("", "")
    two_nodes = bool(lb)

    bw = int(340 * k) if two_nodes else int(460 * k)
    bh = int(104 * k)
    gap = int(76 * k)
    pad_x = int(78 * k)
    top_y = int(138 * k)

    if side == "right" and two_nodes:
        c2x = W - pad_x - bw / 2
        c1x = c2x - bw - gap
    elif side == "right":
        c1x = W - pad_x - bw / 2
        c2x = c1x
    else:
        c1x = pad_x + bw / 2
        c2x = c1x + bw + gap
    cy = top_y + bh / 2

    badge_txt = _up(badge or ("KEY FACT" if EN else "DOSYA DETAYI"))[:26]
    badge_w = int(fb_badge.getlength(badge_txt) + 36 * k)
    bx0 = int(c1x - bw / 2)
    by0 = int(top_y - 48 * k)

    pipe = _pipe(W, H, out)
    for f in range(int(dur * FPS)):
        t = f / FPS
        e_in = _ease(t / 0.35)
        e_out = _ease((t - (dur - 0.4)) / 0.4) if t > dur - 0.4 else 0.0
        vis = max(0.0, min(1.0, e_in) * (1.0 - e_out))
        A = int(255 * vis)
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)

        # 1) Editoryal kırmızı köşe kadraj çizgileri (görsele haber/dosya çerçevesi hissi katar)
        arm_w = int(110 * k * _ease(t / 0.45))
        arm_h = int(72 * k * _ease(t / 0.45))
        m = int(42 * k)
        if arm_w > 4 and A > 10:
            col_br = RED + (int(A * 0.85),)
            lw = max(2, int(4 * k))
            d.line([(m, m), (m + arm_w, m)], fill=col_br, width=lw)
            d.line([(m, m), (m, m + arm_h)], fill=col_br, width=lw)
            d.line([(W - m, m), (W - m - arm_w, m)], fill=col_br, width=lw)
            d.line([(W - m, m), (W - m, m + arm_h)], fill=col_br, width=lw)

        # 2) Kategori rozeti
        if A > 10:
            d.rounded_rectangle(
                [bx0, by0, bx0 + badge_w, by0 + int(38 * k)],
                radius=int(6 * k),
                fill=RED + (int(A * 0.94),),
            )
            d.text((bx0 + badge_w / 2, by0 + int(19 * k)), badge_txt, font=fb_badge, fill=CREAM + (A,), anchor="mm")

        # 3) İlk düğüm kutusu
        p1 = _ease((t - 0.12) / 0.35) * vis
        if p1 > 0:
            s1 = 0.90 + 0.10 * p1
            a1 = int(255 * p1)
            w1, h1 = bw * s1, bh * s1
            d.rounded_rectangle(
                [c1x - w1 / 2, cy - h1 / 2, c1x + w1 / 2, cy + h1 / 2],
                radius=int(12 * k),
                fill=(14, 15, 20, int(a1 * 0.88)),
                outline=CREAM + (int(a1 * 0.9),),
                width=max(2, int(3 * k)),
            )
            d.rectangle(
                [c1x - w1 / 2, cy - h1 / 2 + int(10 * k), c1x - w1 / 2 + int(6 * k), cy + h1 / 2 - int(10 * k)],
                fill=RED + (a1,),
            )
            t_la = _up(la)[:24]
            f_n1 = fb_node
            while f_n1.getlength(t_la) > w1 - 34 * k and f_n1.size > 18:
                f_n1 = ImageFont.truetype(FB, f_n1.size - 2)
            if sa:
                d.text((c1x + 4 * k, cy - 14 * k), _typed(t_la, t, 0.15, cps=28), font=f_n1, fill=CREAM + (a1,), anchor="mm")
                d.text((c1x + 4 * k, cy + 24 * k), sa[:32], font=fs_sub, fill=(215, 206, 196, a1), anchor="mm")
            else:
                d.text((c1x + 4 * k, cy), _typed(t_la, t, 0.15, cps=28), font=f_n1, fill=CREAM + (a1,), anchor="mm")

        # 4) Ok + İkinci düğüm kutusu (varsa)
        if two_nodes:
            arr_prog = _ease((t - 0.55) / 0.35)
            if arr_prog > 0 and A > 10:
                _arrow(d, (c1x + bw / 2 + 8 * k, cy), (c2x - bw / 2 - 8 * k, cy), arr_prog, k, A)
            p2 = _ease((t - 0.80) / 0.35) * vis
            if p2 > 0:
                s2 = 0.90 + 0.10 * p2
                a2 = int(255 * p2)
                w2, h2 = bw * s2, bh * s2
                d.rounded_rectangle(
                    [c2x - w2 / 2, cy - h2 / 2, c2x + w2 / 2, cy + h2 / 2],
                    radius=int(12 * k),
                    fill=(18, 14, 16, int(a2 * 0.90)),
                    outline=RED + (a2,),
                    width=max(2, int(3.5 * k)),
                )
                t_lb = _up(lb)[:24]
                f_n2 = fb_node
                while f_n2.getlength(t_lb) > w2 - 34 * k and f_n2.size > 18:
                    f_n2 = ImageFont.truetype(FB, f_n2.size - 2)
                if sb:
                    d.text((c2x, cy - 14 * k), _typed(t_lb, t, 0.82, cps=28), font=f_n2, fill=CREAM + (a2,), anchor="mm")
                    d.text((c2x, cy + 24 * k), sb[:32], font=fs_sub, fill=(238, 175, 168, a2), anchor="mm")
                else:
                    d.text((c2x, cy), _typed(t_lb, t, 0.82, cps=28), font=f_n2, fill=CREAM + (a2,), anchor="mm")

        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


# ------------------------------------------------------------------ NOXA: kendi görsel dili (noxa_grafik.py)
if EN:
    import noxa_grafik as _nx
    render_counter = _nx.render_counter
    render_stamp = _nx.render_stamp
    render_flow = _nx.render_flow
    render_board = _nx.render_board
    render_document = _nx.render_document
    render_timeline = _nx.render_timeline
    render_quote = _nx.render_quote
    render_person = _nx.render_person
    render_person_sticker = _nx.render_person_sticker
    render_thing_sticker = _nx.render_thing_sticker
    render_chapter = _nx.render_chapter
