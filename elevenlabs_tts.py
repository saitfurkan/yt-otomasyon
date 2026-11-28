"""ElevenLabs ile metinden ses (klon ses). Aynı metin için ikinci kez kredi harcamaz (önbellek)."""
import hashlib
import json
import re
import os
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, ".tts")
MODEL = os.environ.get("ELEVEN_MODEL", "eleven_multilingual_v2")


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


SPEED = float(os.environ.get("ELEVEN_SPEED", "0.88"))
PAUSE = os.environ.get("ELEVEN_PAUSE", "0.45")


def prep(text):
    """Cümle sonlarına kısa duraklama ekler (noktalamaya uysun, nefes payı olsun)."""
    t = re.sub(r"([.!?…])\s+", lambda m: m.group(1) + f' <break time="{PAUSE}s" /> ', text.strip())
    t = re.sub(r":\s+", f': <break time="0.3s" /> ', t)
    return t


def synth(text, out_path):
    """text -> mp3. Önbellekte varsa kredi harcamaz. Dönüş: (yol, harcanan_karakter)."""
    os.makedirs(CACHE, exist_ok=True)
    text_in = prep(text)
    h = hashlib.sha256((MODEL + "|" + str(SPEED) + "|" + PAUSE + "|" + text_in).encode()).hexdigest()[:24]
    cached = os.path.join(CACHE, h + ".mp3")
    if os.path.exists(cached):
        if cached != out_path:
            open(out_path, "wb").write(open(cached, "rb").read())
        return out_path, 0
    k, v = _key()
    body = json.dumps({
        "text": text_in, "model_id": MODEL, "language_code": "tr",
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.8, "style": 0.2, "use_speaker_boost": True, "speed": SPEED},
    }).encode()
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{v}?output_format=mp3_44100_128", data=body,
        headers={"xi-api-key": k, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    try:
        audio = urllib.request.urlopen(req, timeout=180).read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"ElevenLabs HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:300]}")
    open(cached, "wb").write(audio)
    open(out_path, "wb").write(audio)
    return out_path, len(text)
