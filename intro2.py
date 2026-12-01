"""Son Tanık girişi, 2. nesil: hızlı kesmeler, olay yeri flaşı, modern kalın yazı, harf harf giriş, RGB kayması, ışık süpürmesi.
Üç fikir (her biri "son tanık kim?" sorusuna bir cevap):
  G  Göz      : olay yerinin delilleri flaş flaş geçer, sonda bir göz; göz bebeğinde polis ışıkları. Tanık = izleyen göz.
  S  Şerit    : olay yeri fotoğrafları, sonda ekranı enlemesine kesen sarı olay yeri şeridi; şeridin üstünde SON TANIK.
  K  Kamera   : güvenlik kamerası kaydı (saat damgası, REC, tarama çizgileri, bozulma); kayıt bozulup başlığa döner. Tanık = kamera.
Kareler numpy/Pillow ile çizilir (1920x1080), ffmpeg 4K'ya büyütür ve giriş sesini ekler."""
import json
import math
import os
import random
import subprocess
import sys
import time
import urllib.request

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.join(HERE, "brand", "intro")
WORK = os.path.join(HERE, "intro_work")
os.makedirs(OUT, exist_ok=True)
os.makedirs(WORK, exist_ok=True)
FPS, D = 30, 6.0
W, H = 1920, 1080
F_TITLE = os.path.join(HERE, "fonts", "BebasNeue-Regular.ttf")
F_SUB = os.path.join(HERE, "fonts", "Montserrat.ttf")
RED = (214, 40, 40)
YEL = (245, 200, 20)
UA = "Mozilla/5.0"

PHOTO = ("cinematic photograph, photorealistic, harsh forensic camera flash lighting, deep black background, high contrast, "
         "sharp focus, film grain, no people facing camera, no text, no letters, no logos, no watermark")
CCTV = ("security camera footage still, high angle wide lens, monochrome greenish night vision, low light noise, "
        "no text, no timestamp, no letters, no logos")

KONSEPT = {
    "G": ("Göz: son tanık izleyen göz",
          ["a single yellow forensic evidence marker cone standing on a wet dark street at night, the marker is blank",
           "a broken wristwatch lying face up on wet asphalt, cracked glass, stopped hands, centered",
           "a security camera mounted on a dark brick wall at night in the rain, a tiny red light glowing, centered",
           "an overturned wooden chair in an empty dark room, a flashlight beam crossing it, centered",
           "extreme macro close-up of a human eye in darkness, the pupil and iris reflecting red and blue police lights, "
           "wet eyelashes, perfectly centered, cinematic"], PHOTO),
    "S": ("Şerit: olay yeri şeridiyle açılan başlık",
          ["police car emergency lights blurred red and blue in heavy rain at night, bokeh, wet street",
           "a gloved forensic investigator hand holding a small blank transparent evidence bag with a key inside, flash",
           "muddy footprints leading away on a dark wet floor, forensic flash, top view",
           "a half open door in a dark apartment hallway, thin light leaking from inside, centered",
           "a dark empty apartment corridor at night lit by red and blue police lights from a window, deep perspective, "
           "centered, no tape"], PHOTO),
    "K": ("Kamera: son tanık güvenlik kamerası",
          ["an empty underground parking garage at night seen from a ceiling corner",
           "a long empty apartment hallway seen from a ceiling corner",
           "a lone silhouetted person in a long coat walking away under a single street lamp, seen from above",
           "a door slowly closing at the end of a dark corridor, seen from a ceiling corner",
           "close-up of a dome security camera lens on a dark ceiling, its glass reflecting the room, centered"], CCTV),
}
CUTS = [0.0, 0.85, 1.65, 2.45, 3.2]
WALL = os.path.join(OUT, "kapak_K1_ham.jpg")          # beğenilen kanal kapağı arka planı (dosya duvarı)
# duvardaki yakın planlar (2560x1440 görselde merkez x, y ve genişlik); sonda tüm duvar, başlık ortadaki siyah panoya
WALL_SHOTS = [(560, 480, 560), (1270, 330, 640), (860, 1200, 600), (1570, 1210, 520)]
BOARD = (1275, 695)          # plan başlangıçları; son plan 3.2'den sona kadar
T_TITLE = 3.45


