"""Hareketli grafikler: anlatımda önemli bir rakam ya da tarih-yer geçtiği anda ekrana gelen kısa animasyonlar.
- SAYAÇ: "40 milyon dolar" söylenirken 34.000.000'dan 40.000.000'a hızla yükselen büyük rakam + birim.
- DAMGA: "19 Şubat 2013, New York" söylenirken sol altta daktilo gibi yazılan dosya damgası.
Kareler Pillow ile şeffaf (alfa kanallı) kısa videolar olarak çizilir ve ana videonun üstüne bindirilir."""
import math
import os
import re
import subprocess

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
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
    return w.lower().replace("I", "ı").replace("İ", "i").strip(".,;:!?…\"'()")


def _up(s):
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
    """Türkçe binlik ayırıcı: 40000000 -> 40.000.000"""
    return f"{int(round(n)):,}".replace(",", ".")


def detect(words, times, min_gap=9.0, max_counters=12, max_stamps=6):
    """Altyazı kelimelerinden (rakamlı) olayları bulur: [(tür, başlangıç_sn, veri)]."""
    ev = []
    n = len(words)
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
    """Arka planı karartan yarı saydam panel: görüntü hafifçe seçilir, şema okunur."""
    m = Image.new("L", (W, H), int(226 * a))
    return Image.merge("RGBA", (Image.new("L", (W, H), 8), Image.new("L", (W, H), 9), Image.new("L", (W, H), 12), m))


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


SEMA_RE = re.compile(r"\[\s*(ŞEMA|SEMA|PİRAMİT|PIRAMIT|HARİTA|HARITA|BELGE|ZAMAN|BAĞ|BAG|İFADE|IFADE)\s*:\s*([^\]]+)\]", re.I)


def parse_tag(kind, body):
    """'Başlık | A > B > C' -> ('akis'|'piramit', başlık, [A, B, C])"""
    title, rest = (body.split("|", 1) if "|" in body else ("", body))
    ku = kind.upper()
    if ku.startswith("İ") or ku.startswith("IF"):        # ifade kartı: [İFADE: kim | "söz"]
        return "ifade", title.strip(), [x.strip() for x in rest.split("|") if x.strip()][:3]
    if ku.startswith("BA"):                             # bağlantı panosu: kişiler ve "A - B: ilişki" satırları | ile ayrılır
        return "bag", title.strip(), [x.strip() for x in rest.split("|") if x.strip()][:14]
    if ku.startswith("B"):                              # belge satırları | ile ayrılır, * vurgulu satır
        return "belge", title.strip(), [x.strip() for x in rest.split("|") if x.strip()][:8]
    items = [x.strip() for x in re.split(r"\s*>\s*", rest) if x.strip()]
    kind = {"P": "piramit", "H": "harita", "Z": "zaman"}.get(ku[0], "akis")
    return kind, title.strip(), items[:8]


def _norm(w):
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


