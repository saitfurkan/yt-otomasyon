"""Tek seferlik: YouTube izni için cihaz kodu akışı. Kodu Telegram'dan gönderir, onayı bekler,
refresh token'ı yine Telegram'dan (senin özel sohbetine) gönderir.
"""
import http.client
import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"].strip()
CID, CSEC = os.environ["YT_CLIENT_ID"].strip(), os.environ["YT_CLIENT_SECRET"].strip()
_K = os.environ.get("KANAL", "").strip().lower()
NOXA = _K == "noxa"
NOPO = _K in ("noponoxen", "nopenoxen", "nope noxen")
SECRET = "YT_REFRESH_TOKEN_NOXA" if NOXA else ("YT_REFRESH_TOKEN_NOPONOXEN" if NOPO else "YT_REFRESH_TOKEN")
KANAL_AD = "NOXA" if NOXA else ("NOPENOXEN" if NOPO else "MOB&COG")


def tg(method, **p):
    data = urllib.parse.urlencode(p).encode()
    last_err = None
    for i in range(5):
        try:
            req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}", data=data)
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)["result"]
        except (
            urllib.error.URLError,
            ConnectionResetError,
            TimeoutError,
            socket.timeout,
            http.client.HTTPException,
        ) as e:
            last_err = e
            time.sleep(2 * (i + 1))
    raise last_err


def post(url, **p):
    for i in range(3):
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode(p).encode())
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            return json.loads(e.read().decode())
        except (urllib.error.URLError, ConnectionResetError, TimeoutError, socket.timeout) as e:
            if i == 2:
                raise
            time.sleep(2 * (i + 1))


ups = tg("getUpdates", timeout=0)
chats = [u["message"]["chat"]["id"] for u in ups if "message" in u]
_cf = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".chat", "id")
if os.path.exists(_cf):
    chats.append(open(_cf).read().strip())
if not chats:
    raise SystemExit("Önce Telegram'da bota herhangi bir mesaj yaz (örnek: merhaba), sonra bu işi tekrar çalıştır.")
chat = chats[-1]

dc = post(
    "https://oauth2.googleapis.com/device/code",
    client_id=CID,
    scope="https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube",
)
if "device_code" not in dc:
    tg("sendMessage", chat_id=chat, text="Google hatası: " + json.dumps(dc)[:500])
    raise SystemExit(dc)

tg(
    "sendMessage",
    chat_id=chat,
    text=(
        f"YouTube izni için: google.com/device adresine git, bu kodu yaz: {dc['user_code']}\n"
        f"Google hesabınla giriş yap. Hesap/kanal seçme ekranı çıkarsa {KANAL_AD} kanalını seç ve izin ver. 15 dakikan var."
    ),
)

end = time.time() + 900
while time.time() < end:
    time.sleep(max(5, dc.get("interval", 5)))
    r = post(
        "https://oauth2.googleapis.com/token",
        client_id=CID,
        client_secret=CSEC,
        device_code=dc["device_code"],
        grant_type="urn:ietf:params:oauth:grant-type:device_code",
    )
    if "refresh_token" in r:
        try:
            rq = urllib.request.Request(
                "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
                headers={"Authorization": "Bearer " + r["access_token"]},
            )
            ad = json.load(urllib.request.urlopen(rq, timeout=40))["items"][0]["snippet"]["title"]
        except Exception:
            ad = "?"
        temiz_ad = ad.strip().upper().replace(" ", "").replace("NOPON", "NOPEN")
        uygun = temiz_ad.startswith(KANAL_AD.split("&")[0][:4])
        tg(
            "sendMessage",
            chat_id=chat,
            text=(
                f"İzin verilen kanal: {ad}\n"
                + ("" if uygun else f"DİKKAT: Bu {KANAL_AD} değil gibi görünüyor. Yanlış kanalsa bu kodu kaydetme, işi tekrar çalıştır.\n")
                + f"Bu kodu GitHub'da {SECRET} adıyla secret olarak ekle:"
            ),
        )
        tg("sendMessage", chat_id=chat, text=r["refresh_token"])
        print("token gönderildi")
        break
    if r.get("error") not in ("authorization_pending", "slow_down"):
        tg("sendMessage", chat_id=chat, text="Hata: " + json.dumps(r)[:400])
        raise SystemExit(r)
else:
    tg("sendMessage", chat_id=chat, text="Süre doldu, işi tekrar çalıştır.")
