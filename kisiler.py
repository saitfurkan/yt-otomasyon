"""Furkan'ın eklediği kişi fotoğrafları (kisiler/<ad-soyad>.jpg + .txt). Ada göre bulma ve açıklama kaynakları."""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "kisiler")
TR = str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiuCGIOSUAIU")


def slug(s):
    import unicodedata
    s = re.sub(r"\(.*?\)", " ", s).translate(TR)
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


OTO = os.path.join(HERE, ".gorsel", "kisi_oto")   # otomatik bulunan özgür lisanslı fotoğraflar (önbellek)


def _all():
    out = []
    files = []
    for dd in (DIR, OTO):
        if os.path.isdir(dd):
            files += [(dd, f) for f in sorted(os.listdir(dd))]
    for dd, f in files:
        if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            stem = os.path.splitext(f)[0]
            meta = {}
            mp = os.path.join(dd, stem + ".json")
            if os.path.exists(mp):
                try:
                    meta = json.load(open(mp, encoding="utf-8"))
                except Exception:
                    pass
            keys = {stem} | {slug(a) for a in meta.get("lakap", [])}
            if meta.get("yok"):
                continue
            out.append((os.path.join(dd, f), keys, meta))
    return out


def find(name):
    """Ada (ya da lakaba) göre fotoğraf yolu. 'İsmail Atız (Hamuş)' -> kisiler/ismail-atiz.jpg"""
    n = slug(name)
    lak = [slug(x) for x in re.findall(r"\((.*?)\)", name)]
    if not n and not lak:
        return None
    for path, keys, _ in _all():
        for k in keys:
            if k and (k == n or k in lak or (len(k) >= 6 and len(n) >= 6 and (k in n or n in k))):
                return path
    return None


def _coklu_kelime_gercek_mi(ad, text):
    """Çok kelimeli bir adın ('Özgür Özel' gibi) metinde GERÇEKTEN özel isim olarak mı geçtiğini kontrol
    eder (her kelimenin ilk harfi büyük). 15 Aralık (Furkan: "cinsiyet değişimi fabrikası" videosunda
    konuyla alakasız Özgür Özel çıkartması çıktı): adın kelimeleri Türkçede çok yaygın sıradan sözcüklerse
    (örn. "özgür" = free, "özel" = private) birbirine bitişik geçtikleri her yerde slug-eşleşmesi yanlışlıkla
    o kişiyi tetikliyordu; artık yalnızca gerçekten Özel İsim gibi (Büyük Harfli) yazıldığı yerler sayılır."""
    parts = [p for p in re.split(r"[^\wçğıöşüÇĞİÖŞÜ]+", ad, flags=re.UNICODE) if p]
    if len(parts) < 2:
        return True                                   # tek kelimelik ad/lakapta eski davranış (slug yeterli)
    pat = re.compile(r"\b" + r"\s+".join(re.escape(p) for p in parts) + r"\b", re.IGNORECASE | re.UNICODE)
    for m in pat.finditer(text):
        words = re.split(r"\s+", text[m.start():m.end()])
        if len(words) == len(parts) and all(w[:1] == w[:1].upper() and w[:1].isalpha() for w in words):
            return True
    return False


def credits(text):
    """Metinde adı geçen ve fotoğrafı kullanılan kişilerin kaynak satırları."""
    low = slug(text)
    out = []
    for path, keys, meta in _all():
        if any(k and k in low for k in keys) and _coklu_kelime_gercek_mi(meta.get("ad") or "", text):
            out.append(f"{meta.get('ad', os.path.basename(path))}: {meta.get('kaynak') or 'kaynak belirtilmedi'}")
    return out


def people_in(text, limit=3):
    """Metinde geçen, fotoğrafı olan kişiler (kapak için), metinde ilk geçiş sırasıyla."""
    low = slug(text)
    hits = []
    for path, keys, meta in _all():
        if not _coklu_kelime_gercek_mi(meta.get("ad") or "", text):
            continue
        pos = [low.find(k) for k in keys if k and k in low]
        if pos:
            hits.append((min(pos), path, meta.get("ad", "")))
    return [(p, a) for _, p, a in sorted(hits)[:limit]]


def cutout(path, cache_dir):
    """Arka planı silinmiş kişi (RGBA PNG). rembg (u2net_human_seg) yoksa ya da başarısızsa None."""
    os.makedirs(cache_dir, exist_ok=True)
    out = os.path.join(cache_dir, os.path.splitext(os.path.basename(path))[0] + f"_{int(os.path.getmtime(path))}.png")
    if os.path.exists(out):
        return out
    try:
        from rembg import new_session, remove
        from PIL import Image
        global _SESSION
        try:
            _SESSION
        except NameError:
            _SESSION = new_session("u2net_human_seg")
        im = Image.open(path).convert("RGB")
        im.thumbnail((1600, 1600))
        cut = remove(im, session=_SESSION)
        bb = cut.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
        if not bb or (bb[2] - bb[0]) * (bb[3] - bb[1]) < 0.05 * im.width * im.height:
            return None
        cut.crop(bb).save(out)
        return out
    except Exception as e:
        print("arka plan silinemedi:", e)
        return None


