import json, os, urllib.parse, urllib.request
import youtube_upload as yu
tok = yu.access_token()
def get(p, **q):
    u = "https://www.googleapis.com/youtube/v3/" + p + "?" + urllib.parse.urlencode(q)
    try:
        return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"Authorization": f"Bearer {tok}"}), timeout=30))
    except Exception as e:
        return {"hata": str(e)[:200]}
for h in os.environ.get("TUTAMAC", "cark").split(","):
    r = get("channels", part="snippet,statistics", forHandle=h.strip())
    it = r.get("items") or []
    print("TUTAMAC @%s:" % h.strip(), "DOLU -> " + it[0]["snippet"]["title"] + " (" + str(it[0]["statistics"].get("subscriberCount")) + " abone)" if it else "boş görünüyor")
for q in os.environ.get("ARA", "Çark").split(","):
    r = get("search", part="snippet", q=q.strip(), type="channel", maxResults=10, regionCode="TR")
    for it in r.get("items", []):
        cid = it["snippet"]["channelId"]
        st = get("channels", part="statistics,snippet", id=cid).get("items", [{}])[0]
        print("ARAMA", q.strip(), "|", it["snippet"]["title"], "|", st.get("snippet", {}).get("customUrl"), "|", st.get("statistics", {}).get("subscriberCount"), "abone |", it["snippet"]["description"][:60].replace("\n", " "))
