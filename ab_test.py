"""Otomatik A/B testi (Furkan, 2 Aralık 2026: "AB testi yap, beni uğraştırma").
YouTube'un kendi A/B aracı API ile başlatılamıyor; bu yüzden sıralı test: yayından sonra 72 saat boyunca kapak/başlık
seçenekleri 6 saatlik dilimlerle dönüşümlü gösterilir (A,B,C,A,B,C...), her dilimde gelen izlenme o seçeneğe yazılır.
Sonunda en çok izlenme getiren seçenek kalıcı olur ve Telegram'a bildirilir. Saatlik ve günlük farkları dengelemek için
her seçenek günün farklı saatlerine düşecek şekilde döner. Kayıtlar: ab/<video_id>/ (kapaklar) + ab/<video_id>.json."""
import datetime
import json
import os
import shutil
import urllib.request

import youtube_upload as yu

HERE = os.path.dirname(os.path.abspath(__file__))
AB = os.path.join(HERE, "ab")
SLOT_H = 6
SLOTS = 12          # 72 saat


def _kanal():
    try:
        import kanal
        return kanal.KANAL
    except Exception:
        return "mobcog"


def register(vid, titles, thumbs, publish_at):
    os.makedirs(os.path.join(AB, vid), exist_ok=True)
    paths = []
    for i, p in enumerate(thumbs[:3]):
        if p and os.path.exists(p):
            dst = os.path.join(AB, vid, "abc"[i] + ".jpg")
            shutil.copy(p, dst)
            paths.append(os.path.relpath(dst, HERE))
    n = max(len(paths), len(titles[:3]))
    rec = {"vid": vid, "titles": (titles[:3] + [titles[0]] * 3)[:n], "thumbs": (paths + paths[:1] * 3)[:n],
           "start": publish_at or yu._iso(datetime.datetime.utcnow()), "slots": [], "done": False, "kanal": _kanal()}
    rec["a_sig"] = _sig(rec)                            # yüklemede bu kapak zaten kondu
    if rec["kanal"] == "noxa":                          # Furkan 3 Aralık: Noxa'da tek kapak, A/B dönüşümü yok
        rec.update(done=True, winner=0, note="Noxa: tek kapak")
    json.dump(rec, open(os.path.join(AB, vid + ".json"), "w"), ensure_ascii=False, indent=1)
    return rec


def _api(tok, url, method="GET", body=None):
    return yu._api(tok, url, method, body)


def _views(tok, vid):
    r = _api(tok, f"https://www.googleapis.com/youtube/v3/videos?part=statistics&id={vid}")
    return int(r["items"][0]["statistics"].get("viewCount", 0)) if r.get("items") else None


def _apply(tok, vid, title, thumb):
    r = _api(tok, f"https://www.googleapis.com/youtube/v3/videos?part=snippet&id={vid}")
    if not r.get("items"):
        return False
    sn = r["items"][0]["snippet"]
    if title and sn.get("title") != title:
        body = {"id": vid, "snippet": {"title": title[:100], "description": sn.get("description", ""),
                                       "tags": sn.get("tags", []), "categoryId": sn.get("categoryId", "25"),
                                       "defaultLanguage": sn.get("defaultLanguage", "tr")}}
        _api(tok, "https://www.googleapis.com/youtube/v3/videos?part=snippet", "PUT", body)
    if thumb and os.path.exists(os.path.join(HERE, thumb)):
        req = urllib.request.Request(f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}",
                                     data=open(os.path.join(HERE, thumb), "rb").read(), method="POST",
                                     headers={"Authorization": f"Bearer {tok}", "Content-Type": "image/jpeg"})
        urllib.request.urlopen(req, timeout=60)
    return True


def order(n):
    """12 dilim için dönüşüm: her seçenek farklı günlere ve saatlere dağılır."""
    base = list(range(n))
    seq = []
    k = 0
    while len(seq) < SLOTS:
        seq += base[k % n:] + base[:k % n]
        k += 1
    return seq[:SLOTS]


def _ensure_a(rec, tok):
    """Asıl kapak dosyası yoksa (sonradan teste alınan video) YouTube'daki mevcut kapağı indir."""
    a = rec["thumbs"][0] if rec["thumbs"] else None
    if a and os.path.exists(os.path.join(HERE, a)):
        return
    r = _api(tok, f"https://www.googleapis.com/youtube/v3/videos?part=snippet&id={rec['vid']}")
    th = r["items"][0]["snippet"]["thumbnails"] if r.get("items") else {}
    url = (th.get("maxres") or th.get("standard") or th.get("high") or {}).get("url")
    if url:
        dst = os.path.join(AB, rec["vid"], "a.jpg")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, "wb").write(urllib.request.urlopen(url, timeout=60).read())
        rec["thumbs"][0] = os.path.relpath(dst, HERE)


