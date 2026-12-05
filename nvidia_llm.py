"""Ücretsiz NVIDIA Nemotron 3 Ultra çağrısı (OpenAI uyumlu /chat/completions).
Ağır metin/senaryo işleri için Claude kotası yerine bunu kullan.

Kullanım:
    import nvidia_llm
    metin = nvidia_llm.generate(system="...", user="...", max_tokens=16000)

NVIDIA_API_KEY ortam değişkeninden okunur (asla koda yazma, asla commit etme).
"""
import json
import os
import time
import urllib.request
import urllib.error

BASE_URL = os.environ.get("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
MODEL = os.environ.get("NVIDIA_MODEL", "nvidia/nemotron-3-ultra-550b-a55b")


class NvidiaLLMError(RuntimeError):
    pass


def generate(user, system=None, max_tokens=8000, temperature=0.7, retries=3, thinking=False):
    """Tek bir tamamlama isteği gönderir, model cevabının metnini döner.

    Nemotron 3 Ultra bir "reasoning" modelidir: varsayılan olarak önce uzun bir
    reasoning_content üretir, asıl cevabı (content) ondan SONRA yazar. Uzun/biçimi
    kesin olması gereken çıktılarda (ör. senaryo dosyası) thinking=False (varsayılan)
    kullanılır ki content hemen gelsin ve max_tokens'ın tamamı asıl metne gitsin;
    thinking=True verirsen reasoning açılır ama max_tokens'ı yüksek tutman gerekir.
    """
    key = os.environ.get("NVIDIA_API_KEY", "").strip()
    if not key:
        raise NvidiaLLMError("NVIDIA_API_KEY tanımlı değil (ortam değişkeni / GitHub Secret olarak eklenmeli)")

    messages = []
    if not thinking:
        messages.append({"role": "system", "content": "detailed thinking off"})
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user})

    payload = json.dumps({
        "model": MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        data=payload,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    last_err = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read())
            msg = data["choices"][0]["message"]
            content = msg.get("content")
            if not content:
                finish = data["choices"][0].get("finish_reason")
                raise NvidiaLLMError(
                    f"NVIDIA yanıtı boş content döndü (finish_reason={finish}); "
                    "max_tokens'ı artır ya da thinking=False kullan."
                )
            return content
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")
            last_err = NvidiaLLMError(f"NVIDIA API HTTP {e.code}: {body[:500]}")
            if e.code in (429, 500, 502, 503) and attempt < retries - 1:
                time.sleep(5 * (attempt + 1))
                continue
            raise last_err
        except urllib.error.URLError as e:
            last_err = NvidiaLLMError(f"NVIDIA API bağlantı hatası: {e}")
            if attempt < retries - 1:
                time.sleep(5 * (attempt + 1))
                continue
            raise last_err
    raise last_err