def render_document(title, lines, appear, dur, W, H, out):
    """Belge: kâğıt bir sayfa hafif eğik süzülerek gelir, satırlar daktilo gibi belirir; '*' ile işaretli satır
    söylendiği anda fosforlu kalemle çizilir. Coffeezilla / MagnatesMedia tarzı kanıt gösterimi.
    lines: ["İstanbul Cumhuriyet Başsavcılığı", "*210 milyar lira işlem hacmi", ...]"""
    k = W / 1920
    pw = int(1100 * k)
    fh = ImageFont.truetype(FB, int(62 * k))
    fl = ImageFont.truetype(FSERIF, int(34 * k))
    items = [(l.startswith("*"), l.lstrip("*").strip()) for l in lines]
    # satır kaydırma
    wrapped = []
    for hi, t in items:
        cur, rows = "", []
        for w in t.split():
            if fl.getlength((cur + " " + w).strip()) > pw - 140 * k and cur:
                rows.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip()
        rows.append(cur)
        wrapped.append((hi, rows))
    ph = int((70 + (120 if title else 0) + 70) * k + sum(len(r) * 50 * k + 16 * k for _, r in wrapped))
    paper = _paper(pw, ph)
    pipe = _pipe(W, H, out)
    for f in range(int(dur * FPS)):
        t = f / FPS
        a = min(1.0, t / 0.35) * min(1.0, (dur - t) / 0.5)
        img = _panel(W, H, k, a * 0.9)
        pg = paper.copy()
        d = ImageDraw.Draw(pg)
        y = 70 * k
        if title:
            d.text((70 * k, y), _up(title), font=fh, fill=(30, 28, 26, 255))
            y += 86 * k
            d.line([70 * k, y, pw - 70 * k, y], fill=(120, 30, 26, 255), width=max(2, int(4 * k)))
            y += 34 * k
        for i, (hi, rows) in enumerate(wrapped):
            ti = appear[i] if i < len(appear) else appear[-1]
            if t < ti - 0.6:
                break
            for r in rows:
                if hi:
                    hp = _ease((t - ti) / 0.7)
                    if hp > 0:
                        wl = fl.getlength(r) * hp
                        d.rectangle([66 * k, y - 4 * k, 74 * k + wl, y + 44 * k], fill=(255, 226, 60, 200))
                n = len(r) if t >= ti else int(len(r) * max(0.0, (t - (ti - 0.6)) / 0.6))
                d.text((70 * k, y), r[:n], font=fl, fill=(25, 24, 22, 255) if hi else (60, 58, 55, 255))
                y += 50 * k
            y += 16 * k
        # sayfa: hafif eğik, yukarıdan süzülerek, yavaşça yakınlaşır
        z = 0.92 + 0.06 * (t / dur)
        ang = -2.2 + 1.2 * (t / dur)
        enter = (1 - _ease(t / 0.6)) * 140 * k
        pr = pg.resize((int(pw * z), int(ph * z)), Image.BILINEAR).rotate(ang, expand=True, resample=Image.BICUBIC)
        sh = Image.new("RGBA", pr.size, (0, 0, 0, 0))
        sh.putalpha(pr.split()[3].filter(ImageFilter.GaussianBlur(20 * k)).point(lambda v: int(v * 0.7)))
        x0, y0 = int(W / 2 - pr.width / 2), int(max(H * 0.06, H * 0.44 - pr.height / 2) + enter)
        img.alpha_composite(sh, (x0 + int(18 * k), y0 + int(24 * k)))
        img.alpha_composite(pr, (x0, y0))
        if a < 1:
            img.putalpha(img.split()[3].point(lambda x, a=a: int(x * a)))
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
    # pano zemini: koyu, hafif dokulu
    base = Image.effect_noise((W // 4, H // 4), 18).resize((W, H)).convert("RGB")
    base = Image.blend(Image.new("RGB", (W, H), (22, 20, 19)), base, 0.12).convert("RGBA")
    pipe = _pipe(W, H, out)
    for f in range(int(dur * FPS)):
        t = f / FPS
        a = min(1.0, t / 0.4) * min(1.0, (dur - t) / 0.5)
        img = base.copy()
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
    """İfade kartı: iddianame/ifade/tutanaktan kısa bir söz; koyu zeminde büyük tırnak, söz kelime kelime belirir,
    altında kimin söylediği (rol olarak). Belgesellerdeki ses kaydı/ifade anlarının yerini tutar."""
    k = W / 1920
    text = " ".join(l.strip().strip('"“”') for l in lines)
    fq = ImageFont.truetype(FSERIF, int(62 * k))
    fw = ImageFont.truetype(FB, int(40 * k))
    fbig = ImageFont.truetype(FB, int(260 * k))
    words = text.split()
    rows, cur = [], ""
    for w in words:
        if fq.getlength((cur + " " + w).strip()) > W * 0.66 and cur:
            rows.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    rows.append(cur)
    t0 = appear[0] if appear else 0.4
    per = max(0.12, min(0.32, (dur - t0 - 1.5) / max(1, len(words))))
    pipe = _pipe(W, H, out)
    for f in range(int(dur * FPS)):
        t = f / FPS
        a = min(1.0, t / 0.35) * min(1.0, (dur - t) / 0.5)
        img = _panel(W, H, k, a)
        d = ImageDraw.Draw(img)
        A = int(255 * a)
        y0 = H * 0.46 - len(rows) * 36 * k
        d.text((W * 0.155, y0 + 150 * k), "“", font=fbig, fill=RED + (A,), anchor="ls")
        shown = int(max(0.0, t - t0) / per) + 1
        n = 0
        for i, r in enumerate(rows):
            ws = r.split()
            vis = " ".join(ws[:max(0, shown - n)])
            n += len(ws)
            d.text((W * 0.17, y0 + i * 72 * k), vis, font=fq, fill=CREAM + (A,))
        if shown >= len(words):
            d.text((W * 0.17, y0 + len(rows) * 72 * k + 30 * k), "— " + _up(who), font=fw, fill=(214, 120, 110, A))
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out
