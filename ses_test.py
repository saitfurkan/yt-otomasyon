"""Kısa ElevenLabs denemesi: senaryonun ilk 2 paragrafını (en fazla ~700 karakter) yeni doğal ayarlarla,
birbirine bağlı (stitching) okutup, videodaki hafif ses işlemesinden geçirip Telegram'a gönderir."""
import os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import telegram_intake as ti
import video_pipeline as vp
import elevenlabs_tts as et

cid = open(os.path.join(HERE, ".chat", "id")).read().strip()
sp = os.path.join(HERE, "hazir", ti.LATEST() + ".md")
meta, paras, hook = vp.parse_script(sp)
parts, n = [], 0
for p in paras:
    p = p.replace("[duraklama]", " ").strip()
    if parts and n + len(p) > 700:
        break
    parts.append(p[:700])
    n += len(p)
before = et.credits_left()
os.environ["TTS_SES"] = "1"
wd = os.path.join(HERE, "deneme_ses")
os.makedirs(wd, exist_ok=True)
out = os.path.join(HERE, "deneme.mp3")
try:
    files, used = et.synth_all(parts, wd)
    wav = vp.clean_voice(files, os.path.join(wd, "temiz.wav"))
    fills = []
    try:                                   # videodaki gibi: cümle aralarındaki "ah/uh" seslerini sustur
        wh = vp.transcribe(wav)
        fills = vp.find_fillers(wav, wh, [w for p in parts for w in p.split()])
        if fills:
            wav = vp.mute_ranges(wav, fills, os.path.join(wd, "dolgusuz.wav"))
    except Exception as e:
        print("dolgu temizliği atlandı:", e)
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", wav, "-c:a", "libmp3lame", "-b:a", "160k", out], check=True)
except Exception as e:
    ti.say(cid, "ElevenLabs denemesi başarısız: " + str(e)[:400])
    raise
after = et.credits_left()
r = subprocess.run(["curl", "-s", "-m", "120", "-F", f"chat_id={cid}", "-F", f"audio=@{out}", "-F",
                    f"caption=Yeni ayarlarla klon ses denemesi ({used} karakter, {len(fills)} dolgu sesi susturuldu)", f"{ti.API}/sendAudio"], capture_output=True, text=True)
print(r.stdout[:200], "kalan kredi:", after, "önce:", before)
ti.say(cid, f"Deneme gönderildi. Harcanan: {used} karakter." + (f" Kalan kredi: {after}." if after is not None else ""))
