import youtube_upload as yu, json, urllib.request
tok=yu.access_token()
r=yu._api(tok,"https://www.googleapis.com/youtube/v3/videos?part=status,snippet,statistics&id=wNjGLleez6A")
for it in r.get("items",[]): print(it["status"].get("privacyStatus"), it["status"].get("publishAt"), it["snippet"]["title"][:50], it.get("statistics"))
