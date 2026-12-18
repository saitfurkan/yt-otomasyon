"""Wikimedia Commons'tan lisansı uygun GERÇEK yer/nesne fotoğrafları (stadyum, şehir, belge, harita...).
Kişi fotoğrafı çekilmez: sorguları senaryo yazarı yer/nesne olarak verir, ayrıca portre/kişi kategorileri elenir.
Her görselin atıfı (yazar, lisans, bağlantı) toplanır ve video açıklamasına yazılır."""
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request

UA = "SonTanikBot/1.0 (https://github.com/saitfurkan/yt-otomasyon; belgesel kanali) python-urllib"
API = "https://commons.wikimedia.org/w/api.php"
OK_LIC = ("cc by", "cc-by", "cc0", "public domain", "pd", "cc zero", "attribution")
BAD_WORDS = ("portrait", "headshot", "posing", "selfie", "interview", "press conference", "signing", "autograph", "close-up of")


def _get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            return urllib.request.urlopen(req, timeout=60).read()
        except Exception:
            time.sleep(2 * (i + 1))
    return None


def _clean(t):
    return html.unescape(re.sub(r"<[^>]+>", "", t or "")).strip()


def search(query, limit=20, min_w=1600, person=False):
    q = urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrsearch": f"{query} filetype:bitmap",
        "gsrnamespace": "6", "gsrlimit": str(limit), "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata", "iiurlwidth": "3840"})
    raw = _get(API + "?" + q)
    if not raw:
        return []
    pages = (json.loads(raw).get("query") or {}).get("pages") or {}
    out = []
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        if ii.get("mime") not in ("image/jpeg", "image/png") or ii.get("width", 0) < (1000 if person else min_w):
            continue
        if not person and ii["width"] < ii.get("height", 0) * 1.15:            # yatay kadraj
            continue
        md = ii.get("extmetadata") or {}
        lic = _clean((md.get("LicenseShortName") or {}).get("value", ""))
        title = p.get("title", "")
        cats = _clean((md.get("Categories") or {}).get("value", "")).lower()
        desc = _clean((md.get("ImageDescription") or {}).get("value", "")).lower()
        blob = (title + " " + cats + " " + desc).lower()
        if not any(k in lic.lower() for k in OK_LIC):
            continue
        if person:
            full = re.sub(r"\s+", " ", query.lower()).strip()
            if not re.sub(r"^file:", "", title.lower()).strip().startswith(full):   # dosya adı kişinin tam adıyla başlamıyorsa (grup fotoğrafı, başka kişi) alınmaz
                continue
        elif any(b in blob for b in BAD_WORDS):
            continue
        out.append({"title": title, "url": ii.get("thumburl") or ii["url"], "page": ii.get("descriptionurl", ""),
                    "author": _clean((md.get("Artist") or {}).get("value", "")) or "Bilinmiyor", "license": lic,
                    "w": ii["width"], "index": p.get("index", 99)})
    out.sort(key=lambda x: (x["index"], -x["w"]))
    return out


