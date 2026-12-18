"""PATRON - İŞÇİ Yapay Zeka Orkestratörü (Patron: Google Gemini | İşçiler: NVIDIA, OpenRouter, Cloudflare).

Felsefe (Furkan'ın Kuralı: "Sen patronsun, NVIDIA'yı ve diğerlerini kendin için çalıştır, senin kullanım hakkın asla dolmasın"):
1. AĞIR İŞÇİLER (%0 Gemini Kotası):
   - İşçi 1: NVIDIA Nemotron 3 Ultra & Llama/Qwen (NVIDIA_API_KEY, ~40 istek/dk ücretsiz)
   - İşçi 2: OpenRouter Ücretsiz Modeller (:free — OPENROUTER_API_KEY)
   - İşçi 3: Cloudflare Workers AI Llama-3.3-70B (CF_ACCOUNT_ID + CF_API_TOKEN)
2. PATRON (Google Gemini — GEMINI_API_KEY):
   - Hamallık yapmaz; tüm rutin metin, konu listesi, ilk senaryo taslakları, klip seçimi, sahne tarifleri
     ve birincil görsel kontrolleri önce işçilere yaptırılır (role="worker").
   - Patron (role="boss") yalnızca işçilerin 2 denemede çözemediği senaryoyu tek seferde cerrahi olarak
     tamir etmek için veya bütün işçiler aynı anda devre dışı kaldığında son kurtarıcı olarak devreye girer.
   - Böylece Google Gemini kotası ASLA tükenmez!
"""
import base64
import datetime
import http.client
import io
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
API_BASE = os.environ.get("GEMINI_API_BASE", "https://generativelanguage.googleapis.com/v1beta")
RATE_LOCK_PATH = os.environ.get("GEMINI_RATE_LOCK", "/tmp/.google_ai_rate.lock")
MIN_INTERVAL_S = float(os.environ.get("GEMINI_MIN_INTERVAL_S", "0.6"))


def load_dotenv(dotenv_path=None):
    path = dotenv_path or os.path.join(HERE, ".env")
    if not os.path.exists(path):
        return
    try:
        with open(path, encoding="utf-8") as f:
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


load_dotenv()


class GeminiError(RuntimeError):
    pass


class GeminiQuotaExhausted(GeminiError):
    """Tüm işçiler VE Patron (Gemini) kalıcı kota/yetki hatası verdiğinde fırlatılır."""
    pass


def api_key(required=True):
    load_dotenv()
    k = os.environ.get("GEMINI_API_KEY", "").strip()
    if not k and required:
        raise GeminiQuotaExhausted("GEMINI_API_KEY tanımlı değil")
    return k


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


