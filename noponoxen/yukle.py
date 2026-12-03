"""noponoxen: kuyruktaki klipleri YouTube Shorts olarak HEMEN herkese açık yükler.
kuyruk.json: [{"dosya": "noponoxen/kuyruk/smj1.mp4", "baslik": "...", "aciklama": "...", "etiketler": [...],
               "kampanya": "...", "zorunlu": ["#SocialMediaJustice", ...]}]
Zorunlu etiket/cümle eksikse o klip YÜKLENMEZ. Sonuç noponoxen/sonuc.json'a yazılır ve Telegram'a gider."""
import json, os, sys, time, urllib.parse, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ["YT_REFRESH_TOKEN"] = os.environ.get("YT_REFRESH_TOKEN_NOPONOXEN", "").strip()
if not os.environ["YT_REFRESH_TOKEN"]:
    raise SystemExit("YT_REFRESH_TOKEN_NOPONOXEN yok: yanlış kanala yüklememek için duruyorum.")
import kanal; kanal.LANG = "en"
import youtube_upload as yu

def tg(text):
    tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(); cf = os.path.join(ROOT, ".chat", "id")
    if not tok or not os.path.exists(cf): return
    d = urllib.parse.urlencode({"chat_id": open(cf).read().strip(), "text": text, "disable_web_page_preview": "true"}).encode()
    try: urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=d), timeout=30).read()
    except Exception as e: print("telegram:", e)

# Kanal kontrolü: izin verilen kanal noponoxen/nopenoxen değilse hiçbir şey yükleme
t = yu.access_token()
ch = json.load(urllib.request.urlopen(urllib.request.Request(
    "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true", headers={"Authorization": "Bearer " + t}), timeout=40))
ad = ch["items"][0]["snippet"]["title"]
if not ad.strip().lower().startswith(("nopenoxen", "noponoxen")):
    tg(f"[noponoxen] DUR: izinli kanal '{ad}', noponoxen değil. Yükleme yapılmadı."); raise SystemExit(ad)

kuyruk = json.load(open(os.path.join(HERE, "kuyruk.json")))
sp = os.path.join(HERE, "sonuc.json")
sonuc = json.load(open(sp)) if os.path.exists(sp) else []
yapilan = {s["dosya"] for s in sonuc if s.get("url")}
for k in kuyruk:
    if k["dosya"] in yapilan: continue
    metin = k["baslik"] + "\n" + k["aciklama"]
    eksik = [z for z in k.get("zorunlu", []) if z.lower() not in metin.lower()]
    if eksik:
        sonuc.append({**k, "hata": "eksik: " + ", ".join(eksik)}); continue
    try:
        vid = yu.upload(os.path.join(ROOT, k["dosya"]), k["baslik"], k["aciklama"], k.get("etiketler", []), None, shorts=True, category="24")
        url = f"https://www.youtube.com/shorts/{vid}"
        sonuc.append({**k, "url": url, "zaman": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        tg(f"[noponoxen] Yüklendi ({k.get('kampanya','')}): {url}")
    except Exception as e:
        sonuc.append({**k, "hata": str(e)[:300]}); tg(f"[noponoxen] Yükleme hatası {k['dosya']}: {str(e)[:200]}")
    json.dump(sonuc, open(sp, "w"), indent=1, ensure_ascii=False)
json.dump(sonuc, open(sp, "w"), indent=1, ensure_ascii=False)
print(json.dumps(sonuc, ensure_ascii=False, indent=1))
