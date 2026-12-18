"""Animasyonlu harita: [HARİTA: İzmir > Malta > Kıbrıs > Dubai]
Koyu bir dünya haritası; kamera rotanın tamamını görecek şekilde yavaşça yakınlaşır, her yer adı söylendiği anda
nabız atan bir noktayla belirir, yerler arasına kavisli kırmızı rota çizilir ve rota boyunca bir nokta akar.
Belgesel kanallarındaki (Johnny Harris, Vox tarzı) rota haritalarının sade bir karşılığı."""
import json
import math
import os
import re
import subprocess

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:
    Image = ImageDraw = ImageFilter = ImageFont = None

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "assets", "harita")
FB = os.path.join(HERE, "fonts", "BebasNeue-Regular.ttf")
FS = os.path.join(HERE, "fonts", "Oswald.ttf")
FPS = 30
RED = (214, 52, 44)
CREAM = (244, 238, 226)
SEA = (11, 13, 17)
LAND = (34, 36, 42)
LAND_HOT = (70, 30, 28)
BORDER = (58, 60, 68)

# Türkçe adlar / sık geçen yerler -> (enlem, boylam)
ALIAS = {
    "kıbrıs": (35.17, 33.37), "kktc": (35.19, 33.36), "lefkoşa": (35.17, 33.37), "girne": (35.34, 33.32),
    "malta": (35.90, 14.51), "dubai": (25.23, 55.28), "londra": (51.51, -0.13), "atina": (37.98, 23.73),
    "moskova": (55.75, 37.62), "roma": (41.90, 12.50), "napoli": (40.85, 14.27), "kalabriya": (38.91, 16.59),
    "sicilya": (37.60, 14.02), "palermo": (38.12, 13.36), "milano": (45.46, 9.19), "hong kong": (22.32, 114.17),
    "makao": (22.20, 113.55), "meksika": (23.6, -102.5), "kolombiya": (4.6, -74.1), "brezilya": (-14.2, -51.9),
    "gioia tauro": (38.43, 15.90), "antwerp": (51.22, 4.40), "bremen": (53.08, 8.80), "durrës": (41.32, 19.45),
    "durres": (41.32, 19.45), "vlorë": (40.47, 19.49), "vlore": (40.47, 19.49), "tirana": (41.33, 19.82),
    "latacunga": (-0.93, -78.62), "sucumbíos": (0.09, -76.89), "le havre": (49.49, 0.11), "algeciras": (36.13, -5.45),
    "valencia": (39.47, -0.38), "santos": (-23.96, -46.33), "callao": (-12.05, -77.15), "cartagena": (10.39, -75.51),
    "buenaventura": (3.88, -77.03), "manzanillo": (19.05, -104.32), "lázaro cárdenas": (17.96, -102.20),
    "michoacán": (19.57, -101.71), "culiacán": (24.80, -107.39), "sinaloa": (25.0, -107.5), "lagos": (6.52, 3.38),
    "benin city": (6.34, 5.63), "yangon": (16.84, 96.17), "myawaddy": (16.69, 98.51), "sihanoukville": (10.63, 103.52),
    "macau": (22.20, 113.55), "tokyo": (35.68, 139.69), "osaka": (34.69, 135.50), "manila": (14.60, 120.98), "virjin adaları": (18.42, -64.64), "britanya virjin adaları": (18.42, -64.64), "panama": (8.98, -79.52),
    "new york": (40.71, -74.01), "amsterdam": (52.37, 4.90), "rotterdam": (51.92, 4.48), "anvers": (51.22, 4.40),
    "hamburg": (53.55, 9.99), "berlin": (52.52, 13.40), "frankfurt": (50.11, 8.68), "brüksel": (50.85, 4.35),
    "batum": (41.64, 41.64), "tiflis": (41.72, 44.79), "bakü": (40.41, 49.87), "kiev": (50.45, 30.52),
    "izmir": (38.42, 27.14), "istanbul": (41.01, 28.98), "ankara": (39.93, 32.86), "antalya": (36.90, 30.70),
    "mersin": (36.81, 34.64), "adana": (37.00, 35.32), "gaziantep": (37.07, 37.38), "şanlıurfa": (37.16, 38.79),
    "hatay": (36.20, 36.16), "trabzon": (41.00, 39.72), "edirne": (41.68, 26.56), "düzce": (40.84, 31.16),
    "bodrum": (37.03, 27.43), "kuşadası": (37.86, 27.26), "çeşme": (38.32, 26.30), "uşak": (38.68, 29.41),
    "suriye": (35.0, 38.5), "irak": (33.2, 43.7), "iran": (32.4, 53.7), "afganistan": (33.9, 67.7),
    "ekvador": (-1.8, -78.2), "guayaquil": (-2.19, -79.89), "dubai'deki": (25.23, 55.28),
    "cayman ıslands": (19.32, -81.24), "cayman adaları": (19.32, -81.24), "thu thiem": (10.79, 106.73),
    "ho chi minh city": (10.78, 106.69), "saigon": (10.78, 106.69), "hanoi": (21.03, 105.85),
    "district 1": (10.776, 106.701), "district 7": (10.734, 106.722), "thu duc": (10.850, 106.771),
    "tortola": (18.43, -64.62), "silivri": (41.07, 28.25),
}


