"""YouTube Data API v3: refresh-token ile giriş, kaynaklı (resumable) yükleme, kapak ve zamanlama.
Gizli anahtarlar sadece ortam değişkenlerinden okunur: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN."""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kanal


def access_token():
    data = urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"].strip(), "client_secret": os.environ["YT_CLIENT_SECRET"].strip(),
        "refresh_token": os.environ["YT_REFRESH_TOKEN"].strip(), "grant_type": "refresh_token"}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=data), timeout=40) as r:
            return json.load(r)["access_token"]
    except urllib.error.HTTPError as e:
        # 14 Aralık (Furkan): "HTTP Error 400" tek başına teşhis edilemiyordu; Google'ın asıl
        # sebebini (ör. invalid_grant = refresh token iptal/süresi dolmuş) gövdeden okuyup
        # hataya ekliyoruz ki bir dahaki sefere elle mi bakmak gerekiyor hemen anlaşılsın.
        try:
            body = e.read().decode("utf-8", "ignore")[:500]
        except Exception:
            body = ""
        raise RuntimeError(f"YouTube OAuth token yenilenemedi (HTTP {e.code}): {body}") from e


THUMB_ERR = {"msg": ""}


def upload(path, title, description, tags, publish_at=None, shorts=False, thumb=None, category="25"):
    tok = access_token()
    status = {"privacyStatus": "private" if publish_at else "public", "selfDeclaredMadeForKids": False}
    if publish_at:
        status["publishAt"] = publish_at          # ISO 8601, örn. 2026-11-29T16:00:00Z
    description = description.encode("utf-8")[:4800].decode("utf-8", "ignore")      # YouTube sınırı 5000 BAYT (karakter değil)
    body = {"snippet": {"title": title[:100], "description": description, "tags": tags[:15],
                        "categoryId": category, "defaultLanguage": kanal.LANG, "defaultAudioLanguage": kanal.LANG},
            "status": status}
    size = os.path.getsize(path)
    req = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            loc = r.headers["Location"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"YouTube {e.code}: " + e.read().decode("utf-8", "ignore")[:400]) from None
    chunk = 8 * 1024 * 1024
    sent = 0
    with open(path, "rb") as f:
        while sent < size:
            data = f.read(chunk)
            end = sent + len(data) - 1
            for attempt in range(5):
                try:
                    rq = urllib.request.Request(loc, data=data, method="PUT", headers={
                        "Content-Length": str(len(data)), "Content-Range": f"bytes {sent}-{end}/{size}"})
                    with urllib.request.urlopen(rq, timeout=300) as r:
                        res = json.load(r)
                        vid = res["id"]
                        break
                except urllib.error.HTTPError as e:
                    if e.code == 308:
                        vid = None
                        break
                    if attempt == 4:
                        raise
                    time.sleep(3 * (attempt + 1))
            sent += len(data)
    if thumb and vid:
        try:
            rq = urllib.request.Request(
                f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}",
                data=open(thumb, "rb").read(), method="POST",
                headers={"Authorization": f"Bearer {tok}", "Content-Type": "image/jpeg"})
            urllib.request.urlopen(rq, timeout=60).read()
            THUMB_ERR["msg"] = ""
        except Exception as e:
            THUMB_ERR["msg"] = str(e)[:150]
            print("kapak yüklenemedi:", str(e)[:150])
    return vid


def find_uploaded(title):
    """Kanalın yüklemeler listesinden başlığı eşleşen en yeni videonun kimliği (1 kota birimi)."""
    tok = access_token()
    def get(url):
        return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"}), timeout=40))
    ch = get("https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true")
    pl = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    items = get(f"https://www.googleapis.com/youtube/v3/playlistItems?part=snippet&maxResults=50&playlistId={pl}")["items"]
    for it in items:
        if it["snippet"]["title"].strip() == title.strip()[:100]:
            return it["snippet"]["resourceId"]["videoId"]
    return None


