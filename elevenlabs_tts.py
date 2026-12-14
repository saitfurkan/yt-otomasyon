"""ElevenLabs ile metinden ses (klon ses). Aynı metin için ikinci kez kredi harcamaz (önbellek).

Doğal okuma için:
- Cümle sonlarına yapay <break> etiketi KONMAZ (ElevenLabs: çok etiket "ah/uh" gibi sesler ve bozulma yapar).
- Paragraflar "request stitching" ile birbirine bağlanır: her parça önceki parçaların kimliğini ve
  sonraki metni bilir, böylece tonlama paragraf başında sıfırlanmaz.
"""
import hashlib
import http.client
import json
import re
import os
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
import sys
sys.path.insert(0, HERE)
import kanal
CACHE = os.path.join(HERE, ".tts")
MODEL = os.environ.get("ELEVEN_MODEL", "eleven_v4")          # B ayarı: duygu talimatlı v4
FALLBACK = "eleven_multilingual_v2"                             # v4 olmazsa otomatik geçilen model
SPEED = float(os.environ.get("ELEVEN_SPEED", "0.85"))      # 14 Aralık (Furkan: "ne çok hızlı ne çok yavaş"):
# 1.0/0.9 hızlı geldi, 0.8 fazla yavaş/ağır geldi; 0.85 ortası
STABILITY = float(os.environ.get("ELEVEN_STABILITY", "0.5"))    # düşük = daha canlı ama tutarsız tonlama; Furkan
                                                                   # gereksiz yerlerde aşırı heyecan şikayet etti, yükseltildi
STYLE = float(os.environ.get("ELEVEN_STYLE", "0.3"))             # anlatım vurgusu; abartılı tonlamayı azaltmak için düşürüldü
SIMILARITY = float(os.environ.get("ELEVEN_SIMILARITY", "0.8"))
VERSION = "v3-duygu"                                              # ayar değişince önbellek yenilensin
LAST = {"id": None}
NOTE = {"msg": ""}


def _key():
    k = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    v = os.environ.get("ELEVENLABS_VOICE_ID", "").strip()
    if not k or not v:
        raise RuntimeError("ELEVENLABS_API_KEY / ELEVENLABS_VOICE_ID tanımlı değil")
    return k, v


def credits_left():
    """Kalan kredi (anahtarın kullanıcı okuma izni yoksa None)."""
    try:
        k, _ = _key()
        req = urllib.request.Request("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": k})
        d = json.load(urllib.request.urlopen(req, timeout=30))
        return d["character_limit"] - d["character_count"]
    except Exception:
        return None


TAG_MODELS = ("eleven_v3", "eleven_v4")


def tags_ok(model=None):
    """Bu model [tense] gibi duygu etiketlerini anlıyor mu?"""
    return (model or MODEL) in TAG_MODELS


def prep(text, model=None):
    """Boşlukları düzeltir. Duygu etiketi anlamayan modelde [etiket]leri siler (yoksa okur)."""
    t = re.sub(r"<break[^>]*/>", " ", text)
    if not tags_ok(model):
        t = re.sub(r"\[[^\]\n]{1,40}\]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\.{4,}", "...", t)
    return t