def bfl(prompt, dest, style):
    if os.path.exists(dest):
        return dest
    key = os.environ["BFL_API_KEY"].strip()
    hdr = {"x-key": key, "accept": "application/json", "Content-Type": "application/json", "User-Agent": UA}
    body = {"prompt": prompt + ", " + style, "width": 1920, "height": 1088, "output_format": "jpeg"}
    for _ in range(3):
        try:
            job = json.load(urllib.request.urlopen(urllib.request.Request("https://api.bfl.ai/v1/flux-2-pro",
                            data=json.dumps(body).encode(), method="POST", headers=hdr), timeout=60))
            poll = job.get("polling_url")
            for _ in range(100):
                time.sleep(2)
                res = json.load(urllib.request.urlopen(urllib.request.Request(poll, headers=hdr), timeout=60))
                st = res.get("status")
                if st == "Ready":
                    open(dest, "wb").write(urllib.request.urlopen(res["result"]["sample"], timeout=120).read())
                    return dest
                if st not in ("Pending", "Processing", "Queued", None):
                    print("bfl:", st)
                    break
        except Exception as e:
            print("bfl hata:", str(e)[:200])
            time.sleep(4)
    return None


# ---------------------------------------------------------------- çizim yardımcıları
def prep(path, mono=False):
    im = Image.open(path).convert("RGB")
    im = im.resize((int(W * 1.18), int(W * 1.18 * im.height / im.width)), Image.LANCZOS)
    if mono:
        g = im.convert("L")
        im = Image.merge("RGB", (g.point(lambda v: int(v * 0.78)), g, g.point(lambda v: int(v * 0.8))))
    else:
        im = ImageEnhance.Contrast(im).enhance(1.12)
        im = ImageEnhance.Color(im).enhance(0.85)
    return im


def kenburns(im, p, direction):
    """p: 0..1 plan içindeki ilerleme. Hızlı itiş (yakınlaşma) + hafif kayma."""
    z = 1.0 + 0.10 * p
    cw, ch = int(W / z * 1.0), int(H / z * 1.0)
    cx = im.width / 2 + direction * 40 * p
    cy = im.height / 2
    box = (int(cx - cw / 2), int(cy - ch / 2), int(cx + cw / 2), int(cy + ch / 2))
    return im.crop(box).resize((W, H), Image.BILINEAR)


def rgb_split(im, amt):
    if amt < 1:
        return im
    r, g, b = im.split()
    r = ImageChops.offset(r, int(amt), 0)
    b = ImageChops.offset(b, -int(amt), 0)
    return Image.merge("RGB", (r, g, b))


def vignette():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((x - W / 2) / (W * 0.62)) ** 2 + ((y - H / 2) / (H * 0.62)) ** 2)
    v = np.clip(1.15 - d * 0.75, 0.25, 1)
    return v[..., None]


VIG = None


def grain(arr, amt=10):
    return np.clip(arr + np.random.normal(0, amt, arr.shape[:2])[..., None], 0, 255)


def text_layer(txt, font, fill, tracking=0, glow=0):
    """Harf aralıklı yazıyı ayrı RGBA katmanında harf harf döndürür: [(harf_katmanı, x)]."""
    widths = [font.getlength(c) for c in txt]
    total = sum(widths) + tracking * (len(txt) - 1)
    x = (W - total) / 2
    out = []
    for c, w in zip(txt, widths):
        out.append((c, x, w))
        x += w + tracking
    return out