def _n(s):
    s = s.replace("I", "ı").replace("İ", "i").lower().strip(" .,'’")
    return s


def _ascii(s):
    return _n(s).translate(str.maketrans("çğıöşüâî", "cgiosuai"))


_CACHE = {}


def _data():
    if not _CACHE:
        _CACHE["u"] = json.load(open(os.path.join(D, "ulkeler.json"), encoding="utf-8"))
        _CACHE["s"] = json.load(open(os.path.join(D, "sehirler.json"), encoding="utf-8"))
    return _CACHE["u"], _CACHE["s"]


def _UP(t):
    """Büyük harf: Türkçede i -> İ; Noxa (İngilizce) kanalında düz büyük harf."""
    import kanal
    return t.upper() if kanal.LANG == "en" else t.upper().replace("i", "İ")


def locate(name):
    """Yer adını (enlem, boylam)'a çevirir; bulunamazsa None.
    'Fatih (İstanbul)' / 'Sofya (Bulgaristan)' gibi parantezli ek açıklamalı adlarda tam ad
    bulunamazsa, sırayla parantez öncesi esas adı ve parantez içindeki (genelde üst bağlam:
    şehir ya da ülke) adı dener — biri çözülürse en azından yaklaşık bir nokta elde edilir."""
    key = _n(name)
    for k in (key, key.split("'")[0]):
        if k in ALIAS:
            return ALIAS[k]
    countries, cities = _data()
    a = _ascii(key.split("'")[0])
    best = None
    for c in cities:
        if _ascii(c[0]) == a or _ascii(c[1] or "") == a:
            if best is None or c[5] > best[5]:
                best = c
    if best:
        return (best[3], best[4])
    for c in countries:
        if _ascii(c["ad"]) == a or _ascii(c["en"]) == a:
            return (c["ly"], c["lx"])
    m = re.match(r"^(.*?)\s*\(([^)]*)\)\s*$", name.strip())
    if m:
        base, paren = m.group(1).strip(), m.group(2).strip()
        for cand in (base, paren):
            if cand and _n(cand) != key:
                r = locate(cand)
                if r is not None:
                    return r
    return None


def _merc(lat, lon):
    lat = max(-80, min(80, lat))
    return lon, math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def _en():
    import kanal
    return kanal.LANG == "en"


def _base(view, W, H, hot_pts):
    """view: (x0, y0, x1, y1) Mercator derece cinsinden; harita katmanını çizer."""
    countries, _ = _data()
    SEA, LAND, LAND_HOT, BORDER = (globals()["SEA"], globals()["LAND"], globals()["LAND_HOT"], globals()["BORDER"])
    if _en():                                   # NOXA: daha soğuk, nötr gri kara, koyu kırmızı vurgulu ülke
        SEA, LAND, LAND_HOT, BORDER = (9, 9, 11), (30, 30, 35), (62, 16, 20), (54, 54, 60)
    x0, y0, x1, y1 = view
    img = Image.new("RGB", (W, H), SEA)
    d = ImageDraw.Draw(img)

    def P(lon, lat):
        mx, my = _merc(lat, lon)
        return ((mx - x0) / (x1 - x0) * W, (y1 - my) / (y1 - y0) * H)

    for c in countries:
        for ring in c["r"]:
            xs = [p[0] for p in ring]
            if max(xs) < x0 - 5 or min(xs) > x1 + 5:
                continue
            pts = [P(lon, lat) for lon, lat in ring]
            hot = any(_inside(lon, lat, ring) for lat, lon in hot_pts)
            d.polygon(pts, fill=LAND_HOT if hot else LAND, outline=BORDER)
    # hafif ızgara: harita masası hissi
    g = Image.new("L", (W, H), 0)
    gd = ImageDraw.Draw(g)
    step = max(2, int((x1 - x0) / 8))
    lon = math.floor(x0 / step) * step
    while lon < x1:
        X = (lon - x0) / (x1 - x0) * W
        gd.line([X, 0, X, H], fill=22)
        lon += step
    img = Image.composite(Image.new("RGB", (W, H), (60, 64, 74)), img, g)
    # kenar karartma
    v = Image.new("L", (W, H), 0)
    ImageDraw.Draw(v).ellipse([-W * 0.25, -H * 0.35, W * 1.25, H * 1.35], fill=255)
    v = v.filter(ImageFilter.GaussianBlur(W / 10))
    img = Image.composite(img, Image.new("RGB", (W, H), (4, 5, 7)), v)
    return img, P


