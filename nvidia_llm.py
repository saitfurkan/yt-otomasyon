"""Ücretsiz NVIDIA Nemotron 3 Ultra çağrısı (OpenAI uyumlu /chat/completions).
Ağır metin/senaryo işleri için Claude kotası yerine bunu kullan.

Kullanım:
    import nvidia_llm
    metin = nvidia_llm.generate(system="...", user="...", max_tokens=16000)

NVIDIA_API_KEY ortam değişkeninden okunur (asla koda yazma, asla commit etme).
"""
import base64
import datetime
import http.client
import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = os.environ.get("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
MODEL = os.environ.get("NVIDIA_MODEL", "nvidia/nemotron-3-ultra-550b-a55b")

HERE = os.path.dirname(os.path.abspath(__file__))

# Merkezi hız sınırlayıcı: aynı makinede çalışan TÜM otomasyonlar (run_pipeline.py,
# noponoxen/klip_uret.py, ...) bu dosyayı import ettiği an aynı kilide tabi olur; NVIDIA'nın
# ~40 istek/dk sınırına tek bir süreç değil hepsi birlikte takılmasın diye istekler arası
# minimum boşluk burada, tek noktada uygulanır. Ayrı GitHub Actions runner'ları arasında paylaşılan
# bir durum olmadığından (her workflow kendi izole makinesinde çalışır), gerçek merkezi sınır
# ayrıca workflow dosyalarında ortak bir concurrency group'u ile de sağlanır.
RATE_LOCK_PATH = os.environ.get("NVIDIA_RATE_LOCK", "/tmp/.nvidia_llm_rate.lock")
MIN_INTERVAL_S = float(os.environ.get("NVIDIA_MIN_INTERVAL_S", "1.6"))


class NvidiaLLMError(RuntimeError):
    pass


class NvidiaCreditExhausted(NvidiaLLMError):
    """Kalıcı yetki/kota hatası (402, 403) ya da art arda denemelere rağmen çözülmeyen 429.
    Bu, 'tekrar denersem düzelir' türünden geçici bir hata değildir; çağıran kod burada
    NVIDIA'yı tamamen devre dışı bırakıp mevcut (Claude/manuel) akışa düşmelidir."""
    pass


def _pace():
    """Bu süreçteki (ve mümkünse aynı makinedeki diğer süreçlerdeki) çağrılar arasında
    en az MIN_INTERVAL_S saniye bırakır. Kilit dosyası açılamazsa (ör. Windows, salt-okunur /tmp)
    sessizce atlanır; rate limit koruması yine de HTTP 429 yeniden deneme mantığıyla sürer."""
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
    """Aktif bir görsel (vision/VLM) modeli seçer: önce NVIDIA_VLM_MODEL ortam değişkeni, yoksa
    /v1/models listesinden adında vl/vision/neva/vila geçen, henüz 404 vermemiş ilk model.
    Bulunamazsa None döner (çağıran verify_image o zaman sessizce atlar, mevcut görsel akışını bozmaz).
    15 Aralık: önceden seçilen tek model /chat/completions'ta 404 verirse (adı /v1/models'ta
    listelenip o endpoint'te artık yayında olmayan modeller için olur) tüm çalıştırma boyunca sessizce
    hiçbir görsel doğrulanmıyordu; artık 404 veren model "denendi" sayılıp listedeki bir sonrakine geçilir."""
    if _VLM_MODEL_CACHE["id"] and _VLM_MODEL_CACHE["id"] not in _VLM_MODEL_CACHE["denendi"]:
        return _VLM_MODEL_CACHE["id"]
    forced = os.environ.get("NVIDIA_VLM_MODEL", "").strip()
    if forced and forced not in _VLM_MODEL_CACHE["denendi"]:
        _VLM_MODEL_CACHE["id"] = forced
        return forced
    key = os.environ.get("NVIDIA_API_KEY", "").strip()
    if not key:
        return None
    if _VLM_MODEL_CACHE["adaylar"] is None:
        adaylar = []
        try:
            req = urllib.request.Request(f"{BASE_URL}/models", headers={"Authorization": f"Bearer {key}"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read())
            adaylar = [m.get("id", "") for m in data.get("data", [])
                       if any(tok in m.get("id", "").lower() for tok in ("vl", "vision", "neva", "vila"))]
        except Exception as e:
            print("NVIDIA /v1/models okunamadı (VLM doğrulama bu çalıştırmada atlanacak):", e)
        _VLM_MODEL_CACHE["adaylar"] = adaylar
    for mid in _VLM_MODEL_CACHE["adaylar"]:
        if mid not in _VLM_MODEL_CACHE["denendi"]:
            _VLM_MODEL_CACHE["id"] = mid
            return mid
    return None


def _vlm_model_basarisiz(mid):
    """verify_image bir modelden 404 (model artık yok/yanlış endpoint) alınca çağırır: o model bir
    daha denenmez, bir sonraki adaya geçilir (çalıştırma ortasında sessiz tam iptal yerine)."""
    if mid:
        _VLM_MODEL_CACHE["denendi"].add(mid)
        if _VLM_MODEL_CACHE["id"] == mid:
            _VLM_MODEL_CACHE["id"] = None


def verify_image(path, expectation, max_tokens=12):
    """Fotoğrafın 'expectation' (kısa İngilizce/Türkçe açıklama, ör. arama sorgusu) ile görsel olarak
    uyuşup uyuşmadığını NVIDIA VLM'e sorar.
    Dönüş: True (uyuşuyor), False (uyuşmuyor, görsel REDDEDİLMELİ), None (VLM kullanılamadı/hata ->
    görsel reddedilmemeli, mevcut filtreleme akışı aynen sürsün). Asla exception fırlatmaz."""
    model = _pick_vlm_model()
    key = os.environ.get("NVIDIA_API_KEY", "").strip()
    if not model or not key:
        return None
    try:
        raw = open(path, "rb").read()
        try:
            import io
            from PIL import Image
            im = Image.open(io.BytesIO(raw)).convert("RGB")
            im.thumbnail((768, 768))
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=80)
            raw = buf.getvalue()
        except Exception:
            pass  # Pillow yoksa/bozuksa orijinal bayt gönderilir
        b64 = base64.b64encode(raw).decode()
        payload = json.dumps({
            "model": model,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": (
                        f"Does this photo genuinely and specifically show: {expectation}? "
                        "Answer with exactly one word: YES or NO."
                    )},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                ],
            }],
            "max_tokens": max_tokens,
            "temperature": 0.0,
        }).encode("utf-8")
        _pace()
        req = urllib.request.Request(
            f"{BASE_URL}/chat/completions", data=payload,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=60) as r:
            res = json.loads(r.read())
        text = (res["choices"][0]["message"]["content"] or "").strip().upper()
        if text.startswith("Y"):
            return True
        if text.startswith("N"):
            return False
        return None
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", "replace")[:300]
        except Exception:
            pass
        print(f"NVIDIA VLM doğrulaması atlandı (model: {model}, HTTP {e.code}): {body}")
        if e.code == 404:                     # model artık o endpoint'te yok: bir daha denenmesin, bir sonrakine geç
            _vlm_model_basarisiz(model)
        return None
    except Exception as e:
        print(f"NVIDIA VLM doğrulaması atlandı (fail-open, görsel elenmedi, model: {model}):", str(e)[:150])
        return None


