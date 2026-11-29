"""Telegram'daki konu seçimini okur: son gönderilen öneri listesinden sonra Furkan bir numara yazdıysa (ör. "2"),
seçimi konular/secim/<liste>.json olarak kaydeder ve Telegram'dan onay verir. Senaryoyu Claude'un zamanlanmış görevi
yazar ve videoyu başlatır. Telegram güncellemeleri tüketilmez (offset ilerletilmez), sadece okunur."""
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
API = f"https://api.telegram.org/bot{TOKEN}"
KEYCAP = re.compile(r"^\s*([1-9])️?⃣\s*(.*)$")
PICK = re.compile(r"^\s*/?(?:konu\s*)?([1-9])\s*[.)]?\s*(?:numara|nolu|no)?\s*$", re.I)


def tg(method, **p):
    data = urllib.parse.urlencode(p).encode()
    return json.load(urllib.request.urlopen(f"{API}/{method}", data=data, timeout=30))


def say(cid, text):
    try:
        tg("sendMessage", chat_id=cid, text=text)
    except Exception as e:
        print("telegram:", e)


def topics(path):
    out = {}
    cur = None
    for line in open(path, encoding="utf-8"):
        m = KEYCAP.match(line)
        if m:
            cur = int(m.group(1))
            out[cur] = {"baslik": m.group(2).strip(), "metin": ""}
        elif cur and line.strip():
            out[cur]["metin"] += line.strip() + " "
    return out


def main():
    gp = os.path.join(HERE, "konular", "gonderim.json")
    cidf = os.path.join(HERE, ".chat", "id")
    if not (TOKEN and os.path.exists(gp) and os.path.exists(cidf)):
        print("seçim: gönderilmiş liste ya da sohbet yok")
        return
    cid = open(cidf).read().strip()
    g = json.load(open(gp))
    stem = os.path.basename(g["dosya"])[:-3]
    sp = os.path.join(HERE, "konular", "secim", stem + ".json")
    if os.path.exists(sp):
        print("seçim: bu liste için seçim zaten var")
        return
    lst = topics(os.path.join(HERE, g["dosya"]))
    ups = tg("getUpdates", timeout=0, allowed_updates=json.dumps(["message"])).get("result", [])
    for u in ups:
        m = u.get("message") or {}
        if str(m.get("chat", {}).get("id")) != cid or m.get("date", 0) <= g["zaman"]:
            continue
        pm = PICK.match(m.get("text") or "")
        if not pm:
            continue
        n = int(pm.group(1))
        if n not in lst:
            say(cid, f"Listede {n} numara yok. 1-{max(lst)} arasında bir numara yaz.")
            continue
        rec = {"dosya": g["dosya"], "secim": n, "baslik": lst[n]["baslik"], "ozet": lst[n]["metin"].strip(),
               "zaman": m["date"], "durum": "bekliyor"}
        os.makedirs(os.path.dirname(sp), exist_ok=True)
        json.dump(rec, open(sp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        subprocess.run(["git", "add", sp], check=True)
        subprocess.run(["git", "-c", "user.name=bot", "-c", "user.email=bot@users.noreply.github.com",
                        "commit", "-m", f"Konu secildi: {stem} #{n}"], check=True)
        subprocess.run("git pull --rebase && git push", shell=True, check=True)
        say(cid, f"✅ {n} numarayı seçtin: {lst[n]['baslik']}\n\nŞimdi araştırıp senaryosunu yazıyorum. "
                 "Video hazırlanıp YouTube'a otomatik zamanlanacak (uzun video 18:00, Short'lar 21:30 ve 12:30, Türkiye saati). "
                 "Önizlemeler buraya gelecek. Başka bir şey yapmana gerek yok.")
        print("seçim kaydedildi:", rec)
        return
    print("seçim: yeni cevap yok")


if __name__ == "__main__":
    main()
