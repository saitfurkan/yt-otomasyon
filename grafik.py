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


def render_stamp(text, W, H, out, dur=3.8):
    """Sol altta, altyazının üstünde daktilo gibi yazılan dosya damgası; önünde kırmızı çizgi."""
    k = W / 1920
    font = ImageFont.truetype(FB, int(64 * k))
    frames = int(dur * FPS)
    pipe = subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", out],
                            stdin=subprocess.PIPE)
    x0, y0 = 90 * k, H * 0.12
    for f in range(frames):
        t = f / FPS
        nchar = int(len(text) * min(1.0, t / max(0.5, len(text) * 0.035)))
        a = min(1.0, (dur - t) / 0.4)
        shown = text[:nchar] + ("|" if nchar < len(text) and int(t * 8) % 2 == 0 else "")

        def draw(d, shown=shown, t=t):
            h = 70 * k * min(1.0, t / 0.2)
            d.rectangle([x0, y0 - h / 2, x0 + 8 * k, y0 + h / 2], fill=RED + (255,))
            d.text((x0 + 28 * k, y0), shown, font=font, fill=CREAM + (255,), anchor="lm")
        img = _shadowed(W, H, draw, 12 * k)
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
