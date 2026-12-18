"""Telegram'dan sesleri alır, videoyu üretir, YouTube'a zamanlanmış yükler.
Komutlar (sadece sen yazarsın):
  /senaryo 02-kumarbaz-futbol-kulubu   -> hangi senaryo (hazir/ klasöründeki dosya adı)
  (sonra sesli mesaj(lar)ı gönder)
  /bitti                         -> üretimi başlatır
  /ident  (sesli mesaja yanıt/altyazı olarak 'ident' yaz) -> açılış sesini kaydeder
Durum tutmaz: Telegram güncellemeleri /bitti işlenene kadar bekletilir."""
import datetime
import json
import os
import re
import shutil
import sys
import urllib.parse
import urllib.request

import video_pipeline as vp

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
API = f"https://api.telegram.org/bot{TOKEN}"
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "_work")


def tg(method, **params):
    import time
    data = urllib.parse.urlencode(params).encode()
    last_err = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{API}/{method}", data=data), timeout=60) as r:
                return json.load(r)["result"]
        except Exception as e:
            last_err = e
            if attempt < 3:
                time.sleep(2 * (attempt + 1))
    raise last_err


SES = os.path.join(HERE, ".ses")


def keep_voices(files, sid):
    """Sesleri (özel) Actions önbelleğinde sakla: video hatalıysa yeniden söylemen gerekmez (/tekrar)."""
    shutil.rmtree(SES, ignore_errors=True)
    os.makedirs(SES)
    for i, f in enumerate(files):
        shutil.copy(f, os.path.join(SES, f"in{i:03d}"))
    open(os.path.join(SES, "sid.txt"), "w").write(sid)


def LATEST():
    fs = sorted(f for f in os.listdir(os.path.join(HERE, "hazir")) if f.endswith(".md"))
    return fs[-1][:-3] if fs else ""


def say(chat, text):
    # 15 Aralık: bu metin yalnız Telegram'a gidiyordu, GH Actions log'unda hiç görünmüyordu (stdout
    # buffer'a takılıyordu) — teşhis için artık stderr'e flush'lı da yazılıyor, Telegram göndermeyi etkilemez.
    import sys
    print("[ti.say]", text[:500], file=sys.stderr, flush=True)
    try:
        tg("sendMessage", chat_id=chat, text=text[:3900])
    except Exception as e:
        print("mesaj gönderilemedi:", e, file=sys.stderr, flush=True)


def send_audio(chat, path, caption=""):
    """Kısa ses dosyasını Telegram'a gönder (ör. ücretsiz klon ses örneği)."""
    import subprocess
    try:
        r = subprocess.run(["curl", "-s", "-m", "120", "-F", f"chat_id={chat}", "-F", f"audio=@{path}",
                            "-F", f"caption={caption[:900]}", f"{API}/sendAudio"], capture_output=True, text=True)
        return '"ok":true' in r.stdout
    except Exception as e:
        print("ses gönderilemedi:", e)
        return False


def send_video(chat, path, caption=""):
    """Dosyayı Telegram'a video olarak gönder (50 MB altı). Hata olursa sessizce geç."""
    import subprocess
    try:
        r = subprocess.run(["curl", "-s", "-m", "300", "-F", f"chat_id={chat}", "-F", f"video=@{path}", "-F", "supports_streaming=true",
                            "-F", f"caption={caption[:900]}", f"{API}/sendVideo"], capture_output=True, text=True)
        return '"ok":true' in r.stdout
    except Exception as e:
        print("video gönderilemedi:", e)
        return False


def make_preview(video, out, max_mb=44):
    """Telegram sınırına (50 MB) sığan küçük önizleme: süreye göre bitrate hesaplanır."""
    import subprocess
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", video],
                               capture_output=True, text=True).stdout.strip() or 0)
    if dur <= 0:
        return None
    vb = max(150, int((max_mb * 8192) / dur - 64))
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", video, "-vf", "scale=854:-2", "-c:v", "libx264",
                    "-preset", "veryfast", "-b:v", f"{vb}k", "-maxrate", f"{int(vb * 1.3)}k", "-bufsize", f"{vb * 2}k",
                    "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", out], check=True)
    return out


def fetch_file(file_id, dest):
    info = tg("getFile", file_id=file_id)
    url = f"https://api.telegram.org/file/bot{TOKEN}/{info['file_path']}"
    with urllib.request.urlopen(url, timeout=120) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)
    return dest


def audio_of(msg):
    for k in ("voice", "audio"):
        if k in msg:
            return msg[k]["file_id"]
    d = msg.get("document")
    if d and (d.get("mime_type", "").startswith("audio") or d.get("file_name", "").lower().endswith((".m4a", ".mp3", ".wav", ".ogg", ".aac"))):
        return d["file_id"]
    return None