def draw_title(frame, t, concept, size=300, yc=None):
    """Modern başlık: harfler sırayla büyükten küçüğe, bulanıktan nete iner; kırmızı çizgi soldan açılır; ışık süpürür."""
    if t < T_TITLE:
        return frame
    k = t - T_TITLE
    big = ImageFont.truetype(F_TITLE, size)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    txt = "SON TANIK"
    letters = text_layer(txt, big, None, tracking=int(size * 0.09))
    yc = yc or H * 0.47
    for i, (c, x, w) in enumerate(letters):
        if c == " ":
            continue
        lk = k - i * 0.055
        if lk <= 0:
            continue
        p = min(1.0, lk / 0.32)
        e = 1 - (1 - p) ** 3
        s = 1.6 - 0.6 * e
        a = int(255 * min(1, lk / 0.18))
        f = ImageFont.truetype(F_TITLE, max(10, int(size * s)))
        L = Image.new("RGBA", (int(w * 2.2) + 40, 700), (0, 0, 0, 0))
        col = RED if i < 3 else (245, 242, 236)          # SON kırmızı, TANIK beyaz
        ImageDraw.Draw(L).text((L.width / 2, 350), c, font=f, fill=col + (a,), anchor="mm")
        if e < 0.95:
            L = L.filter(ImageFilter.GaussianBlur(10 * (1 - e)))
        lay.alpha_composite(L, (int(x + w / 2 - L.width / 2), int(yc - 350)))
    # ince kırmızı çizgi: yazının altında ortadan iki yana açılır
    lk = k - 0.55
    if lk > 0:
        e = 1 - (1 - min(1.0, lk / 0.35)) ** 3
        half = int(size * 1.7 * e)
        d.rectangle([W / 2 - half, yc + size * 0.48, W / 2 + half, yc + size * 0.48 + max(3, size // 50)], fill=RED + (255,))
    # ışık süpürmesi (yazının üstünden geçen parlak şerit)
    sk = k - 0.9
    if 0 < sk < 0.6:
        sx = -300 + (W + 600) * (sk / 0.6)
        sweep = Image.new("L", (W, H), 0)
        ImageDraw.Draw(sweep).polygon([(sx, 0), (sx + 120, 0), (sx - 80, H), (sx - 200, H)], fill=150)
        sweep = sweep.filter(ImageFilter.GaussianBlur(40))
        alpha = lay.split()[3]
        shine = Image.new("RGBA", (W, H), (255, 255, 255, 0))
        shine.putalpha(ImageChops.multiply(sweep, alpha))
        lay.alpha_composite(shine)
    # başlığın arkasında yumuşak gölge
    sh = lay.split()[3].filter(ImageFilter.GaussianBlur(24)).point(lambda v: int(v * 0.85))
    base = frame.convert("RGBA")
    base.alpha_composite(Image.merge("RGBA", (Image.new("L", (W, H), 0),) * 3 + (sh,)))
    base.alpha_composite(lay)
    rs = max(0.0, 14 * (1 - k / 0.5))           # başlık girerken RGB kayması
    return rgb_split(base.convert("RGB"), rs)


def tape(frame, t):
    """Sarı olay yeri şeridi: soldan hızla girip ekranı çapraz keser, üstünde tekrar eden 'SON TANIK'."""
    k = t - (T_TITLE - 0.35)
    if k < 0:
        return frame
    e = 1 - (1 - min(1.0, k / 0.35)) ** 3
    band = Image.new("RGBA", (int(W * 1.6), 120), YEL + (255,))
    bd = ImageDraw.Draw(band)
    f = ImageFont.truetype(F_TITLE, 84)
    x = -((t * 140) % 520)
    while x < band.width:
        bd.text((x, 60), "SON TANIK  •  OLAY YERİ  •", font=f, fill=(15, 15, 15, 255), anchor="lm")
        x += 1040
    for band_y, ang, dirn in ((H * 0.80, -8, 1), (H * 0.18, 6, -1)):
        b = band.rotate(ang, expand=True, resample=Image.BICUBIC)
        off = int((1 - e) * W * 1.3) * dirn
        fr = frame.convert("RGBA")
        fr.alpha_composite(b, (int(W / 2 - b.width / 2 - off), int(band_y - b.height / 2)))
        frame = fr.convert("RGB")
    return frame


def cctv_hud(frame, t):
    d = ImageDraw.Draw(frame)
    f = ImageFont.truetype(F_SUB, 38)
    sec = 3 * 3600 + 14 * 60 + 7 + t
    stamp = "29.11.2026  %02d:%02d:%02d" % (sec // 3600, (sec % 3600) // 60, sec % 60)
    d.text((70, 60), "CAM 04", font=f, fill=(235, 235, 235))
    d.text((W - 70, 60), stamp, font=f, fill=(235, 235, 235), anchor="ra")
    if int(t * 2) % 2 == 0:
        d.ellipse([70, H - 110, 106, H - 74], fill=RED)
    d.text((122, H - 92), "REC", font=f, fill=(235, 235, 235), anchor="lm")
    arr = np.asarray(frame).astype(np.float32)
    arr[::3] *= 0.82                                    # tarama çizgileri
    return Image.fromarray(arr.astype(np.uint8))


def glitch(frame, amt):
    if amt <= 0:
        return frame
    arr = np.asarray(frame).copy()
    for _ in range(int(6 * amt) + 1):
        y = random.randint(0, H - 40)
        h = random.randint(8, 60)
        arr[y:y + h] = np.roll(arr[y:y + h], random.randint(-int(120 * amt), int(120 * amt)), axis=1)
    return rgb_split(Image.fromarray(arr), 18 * amt)


def render(tag, imgs, wav, out):
    global VIG
    VIG = vignette()
    mono = tag == "K"
    shots = [prep(p, mono) for p in imgs]
    random.seed(7)
    np.random.seed(7)
    raw = os.path.join(WORK, f"{tag}_raw.mp4")
    pipe = subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", raw],
                            stdin=subprocess.PIPE)
    n = int(D * FPS)
    ends = CUTS[1:] + [D]
    for fi in range(n):
        t = fi / FPS
        si = max(i for i, c in enumerate(CUTS) if t >= c)
        p = (t - CUTS[si]) / (ends[si] - CUTS[si])
        fr = kenburns(shots[si], p if si < 4 else min(1.0, p * 0.6), 1 if si % 2 == 0 else -1)
        if si == 4 and t >= T_TITLE - 0.2:            # başlık gelirken arka plan kararır
            dim = min(1.0, (t - (T_TITLE - 0.2)) / 0.5)
            fr = ImageEnhance.Brightness(fr).enhance(1 - 0.45 * dim)
        dt = t - CUTS[si]
        if tag == "K":
            fr = cctv_hud(fr, t)
            if dt < 0.12 or (si == 4 and T_TITLE - 0.25 < t < T_TITLE + 0.1):
                fr = glitch(fr, 1.0)
        elif dt < 0.1 and si > 0:                         # kesmede olay yeri flaşı
            fr = rgb_split(fr, 16)
        if tag == "S":
            fr = tape(fr, t)
        fr = draw_title(fr, t, tag)
        arr = np.asarray(fr).astype(np.float32) * VIG
        if tag != "K" and si > 0 and dt < 0.16:          # beyaz flaş, hızla söner
            arr = arr + (255 - arr) * (1 - dt / 0.16) ** 2
        arr = grain(arr, 7)
        if t > D - 0.3:
            arr *= (D - t) / 0.3
        if t < 0.25:
            arr *= t / 0.25
        pipe.stdin.write(arr.astype(np.uint8).tobytes())
    pipe.stdin.close()
    pipe.wait()
    return finish(raw, wav, out, tag)


T_STAMP = 4.06           # damganın panoya bastığı an: sesteki "son sözü" ile "tanık söyler" arasındaki boşluk
HIZLI = os.environ.get("HIZLI") == "1"   # Furkan: konuşmasız, kısa, hızlı ve "premium" giriş
if HIZLI:
    D = 3.0
    CUTS = [0.0, 0.2, 0.4, 0.6, 0.8]
    T_STAMP = 1.62
VOICE_AT = 1.1           # giriş sesindeki konuşma bu kadar gecikmeli başlar (make_ident ile aynı)


def finish(raw, wav, out, tag):
    """Ses: önce kısa, alçak bir vuruş ve yükselen uğultu (konuşma başlamadan biter); konuşma tek başına, altında efekt
    yok; konuşma bitince tam sessizlik."""
    voice = os.path.join(WORK, "ses_temiz.wav")
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", os.path.join(HERE, "assets", "ident.wav"), "-af",
                    "highpass=f=100,deesser=i=0.4:m=0.5:f=0.5,equalizer=f=150:t=q:w=1:g=2,"
                    "acompressor=threshold=-20dB:ratio=2:attack=10:release=200,volume=2.2,alimiter=limit=0.8:attack=5:release=60,"
                    f"afade=t=in:d=0.04,areverse,afade=t=in:d=0.25,areverse,adelay={int(VOICE_AT * 1000)}|{int(VOICE_AT * 1000)},apad",
                    "-t", f"{D}", "-ar", "44100", "-ac", "1", voice], check=True)
    fx = os.path.join(WORK, f"{tag}_fx.wav")
    v0 = VOICE_AT + 0.3                    # efektler konuşmanın ilk hecesinde tamamen susmuş olur
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "sine=f=46:d=2", "-f", "lavfi", "-i", "anoisesrc=d=2:c=brown:a=0.5",
                    "-f", "lavfi", "-i", "sine=f=62:d=0.2", "-f", "lavfi", "-i", "anoisesrc=d=0.2:c=pink:a=0.8",
                    "-filter_complex",
                    f"[0:a]volume=1.2,afade=t=out:st=0.1:d={v0 - 0.2:.2f}[s];"
                    f"[1:a]lowpass=f=260,afade=t=in:d=0.3,afade=t=out:st=0.5:d={v0 - 0.6:.2f},volume=0.7[n];"
                    f"[s][n]amix=inputs=2:normalize=0,atrim=0:{v0:.2f},apad[pre];"
                    # damga sesi: kısa, kuru "tak" (0,2 sn), konuşmadaki boşluğa denk gelir
                    "[2:a]volume=1.6,afade=t=out:st=0.02:d=0.16[t1];[3:a]lowpass=f=900,afade=t=out:st=0.0:d=0.09,volume=0.8[t2];"
                    f"[t1][t2]amix=inputs=2:normalize=0,adelay={int(T_STAMP * 1000)}|{int(T_STAMP * 1000)},apad[th];"
                    "[pre][th]amix=inputs=2:normalize=0[o]",
                    "-map", "[o]", "-t", f"{D}", "-ar", "44100", "-ac", "1", fx], check=True)
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", raw, "-i", voice, "-i", fx, "-filter_complex",
                    "[0:v]scale=3840:2160:flags=lanczos,format=yuv420p[v];[1:a][2:a]amix=inputs=2:normalize=0,alimiter=limit=0.95[a]",
                    "-map", "[v]", "-map", "[a]", "-t", f"{D}", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                    "-maxrate", "20M", "-bufsize", "40M", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], check=True)
    return out


