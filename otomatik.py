"""Tam otomatik üretim: sıradaki senaryoyu klon sesle okut -> video + Shorts -> YouTube'a zamanlanmış yükle.
Kullanım: python otomatik.py [senaryo-adi]   (adı verilmezse hazir/ içinde henüz üretilmemiş ilk senaryo)"""
import glob
import hashlib
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kanal                      # önce kanal: ses/YouTube anahtarlarını ve görsel stilini ayarlar
import google_ai
import google_tts as gt
import elevenlabs_tts as et
import yonetmen
import telegram_intake as ti
import video_pipeline as vp


def use_gemini_tts():
    """GEMINI_VOICE_ID / GEMINI_VOICE_KEY tanımlıysa veya TTS_SAGLAYICI=gemini seçildiyse Google TTS kullanır."""
    google_ai.load_dotenv()
    prov = os.environ.get("TTS_SAGLAYICI", "").strip().lower()
    if prov == "gemini":
        return True
    if prov == "elevenlabs":
        return False
    return gt.is_cloned_voice()


def active_tts():
    return gt if use_gemini_tts() else et


def pick(left=None):
    """Sıradaki senaryoyu seçer. left verilmişse (kalan ElevenLabs kredisi) ve elle bir senaryo
    istenmemişse: sıradaki en eski senaryo kredi için fazla büyükse atlanır, kalan krediye SIĞAN
    ilk senaryo üretilir (Furkan: "krediyi bitirerek, ona uygun video oluşturarak devam et").
    Hiçbiri sığmıyorsa eskisi gibi sıradaki ilk senaryo döner (çağıran taraf kredi yetersizliğini
    bildirir)."""
    arg = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SENARYO", "")).strip()
    if arg:
        return arg[:-3] if arg.endswith(".md") else arg
    bf = kanal.BITENLER
    done = set(open(bf).read().split()) if os.path.exists(bf) else set()
    adaylar = [f[:-3] for f in sorted(os.listdir(kanal.HAZIR)) if f.endswith(".md") and f[:-3] not in done]
    if not adaylar:
        return ""
    if left is None:
        return adaylar[0]
    for sid in adaylar:
        try:
            _, paras, _ = vp.parse_script(os.path.join(kanal.HAZIR, sid + ".md"))
        except Exception:
            continue
        if sum(len(p) for p in paras) <= left:
            return sid
    return adaylar[0]


def voice_key(paras):
    """Aynı senaryo + aynı ses ayarı = aynı anahtar. Bu anahtarla kayıtlı ses varsa tekrar istek gitmez."""
    tts = active_tts()
    extra = gt.active_voice() if tts is gt else ""
    raw = f"{tts.MODEL}|{tts.SPEED}|{tts.VERSION}|{extra}|" + "\n".join(paras)
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


def cached_voice(sid, paras, need):
    """Önceki üretimin sesi: önce senaryo anahtarlı kayıt; yoksa (bu senaryo daha önce üretildiyse) önbellekteki
    süresi metne uyan en yeni uzun ses dosyası."""
    os.makedirs(et.CACHE, exist_ok=True)
    mp = os.path.join(et.CACHE, f"ses_{voice_key(paras)}.json")
    if os.path.exists(mp):
        d = json.load(open(mp))
        fs = [os.path.join(et.CACHE, f) for f in d["files"]]
        if all(os.path.exists(f) for f in fs):
            return fs, d.get("mood", "gerilim")
    bf = kanal.BITENLER
    done = open(bf).read().split() if os.path.exists(bf) else []
    # Eski "süresi uyan en yeni ses" tahmini yalnızca açıkça istenirse: metin değişmişse eski sesi almak
    # altyazı/ses uyumsuzluğu yaratır (30 Kasım Casperlar hatası).
    if sid in done and os.environ.get("ESKI_SES") == "1":
        cands = sorted(glob.glob(os.path.join(et.CACHE, "*.mp3")), key=os.path.getmtime, reverse=True)
        for f in cands[:6]:
            try:
                d = vp.duration(f)
            except Exception:
                continue
            if need / 20 < d < need / 8:
                save_voice(paras, [f], "gerilim")          # bir dahaki sefere doğrudan anahtarla bulunsun
                return [f], None
    return None, None


def save_voice(paras, files, mood):
    names = []
    k = voice_key(paras)
    for i, f in enumerate(files):
        n = f"ses_{k}_{i}.mp3"
        shutil.copy(f, os.path.join(et.CACHE, n))
        names.append(n)
    json.dump({"files": names, "mood": mood}, open(os.path.join(et.CACHE, f"ses_{k}.json"), "w"))


