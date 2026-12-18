"""Birincil Ağır İşçi: Ücretsiz NVIDIA Nemotron 3 Ultra & Yedek NVIDIA Modelleri + NVIDIA VLM.

Patron (Google Gemini) kendi kotasını tüketmesin diye tüm uzun metin/senaryo, konu listesi,
klip seçimi ve birincil görsel doğrulama işlerini önce bu işçi sırtlanır (~40 istek/dk ücretsiz).
"""
import base64
import datetime
import http.client
import io
import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = os.environ.get("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
MODEL = os.environ.get("NVIDIA_MODEL", "nvidia/nemotron-3-ultra-550b-a55b")
FALLBACK_MODELS = [
    "meta/llama-3.3-70b-instruct",
    "qwen/qwen2.5-72b-instruct",
    "nvidia/llama-3.1-nemotron-ultra-253b-v1",
]

HERE = os.path.dirname(os.path.abspath(__file__))
RATE_LOCK_PATH = os.environ.get("NVIDIA_RATE_LOCK", "/tmp/.nvidia_llm_rate.lock")
MIN_INTERVAL_S = float(os.environ.get("NVIDIA_MIN_INTERVAL_S", "1.6"))


class NvidiaLLMError(RuntimeError):
    pass


class NvidiaCreditExhausted(NvidiaLLMError):
    """NVIDIA kalıcı kota/yetki hatası; çağrıyı yapan yönlendirici diğer işçilere veya Patron'a (Gemini) geçer."""
    pass


def _load_env():
    env_p = os.path.join(HERE, ".env")
    if not os.path.exists(env_p):
        return
    try:
        with open(env_p, encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, _, v = line.partition("=")
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
    except Exception:
        pass


def api_key():
    _load_env()
    return os.environ.get("NVIDIA_API_KEY", "").strip()


def _pace():
    try:
        import fcntl
        with open(RATE_LOCK_PATH, "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                f.seek(0)
                raw = f.read().strip()
                last = float(raw) if raw else 0.0
                wait = MIN_INTERVAL_S - (time.time() - last)
                if wait > 0:
                    time.sleep(wait)
                f.seek(0)
                f.truncate()
                f.write(str(time.time()))
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)
    except Exception:
        pass


_VLM_MODEL_CACHE = {"id": None, "adaylar": None, "denendi": set()}


def _pick_vlm_model():
    if _VLM_MODEL_CACHE["id"] and _VLM_MODEL_CACHE["id"] not in _VLM_MODEL_CACHE["denendi"]:
        return _VLM_MODEL_CACHE["id"]
    forced = os.environ.get("NVIDIA_VLM_MODEL", "").strip()
    if forced and forced not in _VLM_MODEL_CACHE["denendi"]:
        _VLM_MODEL_CACHE["id"] = forced
        return forced
    key = api_key()
    if not key:
        return None
    if _VLM_MODEL_CACHE["adaylar"] is None:
        adaylar = []
        try:
            req = urllib.request.Request(f"{BASE_URL}/models", headers={"Authorization": f"Bearer {key}"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read())
            adaylar = [
                m.get("id", "")
                for m in data.get("data", [])
                if any(tok in m.get("id", "").lower() for tok in ("vl", "vision", "neva", "vila", "llama-3.2-90b-vision", "llama-3.2-11b-vision"))
            ]
        except Exception:
            pass
        _VLM_MODEL_CACHE["adaylar"] = adaylar
    for mid in _VLM_MODEL_CACHE["adaylar"]:
        if mid not in _VLM_MODEL_CACHE["denendi"]:
            _VLM_MODEL_CACHE["id"] = mid
            return mid
    return None


def _vlm_model_basarisiz(mid):
    if mid:
        _VLM_MODEL_CACHE["denendi"].add(mid)
        if _VLM_MODEL_CACHE["id"] == mid:
            _VLM_MODEL_CACHE["id"] = None


def verify_image(path, expectation, max_tokens=16, person=False):
    """Önce ücretsiz NVIDIA VLM işçisiyle fotoğraf doğrulaması yapar; sonuç alamazsa None döner (Patron devralır)."""
    key = api_key()
    if not key or not os.path.exists(path):
        return None
    for _ in range(3):
        model = _pick_vlm_model()
        if not model:
            return None
        try:
            raw = open(path, "rb").read()
            try:
                from PIL import Image
                im = Image.open(io.BytesIO(raw)).convert("RGB")
                if im.width < 320 or im.height < 240:
                    return False
                im.thumbnail((768, 768))
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=80)
                raw = buf.getvalue()
            except Exception:
                pass
            b64 = base64.b64encode(raw).decode("ascii")
            q_txt = (
                f"Does this image clearly show a real human photograph plausible for '{expectation}' without stock watermarks? Answer ONLY one word: YES or NO."
                if person
                else f"Does this photo genuinely and specifically depict '{expectation}' without stock watermarks or unrelated clipart? Answer ONLY one word: YES or NO."
            )
            payload = json.dumps({
                "model": model,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": q_txt},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                    ],
                }],
                "max_tokens": max_tokens,
                "temperature": 0.0,
            }).encode("utf-8")
            _pace()
            req = urllib.request.Request(
                f"{BASE_URL}/chat/completions",
                data=payload,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=45) as r:
                res = json.loads(r.read())
            text = (res["choices"][0]["message"]["content"] or "").strip().upper()
            if text.startswith("Y"):
                return True
            if text.startswith("N"):
                return False
            return None
        except urllib.error.HTTPError as e:
            if e.code in (404, 400):
                _vlm_model_basarisiz(model)
                continue
            return None
        except Exception:
            return None
    return None


