"""ElevenLabs ile metinden ses (klon ses). Aynı metin için ikinci kez kredi harcamaz (önbellek).

Doğal okuma için:
- Cümle sonlarına yapay <break> etiketi KONMAZ (ElevenLabs: çok etiket "ah/uh" gibi sesler ve bozulma yapar).
- Paragraflar "request stitching" ile birbirine bağlanır: her parça önceki parçaların kimliğini ve
  sonraki metni bilir, böylece tonlama paragraf başında sıfırlanmaz.
"""
import hashlib
import json
import re
import os
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, ".tts")
MODEL = os.environ.get("ELEVEN_MODEL", "eleven_multilingual_v2")
SPEED = float(os.environ.get("ELEVEN_SPEED", "1.0"))
STABILITY = float(os.environ.get("ELEVEN_STABILITY", "0.45"))    # düşük = daha canlı tonlama (çok düşük bozulma yapar)
STYLE = float(os.environ.get("ELEVEN_STYLE", "0.3"))             # anlatım vurgusu
SIMILARITY = float(os.environ.get("ELEVEN_SIMILARITY", "0.8"))
VERSION = "v2-dogal"                                              # ayar değişince önbellek yenilensin
LAST = {"id": None}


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


def prep(text):
    """Sadece boşlukları düzeltir. Duraklamayı noktalama zaten veriyor; etiket eklenmez."""
    t = re.sub(r"<break[^>]*/>", " ", text)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\.{4,}", "...", t)
    return t


def synth(text, out_path, prev_text="", next_text="", prev_ids=None):
    """text -> mp3. Önbellekte varsa kredi harcamaz. Dönüş: (yol, harcanan_karakter).
    Son isteğin kimliği LAST['id'] içinde (önbellekten geldiyse None)."""
    os.makedirs(CACHE, exist_ok=True)
    text_in = prep(text)
    settings = f"{MODEL}|{SPEED}|{STABILITY}|{STYLE}|{SIMILARITY}|{VERSION}"
    h = hashlib.sha256((settings + "|" + text_in + "|" + prev_text[-300:] + "|" + next_text[:300]).encode()).hexdigest()[:24]
    cached = os.path.join(CACHE, h + ".mp3")
    LAST["id"] = None
    if os.path.exists(cached):
        if cached != out_path:
            open(out_path, "wb").write(open(cached, "rb").read())
        return out_path, 0
    k, v = _key()
    body = {
        "text": text_in, "model_id": MODEL, "language_code": "tr",
        "voice_settings": {"stability": STABILITY, "similarity_boost": SIMILARITY, "style": STYLE,
                           "use_speaker_boost": True, "speed": SPEED},
    }
    ids = [i for i in (prev_ids or []) if i][-3:]          # ElevenLabs en fazla 3 kimlik kabul ediyor
    if ids:
        body["previous_request_ids"] = ids
    elif prev_text:
        body["previous_text"] = prep(prev_text)[-1000:]
    if next_text:
        body["next_text"] = prep(next_text)[:1000]
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{v}?output_format=mp3_44100_128", data=json.dumps(body).encode(),
        headers={"xi-api-key": k, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            audio = r.read()
            LAST["id"] = r.headers.get("request-id")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"ElevenLabs HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:300]}")
    open(cached, "wb").write(audio)
    open(out_path, "wb").write(audio)
    return out_path, len(text_in)


def synth_all(paras, workdir, name="in"):
    """Bütün paragrafları birbirine bağlı (stitching) seslendirir. Dönüş: (dosyalar, harcanan_karakter)."""
    files, used, ids = [], 0, []
    for i, p in enumerate(paras):
        f = os.path.join(workdir, f"{name}{i:03d}.mp3")
        prev_text = " ".join(paras[max(0, i - 2):i])
        next_text = paras[i + 1] if i + 1 < len(paras) else ""
        _, u = synth(p, f, prev_text=prev_text, next_text=next_text, prev_ids=ids)
        if LAST["id"]:
            ids.append(LAST["id"])
        files.append(f)
        used += u
    return files, used