def _sig(rec):
    p = os.path.join(HERE, rec["thumbs"][0]) if rec.get("thumbs") else ""
    if not (p and os.path.exists(p)):
        return None
    import hashlib
    return hashlib.md5(open(p, "rb").read()).hexdigest() + "|" + (rec["titles"][0] if rec.get("titles") else "")


def presync(rec, tok):
    """Yayından ÖNCE: A kapağı/başlığı sonradan yenilendiyse (ab_kapak.py) YouTube'daki zamanlanmış videoya hemen uygula.
    (3 Aralık: Noxa'nın ilk videosunda yeni kapaklar depoda kaldı, YouTube'da eski kapak duruyordu.)"""
    sig = _sig(rec)
    if not sig or rec.get("a_sig") == sig:
        return False
    _apply(tok, rec["vid"], rec["titles"][0], rec["thumbs"][0])
    rec["a_sig"] = sig
    print("A/B ön kapak uygulandı:", rec["vid"])
    return True


def step(rec, tok, say=None):
    now = datetime.datetime.utcnow()
    start = yu._dt(rec["start"])
    if rec.get("done"):
        return False
    if now < start + datetime.timedelta(minutes=10):
        return presync(rec, tok)
    _ensure_a(rec, tok)
    n = len(rec["titles"])
    if n < 2:
        rec["done"] = True
        return True
    seq = order(n)
    idx = int((now - start).total_seconds() // (SLOT_H * 3600))
    views = _views(tok, rec["vid"])
    if views is None:
        rec["done"] = True
        rec["note"] = "video bulunamadı"
        return True
    cur = rec["slots"][-1] if rec["slots"] else None
    if cur and cur["i"] == idx:
        return False                                   # aynı dilim, iş yok
    if cur and cur.get("end") is None:
        cur["end"] = views
        cur["gain"] = views - cur["v0"]
    if idx >= SLOTS:
        score = [0] * n
        cnt = [0] * n
        for s in rec["slots"]:
            if s.get("gain") is not None:
                score[s["var"]] += s["gain"]
                cnt[s["var"]] += 1
        avg = [score[i] / cnt[i] if cnt[i] else 0 for i in range(n)]
        win = max(range(n), key=lambda i: avg[i])
        if avg[win] < 1.15 * avg[0]:
            win = 0                                     # belirgin fark yoksa ilk seçenek
        _apply(tok, rec["vid"], rec["titles"][win], rec["thumbs"][win])
        rec.update(done=True, winner=win, avg=avg)
        if say:
            lines = [f"{'ABC'[i]}: {rec['titles'][i][:60]} → dilim başı {avg[i]:.0f} izlenme" for i in range(n)]
            say("A/B testi bitti (https://youtu.be/" + rec["vid"] + "):\n" + "\n".join(lines) +
                f"\nKazanan: {'ABC'[win]} (kalıcı yapıldı)")
        return True
    var = seq[idx]
    _apply(tok, rec["vid"], rec["titles"][var], rec["thumbs"][var])
    rec["slots"].append({"i": idx, "var": var, "v0": views, "t": yu._iso(now), "end": None})
    return True


def main():
    tok = yu.access_token()
    say = None
    try:
        import telegram_intake as ti
        cid = open(os.path.join(HERE, ".chat", "id")).read().strip()
        say = lambda m: ti.say(cid, m)
    except Exception:
        pass
    changed = False
    for f in sorted(os.listdir(AB)) if os.path.isdir(AB) else []:
        if not f.endswith(".json"):
            continue
        p = os.path.join(AB, f)
        rec = json.load(open(p))
        if rec.get("vid") in {"2YQHD3XwrDA"}:
            if not rec.get("done"):
                rec["done"] = True
                json.dump(rec, open(p, "w"), ensure_ascii=False, indent=1)
                changed = True
            continue
        if rec.get("kanal", "mobcog") != _kanal():
            continue                                    # diğer kanalın videosu: o kanalın anahtarıyla ayrı çalışır
        try:
            if step(rec, tok, say):
                json.dump(rec, open(p, "w"), ensure_ascii=False, indent=1)
                changed = True
                print("A/B:", rec["vid"], "dilim", len(rec["slots"]), "bitti" if rec.get("done") else "")
        except Exception as e:
            body = ""
            try:
                body = e.read().decode()[:400]
            except Exception:
                pass
            print("A/B hata:", rec.get("vid"), e, body)
    return changed


if __name__ == "__main__":
    main()
