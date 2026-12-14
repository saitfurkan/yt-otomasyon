"""Telegram'daki konu seçimini okur: son gönderilen öneri listesinden sonra Furkan bir numara yazdıysa (ör. "2"),
seçimi konular/secim/<liste>.json olarak kaydeder ve Telegram'dan onay verir. Senaryoyu Claude'un zamanlanmış görevi
yazar ve videoyu başlatır. Telegram güncellemeleri tüketilmez (offset ilerletilmez), sadece okunur."""
import datetime
import json
import time
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
API = f"https://api.telegram.org/bot{TOKEN}"
KEYCAP = re.compile(r"^\s*([1-9])(?:️?⃣|\.)\s+(.*)$")   # "1⃣ ..." ya da ana prompt biçimi "1. Ülke - Başlık: ..."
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


def save_photos(cid):
    """Telegram'dan açıklamalı (caption) fotoğraf: 'Ad Soyad (Lakap) | kaynak: X' -> kisiler/ad-soyad.jpg + .json.
    Birden fazla fotoğraf tek seferde (albüm) gönderilirse Telegram caption'ı yalnızca GRUPTAKİ TEK bir
    mesaja ekler; diğer fotoğraflar media_group_id paylaşır ama caption'ları boştur. Bu yüzden önce
    grup başına caption'ı bulup tüm üyelere uyguluyoruz - yoksa albümdeki diğer fotoğraf(lar) hep
    "caption boş" diye reddedilir."""
    import kisiler
    seen_p = os.path.join(HERE, "kisiler", "alindi.txt")
    warn_p = os.path.join(HERE, "kisiler", "uyarildi.txt")
    seen = set(open(seen_p).read().split()) if os.path.exists(seen_p) else set()
    warned = set(open(warn_p).read().split()) if os.path.exists(warn_p) else set()
    ups = tg("getUpdates", timeout=0, allowed_updates=json.dumps(["message"])).get("result", [])

    group_cap = {}
    for u in ups:
        m = u.get("message") or {}
        gid = m.get("media_group_id")
        cap = (m.get("caption") or "").strip()
        if gid and cap:
            group_cap[gid] = cap

    saved, newly_warned = [], []
    for u in ups:
        m = u.get("message") or {}
        if str(m.get("chat", {}).get("id")) != cid:
            continue
        fid = None
        if m.get("photo"):
            fid = m["photo"][-1]["file_id"]
        elif (m.get("document") or {}).get("mime_type", "").startswith("image/"):
            fid = m["document"]["file_id"]
        if not fid:
            continue
        # update_id'ye göre atla: aynı FOTOĞRAFI (file_unique_id) kullanıcı caption eksik olduğu
        # için tekrar gönderebilir - bunu dosya içeriğine göre kalıcı olarak yok saymak, düzeltme
        # amacıyla yapılan yeniden göndermeyi de sessizce görmezden gelir. update_id her mesaj
        # gönderiminde yenidir, bu yüzden "zaten kaydettik" kontrolünü ona göre yapıyoruz.
        uid = str(u.get("update_id"))
        if uid in seen:
            continue
        seen.add(uid)
        cap = (m.get("caption") or "").strip()
        if not cap:
            gid = m.get("media_group_id")
            cap = group_cap.get(gid, "")
        if not cap:
            if uid not in warned:
                say(cid, "Fotoğraf geldi ama kimin olduğunu yazmamışsın. Tekrar gönder, açıklamasına adını yaz: "
                         "Ad Soyad | kaynak: ...")
                newly_warned.append(uid)
            continue
        name, _, src = cap.partition("|")
        src = re.sub(r"^\s*kaynak\s*:\s*", "", src, flags=re.I).strip()
        lak = [x.strip() for x in re.findall(r"\((.*?)\)", name) if x.strip()]
        clean = re.sub(r"\(.*?\)", "", name).strip()
        sl = kisiler.slug(clean)
        if not sl:
            continue
        fp = tg("getFile", file_id=fid).get("result", {}).get("file_path")
        if not fp:
            continue
        ext = os.path.splitext(fp)[1].lower() or ".jpg"
        os.makedirs(os.path.join(HERE, "kisiler"), exist_ok=True)
        for old in os.listdir(os.path.join(HERE, "kisiler")):
            if os.path.splitext(old)[0] == sl and old.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                os.remove(os.path.join(HERE, "kisiler", old))
        dst = os.path.join(HERE, "kisiler", sl + ext)
        urllib.request.urlretrieve(f"https://api.telegram.org/file/bot{TOKEN}/{fp}", dst)
        json.dump({"ad": clean, "lakap": lak, "kaynak": src}, open(os.path.join(HERE, "kisiler", sl + ".json"), "w",
                  encoding="utf-8"), ensure_ascii=False, indent=1)
        saved.append(clean)
    if saved or len(seen):
        open(seen_p, "w").write("\n".join(sorted(seen)))
    if newly_warned:
        warned |= set(newly_warned)
        open(warn_p, "w").write("\n".join(sorted(warned)))
    if saved or newly_warned:
        # git push başka bir workflow'un eşzamanlı commit'iyle çakışabilir (bu repoda sık
        # oluyor); tek denemede bırakıp sessizce kaybetmek yerine pull --rebase ile tekrar dene.
        subprocess.run(["git", "add", "kisiler"], check=True, cwd=HERE)
        r = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=HERE)
        if r.returncode == 0:
            return
        subprocess.run(["git", "-c", "user.name=bot", "-c", "user.email=bot@users.noreply.github.com",
                        "commit", "-m", "Kisi fotografi: " + (", ".join(saved) if saved else "uyari kaydi")],
                       check=True, cwd=HERE)
        for attempt in range(1, 6):
            push = subprocess.run(["git", "push", "origin", "main"], cwd=HERE,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            if push.returncode == 0:
                break
            print(f"[save_photos] push basarisiz (deneme {attempt}/5):\n{push.stdout}")
            if attempt == 5:
                raise subprocess.CalledProcessError(push.returncode, push.args, push.stdout)
            subprocess.run(["git", "pull", "--rebase", "origin", "main"], check=True, cwd=HERE)
        if saved:
            say(cid, "📸 Kaydedildi: " + ", ".join(saved) + ". Bu kişiler videoda geçince panoda ve kapakta kullanılacak.")


PICK_NOXA = re.compile(r"^\s*/?n\s*[-#.]?\s*([1-9])\s*$", re.I)
KANALLAR = [
    # (ad, gönderim kaydı, seçim klasörü, cevap kalıbı, onay metni)
    ("mobcog", os.path.join(HERE, "konular", "gonderim.json"), os.path.join(HERE, "konular", "secim"), PICK,
     "Video hazırlanıp YouTube'da sıradaki boş yayın gününe zamanlanacak."),
    ("noxa", os.path.join(HERE, "noxa", "konular", "gonderim.json"), os.path.join(HERE, "noxa", "konular", "secim"), PICK_NOXA,
     "Senaryo İngilizce yazılacak; video Noxa kanalında sıradaki boş güne zamanlanacak "
     "(Salı, Perşembe, Cumartesi 12:00 New York = 20:00 Türkiye saati)."),
]


def handle(cid, ups, ad, gp, sdir, pick_re, when_txt):
    if not os.path.exists(gp):
        print(f"seçim ({ad}): gönderilmiş liste yok")
        return True
    g = json.load(open(gp))
    stem = os.path.basename(g["dosya"])[:-3]
    sp = os.path.join(sdir, stem + ".json")
    if os.path.exists(sp):
        print(f"seçim ({ad}): bu liste için seçim zaten var")
        return True
    lst = topics(os.path.join(HERE, g["dosya"]))
    etiket = "[NOXA] " if ad == "noxa" else ""
    for u in ups:
        m = u.get("message") or {}
        if str(m.get("chat", {}).get("id")) != cid or m.get("date", 0) <= g["zaman"]:
            continue
        pm = pick_re.match(m.get("text") or "")
        if not pm:
            continue
        n = int(pm.group(1))
        if n not in lst:
            say(cid, f"{etiket}Listede {n} numara yok. 1-{max(lst)} arasında bir numara yaz.")
            continue
        rec = {"dosya": g["dosya"], "secim": n, "baslik": lst[n]["baslik"], "ozet": lst[n]["metin"].strip(),
               "zaman": m["date"], "durum": "bekliyor", "kanal": ad}
        os.makedirs(os.path.dirname(sp), exist_ok=True)
        json.dump(rec, open(sp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        subprocess.run(["git", "add", sp], check=True)
        subprocess.run(["git", "-c", "user.name=bot", "-c", "user.email=bot@users.noreply.github.com",
                        "commit", "-m", f"Konu secildi ({ad}): {stem} #{n}"], check=True)
        subprocess.run("git pull --rebase && git push", shell=True, check=True)
        say(cid, f"{etiket}✅ {n} numarayı seçtin: {lst[n]['baslik']}\n\nŞimdi araştırıp senaryosunu yazıyorum. "
                 f"{when_txt} Önizlemeler buraya gelecek. Başka bir şey yapmana gerek yok.")
        print("seçim kaydedildi:", rec)
        return True
    print(f"seçim ({ad}): yeni cevap yok")
    return False


def main():
    cidf = os.path.join(HERE, ".chat", "id")
    if not (TOKEN and os.path.exists(cidf)):
        print("seçim: sohbet yok")
        return
    cid = open(cidf).read().strip()
    # --bekle N: liste gönderildikten sonra N saniye boyunca 10 sn'de bir Telegram'a bakar; numara gelir gelmez
    # seçimi kaydedip hemen cevap verir (eski düzende cevap saatlerce gecikiyordu: GitHub'ın 10 dakikalık
    # zamanlayıcısı pratikte 1-2 saatte bir çalışıyor, uzun video üretimi de onu kuyrukta bekletiyordu)
    wait = int(sys.argv[sys.argv.index("--bekle") + 1]) if "--bekle" in sys.argv else 0
    end = time.time() + wait
    while True:
        if wait:
            subprocess.run("git pull -q --rebase", shell=True)
        try:
            save_photos(cid)
        except Exception as e:
            print("fotoğraf kaydı:", e)
        try:
            ups = tg("getUpdates", timeout=0, allowed_updates=json.dumps(["message"])).get("result", [])
        except Exception as e:
            print("seçim: telegram getUpdates hatası (atlanıyor):", e)
            ups = []
        try:
            ups_all = tg("getUpdates", timeout=0).get("result", [])
        except Exception as e:
            ups_all = []
        print(f"[debug] {len(ups)} update(msg), {len(ups_all)} update(tüm tür), son 8(tüm): " +
              repr([(list(u.keys()), (u.get('message') or u.get('edited_message') or {}).get('text'),
                     (u.get('message') or u.get('edited_message') or {}).get('date'),
                     str((u.get('message') or u.get('edited_message') or {}).get('chat', {}).get('id')))
                    for u in ups_all[-8:]]) + f" | cid={cid!r}")
        done = True
        for ad, gp, sdir, pick_re, when_txt in KANALLAR:
            try:
                done = bool(handle(cid, ups, ad, gp, sdir, pick_re, when_txt)) and done
            except Exception as e:
                print(f"seçim ({ad}) hatası:", e)
                done = False
        if not wait or done or time.time() > end:
            return
        time.sleep(10)


if __name__ == "__main__":
    main()