def main():
    os.environ["NO_WHISPER_PROMPT"] = "1"      # temiz klon sesde ipucu metni Whisper'ı yanıltıyor
    os.environ["TTS_SES"] = "1"                # klon ses: ağır mikrofon temizliği yerine hafif işlem
    cidf = os.path.join(HERE, ".chat", "id")
    chat = open(cidf).read().strip() if os.path.exists(cidf) else None
    say = (lambda t: ti.say(chat, kanal.ETIKET + t)) if chat else print
    use_gtts = use_gemini_tts()
    onceden_kredi = (
        None
        if (use_gtts or os.environ.get("KREDISIZ") == "1" or os.environ.get("SES_YENILE") == "1")
        else et.credits_left()
    )
    sid = pick(onceden_kredi)
    if not sid:
        print("Üretilecek yeni senaryo yok.")
        return
    if kanal.NOXA and not os.environ.get("YT_REFRESH_TOKEN"):
        say("Noxa kanalının YouTube izni (YT_REFRESH_TOKEN_NOXA) henüz eklenmemiş. Kredi harcamamak için videoyu üretmedim. "
            "Senaryo hazır bekliyor; izni ekledikten sonra Actions > Otomatik video işini kanal=noxa ile çalıştırman yeterli.")
        return
    spath = os.path.join(kanal.HAZIR, sid + ".md")
    meta, paras, hook_n = vp.parse_script(spath)
    need = sum(len(p) for p in paras)
    shutil.rmtree(ti.WORK, ignore_errors=True)
    os.makedirs(ti.WORK)
    files, mood = (None, None) if os.environ.get("SES_YENILE") == "1" else cached_voice(sid, paras, need)
    used = 0
    if files:
        print(f"ses önbellekten: {len(files)} parça, 0 kredi")
        if not mood:
            _, mood = yonetmen.direct(paras, meta.get("BAŞLIK", ""))       # sadece müzik havası (Gemini, ücretsiz)
        os.environ["MUZIK_MODU"] = mood
    elif os.environ.get("KREDISIZ") == "1":
        say(f"'{meta.get('BAŞLIK', sid)}' için kayıtlı ses bulunamadı. Kredisiz yeniden üretim istendiği için durdum, kredi harcanmadı.")
        return
    else:
        tts_paras, mood = yonetmen.direct(paras, meta.get("BAŞLIK", ""))
        os.environ["MUZIK_MODU"] = mood
        if use_gtts:
            try:
                files, used = gt.synth_all(paras, ti.WORK)
            except Exception as e:
                say(f"Google Gemini seslendirmesi üretilemedi, video yapılmadı ({sid}): {str(e)[:300]}")
                return
            save_voice(paras, files, mood)
            print(f"Google Gemini ses hazır ({gt.active_voice()}): {len(files)} parça, {used} karakter")
        else:
            left = onceden_kredi
            if left is not None and left < need:
                say(f"Sıradaki hiçbir senaryo kalan ElevenLabs kredisine ({left} karakter) sığmıyor "
                    f"(en küçüğü '{meta.get('BAŞLIK', sid)}' için {need} karakter lazım). "
                    "Google klon sesine geçmek için GEMINI_VOICE_ID veya TTS_SAGLAYICI=gemini tanımlayabilirsin.")
                return
            try:
                files, used = et.synth_all(tts_paras, ti.WORK)   # tonlama paragraflar arasında kopmaz
            except Exception as e:
                if "quota" in str(e).lower() or "HTTP 401" in str(e):
                    say(f"'{meta.get('BAŞLIK', sid)}' videosu için ElevenLabs kredisi bitti ya da API key geçersiz ({str(e)[:200]}). "
                        "Google klon sesine geçmek için GEMINI_VOICE_ID ekleyebilirsin.")
                else:
                    say(f"Ses üretilemedi, video yapılmadı ({sid}): {str(e)[:300]}")
                return
            save_voice(paras, files, mood)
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
    qa_ok = (info.get("qa") or {}).get("ok", True)
    try:
        ti.publish(chat, spath, info, otomatik=True)
    except Exception as e:
        # 14 Aralık (Furkan: "hata olunca durmasın, sorunu çözsün ve devam etsin"): video
        # tamamen hazır (render + QC geçti), sadece YouTube'a YÜKLEME adımı patladı (ör.
        # OAuth refresh token sorunu). Bu saatlerce süren üretimi çöpe atmasın diye: bir kez
        # (YUKLEME_TEKRAR henüz "1" değilken) aynı video dosyasıyla tekrar yüklemeyi dener;
        # yine olmazsa (muhtemelen kalıcı bir kimlik bilgisi sorunu, elle bakılmalı) Telegram'a
        # gerçek hatayı yazar, en azından bir dahaki sefere ne olduğu belli olsun.
        if os.environ.get("YUKLEME_TEKRAR") != "1":
            say(f"'{meta.get('BAŞLIK', sid)}' hazır ama YouTube'a yüklerken hata oldu, tekrar deniyorum: {str(e)[:300]}")
            os.environ["YUKLEME_TEKRAR"] = "1"
            ti.publish(chat, spath, info, otomatik=True)
        else:
            say(f"⚠️ '{meta.get('BAŞLIK', sid)}' videosu hazır (render+QC geçti) ama YouTube'a "
                f"yükleme 2 denemede de başarısız oldu, muhtemelen YouTube giriş izni (YT_REFRESH_TOKEN) "
                f"sorunlu — elle kontrol gerekebilir:\n{str(e)[:500]}")
            raise
    if not qa_ok:
        # /tekrar burada işe yaramaz (manuel ses kaydı önbelleğine bakar, bu yolda o önbellek yok).
        # Furkan hiçbir şey yazmasın diye taze sesle (SES_YENILE=1) OTOMATİK olarak bir kez daha
        # deneriz; sonsuz döngüye girmesin diye bu sadece ilk denemede (SES_YENILE henüz "1"
        # değilken) yapılır - ikinci deneme de başarısız olursa elle bakmak gerekir.
        if os.environ.get("SES_YENILE") != "1":
            import subprocess
            subprocess.run(
                ["gh", "api", "-X", "POST",
                 "repos/saitfurkan/yt-otomasyon/actions/workflows/otomatik.yml/dispatches",
                 "-f", "ref=main", "-f", f"inputs[senaryo]={sid}", "-f", f"inputs[kanal]={kanal.KANAL}",
                 "-f", "inputs[ses_yenile]=1"],
                check=False, cwd=HERE,
            )
        else:
            say(f"'{meta.get('BAŞLIK', sid)}' sesi ikinci (taze ses) denemede de sorunlu çıktı. Elle bakmam lazım, bana yaz.")


if __name__ == "__main__":
    main()