if __name__ == "__main__":
    print(upload(sys.argv[1], "test", "test", [], None))


# ---------------------------------------------------------------- yayın takvimi (2 günde 1 video)
MAIN_H, MAIN_M = kanal.MAIN_HM      # MOB&COG: 12:00 Türkiye | Noxa: 12:00 New York
S1_H, S1_M = kanal.S1_HM            # ilk Short, video günü
SN_H, SN_M = kanal.SN_HM            # diğer Short'lar, sonraki günler; ana videoyla çakışmasın
GAP_DAYS = 2
YAYIN_GUNLERI = kanal.YAYIN_GUNLERI  # MOB&COG: Pzt/Çar/Cum | Noxa: Sal/Per/Cmt


def next_day(after_date, inclusive=False):
    """after_date'ten sonraki (inclusive ise kendisi de olabilir) ilk yayın günü."""
    import datetime
    d = after_date if inclusive else after_date + datetime.timedelta(days=1)
    while d.weekday() not in YAYIN_GUNLERI:
        d += datetime.timedelta(days=1)
    return d


def _api(tok, url, method="GET", body=None):
    h = {"Authorization": f"Bearer {tok}"}
    data = None
    if body is not None:
        h["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(url, headers=h, data=data, method=method), timeout=40) as r:
        return json.load(r) if r.length != 0 else {}


def scheduled(tok=None, with_public=False):
    """Kanaldaki zamanlanmış (gizli + publishAt) videolar: [(id, başlık, açıklama, publishAt)]."""
    tok = tok or access_token()
    pl = _api(tok, "https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true")["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [it["snippet"]["resourceId"]["videoId"] for it in
           _api(tok, f"https://www.googleapis.com/youtube/v3/playlistItems?part=snippet&maxResults=50&playlistId={pl}")["items"]]
    out = []
    for i in range(0, len(ids), 50):
        for v in _api(tok, "https://www.googleapis.com/youtube/v3/videos?part=snippet,status&id=" + ",".join(ids[i:i + 50]))["items"]:
            st = v["status"]
            if st.get("privacyStatus") == "private" and st.get("publishAt"):
                out.append((v["id"], v["snippet"]["title"], v["snippet"].get("description", ""), st["publishAt"]))
            elif with_public and st.get("privacyStatus") == "public":
                out.append((v["id"], v["snippet"]["title"], v["snippet"].get("description", ""), v["snippet"]["publishedAt"]))
    return out


def _dt(s):
    import datetime
    return datetime.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")


def _iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def jit(dt, kind="ana"):
    """Yayın saatini her gün farklı yap (Furkan, 2 Aralık: hep 12:00 olmasın, ör. 11:00, 11:30, 12:05, 13:10).
    Tarihe göre sabit (yeniden hesaplanınca aynı çıkar) rastgele kayma: ana video -60/+75 dk, Short'lar -40/+50 dk."""
    import datetime
    import random
    r = random.Random(f"{kanal.KANAL}-{dt.date().isoformat()}-{kind}")
    lo, hi = (-60, 75) if kind == "ana" else (-40, 50)
    m = r.randint(lo, hi)
    if m % 15 == 0:
        m += r.choice((-3, 4, 7))
    return dt + datetime.timedelta(minutes=m)


def slots(n_shorts, tok=None):
    """Yeni video için takvim: son zamanlanmış ana videodan sonraki ilk yayın günü (Pzt/Çar/Cum) 12:00 TR (en erken: 1 saat sonrası).
    Dönüş: [ana, short1, short2, ...] ISO zamanları."""
    import datetime
    now = datetime.datetime.utcnow()
    day = now.date()
    first = datetime.datetime(day.year, day.month, day.day, MAIN_H, MAIN_M)
    if first < now + datetime.timedelta(hours=1):
        first += datetime.timedelta(days=1)
    first = datetime.datetime.combine(next_day(first.date(), True), first.time())
    try:
        # zamanlanmış VE yakında yayınlanmış ana videolar: 2 günlük aralık yayınlanmış videoya göre de korunur
        mains = [_dt(p) for _, t, _, p in scheduled(tok, with_public=True) if "#shorts" not in t.lower()]
        if mains:
            last = max(mains)
            cand = datetime.datetime.combine(next_day(last.date()), datetime.time(MAIN_H, MAIN_M))
            first = max(first, cand)
    except Exception as e:
        print("takvim okunamadı:", e)
    if os.environ.get("ANA_ZAMAN", "").strip():          # elle verilen yayın zamanı (ISO, UTC); geçmişse hemen sonrası
        try:
            first = max(_dt(os.environ["ANA_ZAMAN"].strip()), now + datetime.timedelta(minutes=20))
        except Exception as e:
            print("ANA_ZAMAN okunamadı:", e)
    out = [first if os.environ.get("ANA_ZAMAN", "").strip() else jit(first, "ana")]
    for k in range(1, n_shorts + 1):
        if k == 1:
            out.append(jit(first.replace(hour=S1_H, minute=S1_M), f"s{k}"))
        else:
            out.append(jit((first + datetime.timedelta(days=k - 1)).replace(hour=SN_H, minute=SN_M), f"s{k}"))
    return [_iso(x) for x in out]


def delete_video(tok, vid):
    """Videoyu kalıcı olarak siler (ör. hatalı bulunup düzeltilerek yeniden yüklenen eski kopya)."""
    _api(tok, f"https://www.googleapis.com/youtube/v3/videos?id={vid}", "DELETE")


def set_publish(tok, vid, when):
    _api(tok, "https://www.googleapis.com/youtube/v3/videos?part=status", "PUT",
         {"id": vid, "status": {"privacyStatus": "private", "publishAt": when, "selfDeclaredMadeForKids": False}})


def reschedule_all():
    """Zamanlanmış ana videoları Pzt/Çar/Cum 12:00 TR'ye, Short'larını 21:30 / 18:00 TR'ye yeniden dizer."""
    import datetime
    tok = access_token()
    sch = scheduled(tok)
    mains = sorted([x for x in sch if "#shorts" not in x[1].lower()], key=lambda x: x[3])
    now = datetime.datetime.utcnow()
    day = now.date()
    first = datetime.datetime(day.year, day.month, day.day, MAIN_H, MAIN_M)
    if first < now + datetime.timedelta(hours=1):
        first += datetime.timedelta(days=1)
    sch_ids = {x[0] for x in sch}
    pub = [_dt(x[3]) for x in scheduled(tok, with_public=True)
           if "#shorts" not in x[1].lower() and x[0] not in sch_ids]
    if pub:
        last = max(pub)
        first = max(first, datetime.datetime.combine(next_day(last.date()), datetime.time(MAIN_H, MAIN_M)))
    first = datetime.datetime.combine(next_day(first.date(), True), first.time())
    plan = []
    d0 = None
    for k, (vid, title, _, _) in enumerate(mains):
        d0 = first if d0 is None else datetime.datetime.combine(next_day(d0.date()), first.time())
        plan.append((vid, title, _iso(max(jit(d0, "ana"), now + datetime.timedelta(minutes=30)))))
        shorts = sorted([x for x in sch if f"youtu.be/{vid}" in x[2]], key=lambda x: x[3])
        for j, (sid, st, _, _) in enumerate(shorts):
            t = d0.replace(hour=S1_H, minute=S1_M) if j == 0 else (d0 + datetime.timedelta(days=j)).replace(hour=SN_H, minute=SN_M)
            plan.append((sid, st, _iso(jit(t, f"s{j + 1}"))))
    for vid, title, when in plan:
        set_publish(tok, vid, when)
        print(when, vid, title)
    return plan
