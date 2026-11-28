"""Tam otomatik üretim: sıradaki senaryoyu klon sesle okut -> video + Shorts -> YouTube'a zamanlanmış yükle.
Kullanım: python otomatik.py [senaryo-adi]   (adı verilmezse hazir/ içinde henüz üretilmemiş ilk senaryo)"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import elevenlabs_tts as et
import yonetmen
import telegram_intake as ti
import video_pipeline as vp


def pick():
    arg = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SENARYO", "")).strip()
    if arg:
        return arg[:-3] if arg.endswith(".md") else arg
    bf = os.path.join(HERE, "assets", "bitenler.txt")
    done = set(open(bf).read().split()) if os.path.exists(bf) else set()
    for f in sorted(os.listdir(os.path.join(HERE, "hazir"))):
        if f.endswith(".md") and f[:-3] not in done:
            return f[:-3]
    return ""


def main():
    os.environ["NO_WHISPER_PROMPT"] = "1"      # temiz klon sesde ipucu metni Whisper'ı yanıltıyor
    os.environ["TTS_SES"] = "1"                # klon ses: ağır mikrofon temizliği yerine hafif işlem
    cidf = os.path.join(HERE, ".chat", "id")
    chat = open(cidf).read().strip() if os.path.exists(cidf) else None
    say = (lambda t: ti.say(chat, t)) if chat else print
    sid = pick()
    if not sid:
        print("Üretilecek yeni senaryo yok.")
        return
    spath = os.path.join(HERE, "hazir", sid + ".md")
    meta, paras, hook_n = vp.parse_script(spath)
    need = sum(len(p) for p in paras)
    left = et.credits_left()
    if left is not None and left < need:
        say(f"'{meta.get('BAŞLIK', sid)}' videosu için {need} karakter lazım, ElevenLabs'te {left} kredi kaldı. Üretmedim. Kredi yenilenince otomatik devam eder.")
        return
    shutil.rmtree(ti.WORK, ignore_errors=True)
    os.makedirs(ti.WORK)
    # yönetmen: her cümleye anlamına göre duygu talimatı + konuya uygun müzik havası
    tts_paras, mood = yonetmen.direct(paras, meta.get("BAŞLIK", ""))
    os.environ["MUZIK_MODU"] = mood
    try:
        files, used = et.synth_all(tts_paras, ti.WORK)   # tonlama paragraflar arasında kopmaz
    except Exception as e:
        say(f"Ses üretilemedi, video yapılmadı ({sid}): {str(e)[:300]}")
        raise
    print(f"ses hazır: {len(files)} parça, {used} karakter harcandı")
    if et.NOTE["msg"]:
        say(et.NOTE["msg"])
    ident = os.path.join(HERE, "assets", "ident.wav")
    out = os.path.join(ti.WORK, "out")
    say(f"'{meta.get('BAŞLIK', sid)}' hazırlanıyor (klon ses, {used} kredi). Yaklaşık 1,5 saat sürer.")
    try:
        info = vp.render_all(spath, files, ident if os.path.exists(ident) else None, out, os.path.join(ti.WORK, "w"))
    except Exception as e:
        say("Video üretiminde hata oldu: " + str(e)[-500:])
        raise
    ti.publish(chat, spath, info)


if __name__ == "__main__":
    main()