def synth(text, out_path, prev_text="", next_text="", prev_ids=None, model=None):
    """text -> mp3. Önbellekte varsa kredi harcamaz. Dönüş: (yol, harcanan_karakter).
    Son isteğin kimliği LAST['id'] içinde (önbellekten geldiyse None)."""
    os.makedirs(CACHE, exist_ok=True)
    model = model or MODEL
    text_in = prep(text, model)
    settings = f"{model}|{SPEED}|{STABILITY}|{STYLE}|{SIMILARITY}|{VERSION}"
    h = hashlib.sha256((settings + "|" + text_in + "|" + prev_text[-300:] + "|" + next_text[:300]).encode()).hexdigest()[:24]
    cached = os.path.join(CACHE, h + ".mp3")
    LAST["id"] = None
    if os.path.exists(cached):
        if cached != out_path:
            open(out_path, "wb").write(open(cached, "rb").read())
        return out_path, 0
    k, v = _key()
    body = {
        "text": text_in, "model_id": model, "language_code": kanal.LANG,
        "voice_settings": {"stability": STABILITY, "similarity_boost": SIMILARITY, "style": STYLE,
                           "use_speaker_boost": True, "speed": SPEED},
    }
    if tags_ok(model):
        # v3/v4: stability sadece 0.0 (yaratıcı) / 0.5 (doğal) / 1.0 (sabit) kabul ediliyor; style yok.
        body["voice_settings"] = {"stability": float(os.environ.get("ELEVEN_TAG_STABILITY", "0.5")),
                                  "similarity_boost": SIMILARITY, "speed": SPEED}
    if not tags_ok(model):                                 # bağlama (stitching) sadece v2 ailesinde
        ids = [i for i in (prev_ids or []) if i][-3:]      # ElevenLabs en fazla 3 kimlik kabul ediyor
        if ids:
            body["previous_request_ids"] = ids
        elif prev_text:
            body["previous_text"] = prep(prev_text, model)[-1000:]
        if next_text:
            body["next_text"] = prep(next_text, model)[:1000]
    audio = None
    AG_DENEME = 5  # Furkan: ag kopması/IncompleteRead gibi gecici hatalarda otomasyon DURMASIN,
    # bekleyip ayni istegi tekrar dener; sorun kendiliginden gecerse is akisi kesintisiz devam eder.
    for attempt in range(AG_DENEME):
        req = urllib.request.Request(
            f"https://api.elevenlabs.io/v1/text-to-speech/{v}?output_format=mp3_44100_128", data=json.dumps(body).encode(),
            headers={"xi-api-key": k, "Content-Type": "application/json", "Accept": "audio/mpeg"})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                audio = r.read()
                LAST["id"] = r.headers.get("request-id")
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "ignore")[:300]
            if e.code in (400, 422) and attempt == 0 and ("language" in msg or "speed" in msg or "previous" in msg or "next_text" in msg):
                # model bazı alanları desteklemiyorsa onlarsız bir kez daha dene
                body.pop("language_code", None)
                body.pop("previous_request_ids", None)
                body.pop("previous_text", None)
                body.pop("next_text", None)
                if "speed" in msg:
                    body["voice_settings"].pop("speed", None)
                continue
            raise RuntimeError(f"ElevenLabs HTTP {e.code} ({model}): {msg}")
        except (http.client.IncompleteRead, ConnectionError, TimeoutError, urllib.error.URLError, OSError) as e:
            # Ağdan kaynaklı geçici kopma (ör. "IncompleteRead ... more expected"): kota/API key
            # sorunu DEĞİL. Birkaç saniye bekleyip aynı isteği tekrar dener; son denemede de
            # olmazsa yukarı fırlatır (orada zaten quota/401 dışı hatalar için ayrı akış var).
            if attempt == AG_DENEME - 1:
                raise RuntimeError(f"ElevenLabs ağ hatası ({model}, {attempt + 1} deneme sonrası): {str(e)[:200]}")
            time.sleep(5 * (attempt + 1))
            continue
    if audio is None:
        raise RuntimeError(f"ElevenLabs'ten ses alınamadı ({model})")
    open(cached, "wb").write(audio)
    open(out_path, "wb").write(audio)
    return out_path, len(text_in)


def synth_all(paras, workdir, name="in", model=None):
    """Bütün paragrafları seslendirir. Dönüş: (dosyalar, harcanan_karakter).
    v2: paragraf paragraf, birbirine bağlı (stitching). v4/v3: metin tek parça (v3'te ~4500 karakterlik
    bloklar) gönderilir; model bütün hikâyeyi gördüğü için tonlama baştan sona akar."""
    model = model or MODEL
    if tags_ok(model):
        limit = 90000 if model == "eleven_v4" else 4500
        blocks, cur = [], ""
        for p in paras:
            if cur and len(cur) + len(p) + 2 > limit:
                blocks.append(cur)
                cur = ""
            cur = (cur + "\n\n" + p) if cur else p
        if cur:
            blocks.append(cur)
        files, used = [], 0
        try:
            for i, b in enumerate(blocks):
                f = os.path.join(workdir, f"{name}{i:03d}.mp3")
                _, u = synth(b, f, model=model)
                files.append(f)
                used += u
            return files, used
        except RuntimeError as e:
            if "HTTP 5" in str(e) or "HTTP 429" in str(e) or "quota" in str(e).lower():
                raise
            print(f"[{model} kullanılamadı, {FALLBACK} ile devam] {str(e)[:200]}")
            NOTE["msg"] = f"{model} bu klon sesle çalışmadı, {FALLBACK} ile okundu."
            return synth_all(paras, workdir, name, model=FALLBACK)
    files, used, ids = [], 0, []
    for i, p in enumerate(paras):
        f = os.path.join(workdir, f"{name}{i:03d}.mp3")
        prev_text = " ".join(paras[max(0, i - 2):i])
        next_text = paras[i + 1] if i + 1 < len(paras) else ""
        _, u = synth(p, f, prev_text=prev_text, next_text=next_text, prev_ids=ids, model=model)
        if LAST["id"]:
            ids.append(LAST["id"])
        files.append(f)
        used += u
    return files, used