def next_slot(n):
    """Yayın zamanı (Türkiye = UTC+3). n=0 ana video: 18:00 TR (en az 1 saat sonrası, bugün olmazsa yarın).
    n=1 ilk Short: ana videoyla aynı gün 21:30 TR. n>=2 diğer Short'lar: sonraki günlerde 12:30 TR."""
    now = datetime.datetime.utcnow()
    d = now.date()
    main = datetime.datetime(d.year, d.month, d.day, 15, 0)
    if main < now + datetime.timedelta(hours=1):
        main += datetime.timedelta(days=1)
    if n == 0:
        t = main
    elif n == 1:
        t = main.replace(hour=18, minute=30)
    else:
        t = (main + datetime.timedelta(days=n - 1)).replace(hour=9, minute=30)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def publish(chat, spath, info, shorts_only=False, otomatik=False):
    """Üretilen videoyu kontrol et, Telegram'a önizleme gönder, YouTube'a zamanlanmış yükle.
    otomatik=True: bu video otomatik.py/ElevenLabs klon ses yoluyla üretildi - /tekrar burada
    İŞE YARAMAZ (manuel ses kaydı önbelleğine bakar, bu yolda o önbellek hiç yok)."""
    if info.get("kontrol"):
        say(chat, "Okuma kontrolü:\n" + info["kontrol"])
    qa = info.get("qa") or {}
    say(chat, "Kalite kontrol: " + ("TAMAM" if qa.get("ok") else "SORUNLU") + f" | ses {qa.get('ses_db')} dB, "
              f"ses-görüntü farkı {qa.get('fark_sn')} sn, altyazı kayması medyan {qa.get('kayma_medyan')} sn"
        + ("\n" + "\n".join(qa.get("notlar", [])) if qa.get("notlar") else ""))
    if not qa.get("ok"):
        if otomatik:
            say(chat, "Video hatalı göründüğü için YouTube'a YÜKLEMEDİM. Otomatik olarak taze sesle tekrar deniyorum, "
                      "bir şey yazmana gerek yok.")
        else:
            say(chat, "Video hatalı göründüğü için YouTube'a YÜKLEMEDİM. Sorunu düzeltip /tekrar yazarsan aynı seslerle yeniden üretirim.")
        return
    try:
        pv = make_preview(info["video"], os.path.join(WORK, "onizleme.mp4"))
        if pv:
            send_video(chat, pv, "Ana video önizlemesi (küçültülmüş; asıl video 4K olarak YouTube'a yüklenecek)")
        for n, s in enumerate(info["shorts"], 1):
            send_video(chat, s["file"], f"Short {n} | ses seviyesi {s.get('db')} dB")
    except Exception as e:
        print("önizleme gönderilemedi:", e)
    import kanal
    if os.environ.get("YUKLEME", "1") == "0":             # yalnız önizleme: YouTube'a yükleme yok
        say(chat, kanal.ETIKET + "Bu bir önizleme üretimiydi; YouTube'a yüklenmedi.")
        return
    os.makedirs(os.path.join(HERE, "assets"), exist_ok=True)
    open(kanal.BITENLER, "a").write(os.path.basename(spath)[:-3] + "\n")
    meta = info["meta"]
    title = meta["BAŞLIK"]
    EN = kanal.LANG == "en"
    desc = meta.get("AÇIKLAMA") or (title + ("\n\nNOXA: the hidden systems of the global underworld." if EN else
                                             "\n\nMOB&COG: Olanı değil, nasıl olduğunu anlatıyoruz."))
    if info.get("credits"):
        desc += "\n\nImage, footage and music credits (Wikimedia Commons and archives):" if EN else \
            "\n\nGörsel ve müzik kaynakları (Wikimedia Commons):"
        for cl in info["credits"]:             # açıklama 5000 bayt sınırını aşmasın
            if len((desc + "\n" + cl).encode("utf-8")) > 4200:
                break
            desc += "\n" + cl
    try:
        import kisiler as _ks
        kc = _ks.credits(open(spath, encoding="utf-8").read())
        if kc:
            desc += ("\n\nPhotos:\n" if EN else "\n\nGörseller:\n") + "\n".join(kc)
    except Exception as e:
        print("kişi kaynakları:", e)
    tags = [t.strip() for t in meta.get("ETİKETLER", "noxa,true crime,documentary,organized crime" if EN else
                                        "mob&cog,gerçek hikaye,belgesel").split(",") if t.strip()]
    if all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")):
        import youtube_upload as yu
        lines = []
        try:
            if shorts_only:
                vid = yu.find_uploaded(title)
                if not vid:
                    say(chat, "Kanalda bu başlıkla ana video bulamadım; Shorts yüklenmedi. Ana videoyu yeniden yüklemek için /tekrar yaz.")
                    return
                lines.append(f"Ana video zaten yüklü, tekrar yüklenmedi: https://youtu.be/{vid}")
            else:
                if os.environ.get("HEMEN_YAYIN") == "1":        # istenirse: video ve Short'lar hemen, aynı anda yayında
                    plan = [None] * (len(info["shorts"]) + 1)
                else:
                    plan = yu.slots(len(info["shorts"]))      # 2 günde 1: son zamanlanmış videodan 2 gün sonra
                vid = yu.upload(info["video"], title, desc, tags, publish_at=plan[0], thumb=info["thumbnail"])
                lines.append(f"Ana video yüklendi (zamanlandı): https://youtu.be/{vid}")
                try:                                        # A/B testi kaydı (ab_test.py yayından sonra döndürür)
                    import ab_test
                    meta_ = info.get("meta") or {}
                    titles = [title] + [x for x in (meta_.get("BAŞLIK B"), meta_.get("BAŞLIK C")) if x]
                    _ab = ab_test.register(vid, titles, info.get("ab_thumbs") or [info["thumbnail"]], plan[0])
                    if not _ab.get("done"):
                        lines.append("A/B testi hazır: 3 kapak" + (f", {len(titles)} başlık" if len(titles) > 1 else "") + " yayından sonra 3 gün sırayla denenecek.")
                except Exception as e:
                    print("A/B kaydı:", e)
                lines.append("Kapak: " + ("YÜKLENEMEDİ (" + yu.THUMB_ERR["msg"] + ")" if yu.THUMB_ERR["msg"] else "yüklendi"))
            for n, s in enumerate(info["shorts"], 1):
                if s.get("db", 0) < -40:
                    lines.append(f"Short {n}: sessiz çıktığı için YÜKLENMEDİ ({s.get('db')} dB)")
                    continue
                sv = yu.upload(s["file"], f"{s['hint']}... #Shorts"[:95], (f"Full story: https://youtu.be/{vid}\n\n" if EN else f"Hikâyenin tamamı: https://youtu.be/{vid}\n\n") + desc + "\n#Shorts", tags + ["shorts"],
                               publish_at=(plan[n] if not shorts_only and n < len(plan) else
                                           (None if os.environ.get("HEMEN_YAYIN") == "1" else next_slot(n))))
                lines.append(f"Short {n}: https://youtu.be/{sv}")
            say(chat, "\n".join(lines) + "\nYouTube Studio'dan kontrol edebilirsin.")
        except Exception as e:
            say(chat, "\n".join(lines) + "\nYouTube yükleme hatası: " + str(e)[:500])
            raise
    else:
        say(chat, kanal.ETIKET + ("Video hazır ama Noxa kanalının YouTube izni (YT_REFRESH_TOKEN_NOXA) henüz yok, yüklenmedi."
                                  if EN else "Video hazır ama YouTube anahtarları yok, yüklenmedi."))