def _ozel_isim_mi(w):
    """Kelime gerçekten Büyük Harfle mi başlıyor (özel isim gibi)? 15 Aralık: soyadı/isim tek başına da
    sayıldığından (ör. 'Özel'), Türkçede çok yaygın sıradan bir kelimeyle (özel=private) aynı olduğunda
    cümle içinde HER geçtiğinde yanlışlıkla o kişiyi tetikliyordu; artık yalnız büyük harfle yazıldığı
    yerler (gerçek özel isim kullanımı) sayılır."""
    c = w[:1]
    return bool(c) and c.isalpha() and c == c.upper() and c != c.lower()


def mentions(words, times, t_from, t_to):
    """Konuşmada her kişinin İLK geçtiği an: [(an, foto, ad)]."""
    toks = [slug(w) for w in words]
    out = []
    for path, keys, meta in _all():
        best = None
        for key in keys:
            parts = [p for p in key.split("-") if p]
            n = len(parts)
            for i in range(len(toks) - n + 1):
                ti = times[i][0] if isinstance(times[i], (tuple, list)) else times[i]
                if ti < t_from or ti > t_to:
                    continue
                if _ozel_isim_mi(words[i]) and all(toks[i + j].startswith(parts[j]) for j in range(n)):
                    best = ti if best is None else min(best, ti)
                    break
        if best is not None:
            out.append((best, path, meta.get("ad") or os.path.basename(path)))
    return sorted(out)


# ------------------------------------------------------------ özgür lisanslı kişi fotoğrafı arama (haber sitesi YOK)
# Sıra: Wikidata resmi (P18, Commons) -> Commons dosya adı tam ad -> FBI aranan listesi (ABD federal eseri, kamu malı)
# -> Openverse (yalnız ticari kullanıma ve değiştirmeye izinli CC lisansları; başlıkta tam ad şartı).
UA = "MobCogBot/1.0 (https://github.com/saitfurkan/yt-otomasyon) python-urllib"


def _json(url):
    import urllib.request
    try:
        return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=40))
    except Exception:
        return {}


def _norm(s):
    return " ".join(slug(s).split("-"))


def _wikidata(name):
    import urllib.parse
    found = []
    for lang in ("tr", "en", "it", "es", "pt", "fr", "de", "nl", "sq", "ru", "ja", "zh"):
        r = _json("https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "wbsearchentities", "search": name, "language": lang, "format": "json", "type": "item", "limit": 5}))
        found += [x for x in r.get("search", []) if x["id"] not in {f["id"] for f in found}]
    for it in found:
        labels = [it.get("label", "")] + list((it.get("aliases") or []))
        if _norm(name) not in [_norm(x) for x in labels] and _norm(it.get("match", {}).get("text", "")) != _norm(name):
            continue
        e = _json(f"https://www.wikidata.org/wiki/Special:EntityData/{it['id']}.json").get("entities", {}).get(it["id"], {})
        cl = e.get("claims", {})
        if "Q5" not in [c["mainsnak"].get("datavalue", {}).get("value", {}).get("id") for c in cl.get("P31", [])]:
            continue                                         # insan değilse alma
        p18 = cl.get("P18")
        if not p18:
            continue
        fn = p18[0]["mainsnak"]["datavalue"]["value"]
        q = _json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "query", "format": "json", "titles": "File:" + fn, "prop": "imageinfo",
             "iiprop": "url|extmetadata", "iiurlwidth": "1600"}))
        for p in (q.get("query", {}).get("pages") or {}).values():
            ii = (p.get("imageinfo") or [{}])[0]
            md = ii.get("extmetadata") or {}
            import commons
            lic = commons._clean((md.get("LicenseShortName") or {}).get("value", ""))
            if not any(x in lic.lower() for x in commons.OK_LIC):
                continue
            au = commons._clean((md.get("Artist") or {}).get("value", "")) or "Bilinmiyor"
            return ii.get("thumburl") or ii.get("url"), f"Wikimedia Commons — {au}, {lic}, {ii.get('descriptionurl', '')}"
    return None


def _commons(name):
    import commons
    for q in (name, f'incategory:"{name}"'):
        for it in commons.search(q, limit=15, min_w=400, person=(q == name))[:1]:
            return it["url"], f"Wikimedia Commons — {it['author'][:60]}, {it['license']}, {it['page']}"
    return None


def _fbi(name):
    import urllib.parse
    r = _json("https://api.fbi.gov/wanted/v1/list?" + urllib.parse.urlencode({"title": name, "pageSize": 5}))
    for it in r.get("items", []):
        if _norm(name) in _norm(it.get("title", "")) and it.get("images"):
            return it["images"][0].get("original") or it["images"][0].get("large"), \
                f"FBI (ABD federal kamu malı eser), {it.get('url', '')}"
    return None


