"""Kısa ElevenLabs denemesi: senaryonun ilk iki cümlesini klon sesle okutup Telegram'a gönderir."""
import os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import telegram_intake as ti
import video_pipeline as vp
import elevenlabs_tts as et

cid = open(os.path.join(HERE, ".chat", "id")).read().strip()
sp = os.path.join(HERE, "hazir", ti.LATEST() + ".md")
meta, paras, hook = vp.parse_script(sp)
pi = next((i for i, p in enumerate(paras) if "Lig" in p), 0)
sents = re.split(r"(?<=[.!?])\s+", paras[pi].replace("[duraklama]", " "))
text = " ".join(sents[:3])[:260]
before = et.credits_left()
out = os.path.join(HERE, "deneme.mp3")
try:
    _, used = et.synth(text, out)
except Exception as e:
    ti.say(cid, "ElevenLabs denemesi başarısız: " + str(e)[:400])
    raise
after = et.credits_left()
r = subprocess.run(["curl", "-s", "-m", "120", "-F", f"chat_id={cid}", "-F", f"audio=@{out}", "-F",
                    f"caption=ElevenLabs klon ses denemesi ({used} karakter)", f"{ti.API}/sendAudio"], capture_output=True, text=True)
print(r.stdout[:200], "kalan kredi:", after, "önce:", before)
ti.say(cid, f"Deneme gönderildi. Harcanan: {used} karakter." + (f" Kalan kredi: {after}." if after is not None else ""))