def _inside(x, y, ring):
    c = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            c = not c
        j = i
    return c


def _ease(p):
    p = min(1.0, max(0.0, p))
    return 1 - (1 - p) ** 3


def _arc(p0, p1, n=60):
    (x0, y0), (x1, y1) = p0, p1
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy) or 1
    h = min(0.28 * L, 260)
    cx, cy = mx - dy / L * h, my + dx / L * h
    if cy > my:                                   # kavis hep yukarı doğru
        cx, cy = mx + dy / L * h, my - dx / L * h
    return [((1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t * t * x1, (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t * t * y1)
            for t in [i / n for i in range(n + 1)]]


def render_route(title, places, appear, dur, W, H, out):
    """places: ["İzmir", "Malta: ödeme şirketi", ...]; appear: her yerin görünme saniyesi (klibe göre).
    Kamera her ayağı takip eder: ayak çizilirken o iki noktaya yakınlaşır, ok başı rotada ilerler; son yer belirince
    bütün rotaya açılır ve rota üstünde nokta akar."""
    labs, pts = [], []
    for p in places:
        name, sub = (p.split(":", 1) + [""])[:2]
        ll = locate(name.strip())
        if ll is None:
            continue
        labs.append((name.strip(), sub.strip()))
        pts.append(ll)
    if len(pts) < 2:
        raise ValueError("haritada en az 2 yer bulunmalı: " + ", ".join(places))
    appear = appear[:len(pts)] + [appear[-1]] * (len(pts) - len(appear))
    ms = [_merc(la, lo) for la, lo in pts]
    xs, ys = [m[0] for m in ms], [m[1] for m in ms]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    span = max(max(xs) - min(xs), (max(ys) - min(ys)) * W / H, 6.0) * 1.55
    S = 3.2                                          # taban harita çözünürlüğü: yakın planda da keskin kalsın
    bw, bh = int(W * S), int(H * S)
    view = (cx - span / 2, cy - span * H / W / 2, cx + span / 2, cy + span * H / W / 2)
    base, P = _base(view, bw, bh, pts)
    sp = [P(lo, la) for la, lo in pts]               # taban piksel koordinatları
    arcs = [_arc(sp[i - 1], sp[i], n=90) for i in range(1, len(sp))]
    k = W / 1920
    EN = _en()
    col = ((200, 22, 30) if EN else RED) + (255,)
    fl = ImageFont.truetype(FB, int(54 * k))
    fs = ImageFont.truetype(FS, int(26 * k))
    ft = ImageFont.truetype(FB, int(64 * k))
    if EN:
        fl = ImageFont.truetype(os.path.join(HERE, "fonts", "Montserrat-ExtraBold.ttf"), int(40 * k))
        fs = ImageFont.truetype(os.path.join(HERE, "fonts", "NoxaMono.ttf"), int(21 * k))

    def rect_for(idx, pad=0.42):
        """verilen noktaları içine alan 16:9 kamera dikdörtgeni (taban pikselinde): (merkez_x, merkez_y, genişlik)"""
        X = [sp[i][0] for i in idx]
        Y = [sp[i][1] for i in idx]
        w = max(max(X) - min(X), (max(Y) - min(Y)) * W / H)
        w = max(W * 0.72, w * (1 + 2 * pad))
        w = min(w, bw)
        return ((min(X) + max(X)) / 2, (min(Y) + max(Y)) / 2 - w * 0.03, w)

    full = (bw / 2, bh / 2, float(bw))
    shots = [(appear[0] - 1.0, rect_for([0, 1], 0.6))]
    for i in range(1, len(sp)):
        shots.append((appear[i] - 0.9, rect_for([i - 1, i])))
    shots.append((appear[-1] + 0.9, full))

    def cam(t):
        cur = shots[0][1]
        for j in range(len(shots)):
            t0, r = shots[j]
            if t < t0:
                break
            prev = shots[j - 1][1] if j else r
            e = 0.5 - 0.5 * math.cos(math.pi * min(1.0, (t - t0) / 1.1))
            cur = tuple(prev[q] + (r[q] - prev[q]) * e for q in range(2)) + (prev[2] * (r[2] / prev[2]) ** e,)
        x, y, w = cur
        h = w * H / W
        x = min(max(x, w / 2), bw - w / 2)
        y = min(max(y, h / 2), bh - h / 2)
        return x, y, w, h

    pipe = subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", out],
                            stdin=subprocess.PIPE)
    for f in range(int(dur * FPS)):
        t = f / FPS
        x, y, cw, ch = cam(t)
        x0, y0 = x - cw / 2, y - ch / 2
        sc = W / cw
        img = base.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch))).resize((W, H), Image.BILINEAR).convert("RGBA")
        d = ImageDraw.Draw(img, "RGBA")
        T = lambda q: ((q[0] - x0) * sc, (q[1] - y0) * sc)
        # ayaklar: kesikli iz + ok başı ilerler
        for i in range(1, len(sp)):
            prog = _ease((t - (appear[i] - 0.9)) / 1.0)
            if prog <= 0:
                continue
            a = [T(q) for q in arcs[i - 1]]
            m = max(2, int(len(a) * prog))
            d.line(a[:m], fill=col[:3] + (90,), width=max(6, int(12 * k)), joint="curve")
            d.line(a[:m], fill=col, width=max(3, int((4 if EN else 6) * k)), joint="curve")
            jj = m - 1 if prog < 1 else int(len(a) * 0.86)
            (ax, ay), (bx, by) = a[max(0, jj - 3)], a[jj]
            ang = math.atan2(by - ay, bx - ax)
            L = 34 * k
            d.polygon([(bx + 6 * k * math.cos(ang), by + 6 * k * math.sin(ang)),
                       (bx - L * math.cos(ang - 0.5), by - L * math.sin(ang - 0.5)),
                       (bx - L * 0.55 * math.cos(ang), by - L * 0.55 * math.sin(ang)),
                       (bx - L * math.cos(ang + 0.5), by - L * math.sin(ang + 0.5))], fill=col)
        # noktalar + etiketler (ekran koordinatında; yakın etiketler çakışmasın)
        boxes = []
        for i in range(len(sp)):
            p = (t - appear[i]) / 0.35
            if p <= 0:
                continue
            X, Y = T(sp[i])
            r = (10 + 6 * (1 - _ease(p))) * k
            ring = ((t - appear[i]) % 1.6) / 1.6
            rr = r + ring * 50 * k
            if EN:
                d.rectangle([X - rr, Y - rr, X + rr, Y + rr], outline=col[:3] + (int(200 * (1 - ring)),), width=max(1, int(2 * k)))
                d.rectangle([X - r * 0.8, Y - r * 0.8, X + r * 0.8, Y + r * 0.8], fill=col, outline=(242, 242, 244, 255), width=max(1, int(2 * k)))
            else:
                d.ellipse([X - rr, Y - rr, X + rr, Y + rr], outline=RED + (int(200 * (1 - ring)),), width=max(2, int(3 * k)))
                d.ellipse([X - r, Y - r, X + r, Y + r], fill=CREAM + (255,), outline=RED + (255,), width=max(2, int(4 * k)))
            al = int(255 * min(1.0, p))
            name, sub = labs[i]
            if EN:
                la, lo = pts[i]
                sub = sub or f"{abs(la):.2f}°{'N' if la >= 0 else 'S'}  {abs(lo):.2f}°{'E' if lo >= 0 else 'W'}"
            nm = _UP(name)
            wl = max(fl.getlength(nm), fs.getlength(sub) if sub else 0)
            hl = fl.size * 1.1 + (fs.size * 1.4 if sub else 0)
            g = 24 * k
            cands = [(X + g, Y - fl.size * 0.6), (X - g - wl, Y - fl.size * 0.6), (X + g, Y + g * 0.6),
                     (X - g - wl, Y + g * 0.6), (X + g, Y - hl - g), (X - g - wl, Y - hl - g)]
            if X > W * 0.7:
                cands = [cands[1], cands[0], cands[3], cands[2], cands[5], cands[4]]
            pick = None
            for c in cands:
                rb = (c[0], c[1], c[0] + wl, c[1] + hl)
                if all(rb[2] < b[0] or rb[0] > b[2] or rb[3] < b[1] or rb[1] > b[3] for b in boxes) and 0 < c[0] and c[0] + wl < W:
                    pick = c
                    break
            if pick is None:                             # geniş planda üst üste binen etiket yazılmaz (nokta kalır)
                continue
            boxes.append((pick[0], pick[1], pick[0] + wl, pick[1] + hl))
            tx, ty = pick
            d.text((tx + 3 * k, ty + 3 * k), nm, font=fl, fill=(0, 0, 0, int(al * 0.8)))
            d.text((tx, ty), nm, font=fl, fill=((242, 242, 244) if EN else CREAM) + (al,))
            if sub:
                d.text((tx, ty + fl.size * 1.1), (sub.upper() if EN else sub), font=fs,
                       fill=((150, 150, 158, al) if EN else (235, 150, 140, al)))
        # rota üstünde akan nokta (son yer belirdikten sonra)
        if t > appear[-1] + 0.6:
            u = ((t - appear[-1] - 0.6) / 1.1) % len(arcs)
            j, fr = int(u), u - int(u)
            a = arcs[j]
            X, Y = T(a[min(len(a) - 1, int(fr * (len(a) - 1)))])
            r = 8 * k
            d.ellipse([X - r, Y - r, X + r, Y + r], fill=((242, 242, 244, 255) if EN else (255, 210, 120, 255)))
        if title and EN:                             # NOXA: sol üst dosya başlığı (diğer grafiklerle aynı)
            import noxa_grafik as _nx
            sh = Image.new("L", (W, H), 0)
            ImageDraw.Draw(sh).rectangle([0, 0, W * 0.6, 260 * k], fill=170)
            img.alpha_composite(Image.merge("RGBA", (Image.new("L", (W, H), 8),) * 3 + (sh.filter(ImageFilter.GaussianBlur(70 * k)),)))
            _nx.header(ImageDraw.Draw(img), W, k, "ROUTE", title, t)
        elif title:
            dd = ImageDraw.Draw(img, "RGBA")
            dd.rectangle([0, 0, W, 110 * k], fill=(0, 0, 0, 150))
            dd.text((W / 2, 56 * k), _UP(title), font=ft, fill=CREAM + (255,), anchor="mm")
        a = min(1.0, t / 0.4) * min(1.0, (dur - t) / 0.5)
        if a < 1:
            img.putalpha(int(255 * a))
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


