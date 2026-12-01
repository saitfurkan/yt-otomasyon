"""Kanaldaki tüm uzun videoların kapaklarını tek tip yazıyla (Bebas Neue, son satır kırmızı) yeniden üretir.
Kapak arka planı kayıtlı görsellerden gelir (.gorsel önbelleği): ücretli istek YOK.
MOD=liste  -> yeni kapakları teshis/kapak/ klasörüne yazar (mevcut kapaklar da yanına), YouTube'a dokunmaz.
MOD=uygula -> yeni kapakları YouTube'a yükler."""
import glob
import json
import os
import re
import shutil
import urllib.request

os.environ["KREDISIZ"] = "1"
import video_pipeline as vp
import youtube_upload as yu

OUT = "teshis/kapak"


def norm(s):
    return re.sub(r"[^0-9a-zçğıöşü]", "", s.lower().replace("I", "ı").replace("İ", "i"))


def main():
    mod = os.environ.get("MOD", "liste")
    tok = yu.access_token()
    h = {"Authorization": f"Bearer {tok}"}

    def get(u):
        return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=40))
    pl = get("https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true")["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, tokn = [], ""
    while True:
        r = get(f"https://www.googleapis.com/youtube/v3/playlistItems?part=snippet&maxResults=50&playlistId={pl}" + (f"&pageToken={tokn}" if tokn else ""))
        ids += [i["snippet"]["resourceId"]["videoId"] for i in r["items"]]
        tokn = r.get("nextPageToken")
        if not tokn:
            break
    vids = []
    for i in range(0, len(ids), 50):
        vids += get("https://www.googleapis.com/youtube/v3/videos?part=snippet,status&id=" + ",".join(ids[i:i + 50]))["items"]
    scripts = {}
    for f in glob.glob("hazir/*.md"):
        try:
            meta, paras, _ = vp.parse_script(f)
            scripts[norm(meta["BAŞLIK"])] = (f, meta, paras)
        except Exception:
            pass
    os.makedirs(OUT, exist_ok=True)
    rapor = []
    sadece = norm(os.environ.get("SADECE", ""))
    import kisiler
    for v in vids:
        t = v["snippet"]["title"]
        if "#shorts" in t.lower() or (sadece and sadece not in norm(t)):
            continue
        st = v["status"].get("privacyStatus")
        sc = scripts.get(norm(t))
        try:
            urllib.request.urlretrieve(v["snippet"]["thumbnails"].get("maxres", v["snippet"]["thumbnails"]["high"])["url"],
                                       os.path.join(OUT, f"{v['id']}_eski.jpg"))
        except Exception:
            pass
        if not sc:
            rapor.append(f"{v['id']} | {st} | {t[:60]} | senaryo bulunamadı")
            continue
        f, meta, paras = sc
        tq = vp.plan_cache("kapak", vp._gkey("\n".join(paras)), lambda: None)
        tc = os.path.join(vp.GCACHE, vp._gkey(tq, vp.THUMB_STYLE) + ".img") if tq else None
        bg = os.path.join(OUT, "bg.jpg")
        if tc and os.path.exists(tc):
            shutil.copy(tc, bg)
        elif os.environ.get("KISILER"):
            bg = None                                    # kayıtlı görsel yok: koyu zemin + kişi kartları
        else:
            rapor.append(f"{v['id']} | {st} | {t[:60]} | kayıtlı kapak görseli yok")
            continue
        yeni = os.path.join(OUT, f"{v['id']}_yeni.jpg")
        import grafik
        for _, kd, _, its in vp.parse_diagrams(f):         # adı geçen kişilerin özgür lisanslı fotoğrafları
            if kd == "bag":
                for nm, _ in grafik.parse_board(its)[0]:
                    kisiler.auto(nm)
        for nm in [x.strip() for x in re.split(r"[;,]", meta.get("KİŞİLER") or "") if x.strip()]:
            kisiler.auto(nm)
        ekle = [x.strip() for x in os.environ.get("KISILER", "").split(",") if x.strip()]
        kk = [kisiler.auto(x) or kisiler.find(x) for x in ekle]
        kk = [p for p in kk if p] or [p for p, _ in kisiler.people_in("\n".join(paras), 3)]
        vp.make_thumbnail(bg, meta.get("KAPAK") or meta["BAŞLIK"].split(":")[0], yeni, people=kk)
        if bg:
            os.remove(bg)
        durum = "hazır"
        if mod == "uygula":
            rq = urllib.request.Request(f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={v['id']}",
                                        data=open(yeni, "rb").read(), method="POST",
                                        headers={"Authorization": f"Bearer {tok}", "Content-Type": "image/jpeg"})
            try:
                urllib.request.urlopen(rq, timeout=60).read()
                durum = "YÜKLENDİ"
            except Exception as e:
                durum = "yüklenemedi: " + str(e)[:80]
        rapor.append(f"{v['id']} | {st} | {t[:60]} | {os.path.basename(f)} | {durum}")
    open(os.path.join(OUT, "rapor.txt"), "w").write("\n".join(rapor) + "\n")
    print("\n".join(rapor))


if __name__ == "__main__":
    main()