def _http_json(method, url, key, payload=None, timeout=180, retries=2):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json", "x-goog-api-key": key}
    last_err = None
    for attempt in range(retries):
        _pace()
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", "replace")[:600]
            except Exception:
                pass
            if e.code in (500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(3 * (attempt + 1))
                last_err = GeminiError(f"HTTP {e.code}: {body}")
                continue
            raise GeminiError(f"HTTP {e.code}: {body}") from e
        except (
            http.client.IncompleteRead,
            http.client.RemoteDisconnected,
            ConnectionError,
            TimeoutError,
            socket.timeout,
            urllib.error.URLError,
            OSError,
        ) as e:
            last_err = GeminiError(f"Ağ hatası: {e}")
            if attempt < retries - 1:
                time.sleep(3 * (attempt + 1))
                continue
            raise last_err from e
    raise last_err or GeminiError("Bilinmeyen istek hatası")


_MODEL_CACHE = {
    "key": None,
    "raw": None,
    "dead": set(),
    "image_dead": False,
    "or_dead": False,
    "cf_dead": False,
    "or_models": None,
}


def _all_models(key):
    if _MODEL_CACHE["key"] == key and _MODEL_CACHE["raw"] is not None:
        return _MODEL_CACHE["raw"]
    try:
        res = _http_json("GET", f"{API_BASE}/models?pageSize=200", key, timeout=30, retries=1)
        models = res.get("models") or []
        _MODEL_CACHE["key"] = key
        _MODEL_CACHE["raw"] = models
        return models
    except GeminiError as e:
        if any(code in str(e) for code in ("HTTP 400", "HTTP 401", "HTTP 403")):
            raise GeminiQuotaExhausted(f"GEMINI_API_KEY geçersiz veya yetkisiz: {e}") from e
        return []


def text_models(key=None, tier="pro"):
    key = key or api_key()
    forced = os.environ.get("GEMINI_MODEL", "").strip()
    if forced and tier == "pro":
        return [forced]
    forced_flash = os.environ.get("GEMINI_FLASH_MODEL", "").strip()
    if forced_flash and tier == "flash":
        return [forced_flash]

    models = _all_models(key)
    exclude = (
        "image", "tts", "live", "audio", "embedding", "robotics", "computer",
        "learnlm", "imagen", "veo", "aqa", "transcribe", "native-audio"
    )
    avail = []
    for m in models:
        methods = m.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            continue
        name = m.get("name", "").split("/", 1)[-1]
        low = name.lower()
        if not low.startswith("gemini") or any(x in low for x in exclude):
            continue
        if name not in _MODEL_CACHE["dead"]:
            avail.append(name)

    # Ücretsiz katmanda bile yüksek günlük hakka sahip hızlı modeller + faturalandırma açıksa Gemini 4
    preferred_pro = [
        "gemini-4-carbon",
        "gemini-4-neon",
        "gemini-3.7-flash",
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-flash-lite-latest",
        "gemini-3-flash-preview",
    ]
    preferred_flash = [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-flash-lite-latest",
        "gemini-3.7-flash",
        "gemini-3.8-flash",
    ]
    pref = preferred_pro if tier == "pro" else preferred_flash

    def rank(name):
        for idx, p in enumerate(pref):
            if name == p or name.startswith(p + "-"):
                return (0, idx, name)
        m = re.match(r"gemini-(\d+(?:\.\d+)?)", name)
        ver = -float(m.group(1)) if m else 0.0
        return (1, ver, 1 if "lite" in name else 0)

    if avail:
        return sorted(set(avail), key=rank)[:8]

    fallback = (
        ["gemini-3.7-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-flash-lite-latest"]
        if tier == "pro"
        else ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-3.7-flash"]
    )
    return [m for m in fallback if m not in _MODEL_CACHE["dead"]] or fallback


def image_models(key=None):
    key = key or api_key()
    forced = os.environ.get("GEMINI_IMAGE_MODEL", "").strip()
    if forced:
        method = "predict" if forced.startswith("imagen") else "generateContent"
        return [(forced, method)]

    models = _all_models(key)
    found = []
    for m in models:
        name = m.get("name", "").split("/", 1)[-1]
        if name in _MODEL_CACHE["dead"]:
            continue
        low = name.lower()
        methods = m.get("supportedGenerationMethods") or []
        if ("image" in low or "banana" in low) and "generateContent" in methods:
            found.append((name, "generateContent"))
        elif "imagen" in low and "predict" in methods:
            found.append((name, "predict"))

    pref = [
        "gemini-3.1-flash-image",
        "gemini-nano-banana-2.1",
        "gemini-nano-banana-3",
        "gemini-3-pro-image",
        "gemini-3.1-flash-lite-image",
        "gemini-2.5-flash-image",
    ]

    def rank(item):
        n = item[0]
        for idx, p in enumerate(pref):
            if n == p or n.startswith(p):
                return (0, idx)
        return (1, 0 if "flash" in n else 1)

    if found:
        seen, out = set(), []
        for it in sorted(found, key=rank):
            if it[0] not in seen:
                seen.add(it[0])
                out.append(it)
        return out[:6]
    return [("gemini-3.1-flash-image", "generateContent"), ("gemini-nano-banana-2.1", "generateContent")]


def extract_text(resp):
    pf = resp.get("promptFeedback") or {}
    if pf.get("blockReason"):
        raise GeminiError(f"İçerik filtresi engelledi: {pf.get('blockReason')}")
    cands = resp.get("candidates") or []
    if not cands:
        raise GeminiError("Boş aday yanıtı döndü")
    cand = cands[0]
    parts = (cand.get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if not text.strip():
        raise GeminiError(f"Yanıtta metin yok (finishReason={cand.get('finishReason')})")
    return text


def parse_json(text):
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I)
    try:
        return json.loads(t)
    except ValueError:
        for open_ch, close_ch in (("{", "}"), ("[", "]")):
            a, b = t.find(open_ch), t.rfind(close_ch)
            if a >= 0 and b > a:
                try:
                    return json.loads(t[a:b + 1])
                except ValueError:
                    continue
        raise


# ---------------------------------------------------------------------------
# ÜCRETSİZ İŞÇİ KATMANI (1: NVIDIA -> 2: OpenRouter :free -> 3: Cloudflare AI)
# ---------------------------------------------------------------------------

def _worker_nvidia(user, system=None, max_tokens=16000, temperature=0.7, thinking=False, json_out=False):
    import nvidia_llm
    if not nvidia_llm.api_key():
        return None
    prompt_user = user + ("\n\nYANITI SADECE GEÇERLİ JSON OLARAK DÖNDÜR, başka açıklama yazma." if json_out else "")
    txt = nvidia_llm.generate_worker_only(
        user=prompt_user,
        system=system,
        max_tokens=max_tokens,
        temperature=temperature,
        thinking=thinking,
    )
    return parse_json(txt) if json_out else txt


def _openrouter_free_models(or_key):
    if _MODEL_CACHE["or_models"] is not None:
        return _MODEL_CACHE["or_models"]
    defaults = [
        "deepseek/deepseek-chat-v3-0324:free",
        "meta-llama/llama-3.3-70b-instruct:free",
        "qwen/qwen-2.5-72b-instruct:free",
        "google/gemma-3-27b-it:free",
    ]
    try:
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/models",
            headers={"Authorization": f"Bearer {or_key}", "User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read().decode("utf-8"))
        avail = [m.get("id", "") for m in data.get("data", []) if str(m.get("id", "")).endswith(":free")]
        ordered = [d for d in defaults if d in avail] + [a for a in avail if a not in defaults][:4]
        _MODEL_CACHE["or_models"] = ordered or defaults
    except Exception:
        _MODEL_CACHE["or_models"] = defaults
    return _MODEL_CACHE["or_models"]


def _worker_openrouter(user, system=None, max_tokens=12000, temperature=0.7, json_out=False):
    load_dotenv()
    or_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not or_key or _MODEL_CACHE["or_dead"]:
        return None
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    prompt_user = user + ("\n\nReturn ONLY valid JSON." if json_out else "")
    messages.append({"role": "user", "content": prompt_user})

    for mdl in _openrouter_free_models(or_key)[:4]:
        payload = json.dumps({
            "model": mdl,
            "messages": messages,
            "max_tokens": min(max_tokens, 16000),
            "temperature": min(temperature, 1.0),
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=payload,
            method="POST",
            headers={
                "Authorization": f"Bearer {or_key}",
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                res = json.loads(r.read().decode("utf-8"))
            txt = ((res.get("choices") or [{}])[0].get("message") or {}).get("content", "").strip()
            if not txt:
                continue
            return parse_json(txt) if json_out else txt
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")[:250]
            if e.code in (401, 402) or (e.code == 429 and "per-day" in body):
                _MODEL_CACHE["or_dead"] = True
                return None
            continue
        except Exception:
            continue
    return None


def _worker_cloudflare(user, system=None, max_tokens=4096, temperature=0.6, json_out=False):
    load_dotenv()
    acc = os.environ.get("CF_ACCOUNT_ID", "").strip()
    tok = os.environ.get("CF_API_TOKEN", "").strip()
    if not acc or not tok or _MODEL_CACHE["cf_dead"] or max_tokens > 8500:
        return None
    messages = []
    if system:
        messages.append({"role": "system", "content": system[:12000]})
    prompt_user = user + ("\n\nReturn ONLY valid JSON." if json_out else "")
    messages.append({"role": "user", "content": prompt_user})
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    payload = json.dumps({
        "messages": messages,
        "max_tokens": min(max_tokens, 4096),
        "temperature": temperature,
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            res = json.loads(r.read().decode("utf-8"))
        txt = ((res.get("result") or {}).get("response") or "").strip()
        if not txt:
            return None
        return parse_json(txt) if json_out else txt
    except urllib.error.HTTPError as e:
        if e.code in (401, 402, 403, 429):
            _MODEL_CACHE["cf_dead"] = True
        return None
    except Exception:
        return None


def _run_workers(user, system=None, max_tokens=16000, temperature=0.7, thinking=False, json_out=False):
    """Sırayla ücretsiz işçileri (NVIDIA -> OpenRouter -> Cloudflare) çalıştırır."""
    for name, fn in (
        ("NVIDIA", lambda: _worker_nvidia(user, system, max_tokens, temperature, thinking, json_out)),
        ("OpenRouter", lambda: _worker_openrouter(user, system, max_tokens, temperature, json_out)),
        ("Cloudflare", lambda: _worker_cloudflare(user, system, max_tokens, temperature, json_out)),
    ):
        try:
            out = fn()
            if out is not None:
                print(f"   [İşçi: {name}] görev tamamlandı (0 Gemini kotası harcandı)")
                return out
        except Exception as e:
            print(f"   [İşçi: {name} atlandı] {str(e)[:160]}")
            continue
    return None


def _generate_gemini_only(
    user,
    system=None,
    max_tokens=16384,
    temperature=0.7,
    retries=2,
    thinking=False,
    json_out=False,
    tier="pro",
):
    """Doğrudan Patron'u (Google Gemini) çalıştırır."""
    key = api_key()
    cands = text_models(key, tier=tier)
    last_err = None
    quota_hits = 0

    for model in cands:
        eff_tokens = max(max_tokens, 2048) if ("3.7" in model or "3.8" in model or "4-" in model) else max_tokens
        gen_cfg = {
            "temperature": temperature,
            "maxOutputTokens": eff_tokens,
        }
        if json_out:
            gen_cfg["responseMimeType"] = "application/json"
        if not thinking and "lite" in model:
            gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}

        payload = {
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": gen_cfg,
        }
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}

        try:
            req_timeout = 150 if (tier == "pro" and max_tokens >= 8000) else 25
            try:
                resp = _http_json(
                    "POST",
                    f"{API_BASE}/models/{model}:generateContent",
                    key,
                    payload=payload,
                    timeout=req_timeout,
                    retries=1,
                )
            except GeminiError as e_cfg:
                if "thinkingConfig" in gen_cfg and "HTTP 400" in str(e_cfg):
                    gen_cfg.pop("thinkingConfig", None)
                    resp = _http_json(
                        "POST",
                        f"{API_BASE}/models/{model}:generateContent",
                        key,
                        payload=payload,
                        timeout=req_timeout,
                        retries=1,
                    )
                else:
                    raise
            txt = extract_text(resp)
            print(f"   [Patron: Gemini {model}] görev tamamlandı")
            return parse_json(txt) if json_out else txt
        except GeminiError as e:
            msg = str(e)
            last_err = f"{model}: {msg[:260]}"
            if (
                "HTTP 404" in msg
                or "not found" in msg.lower()
                or "no longer available" in msg.lower()
                or "not supported" in msg.lower()
                or "timed out" in msg.lower()
            ):
                _MODEL_CACHE["dead"].add(model)
                continue
            if "HTTP 429" in msg or "RESOURCE_EXHAUSTED" in msg:
                quota_hits += 1
                if "billing" in msg.lower() or "limit: 0" in msg.lower():
                    _MODEL_CACHE["dead"].add(model)
                continue
            if "HTTP 503" in msg:
                continue
            if "HTTP 401" in msg or "HTTP 403" in msg or "API_KEY_INVALID" in msg:
                raise GeminiQuotaExhausted(last_err) from e
            continue
        except ValueError as e:
            last_err = f"{model}: JSON ayrıştırma hatası: {e}"
            continue

    if quota_hits and quota_hits >= len(cands):
        raise GeminiQuotaExhausted(f"Tüm Gemini modellerinde kota doldu: {last_err}")
    raise GeminiError(f"Gemini metin üretimi başarısız: {last_err}")


def generate(
    user,
    system=None,
    max_tokens=16384,
    temperature=0.7,
    retries=2,
    thinking=False,
    json_out=False,
    tier="pro",
    role="worker",
):
    """Ana orkestratör:
    - role='worker' (varsayılan): Önce ücretsiz işçileri (NVIDIA -> OpenRouter -> Cloudflare) çalıştırır;
      yalnızca işçilerin hepsi başarısızsa Patron (Gemini) devreye girer.
    - role='boss': İşçinin çözemediği kritik düzeltme veya son denetim için doğrudan Patron (Gemini) çalışır;
      eğer o an Gemini kotası doluysa yine işçilere devredip üretimi asla durdurmaz.
    """
    if role != "boss":
        worker_out = _run_workers(
            user=user,
            system=system,
            max_tokens=max_tokens,
            temperature=temperature,
            thinking=thinking,
            json_out=json_out,
        )
        if worker_out is not None:
            return worker_out

    if api_key(required=False):
        try:
            return _generate_gemini_only(
                user=user,
                system=system,
                max_tokens=max_tokens,
                temperature=temperature,
                retries=retries,
                thinking=thinking,
                json_out=json_out,
                tier=tier,
            )
        except GeminiError as e:
            if role == "boss":
                worker_out = _run_workers(
                    user=user,
                    system=system,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    thinking=thinking,
                    json_out=json_out,
                )
                if worker_out is not None:
                    return worker_out
            raise

    raise GeminiQuotaExhausted("Hiçbir işçi (NVIDIA/OpenRouter/Cloudflare) veya Patron (GEMINI_API_KEY) yanıt veremedi")


def verify_image(path, expectation, max_tokens=120, person=False):
    """Önce ücretsiz NVIDIA VLM işçisine sorar (0 Gemini kotası); yalnız NVIDIA VLM kararsız/kapalıysa
    Patron (Gemini Flash-Lite Vision) son kontrolü yapar."""
    if not os.path.exists(path):
        return None

    # 1) Önce ücretsiz NVIDIA VLM işçisi
    try:
        import nvidia_llm
        nv_verdict = nvidia_llm.verify_image(path, expectation, person=person)
        if nv_verdict is not None:
            return nv_verdict
    except Exception:
        pass

    # 2) Yalnız işçi yanıt veremediyse Patron (en yüksek kotalı Flash-Lite Vision)
    key = api_key(required=False)
    if not key:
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
            im.save(buf, format="JPEG", quality=82)
            raw = buf.getvalue()
        except Exception:
            pass

        b64 = base64.b64encode(raw).decode("ascii")
        if person:
            check_prompt = (
                f"Expected public figure / person: '{expectation}'. "
                "1) Does this image clearly show a real human photograph plausible for this named person (not a map, flag, building, document, logo, cartoon, or empty scene)? "
                "2) Is it free of large stock watermarks (Getty, Shutterstock, Alamy, iStock)? "
                "Reply ONLY with JSON: {\"match\": true} or {\"match\": false}."
            )
        else:
            check_prompt = (
                f"Expected real-world place, institution, building, or specific object: '{expectation}'. "
                "1) Does this photo genuinely and specifically depict that place, building, institution, or object (NOT an unrelated random stock photo, random smiling office workers, cartoon/clipart, pure text slide, or unrelated person selfie)? "
                "2) Is it free of visible stock watermarks (Shutterstock, Getty, Alamy, iStock)? "
                "Reply ONLY with JSON: {\"match\": true} or {\"match\": false}."
            )

        for model in text_models(key, tier="flash")[:2]:
            payload = {
                "contents": [{
                    "role": "user",
                    "parts": [
                        {"text": check_prompt},
                        {"inlineData": {"mimeType": "image/jpeg", "data": b64}},
                    ],
                }],
                "generationConfig": {
                    "temperature": 0.0,
                    "maxOutputTokens": 256,
                    "responseMimeType": "application/json",
                },
            }
            if "lite" in model:
                payload["generationConfig"]["thinkingConfig"] = {"thinkingBudget": 0}
            try:
                resp = _http_json(
                    "POST",
                    f"{API_BASE}/models/{model}:generateContent",
                    key,
                    payload=payload,
                    timeout=35,
                    retries=1,
                )
                data = parse_json(extract_text(resp))
                if isinstance(data, dict) and "match" in data:
                    return bool(data["match"])
            except GeminiError as e:
                if "HTTP 404" in str(e) or "HTTP 429" in str(e):
                    _MODEL_CACHE["dead"].add(model)
                continue
            except Exception:
                continue
        return None
    except Exception:
        return None


def _fit_aspect(raw_bytes, orientation, dest):
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        tw, th = (1920, 1080) if orientation == "landscape" else (1080, 1920)
        scale = max(tw / im.width, th / im.height)
        nw, nh = int(im.width * scale) + 1, int(im.height * scale) + 1
        im = im.resize((nw, nh), Image.LANCZOS)
        x0, y0 = (nw - tw) // 2, (nh - th) // 2
        im = im.crop((x0, y0, x0 + tw, y0 + th))
        ext = os.path.splitext(dest)[1].lower()
        if ext in (".jpg", ".jpeg"):
            im.save(dest, format="JPEG", quality=93)
        else:
            im.save(dest, format="PNG")
        return dest
    except Exception:
        with open(dest, "wb") as f:
            f.write(raw_bytes)
        return dest


def generate_image(prompt, orientation="landscape", dest=None, style=None):
    key = api_key(required=False)
    if not key or not dest or _MODEL_CACHE.get("image_dead"):
        return None

    aspect = "16:9" if orientation == "landscape" else "9:16"
    aspect_hint = "wide 16:9 horizontal widescreen composition" if orientation == "landscape" else "vertical 9:16 portrait composition"
    full_prompt = (f"{prompt}, {style}, {aspect_hint}" if style else f"{prompt}, {aspect_hint}")[:2200]
    billing_blocks = 0

    for model, method in image_models(key):
        try:
            if method == "predict":
                payload = {
                    "instances": [{"prompt": full_prompt}],
                    "parameters": {"sampleCount": 1, "aspectRatio": aspect},
                }
                resp = _http_json("POST", f"{API_BASE}/models/{model}:predict", key, payload=payload, timeout=120, retries=1)
                preds = resp.get("predictions") or []
                if preds and preds[0].get("bytesBase64Encoded"):
                    return _fit_aspect(base64.b64decode(preds[0]["bytesBase64Encoded"]), orientation, dest)
            else:
                for cfg in (
                    {"responseModalities": ["TEXT", "IMAGE"], "imageConfig": {"aspectRatio": aspect}},
                    {"responseModalities": ["TEXT", "IMAGE"]},
                ):
                    payload = {"contents": [{"parts": [{"text": full_prompt}]}], "generationConfig": cfg}
                    try:
                        resp = _http_json("POST", f"{API_BASE}/models/{model}:generateContent", key, payload=payload, timeout=120, retries=1)
                    except GeminiError as e:
                        if "imageConfig" in str(e) or "HTTP 400" in str(e):
                            continue
                        raise
                    cands = resp.get("candidates") or []
                    if not cands:
                        break
                    parts = (cands[0].get("content") or {}).get("parts") or []
                    b64 = next(
                        (p["inlineData"]["data"] for p in parts if isinstance(p.get("inlineData"), dict) and p["inlineData"].get("data")),
                        None,
                    )
                    if b64:
                        return _fit_aspect(base64.b64decode(b64), orientation, dest)
                    break
        except GeminiError as e:
            msg = str(e)
            if "HTTP 404" in msg or "no longer available" in msg.lower():
                _MODEL_CACHE["dead"].add(model)
            elif "HTTP 429" in msg and ("billing" in msg.lower() or "exceeded your current quota" in msg.lower()):
                _MODEL_CACHE["dead"].add(model)
                billing_blocks += 1
                if billing_blocks >= 2:
                    _MODEL_CACHE["image_dead"] = True
                    return None
            continue
        except Exception:
            continue
    return None


def fallback_alert(reason, repo_root=None):
    root = repo_root or HERE
    try:
        os.makedirs(os.path.join(root, "assets"), exist_ok=True)
        stamp = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        with open(os.path.join(root, "assets", "SISTEM_UYARI_GUNLUGU.txt"), "a", encoding="utf-8") as f:
            f.write(f"{stamp} | {reason}\n")
    except OSError:
        pass

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    cid_file = os.path.join(root, ".chat", "id")
    if not token or not os.path.exists(cid_file):
        return
    try:
        chat = open(cid_file, encoding="utf-8").read().strip()
        text = f"⚠️ DİKKAT: Otomasyon yapay zeka uyarısı: {str(reason)[:350]}"
        data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
        urllib.request.urlopen(
            urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data),
            timeout=30,
        ).read()
    except Exception:
        pass