# ------------------------------------------------------------------ KONUM: adı geçen yere uçarak yakınlaşma
# Belgesel kanallarındaki "Google Earth yakınlaşması": geniş bölge haritasından adı geçen şehre/ülkeye kesintisiz
# yakınlaşır, ülke kırmızıya boyanır, iğne düşer, etiket yazılır, çevredeki ülke ve büyük şehir adları silik görünür.
# Senaryoda işaret gerekmez: anlatımda yer adı geçtiği anda otomatik çıkar (video_pipeline).

_PROJ = {}


def _proj():
    """Ülke halkalarını bir kez Mercator'a çevirir: [(ülke_no, dizi, (minx, miny, maxx, maxy))]."""
    if "r" not in _PROJ:
        import numpy as np
        countries, _ = _data()
        rings = []
        for ci, c in enumerate(countries):
            for ring in c["r"]:
                a = np.array(ring, dtype=float)
                lat = np.clip(a[:, 1], -80, 80)
                m = np.stack([a[:, 0], np.degrees(np.log(np.tan(np.pi / 4 + np.radians(lat) / 2)))], 1)
                rings.append((ci, m, (m[:, 0].min(), m[:, 1].min(), m[:, 0].max(), m[:, 1].max())))
        _PROJ["r"] = rings
    return _PROJ["r"]