def finish_fast(raw, out):
    """Konuşmasız kısa giriş sesi: flaşlarda kısa kayıt-çekim tıkları, yükselen hava (riser), damga anında derin ve kuru
    bir vuruş; vuruşun kuyruğu yumuşakça söner, sonda sessizlik."""
    fx = os.path.join(WORK, "H_fx.wav")
    ts = int(T_STAMP * 1000)
    clicks = "".join(f"[c{i}]" for i in range(4))
    pre = ";".join(f"[3:a]asplit=1[x{i}];[x{i}]adelay={int(c * 1000)}|{int(c * 1000)},apad[c{i}]" if False else
                   f"anoisesrc=d=0.05:c=white:a=0.5,highpass=f=2500,afade=t=out:d=0.05,volume=0.35,"
                   f"adelay={int(c * 1000)}|{int(c * 1000)},apad[c{i}]" for i, c in enumerate(CUTS[:4]))
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", f"anoisesrc=d={T_STAMP:.2f}:c=pink:a=0.6",
                    "-f", "lavfi", "-i", "sine=f=44:d=1.4", "-f", "lavfi", "-i", "anoisesrc=d=0.25:c=brown:a=0.9",
                    "-filter_complex",
                    pre + ";"
                    # riser: bant geçiren hava, yükselerek damgaya kadar
                    f"[0:a]highpass=f=400,lowpass=f=5000,volume='0.5*pow(t/{T_STAMP:.2f},2.2)':eval=frame,"
                    f"afade=t=out:st={T_STAMP - 0.05:.2f}:d=0.05,apad[r];"
                    # vuruş: derin sinüs + kısa gürültü darbesi
                    f"[1:a]volume=1.5,afade=t=out:st=0.05:d=1.2,adelay={ts}|{ts},apad[b];"
                    f"[2:a]lowpass=f=700,afade=t=out:d=0.2,volume=0.9,adelay={ts}|{ts},apad[k];"
                    f"[r]{clicks}[b][k]amix=inputs=7:normalize=0,alimiter=limit=0.9,afade=t=out:st={D - 0.35:.2f}:d=0.35[o]",
                    "-map", "[o]", "-t", f"{D}", "-ar", "44100", "-ac", "1", fx], check=True)
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", raw, "-i", fx, "-filter_complex",
                    "[0:v]scale=3840:2160:flags=lanczos,format=yuv420p[v]",
                    "-map", "[v]", "-map", "1:a", "-t", f"{D}", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                    "-maxrate", "20M", "-bufsize", "40M", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], check=True)
    return out


