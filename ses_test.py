"""Kısa ElevenLabs denemesi (A/B): senaryonun ilk paragraflarını (~600 karakter) iki şekilde okutur ve
ikisini de Telegram'a gönderir:
  A) Multilingual v2 — daha yavaş (0.9), daha canlı ayarlar, paragraflar birbirine bağlı
  B) Eleven v4 — yönetmenin cümle cümle eklediği duygu etiketleriyle ([tense], [whispers] ...), tek parça
Her ikisi de videodaki ses işlemesinden ve "ah/uh" temizliğinden geçer. Hangisi iyiyse video onunla yapılır."""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import telegram_intake as ti
import video_pipeline as vp
import elevenlabs_tts as et
import yonetmen

cid = open(os.path.join(HERE, ".chat", "id")).read().strip()
sp = os.path.join(HERE, "hazir", ti.LATEST() + ".md")
meta, paras, hook = vp.parse_script(sp)
parts, n = [], 0
for p in paras:
    if parts and n + len(p) > 600:
        break
    parts.append(p[:600])
    n += len(p)
os.environ["TTS_SES"] = "1"
tagged, mood = yonetmen.direct(parts, meta.get("BAŞLIK", ""))
before = et.credits_left()


def make(label, model, texts):
    wd = os.path.join(HERE, "deneme_" + label)
    os.makedirs(wd, exist_ok=True)
    out = os.path.join(HERE, f"deneme_{label}.mp3")
    files, used = et.synth_all(texts, wd, model=model)
    wav = vp.clean_voice(files, os.path.join(wd, "temiz.wav"))
    fills = []
    try:
        wh = vp.transcribe(wav)
        fills = vp.find_fillers(wav, wh, [w for p in parts for w in p.split()])
        if fills:
            wav = vp.mute_ranges(wav, fills, os.path.join(wd, "dolgusuz.wav"))
    except Exception as e:
        print("dolgu temizliği atlandı:", e)
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", wav, "-c:a", "libmp3lame", "-b:a", "160k", out], check=True)
    return out, used, len(fills)


results = []
secim = os.environ.get("DENEME", "B").upper()          # sadece istenen deneme(ler): "A", "B" ya da "AB"
for label, model, texts, desc in (("A", "eleven_multilingual_v2", parts, f"Multilingual v2, hız {et.SPEED}"),
                                  ("B", "eleven_v4", tagged, f"Eleven v4, cümle cümle duygu talimatlı, hız {et.SPEED}")):
    if label not in secim:
        continue
    try:
        out, used, nf = make(label, model, texts)
        r = subprocess.run(["curl", "-s", "-m", "120", "-F", f"chat_id={cid}", "-F", f"audio=@{out}", "-F",
                            f"caption=Deneme {label}: {desc} ({used} karakter, {nf} dolgu sesi susturuldu)",
                            f"{ti.API}/sendAudio"], capture_output=True, text=True)
        print(label, r.stdout[:120])
        results.append(f"{label}: gönderildi ({used} karakter)")
    except Exception as e:
        print(label, "hata:", e)
        results.append(f"{label}: yapılamadı ({str(e)[:200]})")
etiket_ornek = next((t for t in tagged if "[" in t), "")[:300]
after = et.credits_left()
ti.say(cid, "Ses denemesi bitti.\n" + "\n".join(results) +
       (f"\nYönetmenin B için eklediği talimatlar (örnek): {etiket_ornek}" if etiket_ornek else "") +
       f"\nMüzik havası: {mood}" + (f"\nKalan kredi: {after}" if after is not None else "") +
       "\nNasıl buldun?")