def _country_of(lat, lon):
    countries, _ = _data()
    for ci, c in enumerate(countries):
        for ring in c["r"]:
            if _inside(lon, lat, ring):
                return ci
    return None


def place_info(name):
    """Yer adı -> dict(ad, lat, lon, ulke_no, ulke_adi, tur('ulke'|'sehir')) ya da None."""
    ll = locate(name)
    if ll is None:
        return None
    countries, _ = _data()
    a = _ascii(name.split("'")[0])
    for ci, c in enumerate(countries):
        if _ascii(c["ad"]) == a or _ascii(c["en"]) == a:
            return {"ad": name, "lat": ll[0], "lon": ll[1], "ci": ci, "ulke": c["en" if _en() else "ad"], "tur": "ulke"}
    ci = _country_of(*ll)
    big = ll in [(35.0, 38.5), (33.2, 43.7), (32.4, 53.7), (33.9, 67.7), (23.6, -102.5), (4.6, -74.1), (-14.2, -51.9), (-1.8, -78.2)]
    return {"ad": name, "lat": ll[0], "lon": ll[1], "ci": ci,
            "ulke": (countries[ci]["en" if _en() else "ad"] if ci is not None else ""), "tur": "ulke" if big else "sehir"}


def _country_span(ci):
    xs0, ys0, xs1, ys1 = [], [], [], []
    for cj, m, (a, b, c, d) in _proj():
        if cj == ci and (c - a) < 300:
            xs0.append(a); ys0.append(b); xs1.append(c); ys1.append(d)
    if not xs0:
        return 10.0
    # en büyük parça (anakara) yeter: denizaşırı adalar görünümü büyütmesin
    return max(min(max(c - a, d - b) for a, b, c, d in [(min(xs0), min(ys0), max(xs1), max(ys1))]), 3.0)


def _csize(ci):
    if "sz" not in _PROJ:
        sz = {}
        for cj, m, (a, b, c, d) in _proj():
            if c - a < 300:
                sz[cj] = max(sz.get(cj, 0), max(c - a, d - b))
        _PROJ["sz"] = sz
    return _PROJ["sz"].get(ci, 0)


