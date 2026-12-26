"""Google Gemini Seslendirme (TTS) ve Klon Ses (Voice Replication) Modülü.

Özellikler:
- GEMINI_VOICE_ID (ör. 'voice_...') veya GEMINI_VOICE_KEY ('voicekey_...') tanımlıysa
  doğrudan Furkan'ın Google üzerinde klonlanmış sesini kullanır.
- Tanımlı değilse belgesel tonuna uygun hazır Google HD anlatıcı sesini ('Charon' / 'Orus') kullanır.
- Aynı metin + ses ayarı için .tts/ klasöründe önbellek tutar (tekrar kota harcamaz).
- elevenlabs_tts.py ile birebir aynı arayüzü (synth, synth_all, MODEL, SPEED, VERSION, CACHE, NOTE) sunar.
"""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import google_ai
import kanal

CACHE = os.path.join(HERE, ".tts")
MODEL = os.environ.get("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
SPEED = float(os.environ.get("GEMINI_TTS_SPEED", "1.0"))
VERSION = "gemini-tts-v1"
NOTE = {"msg": ""}

DEFAULT_PREBUILT_TR = os.environ.get("GEMINI_PREBUILT_VOICE", "Charon")
DEFAULT_PREBUILT_EN = os.environ.get("GEMINI_PREBUILT_VOICE_NOXA", "Charon")


def active_voice():
    """Kanal için aktif Google ses kimliğini döndürür (klon ses varsa öncelikli)."""
    google_ai.load_dotenv()
    if kanal.NOXA:
        v = (
            os.environ.get("GEMINI_VOICE_ID_NOXA", "").strip()
            or os.environ.get("GEMINI_VOICE_KEY_NOXA", "").strip()
            or os.environ.get("GEMINI_VOICE_ID", "").strip()
            or os.environ.get("GEMINI_VOICE_KEY", "").strip()
        )
        return v or DEFAULT_PREBUILT_EN
    v = (
        os.environ.get("GEMINI_VOICE_ID", "").strip()
        or os.environ.get("GEMINI_VOICE_KEY", "").strip()
    )
    return v or DEFAULT_PREBUILT_TR


def is_cloned_voice(voice_id=None):
    v = (voice_id or active_voice()).strip()
    return v.startswith(("voice_", "voicekey_"))


def tts_models(key):
    forced = os.environ.get("GEMINI_TTS_MODEL", "").strip()
    cands = []
    if forced:
        cands.append(forced)
    try:
        for m in google_ai._all_models(key):
            name = m.get("name", "").split("/", 1)[-1]
            methods = m.get("supportedGenerationMethods") or []
            if "tts" in name.lower() and "generateContent" in methods and name not in cands:
                cands.append(name)
    except Exception:
        pass
    for fb in (
        "gemini-3.8-flash-tts",
        "gemini-3.1-flash-tts",
        "gemini-2.5-pro-preview-tts",
        "gemini-2.5-flash-preview-tts",
        "gemini-3.8-flash-lite-tts",
    ):
        if fb not in cands:
            cands.append(fb)
    return cands[:5]


def prep(text):
    """Seslendirmede okunmaması gereken etiketleri, sembolleri ve fazla boşlukları temizler."""
    t = re.sub(r"<break[^>]*/>", " ", text)
    t = re.sub(r"\[[^\]\n]{1,45}\]", " ", t)
    t = re.sub(r"https?://\S+", " ", t)
    t = re.sub(r"\s*/\s*", " ", t)
    t = re.sub(r"\s*&\s*", " ve ", t)
    t = re.sub(r"[*_~|#`]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\.{4,}", "...", t)
    return t


def _audio_bytes_to_mp3(raw_bytes, mime_type, out_path):
    """Gemini TTS çıktısını (PCM L16, WAV veya MP3) standart 44.1kHz MP3 dosyasına dönüştürür."""
    mime_low = (mime_type or "").lower()
    tmp_in = out_path + ".raw_in"
    with open(tmp_in, "wb") as f:
        f.write(raw_bytes)
    try:
        if "l16" in mime_low or "pcm" in mime_low or (not mime_low and raw_bytes[:4] not in (b"RIFF", b"ID3\x03", b"ID3\x04", b"\xff\xfb", b"\xff\xf3")):
            m = re.search(r"rate=(\d+)", mime_low)
            rate = m.group(1) if m else "24000"
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "s16le", "-ar", rate, "-ac", "1", "-i", tmp_in,
                "-ar", "44100", "-ac", "1", "-b:a", "128k", out_path,
            ]
        else:
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", tmp_in, "-ar", "44100", "-ac", "1", "-b:a", "128k", out_path,
            ]
        subprocess.run(cmd, check=True)
    finally:
        if os.path.exists(tmp_in):
            os.remove(tmp_in)
    return out_path