def fallback_alert(reason, repo_root=None):
    """NVIDIA kalıcı olarak kullanılamaz hale geldiğinde (kredi/kota bitti) çağrılır:
    assets/NVIDIA_KREDI_BITTI.txt dosyasına tarih/saat + ayrıntı ekler ve kayıtlı Telegram
    sohbetine uyarı gönderir. Çağıran scriptin akışını etkilememesi için her adım kendi
    içinde hataları yutar (yazma/gönderme başarısız olsa bile exception fırlatmaz)."""
    root = repo_root or HERE
    try:
        os.makedirs(os.path.join(root, "assets"), exist_ok=True)
        stamp = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        with open(os.path.join(root, "assets", "NVIDIA_KREDI_BITTI.txt"), "a", encoding="utf-8") as f:
            f.write(f"{stamp} | {reason}\n")
    except OSError as e:
        print("NVIDIA_KREDI_BITTI.txt yazılamadı:", e)

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    cid_file = os.path.join(root, ".chat", "id")
    if not token or not os.path.exists(cid_file):
        return
    try:
        chat = open(cid_file, encoding="utf-8").read().strip()
        text = "⚠️ DİKKAT: NVIDIA API kredisi/limiti tükendi! Otomasyon yedek olarak Claude kullanımına geçti."
        data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
        urllib.request.urlopen(
            urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data),
            timeout=30,
        ).read()
    except Exception as e:
        print("Telegram uyarısı gönderilemedi:", e)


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
            if e.code in (402, 403):
                # Kalıcı: kredi/yetki sorunu, yeniden denemenin anlamı yok.
                raise NvidiaCreditExhausted(f"NVIDIA API HTTP {e.code} (kredi/yetki): {body[:500]}") from None
            last_err = NvidiaLLMError(f"NVIDIA API HTTP {e.code}: {body[:500]}")
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(5 * (attempt + 1))
                continue
            if e.code == 429:
                # Yeniden denemelere rağmen çözülmeyen 429: kalıcı kota sorunu sayılır.
                raise NvidiaCreditExhausted(f"NVIDIA API 429, {retries} denemede de çözülmedi: {body[:500]}") from None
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
