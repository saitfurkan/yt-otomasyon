"""Furkan'ın eklediği kişi fotoğrafları (kisiler/<ad-soyad>.jpg + .txt). Ada göre bulma ve açıklama kaynakları."""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "kisiler")
TR = str.maketrans("çğıöşüâîûÇĞİÖŞÜÂÎÛ", "cgiosuaiuCGIOSUAIU")


def slug(s):
    s = re.sub(r"\(.*?\)", " ", s).translate(TR).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def _all():
    out = []
    if not os.path.isdir(DIR):
        return out
    for f in sorted(os.listdir(DIR)):
        if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            stem = os.path.splitext(f)[0]
            meta = {}
            mp = os.path.join(DIR, stem + ".json")
            if os.path.exists(mp):
                try:
                    meta = json.load(open(mp, encoding="utf-8"))
                except Exception:
                    pass
            keys = {stem} | {slug(a) for a in meta.get("lakap", [])}
            out.append((os.path.join(DIR, f), keys, meta))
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


def credits(text):
    """Metinde adı geçen ve fotoğrafı kullanılan kişilerin kaynak satırları."""
    low = slug(text)
    out = []
    for path, keys, meta in _all():
        if any(k and k in low for k in keys):
            out.append(f"{meta.get('ad', os.path.basename(path))}: {meta.get('kaynak') or 'kaynak belirtilmedi'}")
    return out


def people_in(text, limit=3):
    """Metinde geçen, fotoğrafı olan kişiler (kapak için), metinde ilk geçiş sırasıyla."""
    low = slug(text)
    hits = []
    for path, keys, meta in _all():
        pos = [low.find(k) for k in keys if k and k in low]
        if pos:
            hits.append((min(pos), path, meta.get("ad", "")))
    return [(p, a) for _, p, a in sorted(hits)[:limit]]
