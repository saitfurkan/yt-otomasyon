"""Örnek kanal analizi: kanalın en çok izlenen uzun videolarını bulur, indirir, her N saniyede bir kare alıp
temas sayfaları (kontakt) üretir, sahne değişim sıklığını ölçer. Çıktı: teshis/ornek/<kanal>/"""
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

import youtube_upload as yu

HANDLE = os.environ.get("KANAL", "").strip().lstrip("@")
N = int(os.environ.get("ADET", "3"))
OUT = f"teshis/ornek/{HANDLE or 'video'}"
os.makedirs(OUT, exist_ok=True)
VIDEOLAR = [x.strip() for x in os.environ.get("VIDEOLAR", "").replace(",", " ").split() if x.strip()]
tok = None if VIDEOLAR else yu.access_token()


def get(path, **q):
    u = "https://www.googleapis.com/youtube/v3/" + path + "?" + urllib.parse.urlencode(q)
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"Authorization": f"Bearer {tok}"}), timeout=40))


def dur_s(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso)
    return sum(int(x or 0) * k for x, k in zip(m.groups(), (3600, 60, 1)))


if VIDEOLAR:                      # API'siz: video kimlikleri doğrudan verildi (YouTube API izni gerekmez)
    rapor = [f"KANAL: {HANDLE} (API'siz, {len(VIDEOLAR)} video)"]
    secim = [{"id": v, "snippet": {"title": v}} for v in VIDEOLAR]
else:
    ch = get("channels", part="snippet,statistics,contentDetails", forHandle=HANDLE)["items"][0]
    cid = ch["id"]
    rapor = [f"KANAL: {ch['snippet']['title']} | abone {ch['statistics'].get('subscriberCount')} | video {ch['statistics'].get('videoCount')}"]
    ids = [i["id"]["videoId"] for i in get("search", part="id", channelId=cid, order="viewCount", type="video", maxResults=25)["items"]]
    vids = get("videos", part="snippet,statistics,contentDetails", id=",".join(ids))["items"]
    vids = [v for v in vids if dur_s(v["contentDetails"]["duration"]) > 300]
    rapor.append("EN ÇOK İZLENEN UZUN VİDEOLAR:")
    for v in vids[:12]:
        try:
            th = v["snippet"]["thumbnails"]
            urllib.request.urlretrieve((th.get("maxres") or th["high"])["url"], os.path.join(OUT, f"kapak_{v['id']}.jpg"))
        except Exception:
            pass
        rapor.append(f"  {v['id']} | {int(v['statistics'].get('viewCount', 0)):,} izlenme | {dur_s(v['contentDetails']['duration'])//60} dk | {v['snippet']['title'][:90]}")
    # son yüklenenlerden de 1 tane (güncel tarz)
    up = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    recent = [i["snippet"]["resourceId"]["videoId"] for i in get("playlistItems", part="snippet", playlistId=up, maxResults=10)["items"]]
    rv = [v for v in get("videos", part="snippet,contentDetails,statistics", id=",".join(recent))["items"] if dur_s(v["contentDetails"]["duration"]) > 300]
    secim = vids[:N - 1] + [v for v in rv if v["id"] not in [x["id"] for x in vids[:N - 1]]][:1]
for v in (secim if os.environ.get("INDIR", "1") == "1" else []):
    vid = v["id"]
    d = os.path.join(OUT, vid)
    os.makedirs(d, exist_ok=True)
    mp4 = f"/tmp/{vid}.mp4"
    r = subprocess.run(["yt-dlp", "-f", "bv*[height<=480]+ba/b[height<=480]", "--merge-output-format", "mp4", "-o", mp4,
                        "--write-auto-subs", "--sub-langs", "tr", "--sub-format", "vtt", "--skip-download" if False else "--no-playlist",
                        f"https://www.youtube.com/watch?v={vid}"], capture_output=True, text=True)
    if not os.path.exists(mp4):
        rapor.append(f"{vid}: İNDİRİLEMEDİ: {(r.stderr or r.stdout)[-300:]}")
        continue
    L = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp4],
                             capture_output=True, text=True).stdout.strip() or 0)
    # sahne değişimleri
    sc = subprocess.run(["ffmpeg", "-i", mp4, "-vf", "select='gt(scene,0.30)',showinfo", "-f", "null", "-"],
                        capture_output=True, text=True).stderr
    cuts = [float(x) for x in re.findall(r"pts_time:([\d.]+)", sc)]
    # her 5 sn'de bir kare, 6x5 temas sayfaları
    step = 5
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", mp4, "-vf",
                    f"fps=1/{step},scale=384:-2,drawtext=text='%{{pts\\:hms}}':x=6:y=6:fontsize=18:fontcolor=yellow:box=1:boxcolor=black@0.6,"
                    f"setpts=N/TB*{step},tile=6x5", "-vsync", "0", os.path.join(d, "kontakt_%02d.jpg")])
    for f in os.listdir("/tmp"):
        if f.startswith(vid) and f.endswith(".vtt"):
            os.replace(os.path.join("/tmp", f), os.path.join(d, "altyazi.vtt"))
    rapor.append(f"{vid} | {v['snippet']['title'][:80]} | {L/60:.1f} dk | {len(cuts)} kesme, ortalama {L/max(1,len(cuts)):.1f} sn'de bir")
    os.remove(mp4)
open(os.path.join(OUT, "rapor.txt"), "w").write("\n".join(rapor) + "\n")
print("\n".join(rapor))