def main():
    if not TOKEN:
        print("TELEGRAM_BOT_TOKEN yok")
        return
    ups = tg("getUpdates", timeout=0, allowed_updates=json.dumps(["message"]))
    msgs = [(u["update_id"], u["message"]) for u in ups if "message" in u]
    if not msgs:
        print("yeni mesaj yok")
        return
    # günlük hatırlatma için sohbet kimliğini sakla (depoya yazılmaz, Actions önbelleğinde tutulur)
    os.makedirs(os.path.join(HERE, ".chat"), exist_ok=True)
    open(os.path.join(HERE, ".chat", "id"), "w").write(str(msgs[-1][1]["chat"]["id"]))
    # ident kaydı
    last_id = msgs[-1][0]
    ident_done = False
    ident_idx = set()
    for i, (uid, m) in enumerate(msgs):
        if (m.get("text") or "").strip().lower().lstrip("/") in ("ident", "ıdent", "i̇dent") and i > 0 and audio_of(msgs[i - 1][1]):
            ident_idx.add(i - 1)
    for i, (uid, m) in enumerate(msgs):
        cap = (m.get("caption") or m.get("text") or "").lower()
        fid = audio_of(m)
        if fid and ("ident" in cap or i in ident_idx):
            os.makedirs(os.path.join(HERE, "assets"), exist_ok=True)
            fetch_file(fid, os.path.join(HERE, "assets", "ident_raw"))
            vp.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(HERE, "assets", "ident_raw"),
                    "-ar", "44100", "-ac", "1", os.path.join(HERE, "assets", "ident.wav")])
            os.remove(os.path.join(HERE, "assets", "ident_raw"))
            say(m["chat"]["id"], "Açılış sesi kaydedildi. Bundan sonra her videoda kullanılacak.")
            ident_done = True
    # /senaryo yazılınca okuma metnini sohbete gönder (bir kez)
    sidx = [i for i, (_, m) in enumerate(msgs) if re.match(r"/senaryo(\s+\S+)?\s*$", (m.get("text") or "").strip(), re.I)]
    if sidx:
        uid_s, m_s = msgs[sidx[-1]]
        stfile = os.path.join(HERE, "assets", "gonderildi.txt")
        done = open(stfile).read().split() if os.path.exists(stfile) else []
        if str(uid_s) not in done:
            sid_s = (re.match(r"/senaryo\s+(\S+)", m_s["text"].strip(), re.I) or [None, LATEST()])[1]
            sp = os.path.join(HERE, "hazir", sid_s if sid_s.endswith(".md") else sid_s + ".md")
            if os.path.exists(sp):
                meta_s, paras_s, hook_s = vp.parse_script(sp, digits=True)
                chat_s = m_s["chat"]["id"]
                say(chat_s, f"Senaryo: {meta_s.get('BAŞLIK', sid_s)}\nAşağıdaki metni sırayla sesli mesaj olarak gönder, "
                            "bitince /bitti yaz. (Açılış cümlesini ayrıca okuma, otomatik eklenir.)")
                for n_, p_ in enumerate(paras_s, 1):
                    say(chat_s, f"{n_}/{len(paras_s)}\n{p_}")
                os.makedirs(os.path.dirname(stfile), exist_ok=True)
                open(stfile, "a").write(str(uid_s) + "\n")
    # son /bitti
    idx = [i for i, (_, m) in enumerate(msgs) if (m.get("text") or "").strip().lower().startswith(("/bitti", "/tekrar"))]
    if not idx:
        if ident_done:
            tg("getUpdates", offset=last_id + 1)
        print("/bitti yok, bekleniyor")
        return
    end = idx[-1]
    start = 0
    sid = None
    repeat = (msgs[end][1].get("text") or "").strip().lower().startswith("/tekrar")
    shorts_only = repeat and "short" in (msgs[end][1].get("text") or "").lower()
    if repeat:
        chat = msgs[end][1]["chat"]["id"]
        sf = os.path.join(SES, "sid.txt")
        if not os.path.exists(sf):
            say(chat, "Saklı ses bulamadım (önbellek temizlenmiş olabilir). /senaryo ile baştan gönder.")
            tg("getUpdates", offset=msgs[end][0] + 1)
            return
        sid = open(sf).read().strip()
        start = end
    for i in range(end if not repeat else -1, -1, -1):
        t = (msgs[i][1].get("text") or "").strip()
        mm = re.match(r"/senaryo(?:\s+(\S+))?\s*$", t, re.I)
        if mm:
            start, sid = i, (mm.group(1) or LATEST())
            break
    chat = msgs[end][1]["chat"]["id"]
    if not sid:
        say(chat, "Önce /senaryo ve dosya adını yaz. Örnek: /senaryo 02-kumarbaz-futbol-kulubu")
        tg("getUpdates", offset=msgs[end][0] + 1)
        return
    spath = os.path.join(HERE, "hazir", sid if sid.endswith(".md") else sid + ".md")
    if not os.path.exists(spath):
        say(chat, f"hazir/{sid}.md bulunamadı. Dosya adını kontrol et.")
        tg("getUpdates", offset=msgs[end][0] + 1)
        return
    if repeat:
        voices = sorted(f for f in os.listdir(SES) if f.startswith("in"))
    else:
        voices = [audio_of(m) for j, (_, m) in enumerate(msgs[start:end], start) if audio_of(m) and j not in ident_idx and "ident" not in (m.get("caption") or "").lower()]
    if not voices:
        say(chat, "Ses bulamadım. Sesli mesajları /senaryo ile /bitti arasında gönder.")
        tg("getUpdates", offset=msgs[end][0] + 1)
        return
    say(chat, f"{len(voices)} ses aldım. Video hazırlanıyor, yaklaşık 30-40 dakika sürer.")
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    if repeat:
        files = []
        for i, f in enumerate(voices):
            shutil.copy(os.path.join(SES, f), os.path.join(WORK, f"in{i}"))
            files.append(os.path.join(WORK, f"in{i}"))
    else:
        files = [fetch_file(f, os.path.join(WORK, f"in{i}")) for i, f in enumerate(voices)]
        keep_voices(files, sid)
    ident = os.path.join(HERE, "assets", "ident.wav")
    out = os.path.join(WORK, "out")
    try:
        info = vp.render_all(spath, files, ident if os.path.exists(ident) else None, out, os.path.join(WORK, "w"))
    except Exception as e:
        say(chat, "Video üretiminde hata oldu: " + str(e)[-600:] + "\nTekrar denemek için /senaryo, sesler ve /bitti'yi yeniden gönder.")
        tg("getUpdates", offset=msgs[end][0] + 1)
        raise
    tg("getUpdates", offset=msgs[end][0] + 1)          # işlendi
    publish(chat, spath, info, shorts_only)


if __name__ == "__main__":
    main()