def archive_grade(img, tone="mavi", seed=0):
    """Belgesel arşiv işlemi (140journos tarzı): renk büyük ölçüde alınır, iki tonlu (duotone) boyanır,
    kontrast artar, film greni ve kenar karartması eklenir. Sıradan bir fotoğrafı 'tasarlanmış' arşiv karesine çevirir."""
    from PIL import Image, ImageFilter, ImageOps, ImageChops, ImageDraw
    import random
    W, H = img.size
    g = ImageOps.autocontrast(img.convert("L"), cutoff=1)
    pal = {"mavi": ((8, 14, 30), (120, 160, 205), (236, 232, 222)),
           "kirmizi": ((14, 6, 8), (170, 40, 36), (240, 226, 214)),
           "sepya": ((18, 14, 10), (130, 104, 78), (238, 228, 208))}[tone]
    duo = ImageOps.colorize(g, black=pal[0], mid=pal[1], white=pal[2])
    out = Image.blend(duo, img, 0.18)
    rnd = random.Random(seed)
    noise = Image.effect_noise((W // 2, H // 2), 28).resize((W, H)).convert("RGB")
    out = ImageChops.overlay(out, Image.blend(Image.new("RGB", (W, H), (128, 128, 128)), noise, 0.35))
    v = Image.new("L", (W, H), 0)
    ImageDraw.Draw(v).ellipse([-W * 0.2, -H * 0.3, W * 1.2, H * 1.3], fill=255)
    v = v.filter(ImageFilter.GaussianBlur(W // 12))
    out = Image.composite(out, Image.new("RGB", (W, H), (0, 0, 0)), v)
    return out


def phone_on_table(img, seed=0):
    """140journos tarzı: arşiv fotoğrafı, ahşap masanın üstünde yatan bir telefonun ekranında. Kenar karartmalı, sıcak ışık."""
    from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageChops
    W, H = img.size
    # ahşap: yatay gerilmiş gürültü + damar çizgileri, kahverengi
    n = Image.effect_noise((max(8, W // 40), max(8, H // 2)), 60).resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(2))
    grain = Image.effect_noise((W // 3, H // 3), 20).resize((W, H))
    wood = ImageChops.add(n, grain, scale=2.0)
    wood = ImageOps.colorize(ImageOps.autocontrast(wood), black=(28, 14, 8), mid=(92, 52, 30), white=(150, 96, 60))
    # telefon
    pw, ph = int(W * 0.56), int(W * 0.56 * 0.48)
    phone = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    d = ImageDraw.Draw(phone)
    r = int(ph * 0.16)
    d.rounded_rectangle([0, 0, pw - 1, ph - 1], radius=r, fill=(12, 12, 14, 255), outline=(70, 70, 76, 255), width=max(2, W // 900))
    m = int(ph * 0.05)
    sw, sh = pw - 2 * m - int(pw * 0.03), ph - 2 * m
    scr = ImageOps.fit(img, (sw, sh))
    mask = Image.new("L", (sw, sh), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, sw - 1, sh - 1], radius=int(r * 0.7), fill=255)
    phone.paste(scr, (m + int(pw * 0.03), m), mask)
    d.ellipse([int(m * 0.55), ph // 2 - m // 3, int(m * 0.55) + m * 2 // 3, ph // 2 + m // 3], fill=(30, 30, 34, 255))
    phone = phone.rotate(-3 + (seed % 3) * 2.5, expand=True, resample=Image.BICUBIC)
    out = wood.convert("RGBA")
    sh_ = Image.new("RGBA", phone.size, (0, 0, 0, 0))
    sh_.putalpha(phone.split()[3].filter(ImageFilter.GaussianBlur(W // 80)).point(lambda v: int(v * 0.8)))
    x0, y0 = (W - phone.width) // 2, (H - phone.height) // 2
    out.alpha_composite(sh_, (x0 + W // 90, y0 + W // 60))
    out.alpha_composite(phone, (x0, y0))
    v = Image.new("L", (W, H), 0)
    ImageDraw.Draw(v).ellipse([-W * 0.1, -H * 0.2, W * 1.1, H * 1.2], fill=255)
    v = v.filter(ImageFilter.GaussianBlur(W // 10))
    return Image.composite(out.convert("RGB"), Image.new("RGB", (W, H), (0, 0, 0)), v)


def to_canvas(src, dst, W=3840, H=2160, tone=None):
    """Her fotoğrafı ekranı tam dolduran 16:9 kareye çevirir: 16:9'a yakınsa doldur-kırp, değilse bulanık arka plan + ortada tam kadraj."""
    from PIL import Image, ImageFilter
    im = Image.open(src).convert("RGB")
    r = im.width / im.height
    def cover(img):
        s = max(W / img.width, H / img.height)
        img = img.resize((int(img.width * s) + 1, int(img.height * s) + 1), Image.LANCZOS)
        x, y = (img.width - W) // 2, (img.height - H) // 2
        return img.crop((x, y, x + W, y + H))
    if 1.4 <= r <= 2.4:
        out = cover(im)
    else:
        bg = cover(im.resize((max(8, im.width // 8), max(8, im.height // 8)))).filter(ImageFilter.GaussianBlur(30))
        bg = Image.eval(bg, lambda v: int(v * 0.55))
        s = min(W * 0.94 / im.width, H * 0.94 / im.height)
        fg = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
        out = bg.copy()
        out.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    if tone == "telefon":
        out = phone_on_table(Image.open(src).convert("RGB") if False else out)
    elif tone:
        out = archive_grade(out, tone)
    out.save(dst, quality=93)
    return dst


def openverse(query, limit=10):
    """Openverse (Flickr, kurum arşivleri vb.): yalnız ticari kullanıma VE değiştirmeye izin veren CC lisansları,
    geniş (yatay) ve büyük görseller. Haber sitesi değil; lisans ve atıf API'den gelir."""
    q = urllib.parse.urlencode({"q": query, "license_type": "commercial,modification", "aspect_ratio": "wide",
                                "size": "large", "page_size": str(limit), "mature": "false"})
    raw = _get("https://api.openverse.org/v1/images/?" + q)
    if not raw:
        return []
    out = []
    for it in json.loads(raw).get("results", []):
        if not it.get("url") or (it.get("width") or 0) < 1200:
            continue
        lic = f"CC {str(it.get('license', '')).upper()} {it.get('license_version') or ''}".strip()
        if it.get("license") in ("cc0", "pdm"):
            lic = "Kamu malı" if it.get("license") == "pdm" else "CC0"
        out.append({"title": it.get("title") or query, "url": it["url"], "page": it.get("foreign_landing_url") or "",
                    "author": it.get("creator") or "Bilinmiyor", "license": lic, "w": it.get("width") or 0, "index": 50})
    return out


VIDEO_BAD = ("music video", "trailer", "advert", "logo", "slideshow", "animation", "presentation", "lecture", "interview",
             "protest", "parade", "festa", "election", "campaign", "rally", "speech", "ceremony", "anniversary", "concert")


def video_search(query, limit=15):
    """Wikimedia Commons'taki özgür lisanslı videolar (ABD devlet kurumları DEA/CBP/Sahil Güvenlik, NARA arşivi,
    Agência Brasil, Prelinger vb. çoğunlukla kamu malı ya da CC). Dönüş: [{url, page, author, license, title}]"""
    q = urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrsearch": f"{query} filetype:video",
        "gsrnamespace": "6", "gsrlimit": str(limit), "prop": "imageinfo", "iiprop": "url|mime|extmetadata|size"})
    raw = _get(API + "?" + q)
    if not raw:
        return []
    out = []
    for p in ((json.loads(raw).get("query") or {}).get("pages") or {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        if not str(ii.get("mime", "")).startswith(("video/", "application/ogg")):
            continue
        md = ii.get("extmetadata") or {}
        lic = _clean((md.get("LicenseShortName") or {}).get("value", ""))
        if not any(k in lic.lower() for k in OK_LIC):
            continue
        title = p.get("title", "")
        blob = (title + " " + _clean((md.get("ImageDescription") or {}).get("value", ""))).lower()
        if any(b in blob for b in VIDEO_BAD) or (ii.get("width") or 0) < 640:
            continue
        words = [w for w in re.findall(r"\w+", query.lower()) if len(w) > 3]
        if words and not any(w[:5] in title.lower() for w in words):     # başlıkta sorgudan bir kelime yoksa alakasız say
            continue
        out.append({"title": title, "url": ii["url"], "page": ii.get("descriptionurl", ""), "license": lic,
                    "author": _clean((md.get("Artist") or {}).get("value", "")) or "Bilinmiyor",
                    "dur": float(ii.get("duration") or 0), "index": p.get("index", 99)})
    out.sort(key=lambda x: x["index"])
    return out


def archive_search(query, limit=6):
    """Internet Archive Prelinger koleksiyonu (kamu malı arşiv filmleri). Dönüş: [{url, page, author, license, title}]"""
    q = urllib.parse.urlencode({"q": f"({query}) AND collection:prelinger AND mediatype:movies", "fl[]": "identifier",
                                "rows": str(limit), "output": "json"})
    raw = _get("https://archive.org/advancedsearch.php?" + q)
    if not raw:
        return []
    out = []
    for d in json.loads(raw).get("response", {}).get("docs", []):
        ident = d["identifier"]
        m = _get(f"https://archive.org/metadata/{ident}")
        if not m:
            continue
        m = json.loads(m)
        mp4 = [f for f in m.get("files", []) if f.get("name", "").endswith(".mp4")]
        if not mp4:
            continue
        title = m.get("metadata", {}).get("title", ident)
        words = [w for w in re.findall(r"\w+", query.lower()) if len(w) > 3]
        if words and not any(w[:5] in (title + " " + str(m.get("metadata", {}).get("subject", ""))).lower() for w in words):
            continue
        f = sorted(mp4, key=lambda x: -int(x.get("size", 0) or 0))[0]
        out.append({"title": m.get("metadata", {}).get("title", ident), "url": f"https://archive.org/download/{ident}/{f['name']}",
                    "page": f"https://archive.org/details/{ident}", "license": "Kamu malı (Prelinger Archives)",
                    "author": m.get("metadata", {}).get("creator", "Prelinger Archives"), "dur": float(f.get("length", 0) or 0),
                    "index": 80})
    return out


def fetch_videos(spec, workdir, per_query=2, seg=9.0):
    """Her GÖRSELLER sorgusu için en fazla per_query arşiv/kurum videosundan seg saniyelik 1080p parça (uzak dosyadan
    yalnız o parça çekilir). Dönüş: {anahtar: [{path, duration, credit, video: True}]}"""
    import subprocess
    res = {}
    os.makedirs(workdir, exist_ok=True)
    for key, q, person in spec:
        if person:
            continue
        got = []
        for it in video_search(q) + (archive_search(q) if os.environ.get("ARSIV_FILM", "1") == "1" else []):
            if len(got) >= per_query:
                break
            start = max(3.0, (it.get("dur") or 60) * 0.3)
            out = os.path.join(workdir, re.sub(r"[^a-z0-9]+", "_", (key + "_" + q).lower())[:40] + f"_v{len(got)}.mp4")
            url = it["url"].split("?")[0]
            urls = [url]
            if "upload.wikimedia.org/wikipedia/commons/" in url:      # önce 720p türevi: daha küçük, daha az istek yükü
                fn = url.rsplit("/", 1)[1]
                urls.insert(0, url.replace("/wikipedia/commons/", "/wikipedia/commons/transcoded/") + f"/{fn}.720p.vp9.webm")
            ok = False
            for u in urls:
                for attempt in range(2):
                    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-user_agent", UA,
                                        "-ss", f"{start:.1f}", "-t", f"{seg}", "-i", u, "-an",
                                        "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30",
                                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", out], capture_output=True, timeout=240)
                    err = r.stderr.decode(errors="ignore")
                    if r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 200000:
                        ok = True
                        break
                    if "429" in err:
                        time.sleep(12 * (attempt + 1))                  # Wikimedia hız sınırı: bekle, tekrar dene
                        continue
                    break
                if ok:
                    break
            time.sleep(3)
            if not ok:
                print("video parçası alınamadı:", it["title"][:50], err[-160:])
                continue
            got.append({"path": out, "duration": seg, "video": True,
                        "credit": f"Video: {re.sub(r'^File:', '', it['title'])[:60]} — {it['author'][:45]}, {it['license']}, {it['page']}"})
        if got:
            res.setdefault(key, []).extend(got)
    return res


VLM_DOGRULA = os.environ.get("GORSEL_VLM_DOGRULA", "1") != "0"


def _vlm_ok(raw_path, expectation, person=False):
    """Önce ücretsiz NVIDIA VLM işçisiyle, işçi yanıt veremezse Patron (Gemini Flash-Lite Vision) ile
    indirilen gerçek yer/kişi fotoğrafının sorguyla eşleşmesini ve filigransız olmasını doğrular."""
    if not VLM_DOGRULA:
        return True
    try:
        import google_ai
        verdict = google_ai.verify_image(raw_path, expectation, person=person)
        return verdict is not False
    except Exception:
        return True


def fetch_map(spec, workdir, per_query=2):
    """spec: [(anahtar, sorgu, kişi_mi)]. Dönüş: {anahtar: [ {path, credit} ]} (16:9 tuvallere çevrilmiş).
    Kişi dışı (gerçek yer/olay) sorgularda, NVIDIA_API_KEY varsa, indirilen her aday NVIDIA VLM ile
    sorguyla eşleşip eşleşmediği konusunda bir kez doğrulanır; açıkça uyuşmuyorsa aday elenir."""
    res = {}
    os.makedirs(workdir, exist_ok=True)
    for key, q, person in spec:
        got = []
        cands = search(q, person=person)
        if not person and len(cands) < per_query + 2:
            cands += openverse(q)                       # Commons yetmezse Openverse (özgür lisanslı)
        for it in cands:
            if len(got) >= per_query:
                break
            data = _get(it["url"])
            if not data or len(data) < 30000:
                continue
            base = os.path.join(workdir, re.sub(r"[^a-z0-9]+", "_", (key + "_" + q).lower())[:40] + f"_{len(got)}")
            try:
                open(base + "_raw.jpg", "wb").write(data)
                if not _vlm_ok(base + "_raw.jpg", q, person=person):
                    continue
                to_canvas(base + "_raw.jpg", base + ".jpg", tone=("kirmizi" if person else ("mavi", "telefon", "sepya")[(len(res) + len(got)) % 3]))
            except Exception:
                continue
            got.append({"path": base + ".jpg", "credit": f"Görsel: {it['author'][:45]}, {it['license']}, {it['page']}"})
            time.sleep(1)
        res.setdefault(key, []).extend(got)
    return res


def fetch(queries, workdir, per_query=3):
    """queries: ['Brentford Community Stadium', ...]. Dönüş: {sorgu: [ {path, credit} ]}"""
    res = {}
    os.makedirs(workdir, exist_ok=True)
    for q in queries:
        got = []
        for k, it in enumerate(search(q)):
            if len(got) >= per_query:
                break
            data = _get(it["url"])
            if not data or len(data) < 40000:
                continue
            path = os.path.join(workdir, re.sub(r"[^a-z0-9]+", "_", q.lower())[:30] + f"_{len(got)}.jpg")
            with open(path, "wb") as f:
                f.write(data)
            got.append({"path": path, "credit": f"{re.sub(r'^File:', '', it['title'])} — {it['author'][:60]}, {it['license']}, {it['page']}"})
            time.sleep(1)
        res[q] = got
    return res


MUSIC_QUERIES = ["dark ambient", "cinematic ambient", "suspense soundtrack", "Scott Buckley", "Kevin MacLeod dark", "Rafael Krux", "Alexander Nakarada"]
MUSIC_GOOD = ("dark", "ambient", "suspense", "cinematic", "creepy", "drone", "tension", "noir", "mystery", "shadow", "silence", "night")
MUSIC_BAD = ("trance", "rock", "dance", "happy", "carefree", "party", "voice", "album", "hour", "lo-fi", "dubstep", "metal", "funk", "polka", "jazz", "cyberpunk")


def music_search(seed=0):
    """Wikimedia Commons'tan CC BY / CC0 / kamu malı, 100-700 sn'lik karanlık/sinematik fon müziği adayları."""
    import random
    cands, seen = [], set()
    queries = list(MUSIC_QUERIES)
    mood = os.environ.get("MUZIK_MODU", "").strip().lower()
    mood_qs = []
    try:
        import yonetmen
        if mood in yonetmen.MOODS:              # konunun havasına uygun aramalar önce
            mood_qs = list(yonetmen.MOODS[mood])
            queries = mood_qs + [q for q in queries if q not in mood_qs]
    except Exception:
        pass
    for q in queries:
        p = urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search", "gsrsearch": f"{q} filetype:audio",
                                    "gsrnamespace": "6", "gsrlimit": "25", "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata"})
        raw = _get(API + "?" + p)
        if not raw:
            continue
        for pg in ((json.loads(raw).get("query") or {}).get("pages") or {}).values():
            ii = (pg.get("imageinfo") or [{}])[0]
            md = ii.get("extmetadata") or {}
            lic = _clean((md.get("LicenseShortName") or {}).get("value", ""))
            title = pg.get("title", "")
            dur, size = ii.get("duration", 0) or 0, ii.get("size", 0) or 0
            low = (title + " " + lic).lower()
            if title in seen or not (100 <= dur <= 700) or size > 30_000_000:
                continue
            if "sa" in re.split(r"[ -]", lic.lower()):          # paylaşım-aynı-lisans (SA) elenir
                continue
            if not any(k in lic.lower() for k in ("cc by", "cc0", "public domain")):
                continue
            if any(b in low for b in MUSIC_BAD):
                continue
            score = sum(1 for g in MUSIC_GOOD if g in low) + (3 if q in mood_qs else 0)
            seen.add(title)
            cands.append((score, title, ii["url"], dur, lic, _clean((md.get("Artist") or {}).get("value", ""))[:60], ii.get("descriptionurl", "")))
    rnd = random.Random(seed)
    rnd.shuffle(cands)
    cands.sort(key=lambda x: -x[0])
    return cands


def _concat_bed(seq, seconds, out_wav):
    import subprocess
    ins = []
    for w in seq:
        ins += ["-i", w]
    n = len(seq)
    if n == 1:
        fc = "[0:a]anull[m]"
    else:
        fc = "[0:a][1:a]acrossfade=d=6:c1=tri:c2=tri[x1];"
        for i in range(2, n):
            fc += f"[x{i - 1}][{i}:a]acrossfade=d=6:c1=tri:c2=tri[x{i}];"
        fc = fc + f"[x{n - 1}]anull[m]"
    fc += ";[m]loudnorm=I=-22:TP=-3:LRA=7,afade=t=in:d=2[o]"
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"] + ins + ["-filter_complex", fc, "-map", "[o]", "-t", f"{seconds + 6:.1f}",
                        "-ar", "44100", "-ac", "1", out_wav], capture_output=True, text=True)
    if r.returncode != 0:
        print("müzik birleştirilemedi:", r.stderr[-300:])
        return False
    return True


def music_bed(seconds, out_wav, workdir, seed=0):
    """Fon müziği yatağı: birkaç parçayı çapraz geçişle uç uca ekler, gerekirse döngüye alır. (wav_yolu, [atıflar]) ya da (None, [])."""
    import subprocess
    cands = music_search(seed)
    got, total = [], 0.0
    for score, title, url, dur, lic, artist, page in cands:
        if total >= seconds + 20 or len(got) >= 6:
            break
        data = _get(url)
        if not data or len(data) < 200000:
            continue
        ext = os.path.splitext(url.split("?")[0])[1] or ".ogg"
        f = os.path.join(workdir, f"muzik_{len(got)}{ext}")
        open(f, "wb").write(data)
        w = os.path.join(workdir, f"muzik_{len(got)}.wav")
        r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", f, "-vn", "-ac", "1", "-ar", "44100", w])
        if r.returncode != 0 or not os.path.exists(w):
            continue
        got.append((w, dur, f"Müzik: {re.sub(r'^File:', '', title)[:60]} — {artist[:40] or 'Bilinmiyor'}, {lic}, {page}"))
        total += dur - 6
    if not got:
        return None, []
    seq, t = [], 0.0
    while t < seconds + 8:
        for w, dur, _ in got:
            seq.append(w)
            t += dur - 6
            if t >= seconds + 8:
                break
    if not _concat_bed(seq, seconds, out_wav):
        return None, []
    return out_wav, [x[2] for x in got]


if __name__ == "__main__":
    import sys
    out = fetch(sys.argv[1:], "ornekler/commons", 2)
    for q, v in out.items():
        print(q, len(v))
        for x in v:
            print("  ", x["credit"][:200])