def _openverse(name):
    import urllib.parse
    r = _json("https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(
        {"q": f'"{name}"', "license_type": "commercial,modification", "page_size": 10}))
    for it in r.get("results", []):
        if _norm(name) in _norm(it.get("title", "")) and it.get("url"):
            return it["url"], f"{it.get('source', 'Openverse')} — {it.get('creator') or 'Bilinmiyor'}, " \
                              f"CC {str(it.get('license', '')).upper()} {it.get('license_version', '')}, {it.get('foreign_landing_url', '')}"
    return None


def from_url(name, url, source=""):
    """Senaryo yazarının bulduğu resmî/basın fotoğrafı (ör. polisin yayımladığı fotoğraf, bakanlık açıklaması).
    Özgür lisanslı fotoğraf yoksa kullanılır; kaynak açıklamaya yazılır."""
    import urllib.request
    clean = re.sub(r"\(.*?\)", "", name).strip()
    sl = slug(clean)
    if not sl or find(name):
        return find(name)
    os.makedirs(OTO, exist_ok=True)
    dst = os.path.join(OTO, sl + ".jpg")
    try:
        import urllib.parse
        u = urllib.parse.urlparse(url)
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36",
            "Referer": f"{u.scheme}://{u.netloc}/", "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"})
        open(dst, "wb").write(urllib.request.urlopen(req, timeout=60).read())
        from PIL import Image
        im = Image.open(dst).convert("RGB")
        if min(im.size) < 160:
            raise ValueError("fotoğraf çok küçük")
        im.save(dst, quality=92)
    except Exception as e:
        print(f"Resmî fotoğraf indirilemedi ({clean}): {e}")
        try:
            os.remove(dst)
        except OSError:
            pass
        return None
    lak = [x.strip() for x in re.findall(r"\((.*?)\)", name) if x.strip()]
    json.dump({"ad": clean, "lakap": lak, "kaynak": source or url, "oto": "senaryo"},
              open(os.path.join(OTO, sl + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"Kişi fotoğrafı (resmî/basın kaynağı): {clean} — {source[:80]}")
    return dst


def auto(name):
    """Kişinin özgür lisanslı fotoğrafını bul ve önbelleğe kaydet. Bulunamazsa 'yok' işareti bırakılır (tekrar aranmaz)."""
    import urllib.request
    clean = re.sub(r"\(.*?\)", "", name).strip()
    sl = slug(clean)
    if not sl or len(sl.split("-")) < 2 or find(name):
        return find(name)
    os.makedirs(OTO, exist_ok=True)
    mp = os.path.join(OTO, sl + ".json")
    if os.path.exists(mp):
        return None
    lak = [x.strip() for x in re.findall(r"\((.*?)\)", name) if x.strip()]
    for fn in (_wikidata, _commons, _fbi, _openverse):
        try:
            got = fn(clean)
        except Exception as e:
            print("kişi foto arama:", fn.__name__, e)
            got = None
        if got and got[0]:
            dst = os.path.join(OTO, sl + ".jpg")
            try:
                req = urllib.request.Request(got[0], headers={"User-Agent": UA})
                open(dst, "wb").write(urllib.request.urlopen(req, timeout=60).read())
                from PIL import Image
                Image.open(dst).convert("RGB").save(dst, quality=92)
            except Exception as e:
                print("indirilemedi:", e)
                continue
            json.dump({"ad": clean, "lakap": lak, "kaynak": got[1], "oto": fn.__name__}, open(mp, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
            print(f"Kişi fotoğrafı bulundu: {clean} ({fn.__name__})")
            return dst
    json.dump({"ad": clean, "yok": True}, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"Kişi fotoğrafı yok (özgür lisanslı): {clean}")
    return None


def all_mentions(words, times, t_from, t_to, gap=25.0, per_person=4):
    """Her kişinin konuşmada geçtiği anlar (aralarında en az gap sn): [(an, foto, ad, sira)] sira 0 = ilk geçiş."""
    toks = [slug(w) for w in words]
    out = []
    for path, keys, meta in _all():
        hits = []
        for key in keys:
            parts = [p for p in key.split("-") if p]
            n = len(parts)
            for i in range(len(toks) - n + 1):
                ti = times[i][0] if isinstance(times[i], (tuple, list)) else times[i]
                if t_from <= ti <= t_to and _ozel_isim_mi(words[i]) and all(toks[i + j].startswith(parts[j]) for j in range(n)):
                    hits.append(ti)
            # soyadı tek başına da sayılır (ör. "Atız", "Gökdemir") — ama ancak Büyük Harfle yazıldıysa
            # (küçük harfle "özel", "atış" gibi sıradan kelimelerle karışmasın)
            if n >= 2 and len(parts[-1]) >= 4:
                for i in range(len(toks)):
                    ti = times[i][0] if isinstance(times[i], (tuple, list)) else times[i]
                    if t_from <= ti <= t_to and _ozel_isim_mi(words[i]) and toks[i].startswith(parts[-1]):
                        hits.append(ti)
        last = None
        sira = 0
        for ti in sorted(set(hits)):
            if last is None or ti - last >= gap:
                out.append((ti, path, meta.get("ad") or os.path.basename(path), sira))
                sira += 1
                last = ti
                if sira >= per_person:
                    break
    return sorted(out)
