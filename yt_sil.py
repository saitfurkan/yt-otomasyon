"""Henüz yayına çıkmamış (gizli + zamanlanmış) bir videoyu ve onun Short'larını siler.
Kullanım: BASLIK="..." python yt_sil.py   Yayındaki (public) hiçbir videoya dokunmaz."""
import json
import os
import urllib.request

import youtube_upload as yu


def main():
    title = os.environ["BASLIK"].strip()[:100]
    tok = yu.access_token()
    h = {"Authorization": f"Bearer {tok}"}

    def get(url):
        return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=40))
    pl = get("https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true")["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [it["snippet"]["resourceId"]["videoId"] for it in
           get(f"https://www.googleapis.com/youtube/v3/playlistItems?part=snippet&maxResults=50&playlistId={pl}")["items"]]
    vids = get("https://www.googleapis.com/youtube/v3/videos?part=snippet,status&id=" + ",".join(ids))["items"]
    mains = [v["id"] for v in vids if v["snippet"]["title"].strip() == title]
    hedef = []
    for v in vids:
        st = v["status"]
        yayinda_sil = os.environ.get("YAYINDAKI") == "1" and v["id"] in mains   # Furkan açıkça istediyse
        if not yayinda_sil and (st.get("privacyStatus") != "private" or not st.get("publishAt")):
            continue                                   # yayında ya da zamanlanmamış: dokunma
        if v["id"] in mains or any(f"youtu.be/{m}" in v["snippet"].get("description", "") for m in mains):
            hedef.append((v["id"], v["snippet"]["title"]))
    for vid, t in hedef:
        req = urllib.request.Request(f"https://www.googleapis.com/youtube/v3/videos?id={vid}", headers=h, method="DELETE")
        urllib.request.urlopen(req, timeout=40)
        print("silindi:", vid, t)
    print(f"toplam {len(hedef)} silindi")
    open("silinenler.txt", "w").write("\n".join(t for _, t in hedef))


if __name__ == "__main__":
    main()
