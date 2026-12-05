"""Ücretsiz NVIDIA Nemotron 3 Ultra çağrısı (OpenAI uyumlu /chat/completions).
Ağır metin/senaryo işleri için Claude kotası yerine bunu kullan.

Kullanım:
    import nvidia_llm
    metin = nvidia_llm.generate(system="...", user="...", max_tokens=16000)

NVIDIA_API_KEY ortam değişkeninden okunur (asla koda yazma, asla commit etme).
"""
import http.client
import json
import os
import socket
import time
import urllib.error
import urllib.request

BASE_URL = os.environ.get("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
MODEL = os.environ.get("NVIDIA_MODEL", "nvidia/nemotron-3-ultra-550b-a55b")


class NvidiaLLMError(RuntimeError):
    pass


def generate(user, system=None, max_tokens=8000, temperature=0.7, retries=3, thinking=False):
    """Tek bir tamamlama isteği gönderir (SSE stream ile timeout yemeden), metni döner.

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
        "stream": True,
    }).encode("utf-8")

    last_err = None
    for attempt in range(retries):
        req = urllib.request.Request(
            f"{BASE_URL}/chat/completions",
            data=payload,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            },
            method="POST",
        )
        try:
            parts = []
            finish_reason = None
            with urllib.request.urlopen(req, timeout=300) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", "ignore").strip()
                    if not line or line.startswith(":"):
                        continue
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    chunk = json.loads(data_str)
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0]
                    if choice.get("finish_reason"):
                        finish_reason = choice.get("finish_reason")
                    delta = choice.get("delta") or {}
                    piece = delta.get("content")
                    if piece:
                        parts.append(piece)

            content = "".join(parts)
            if not content:
                raise NvidiaLLMError(
                    f"NVIDIA yanıtı boş content döndü (finish_reason={finish_reason}); "
                    "max_tokens'ı artır ya da thinking=False kullan."
                )
            return content

        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")
            last_err = NvidiaLLMError(f"NVIDIA API HTTP {e.code}: {body[:500]}")
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(5 * (attempt + 1))
                continue
            raise last_err
        except (
            urllib.error.URLError,
            TimeoutError,
            socket.timeout,
            http.client.HTTPException,
            json.JSONDecodeError,
        ) as e:
            last_err = NvidiaLLMError(f"NVIDIA API bağlantı/zaman aşımı hatası: {e}")
            if attempt < retries - 1:
                time.sleep(5 * (attempt + 1))
                continue
            raise last_err

    raise last_err
