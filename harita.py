"""Animasyonlu harita: [HARİTA: İzmir > Malta > Kıbrıs > Dubai]
Koyu bir dünya haritası; kamera rotanın tamamını görecek şekilde yavaşça yakınlaşır, her yer adı söylendiği anda
nabız atan bir noktayla belirir, yerler arasına kavisli kırmızı rota çizilir ve rota boyunca bir nokta akar.
Belgesel kanallarındaki (Johnny Harris, Vox tarzı) rota haritalarının sade bir karşılığı."""
import json
import math
import os
import subprocess

from PIL import Image, ImageDraw, ImageFilter, ImageFont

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
}


def _n(s):
    s = s.lower().replace("I", "ı").replace("İ", "i").strip(" .,'’")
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
    """Yer adını (enlem, boylam)'a çevirir; bulunamazsa None."""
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
    """places: ["İzmir", "Malta: ödeme şirketi", ...]; appear: her yerin görünme saniyesi (klibe göre)."""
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
    # büyük taban harita: bitişte rota ekranı doldursun, başta biraz daha geniş görünsün (yavaş yakınlaşma)
    S = 1.35
    bw, bh = int(W * S), int(H * S)
    vspan = span * S
    view = (cx - vspan / 2, cy - vspan * H / W / 2, cx + vspan / 2, cy + vspan * H / W / 2)
    base, P = _base(view, bw, bh, pts)
    sp = [P(lo, la) for la, lo in pts]
    arcs = [_arc(sp[i - 1], sp[i]) for i in range(1, len(sp))]
    k = W / 1920
    EN = _en()
    fl = ImageFont.truetype(FB, int(50 * k * S))
    fs = ImageFont.truetype(FS, int(24 * k * S))
    ft = ImageFont.truetype(FB, int(64 * k))
    if EN:
        fl = ImageFont.truetype(os.path.join(HERE, "fonts", "Montserrat-ExtraBold.ttf"), int(38 * k * S))
        fs = ImageFont.truetype(os.path.join(HERE, "fonts", "NoxaMono.ttf"), int(20 * k * S))
    # etiket yerleri: yakın noktalarda yazılar üst üste binmesin (sağ-üst, sağ-alt, sol-üst, sol-alt dene)
    lpos, boxes = [], []
    for i, (x, y) in enumerate(sp):
        name, sub = labs[i]
        wl = max(fl.getlength(name.upper()), fs.getlength(sub) if sub else 0)
        hl = (52 + (34 if sub else 0)) * k * S
        g = 22 * k * S
        cands = [(x + g, y - 30 * k * S), (x + g, y + 14 * k * S), (x - g - wl, y - 30 * k * S), (x - g - wl, y + 14 * k * S),
                 (x + g, y - 30 * k * S - hl), (x - g - wl, y + 14 * k * S + hl)]
        if x > bw * 0.72:
            cands = cands[2:4] + cands[:2] + cands[4:]
        pick = cands[0]
        for c in cands:
            r = (c[0], c[1], c[0] + wl, c[1] + hl)
            if all(r[2] < b[0] or r[0] > b[2] or r[3] < b[1] or r[1] > b[3] for b in boxes):
                pick = c
                break
        boxes.append((pick[0], pick[1], pick[0] + wl, pick[1] + hl))
        lpos.append(pick)
    pipe = subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", out],
                            stdin=subprocess.PIPE)
    for f in range(int(dur * FPS)):
        t = f / FPS
        frame = base.copy()
        d = ImageDraw.Draw(frame, "RGBA")
        for i in range(1, len(sp)):
            prog = _ease((t - (appear[i] - 0.9)) / 0.9)
            if prog <= 0:
                continue
            a = arcs[i - 1]
            m = max(2, int(len(a) * prog))
            d.line(a[:m], fill=((200, 22, 30) if EN else RED) + (255,), width=max(2, int((3 if EN else 5) * k * S)), joint="curve")
        for i, (x, y) in enumerate(sp):
            p = (t - appear[i]) / 0.35
            if p <= 0:
                continue
            r = (9 + 5 * (1 - _ease(p))) * k * S
            ring = ((t - appear[i]) % 1.6) / 1.6
            rr = r + ring * 46 * k * S
            if EN:                                   # NOXA: kare işaret + kare dalga (logo ile aynı biçim)
                d.rectangle([x - rr, y - rr, x + rr, y + rr], outline=(200, 22, 30, int(200 * (1 - ring))), width=max(1, int(2 * k * S)))
                d.rectangle([x - r * 0.8, y - r * 0.8, x + r * 0.8, y + r * 0.8], fill=(200, 22, 30, 255), outline=(242, 242, 244, 255), width=max(1, int(2 * k * S)))
            else:
                d.ellipse([x - rr, y - rr, x + rr, y + rr], outline=RED + (int(200 * (1 - ring)),), width=max(2, int(3 * k * S)))
                d.ellipse([x - r, y - r, x + r, y + r], fill=CREAM + (255,), outline=RED + (255,), width=max(2, int(4 * k * S)))
            al = int(255 * min(1.0, p))
            name, sub = labs[i]
            tx, ty = lpos[i]
            if EN:
                la, lo = pts[i]
                sub = sub or f"{abs(la):.2f}°{'N' if la >= 0 else 'S'}  {abs(lo):.2f}°{'E' if lo >= 0 else 'W'}"
            d.text((tx + 3, ty + 3), _UP(name), font=fl, fill=(0, 0, 0, int(al * 0.8)))
            d.text((tx, ty), _UP(name), font=fl, fill=((242, 242, 244) if EN else CREAM) + (al,))
            if sub:
                d.text((tx, ty + 52 * k * S), (sub.upper() if EN else sub), font=fs, fill=((150, 150, 158, al) if EN else (235, 150, 140, al)))
        # rota üstünde akan nokta (son yer belirdikten sonra)
        if t > appear[-1] + 0.3:
            u = ((t - appear[-1] - 0.3) / 1.1) % len(arcs)
            j, fr = int(u), u - int(u)
            a = arcs[j]
            x, y = a[min(len(a) - 1, int(fr * (len(a) - 1)))]
            r = 8 * k * S
            d.ellipse([x - r, y - r, x + r, y + r], fill=((242, 242, 244, 255) if EN else (255, 210, 120, 255)))
        # kamera: tüm süre boyunca S -> 1 yakınlaşma
        z = 1 + (S - 1) * (1 - _ease(t / max(1.0, dur * 0.85)))
        cw, ch = bw / z, bh / z
        crop = frame.crop((int((bw - cw) / 2), int((bh - ch) / 2), int((bw + cw) / 2), int((bh + ch) / 2))).resize((W, H), Image.BILINEAR)
        img = crop.convert("RGBA")
        if title and EN:                             # NOXA: sol üst dosya başlığı (diğer grafiklerle aynı)
            import noxa_grafik as _nx
            dd = ImageDraw.Draw(img)
            sh = Image.new("L", (W, H), 0)
            ImageDraw.Draw(sh).rectangle([0, 0, W * 0.6, 260 * k], fill=170)
            img.alpha_composite(Image.merge("RGBA", (Image.new("L", (W, H), 8),) * 3 + (sh.filter(ImageFilter.GaussianBlur(70 * k)),)))
            dd = ImageDraw.Draw(img)
            _nx.header(dd, W, k, "ROUTE", title, t)
        elif title:
            dd = ImageDraw.Draw(img)
            dd.rectangle([0, 0, W, 110 * k], fill=(0, 0, 0, 150))
            dd.text((W / 2, 56 * k), _UP(title), font=ft, fill=CREAM + (255,), anchor="mm")
        a = min(1.0, t / 0.4) * min(1.0, (dur - t) / 0.5)
        if a < 1:
            img.putalpha(int(255 * a))
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    pipe.wait()
    return out