def render_wall(wav, out):
    """D: Duvar. Dosya duvarının detaylarına flaşlı hızlı yakın planlar, sonra geri çekilip tüm duvar; lamba titrer,
    başlık ortadaki siyah panoya harf harf iner."""
    global VIG
    VIG = vignette()
    import board_title as bt
    src = Image.open(WALL).convert("RGB").resize((2560, 1440), Image.LANCZOS)
    src = ImageEnhance.Color(ImageEnhance.Contrast(src).enhance(1.04)).enhance(0.82)     # eski, sönük ton
    stamp_l = bt.title_layer(src)            # kanal kapağındaki yazı, panonun ortasına damga gibi basılır
    src_t = src.convert("RGBA")
    src_t.alpha_composite(stamp_l)
    src_t = src_t.convert("RGB")
    bbox = stamp_l.getbbox()
    piece = stamp_l.crop(bbox)
    pcx, pcy = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    gears = cark_frames()
    if gears:                     # yeni marka: duvarda damga yok, darbe anında 3 boyutlu çarklar
        src_t = src
    random.seed(3)
    np.random.seed(3)
    raw = os.path.join(WORK, "D_raw.mp4")
    pipe = subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", raw],
                            stdin=subprocess.PIPE)
    ends = CUTS[1:] + [D]
    bx, by = BOARD
    for fi in range(int(D * FPS)):
        t = fi / FPS
        si = max(i for i, c in enumerate(CUTS) if t >= c)
        p = (t - CUTS[si]) / (ends[si] - CUTS[si])
        if si < 4:
            cx, cy, cw = WALL_SHOTS[si]
            cw = cw * (1 - 0.12 * p)
            cx += (1 if si % 2 else -1) * 30 * p
        else:                                              # geri çekilme: panodan tüm duvara
            e = 1 - (1 - min(1.0, p / 0.55)) ** 3
            cw = 1300 + (2400 - 1300) * e
            cx, cy = bx + (1280 - bx) * e, by + (720 - by) * e
        ch = cw * 9 / 16
        box = (int(cx - cw / 2), int(cy - ch / 2), int(cx + cw / 2), int(cy + ch / 2))
        # damga: T_STAMP'ten 0,14 sn önce büyük ve soluk iner, T_STAMP'te panoya "güm" diye basılır
        if gears and t >= T_STAMP:
            k = t - T_STAMP
            g = gears[min(len(gears) - 1, int(k * FPS))]
            sc_ = 1.0 + 0.05 * math.exp(-k * 9)                 # darbe: hafif büyükten yerine oturur
            gw, gh = int(W * sc_), int(H * sc_)
            gi = g.resize((gw, gh), Image.BICUBIC) if sc_ != 1 else g
            fr = CARK_BG.copy()
            fr.alpha_composite(gi, ((W - gw) // 2, (H - gh) // 2))
            amp = 10 * math.exp(-k * 11)
            arr = np.asarray(fr.convert("RGB")).astype(np.float32)
            if amp > 0.5:
                arr = np.roll(arr, (int(amp * math.cos(k * 77)), int(amp * math.sin(k * 90))), axis=(0, 1))
            if k < 0.06:
                arr = arr + (255 - arr) * 0.5 * (1 - k / 0.06) ** 2
            arr = grain(arr, 5)
            if t > D - 0.35:
                arr *= (D - t) / 0.35
            pipe.stdin.write(np.clip(arr, 0, 255).astype(np.uint8).tobytes())
            continue
        if t >= T_STAMP:
            base = src_t
        elif t >= T_STAMP - 0.14 and not gears:
            q = (t - (T_STAMP - 0.14)) / 0.14
            sc_ = 1.45 - 0.45 * q * q
            pc = piece.resize((int(piece.width * sc_), int(piece.height * sc_)), Image.BILINEAR)
            al = pc.split()[3].point(lambda v: int(v * (0.25 + 0.35 * q)))
            pc.putalpha(al)
            base = src.convert("RGBA")
            base.alpha_composite(pc, (int(pcx - pc.width / 2), int(pcy - pc.height / 2)))
            base = base.convert("RGB")
        else:
            base = src
        if t >= T_STAMP:                                  # çarpma sarsıntısı
            k = t - T_STAMP
            amp = 16 * math.exp(-k * 11)
            box = (box[0] + int(amp * math.sin(k * 90)), box[1] + int(amp * math.cos(k * 77)),
                   box[2] + int(amp * math.sin(k * 90)), box[3] + int(amp * math.cos(k * 77)))
        fr = base.crop(box).resize((W, H), Image.BICUBIC)
        if si < 4:
            fr = fr.filter(ImageFilter.UnsharpMask(3, 80, 2))
        dt = t - CUTS[si]
        if si > 0 and dt < 0.1:
            fr = rgb_split(fr, 14)
        # başlık: panonun ekrandaki yeri
        sc = W / cw
        yc = H / 2 + (by - cy) * sc
        arr = np.asarray(fr).astype(np.float32) * VIG
        flick = 1 + 0.04 * math.sin(t * 23) * math.sin(t * 7.3)          # lamba titremesi
        if T_STAMP <= t < T_STAMP + 0.05:
            flick *= 1.12                                                  # çarpma anında hafif parlama
        arr *= flick
        fl_d, fl_a = (0.06, 0.55) if HIZLI else (0.16, 1.0)
        if si > 0 and dt < fl_d:
            arr = arr + (255 - arr) * fl_a * (1 - dt / fl_d) ** 2
        arr = grain(arr, 7)
        if t > D - 0.3:
            arr *= (D - t) / 0.3
        if t < 0.25:
            arr *= t / 0.25
        pipe.stdin.write(np.clip(arr, 0, 255).astype(np.uint8).tobytes())
    pipe.stdin.close()
    pipe.wait()
    return finish_fast(raw, out) if HIZLI else finish(raw, wav, out, "D")


CARK_BG = None


def cark_frames():
    """brand/cark/anim.tgz içindeki saydam 3 boyutlu çark kareleri (cark3d.py, Blender). Yoksa eski damga kullanılır."""
    global CARK_BG
    tgz = os.path.join(HERE, "brand", "cark", "anim.tgz")
    if os.environ.get("CARK", "1") != "1" or not os.path.exists(tgz):
        return []
    d = os.path.join(WORK, "cark_anim")
    subprocess.run(["mkdir", "-p", d], check=True)
    subprocess.run(["tar", "-xzf", tgz, "-C", d], check=True)
    fs = sorted(os.listdir(os.path.join(d, "anim")))
    out = [Image.open(os.path.join(d, "anim", f)).convert("RGBA").resize((W, H), Image.LANCZOS) for f in fs]
    # arka plan: neredeyse siyah, kırmızı çarkın arkasında çok hafif kızıl ışık
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((xx - W / 2) / (W * 0.42)) ** 2 + ((yy - H / 2) / (H * 0.55)) ** 2)
    glow = np.clip(1 - r, 0, 1) ** 2
    bg = np.stack([8 + 38 * glow, 7 + 6 * glow, 8 + 6 * glow], -1)
    CARK_BG = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8)).convert("RGBA")
    return out