def render_pin(name, dur, W, H, out, sub=""):
    """Tek yere yakınlaşan konum klibi (şeffaf kenarlı, giriş-çıkışta yumuşak geçiş)."""
    import numpy as np
    info = place_info(name)
    if info is None:
        raise ValueError("yer bulunamadı: " + name)
    EN = _en()
    countries, cities = _data()
    k = W / 1920
    sea, land, hot, border = (SEA, LAND, LAND_HOT, BORDER)
    accent = RED
    if EN:
        sea, land, hot, border, accent = (9, 9, 11), (30, 30, 35), (92, 18, 24), (54, 54, 60), (200, 22, 30)
    tx, ty = _merc(info["lat"], info["lon"])
    if info["tur"] == "ulke" and info["ci"] is not None:
        end_span = min(70.0, _country_span(info["ci"]) * 2.4)
    else:
        end_span = 7.0
    start_span = min(150.0, max(end_span * 9, 70.0))
    # kamera hedefin biraz soluna bakar: etiket sağda yer bulsun
    off = 0.10
    SS = 2 if W <= 1920 else 1                         # kenar yumuşatma için 2x çizip küçült
    w2, h2 = W * SS, H * SS
    rings = _proj()
    # sabit katmanlar
    vig = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vig).ellipse([-W * 0.25, -H * 0.35, W * 1.25, H * 1.35], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(W / 10))
    dark = Image.new("RGB", (W, H), (4, 5, 7))
    if EN:
        fN = ImageFont.truetype(os.path.join(HERE, "fonts", "Montserrat-ExtraBold.ttf"), int(64 * k))
        fS = ImageFont.truetype(os.path.join(HERE, "fonts", "NoxaMono.ttf"), int(24 * k))
        fC = ImageFont.truetype(os.path.join(HERE, "fonts", "Montserrat-SemiBold.ttf"), int(22 * k * SS))
        fc = ImageFont.truetype(os.path.join(HERE, "fonts", "NoxaMono.ttf"), int(17 * k * SS))
    else:
        fN = ImageFont.truetype(FB, int(92 * k))
        fS = ImageFont.truetype(FS, int(30 * k))
        fC = ImageFont.truetype(FB, int(30 * k * SS))
        fc = ImageFont.truetype(FS, int(18 * k * SS))
    # çevredeki büyük şehirler (son görünümde silik nokta + ad)
    near = []
    for c in cities:
        mx, my = _merc(c[3], c[4])
        if abs(mx - tx) < end_span * 0.7 and abs(my - ty) < end_span * 0.4 and c[5] > 150000 \
                and (abs(c[3] - info["lat"]) + abs(c[4] - info["lon"])) > end_span * 0.06:
            near.append((c[5], c[0] if not EN else (c[1] or c[0]), mx, my))
    near_ok = []
    for it in sorted(near, reverse=True):
        if all(abs(it[2] - o[2]) + abs(it[3] - o[3]) > end_span * 0.12 for o in near_ok):
            near_ok.append(it)
    near = near_ok[:6]
    total = int(dur * FPS)
    zoom_end = min(dur * 0.62, 2.8)
    pipe = subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", out],
                            stdin=subprocess.PIPE)
    label = _UP(info["ad"].split("'")[0])
    subl = sub or (info["ulke"] if info["tur"] == "sehir" else "")
    coord = f"{abs(info['lat']):.2f}°{'N' if info['lat'] >= 0 else 'S'}  {abs(info['lon']):.2f}°{'E' if info['lon'] >= 0 else 'W'}"
    for f in range(total):
        t = f / FPS
        p = t / zoom_end
        e = 0.5 - 0.5 * math.cos(math.pi * min(1.0, p)) if p < 1 else 1.0
        span = start_span * (end_span / start_span) ** e
        if p >= 1:                                       # yakınlaşma bitince çok yavaş kayma
            span = end_span * (1 - 0.06 * (t - zoom_end) / max(0.1, dur - zoom_end))
        vw, vh = span, span * H / W
        cx = tx + vw * off * min(1.0, e * 1.2)
        cy = ty + vh * 0.02
        x0, y1 = cx - vw / 2, cy + vh / 2
        sx, sy = w2 / vw, h2 / vh
        img = Image.new("RGB", (w2, h2), sea)
        d = ImageDraw.Draw(img)
        hot_a = min(1.0, max(0.0, (t - zoom_end * 0.55) / 0.6))
        hot_c = tuple(int(land[i] + (hot[i] - land[i]) * hot_a) for i in range(3))
        for ci, m, (a, b, c, dd) in rings:
            if c < x0 or a > x0 + vw or dd < cy - vh / 2 or b > y1:
                continue
            pts = np.empty_like(m)
            pts[:, 0] = (m[:, 0] - x0) * sx
            pts[:, 1] = (y1 - m[:, 1]) * sy
            if len(pts) > 400 and span > 40:
                pts = pts[::max(1, len(pts) // 400)]
            d.polygon([tuple(q) for q in pts], fill=hot_c if ci == info["ci"] else land, outline=border,
                      width=max(1, SS))
        # ızgara
        step = 2 if span < 12 else (10 if span < 50 else 20)
        gc = tuple(min(255, v + 7) for v in sea)
        lon = math.floor(x0 / step) * step
        while lon < x0 + vw:
            X = (lon - x0) * sx
            d.line([X, 0, X, h2], fill=gc, width=SS)
            lon += step
        lat_ = math.floor((cy - vh / 2) / step) * step
        while lat_ < y1:
            Yg = (y1 - lat_) * sy
            d.line([0, Yg, w2, Yg], fill=gc, width=SS)
            lat_ += step
        # ülke adları (geniş görünümde) ve yakın şehirler (yakın görünümde)
        if span > end_span * 1.3:
            la = int(110 * min(1.0, (span / end_span - 1.3) / 2))
            taken = []
            for ci, c in enumerate(countries):
                if ci == info["ci"] or _csize(ci) < span * 0.05:
                    continue
                mx, my = _merc(c["ly"], c["lx"])
                X, Y = (mx - x0) * sx, (y1 - my) * sy
                if 60 * SS < X < w2 - 60 * SS and 60 * SS < Y < h2 - 60 * SS:
                    nm = _UP(c["en" if EN else "ad"])
                    lw = fC.getlength(nm)
                    box = (X - lw / 2 - 8 * SS, Y - 20 * SS, X + lw / 2 + 8 * SS, Y + 20 * SS)
                    if any(not (box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3]) for b in taken):
                        continue
                    if lw < 0.16 * w2 and abs(X - (tx - x0) * sx) + abs(Y - (y1 - ty) * sy) > 120 * SS:
                        taken.append(box)
                        d.text((X, Y), nm, font=fC, fill=tuple(min(255, int(v + la * 0.6)) for v in land), anchor="mm")
        img = img.resize((W, H), Image.LANCZOS) if SS > 1 else img
        img = Image.composite(img, dark, vig)
        fr = img.convert("RGBA")
        d = ImageDraw.Draw(fr, "RGBA")
        X, Y = (tx - x0) / vw * W, (y1 - ty) / vh * H
        if t > zoom_end * 0.7:
            na = min(1.0, (t - zoom_end * 0.7) / 0.6)
            for _, nm, mx, my in near:
                nx, ny = (mx - x0) / vw * W, (y1 - my) / vh * H
                if 0 < nx < W and 0 < ny < H and not (X - 140 * k < nx < X + 520 * k and Y - 260 * k < ny < Y + 70 * k):
                    r = 4 * k
                    d.ellipse([nx - r, ny - r, nx + r, ny + r], fill=(150, 150, 158, int(170 * na)))
                    d.text((nx + 10 * k, ny), nm if EN else nm, font=fc.font_variant(size=int(18 * k)) if SS > 1 else fc,
                           fill=(150, 150, 158, int(170 * na)), anchor="lm")
        # iğne: yukarıdan düşer, sekip oturur, dalga yayar
        tp = t - zoom_end * 0.85
        if tp > 0:
            drop = 1 - _ease(tp / 0.35)
            bounce = abs(math.sin(min(1.0, tp / 0.55) * math.pi * 2)) * (1 - min(1.0, tp / 0.55)) * 10 * k
            py = Y - drop * 140 * k - bounce
            ring = (tp % 1.4) / 1.4
            rr = (14 + ring * 48) * k
            if EN:
                d.rectangle([X - rr, Y - rr, X + rr, Y + rr], outline=accent + (int(220 * (1 - ring)),), width=max(2, int(3 * k)))
                s = 13 * k
                d.line([X, py - 70 * k, X, py], fill=(242, 242, 244, 255), width=max(2, int(3 * k)))
                d.rectangle([X - s, py - 70 * k - s, X + s, py - 70 * k + s], fill=accent + (255,), outline=(242, 242, 244, 255), width=max(2, int(3 * k)))
            else:
                d.ellipse([X - rr, Y - rr * 0.5, X + rr, Y + rr * 0.5], outline=accent + (int(220 * (1 - ring)),), width=max(2, int(3 * k)))
                R = 34 * k
                hy = py - 80 * k
                d.polygon([(X - R * 0.86, hy + R * 0.5), (X + R * 0.86, hy + R * 0.5), (X, py)], fill=accent + (255,))
                d.ellipse([X - R, hy - R, X + R, hy + R], fill=accent + (255,))
                d.ellipse([X - R * 0.42, hy - R * 0.42, X + R * 0.42, hy + R * 0.42], fill=CREAM + (255,))
        # etiket: iğnenin sağında, çizgiyle bağlı; harfler sırayla yazılır
        tl = t - zoom_end * 0.95
        if tl > 0:
            la = min(1.0, tl / 0.3)
            n = max(1, int(len(label) * min(1.0, tl / 0.5)))
            lx, ly = X + 90 * k, Y - 200 * k
            if lx + fN.getlength(label) > W - 60 * k:
                lx = X - 70 * k - fN.getlength(label)
            ly = max(60 * k, ly)
            d.line([X + (8 if lx > X else -8) * k, Y - 80 * k, lx + (0 if lx > X else fN.getlength(label)), ly + fN.size * 1.05],
                   fill=(242, 242, 244, int(200 * la)) if EN else CREAM + (int(200 * la),), width=max(2, int(2 * k)))
            d.text((lx + 4 * k, ly + 4 * k), label[:n], font=fN, fill=(0, 0, 0, int(200 * la)))
            d.text((lx, ly), label[:n], font=fN, fill=((242, 242, 244) if EN else CREAM) + (int(255 * la),))
            bar_w = fN.getlength(label) * min(1.0, tl / 0.5)
            yb = ly + fN.size * 1.05
            d.rectangle([lx, yb, lx + bar_w, yb + 5 * k], fill=accent + (int(255 * la),))
            ts = tl - 0.4
            if ts > 0:
                sa = int(255 * min(1.0, ts / 0.3))
                s1 = _UP(subl) if (subl and not EN) else subl.upper()
                line2 = (s1 + "   " if s1 else "") + coord if EN else s1
                if line2:
                    nn = max(1, int(len(line2) * min(1.0, ts / 0.6)))
                    d.text((lx, yb + 16 * k), line2[:nn], font=fS, fill=((150, 150, 158) if EN else (235, 150, 140)) + (sa,))
                if not EN:
                    d.text((lx, yb + 16 * k + fS.size * 1.3), coord[:max(1, int(len(coord) * min(1.0, ts / 0.8)))],
                           font=ImageFont.truetype(FS, int(22 * k)), fill=(170, 170, 176, int(sa * 0.8)))
        a = min(1.0, t / 0.35) * min(1.0, (dur - t) / 0.45)
        if a < 1:
            fr.putalpha(int(255 * a))
        pipe.stdin.write(fr.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out


# yer adı sanılabilecek sıradan sözcükler / kişi adları (yanlış harita çıkmasın)
_STOP = {"van", "ordu", "mut", "bar", "para", "batman", "of", "siirt", "nice", "reading", "mobile", "split", "bath",
         "victoria", "florence", "aurora", "santa", "san", "sale", "como", "eden", "most", "lima", "may", "union",
         "independence", "liberty", "concord", "faith", "hope", "march", "jordan", "chad", "georgia", "turkey",
         "kale", "hilal", "deniz", "derin", "umut", "yaman", "aydın", "barış", "bayburt"}


def mentions(words, times, t_from, t_to, skip=(), gap=18.0, limit=7):
    """Anlatımda geçen yer adları: [(saniye, yer_adı)]; her yer bir kez, büyük harfle başlayan özel ad olarak.
    words/times: altyazı kelimeleri ve zamanları. skip: kişi adlarının parçaları gibi yok sayılacak sözcükler."""
    skip = {_ascii(s) for s in skip}
    if not _en():
        skip |= {"turkiye", "turkey"}                  # Türk izleyiciye Türkiye haritası bilgi vermez
    tt = [x[0] if isinstance(x, (tuple, list)) else x for x in times]
    seen, out, last = set(), [], -99.0
    for i, w in enumerate(words):
        if tt[i] < t_from or tt[i] > t_to:
            continue
        raw = w.strip(".,;:!?…\"“”()")
        if not raw or not raw[0].isupper():
            continue
        prev = words[i - 1].strip() if i else "."
        sent_start = (not prev) or prev[-1] in ".!?:…\"”"
        cands = []
        if i + 1 < len(words):
            n2 = words[i + 1].strip(".,;:!?…\"“”()")
            if n2[:1].isupper():
                cands.append(raw + " " + n2.split("'")[0].split("’")[0])
        cands.append(raw.split("'")[0].split("’")[0])
        for c in cands:
            key = _ascii(c)
            if key in seen or key in _STOP or key in skip or len(key) < 3:
                continue
            if sent_start and _n(c) not in ALIAS and not any(_ascii(x["ad"]) == key or _ascii(x["en"]) == key for x in _data()[0]):
                continue
            info = None
            try:
                if _n(c) in ALIAS or any(_ascii(x["ad"]) == key or _ascii(x["en"]) == key for x in _data()[0]):
                    info = place_info(c)
                else:                                  # şehir veritabanı: yalnız büyük şehirler
                    big = [x for x in _data()[1] if (_ascii(x[0]) == key or _ascii(x[1] or "") == key) and x[5] >= 250000]
                    info = place_info(c) if big else None
            except Exception:
                info = None
            if info:
                seen.add(key)
                if tt[i] - last >= gap:
                    out.append((tt[i], c))
                    last = tt[i]
                break
        if len(out) >= limit:
            break
    return out