def synth(text, out_path, voice=None):
    """Metni Google Gemini TTS (klon ses veya hazır ses) ile MP3 olarak üretir. Dönüş: (yol, karakter_sayısı)."""
    os.makedirs(CACHE, exist_ok=True)
    key = google_ai.api_key()
    voice = (voice or active_voice()).strip()
    text_in = prep(text)
    if not text_in:
        raise RuntimeError("Seslendirilecek metin boş")

    h = hashlib.sha256(f"{VERSION}|{voice}|{SPEED}|{kanal.LANG}|{text_in}".encode("utf-8")).hexdigest()[:24]
    cached = os.path.join(CACHE, f"gtts_{h}.mp3")
    if os.path.exists(cached) and os.path.getsize(cached) > 1000:
        if cached != out_path:
            with open(cached, "rb") as src, open(out_path, "wb") as dst:
                dst.write(src.read())
        return out_path, 0

    if is_cloned_voice(voice):
        voice_configs = [
            {"voice": voice},
            {"replicatedVoiceConfig": {"voiceKey" if voice.startswith("voicekey_") else "voiceId": voice}},
        ]
    else:
        voice_configs = [
            {"prebuiltVoiceConfig": {"voiceName": voice}},
            {"voice": voice},
        ]

    last_err = None
    for model in tts_models(key):
        for vcfg in voice_configs:
            payload = {
                "contents": [{"parts": [{"text": text_in}]}],
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {"voiceConfig": vcfg},
                },
            }
            try:
                resp = google_ai._http_json(
                    "POST",
                    f"{google_ai.API_BASE}/models/{model}:generateContent",
                    key,
                    payload=payload,
                    timeout=360,
                    retries=2,
                )
                cands = resp.get("candidates") or []
                parts = (cands[0].get("content") or {}).get("parts") or [] if cands else []
                inline = next(
                    (p["inlineData"] for p in parts if isinstance(p.get("inlineData"), dict) and p["inlineData"].get("data")),
                    None,
                )
                if not inline:
                    last_err = f"{model}: ses verisi dönmedi"
                    continue
                raw = base64.b64decode(inline["data"])
                _audio_bytes_to_mp3(raw, inline.get("mimeType", ""), cached)
                if cached != out_path:
                    with open(cached, "rb") as src, open(out_path, "wb") as dst:
                        dst.write(src.read())
                return out_path, len(text_in)
            except Exception as e:
                last_err = f"{model}: {str(e)[:260]}"
                if "HTTP 400" in str(e) and len(voice_configs) > 1:
                    continue
                break

    raise RuntimeError(f"Google Gemini TTS ses üretemedi: {last_err}")


def synth_all(paras, workdir, name="in"):
    """Tüm paragrafları doğal akış için ~3500 karakterlik bloklar halinde seslendirir."""
    os.makedirs(workdir, exist_ok=True)
    voice = active_voice()
    limit = 3500
    blocks, cur = [], ""
    for p in paras:
        clean_p = prep(p)
        if not clean_p:
            continue
        if cur and len(cur) + len(clean_p) + 2 > limit:
            blocks.append(cur)
            cur = ""
        cur = (cur + "\n\n" + clean_p) if cur else clean_p
    if cur:
        blocks.append(cur)

    files, used = [], 0
    for i, b in enumerate(blocks):
        out_f = os.path.join(workdir, f"{name}{i:03d}.mp3")
        _, u = synth(b, out_f, voice=voice)
        files.append(out_f)
        used += u
    return files, used