def banner_title(out):
    """Kanal kapağı: K1 duvarı + ortadaki siyah panoda yalnızca modern 'SON TANIK' (son kare görünümü)."""
    global W, H
    src = Image.open(WALL).convert("RGB").resize((2560, 1440), Image.LANCZOS)
    W0, H0 = W, H
    W, H = 2560, 1440
    try:
        import board_title as bt
        img = bt.stamp(src, max_h=330, cy=712)
    finally:
        W, H = W0, H0
    img.save(out, quality=95)
    return out


def main():
    import telegram_intake as ti
    import video_pipeline as vp
    cid = open(os.path.join(HERE, ".chat", "id")).read().strip()
    os.environ["ESKI_INTRO"] = "1"
    _, wav = vp.make_ident(os.path.join(HERE, "assets", "ident.wav"), os.path.join(WORK, "eski.mp4"),
                           os.path.join(WORK, "ses.wav"), WORK)
    sec = os.environ.get("SECIM", "DGSK").upper()
    if HIZLI:
        out = render_wall(None, os.path.join(OUT, "intro2_H.mp4"))
        prev = os.path.join(WORK, "onizleme2_H.mp4")
        ti.make_preview(out, prev)
        ti.send_video(cid, prev, "Yeni intro (3 sn): giriş aynı, sonda SON TANIK yerine 3 boyutlu çarklar; ortadaki kırmızı çark dönüyor. Beğenirsen Claude'a 'introyu onayla' yaz.")
        return
    if "D" in sec and os.path.exists(WALL):
        out = render_wall(wav, os.path.join(OUT, "intro2_D.mp4"))
        prev = os.path.join(WORK, "onizleme2_D.mp4")
        ti.make_preview(out, prev)
        ti.send_video(cid, prev, "Intro D: kanal kapağındaki yazı, sönük renklerle panonun tam ortasına damga gibi basılıyor. Çerçeve yok, eğiklik yok. Tak sesi konuşmandaki boşlukta, konuşma bitince sessizlik.")
        bn = None if "B" not in sec else banner_title(os.path.join(OUT, "kanal_kapak_yeni.jpg"))
        if bn: subprocess.run(["curl", "-s", "-m", "120", "-F", f"chat_id={cid}", "-F", f"document=@{bn}", "-F",
                        "caption=Kanal kapağı (renkler söndürüldü). YouTube Studio > Özelleştirme > Markalama > Banner resmi kısmından yükleyebilirsin.", f"{ti.API}/sendDocument"],
                       capture_output=True)
    sent = ["D"] if "D" in sec else []
    for tag, (name, prompts, style) in KONSEPT.items():
        if tag not in sec:
            continue
        imgs = [bfl(p, os.path.join(OUT, f"v2_{tag}_{i}.jpg"), style) for i, p in enumerate(prompts)]
        if not all(imgs):
            ti.say(cid, f"Intro {tag} yapılamadı (görsel üretilemedi).")
            continue
        out = os.path.join(OUT, f"intro2_{tag}.mp4")
        render(tag, imgs, wav, out)
        prev = os.path.join(WORK, f"onizleme2_{tag}.mp4")
        ti.make_preview(out, prev)
        ti.send_video(cid, prev, f"Intro {tag} — {name}")
        sent.append(tag)
    try:                       # konuya özel video kapağı örneği (son senaryo), yalnız istenirse
        if "T" not in sec:
            raise RuntimeError("kapak örneği istenmedi")
        sp = os.path.join(HERE, "hazir", ti.LATEST() + ".md")
        meta, paras, _ = vp.parse_script(sp)
        tp = vp._bfl_image(vp.thumb_prompt(meta, paras), "landscape", os.path.join(WORK, "thumb.jpg"),
                           style=vp.THUMB_STYLE, size=(1920, 1088))
        th = vp.make_thumbnail(tp, meta.get("KAPAK") or meta["BAŞLIK"].split(":")[0], os.path.join(OUT, "video_kapak_ornek.jpg"))
        subprocess.run(["curl", "-s", "-m", "120", "-F", f"chat_id={cid}", "-F", f"photo=@{th}", "-F",
                        "caption=Yeni video kapağı stili (Karun videosu için örnek): her videoda konuya özel görsel, yazı stili hep aynı",
                        f"{ti.API}/sendPhoto"], capture_output=True)
    except Exception as e:
        print("kapak örneği:", e)
    if sec != "D":
        ti.say(cid, "Yeni intro örnekleri: " + ", ".join(sent) + ". Hangisi olsun? (D / G / S / K)")


if __name__ == "__main__":
    main()