def fallback_alert(reason, repo_root=None):
    root = repo_root or HERE
    try:
        os.makedirs(os.path.join(root, "assets"), exist_ok=True)
        stamp = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        with open(os.path.join(root, "assets", "ISCI_UYARI_GUNLUGU.txt"), "a", encoding="utf-8") as f:
            f.write(f"{stamp} | {reason}\n")
    except OSError:
        pass


def _stream_call(key, model, messages, max_tokens, temperature, retries=2):
    payload = json.dumps({
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": True,
    }).encode("utf-8")

    last_err = None
    for attempt in range(retries):
        _pace()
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
                    if not line or line.startswith(":") or not line.startswith("data:"):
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
            content = "".join(parts).strip()
            if not content:
                raise NvidiaLLMError(f"Boş yanıt ({model}, finish_reason={finish_reason})")
            return content
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")[:400]
            if e.code in (401, 402, 403):
                raise NvidiaCreditExhausted(f"NVIDIA HTTP {e.code}: {body}") from None
            if e.code == 404:
                raise NvidiaLLMError(f"NVIDIA model bulunamadı ({model}): {body}") from None
            last_err = NvidiaLLMError(f"NVIDIA HTTP {e.code} ({model}): {body}")
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(4 * (attempt + 1))
                continue
            if e.code == 429:
                raise NvidiaCreditExhausted(f"NVIDIA 429 hız/kota sınırı ({model}): {body}") from None
            raise last_err
        except (urllib.error.URLError, TimeoutError, socket.timeout, http.client.HTTPException, json.JSONDecodeError) as e:
            last_err = NvidiaLLMError(f"NVIDIA bağlantı hatası ({model}): {e}")
            if attempt < retries - 1:
                time.sleep(4 * (attempt + 1))
                continue
            raise last_err
    raise last_err


def generate_worker_only(user, system=None, max_tokens=16000, temperature=0.7, retries=2, thinking=False):
    """Yalnızca NVIDIA işçisini (birincil model + yedek NVIDIA modelleri) çalıştırır."""
    key = api_key()
    if not key:
        raise NvidiaCreditExhausted("NVIDIA_API_KEY tanımlı değil")

    models_to_try = [MODEL] + [m for m in FALLBACK_MODELS if m != MODEL]
    last_err = None
    for mdl in models_to_try:
        messages = []
        if not thinking and "nemotron" in mdl.lower():
            messages.append({"role": "system", "content": "detailed thinking off"})
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": user})
        try:
            return _stream_call(key, mdl, messages, max_tokens=max_tokens, temperature=temperature, retries=retries)
        except NvidiaCreditExhausted as e:
            last_err = e
            if "HTTP 401" in str(e) or "HTTP 402" in str(e) or "HTTP 403" in str(e):
                raise
            continue
        except NvidiaLLMError as e:
            last_err = e
            continue
    raise NvidiaCreditExhausted(f"Tüm NVIDIA işçi modelleri başarısız: {last_err}")


def generate(user, system=None, max_tokens=16000, temperature=0.7, retries=2, thinking=False):
    """Patron-İşçi yönlendiricisi üzerinden çalıştırır:
    Önce NVIDIA -> sonra OpenRouter (:free) -> sonra Cloudflare -> en son Patron (Google Gemini)."""
    import google_ai
    return google_ai.generate(
        user=user,
        system=system,
        max_tokens=max_tokens,
        temperature=temperature,
        retries=retries,
        thinking=thinking,
        role="worker",
    )
