#!/usr/bin/env python3
"""Google Gemini Ses Klonlama (Voice Replication) Aracı.

Kullanım:
  python3 ses_klonla.py ornek_ses.wav onay_sesi.wav --ad "Furkan"

Gereksinimler:
  1) ornek_ses.wav / .mp3 : Kendi sesinle doğal tonda okunmuş 15-60 saniyelik temiz ses kaydı.
  2) onay_sesi.wav / .mp3 : Kendi sesinle okunmuş onay cümlesi (ör. "Ben Sait Furkan, sesimin Google yapay zeka tarafından klonlanmasına ve kullanılmasına izin veriyorum.").
  3) GEMINI_API_KEY       : .env dosyasında veya ortam değişkeninde tanımlı olmalı.

Başarılı olduğunda dönen kalıcı ses kimliğini (voice_...) ekrana yazar ve .env dosyasına GEMINI_VOICE_ID olarak kaydeder.
"""
import argparse
import base64
import json
import mimetypes
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import google_ai


def to_clean_wav_bytes(path):
    """Ses dosyasını 24kHz mono WAV formatına çevirip baytlarını döndürür."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"Ses dosyası bulunamadı: {path}")
    tmp = path + "._klon_tmp.wav"
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", path, "-ar", "24000", "-ac", "1", tmp,
            ],
            check=True,
        )
        with open(tmp, "rb") as f:
            return f.read(), "audio/wav"
    except Exception:
        mime = mimetypes.guess_type(path)[0] or "audio/wav"
        with open(path, "rb") as f:
            return f.read(), mime
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def save_env_var(key_name, value):
    env_path = os.path.join(HERE, ".env")
    lines = []
    found = False
    if os.path.exists(env_path):
        with open(env_path, encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith(key_name + "="):
                    lines.append(f"{key_name}={value}\n")
                    found = True
                else:
                    lines.append(line)
    if not found:
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        lines.append(f"{key_name}={value}\n")
    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(lines)


def clone_voice(source_path, consent_path, display_name="Furkan", store=True):
    key = google_ai.api_key()
    src_bytes, src_mime = to_clean_wav_bytes(source_path)
    con_bytes, con_mime = to_clean_wav_bytes(consent_path)

    payload = {
        "displayName": display_name,
        "store": store,
        "sourceAudio": {
            "mimeType": src_mime,
            "data": base64.b64encode(src_bytes).decode("ascii"),
        },
        "consentAudio": {
            "mimeType": con_mime,
            "data": base64.b64encode(con_bytes).decode("ascii"),
        },
    }
    resp = google_ai._http_json(
        "POST",
        f"{google_ai.API_BASE}/voices",
        key,
        payload=payload,
        timeout=180,
        retries=2,
    )
    rep = resp.get("replicatedVoice") or resp
    voice_id = rep.get("id") or rep.get("key") or resp.get("name", "").split("/")[-1]
    if not voice_id:
        raise RuntimeError(f"Ses kimliği alınamadı, API yanıtı: {json.dumps(resp, ensure_ascii=False)[:400]}")
    return voice_id, resp


def main():
    ap = argparse.ArgumentParser(description="Google Gemini üzerinde kendi klon sesini oluşturur.")
    ap.add_argument("ornek_ses", help="15-60 sn temiz konuşma kaydı (.wav/.mp3/.m4a)")
    ap.add_argument("onay_sesi", help="Onay cümlesi ses kaydı (.wav/.mp3/.m4a)")
    ap.add_argument("--ad", default="Furkan", help="Ses profili adı (varsayılan: Furkan)")
    ap.add_argument("--yerel-anahtar", action="store_true", help="Sunucuda saklama (store=False, voicekey_ döndür)")
    args = ap.parse_args()

    print("Ses dosyaları hazırlanıyor ve Google Gemini API'ye gönderiliyor...")
    vid, _ = clone_voice(args.ornek_ses, args.onay_sesi, display_name=args.ad, store=not args.yerel_anahtar)
    env_key = "GEMINI_VOICE_KEY" if vid.startswith("voicekey_") else "GEMINI_VOICE_ID"
    save_env_var(env_key, vid)
    save_env_var("TTS_SAGLAYICI", "gemini")
    print(f"\nBaşarılı! Klon ses kimliğin oluşturuldu ve .env dosyasına kaydedildi:")
    print(f"  {env_key}={vid}")
    print("\nGitHub Actions üzerinde de çalışması için bu değeri GitHub Secrets'a aynı isimle ekleyebiliriz.")


if __name__ == "__main__":
    main()
