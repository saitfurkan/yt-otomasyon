"""Instagram Reels yükleyici (Meta Business System User EAA... veya IGA... token ile).
Facebook Sayfası gerektirmez.
Ortam değişkenleri:
  IG_ACCESS_TOKEN  (zorunlu)
  IG_USER_ID       (opsiyonel: boşsa otomatik bulunur)
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

FB_GRAPH = "https://graph.facebook.com/v22.0"
IG_GRAPH = "https://graph.instagram.com/v22.0"


class InstagramError(RuntimeError):
    pass


def _base(token):
    return IG_GRAPH if token.startswith("IG") else FB_GRAPH


def _req(url, data=None, headers=None, method=None, timeout=90):
    if isinstance(data, dict):
        body = urllib.parse.urlencode(data).encode("utf-8")
    else:
        body = data
    req = urllib.request.Request(
        url,
        data=body,
        headers=headers or {},
        method=method or ("POST" if body is not None else "GET"),
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", "ignore")
        raise InstagramError(f"Instagram HTTP {e.code}: {err[:500]}") from None


def get_account(token=None):
    token = (token or os.environ.get("IG_ACCESS_TOKEN", "")).strip()
    if not token:
        raise InstagramError("IG_ACCESS_TOKEN tanımlı değil")

    uid = os.environ.get("IG_USER_ID", "").strip()
    base = _base(token)
    if uid:
        return uid, os.environ.get("IG_USERNAME", uid)

    if base == IG_GRAPH:
        me = _req(f"{base}/me?{urllib.parse.urlencode({'fields': 'user_id,id,username', 'access_token': token})}")
        uid = str(me.get("user_id") or me.get("id") or "").strip()
        if uid:
            return uid, me.get("username") or uid

    # Unified Login / System User (Facebook sayfası olmadan atanmış IG hesabı)
    try:
        res = _req(f"{FB_GRAPH}/me/assigned_instagram_accounts?{urllib.parse.urlencode({'fields': 'id,username', 'access_token': token})}")
        items = res.get("data") or []
        if items:
            return str(items[0]["id"]), items[0].get("username") or str(items[0]["id"])
    except InstagramError:
        pass

    # Yedek: Bağlı sayfa varsa oradan kontrol et
    try:
        res = _req(f"{FB_GRAPH}/me/accounts?{urllib.parse.urlencode({'fields': 'instagram_business_account{id,username}', 'access_token': token})}")
        for page in res.get("data") or []:
            ig = page.get("instagram_business_account")
            if ig and ig.get("id"):
                return str(ig["id"]), ig.get("username") or str(ig["id"])
    except InstagramError:
        pass

    raise InstagramError("Token içinde atanmış Instagram hesabı bulunamadı (Varlıkları Ata > Instagram hesapları'nı kontrol et)")


def upload_reel(local_path=None, video_url=None, caption="", share_to_feed=True):
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        raise InstagramError("IG_ACCESS_TOKEN tanımlı değil")

    uid, _ = get_account(token)
    base = _base(token)

    use_resumable = bool(local_path and os.path.exists(local_path) and base == FB_GRAPH)

    payload = {
        "media_type": "REELS",
        "caption": (caption or "")[:2200],
        "share_to_feed": "true" if share_to_feed else "false",
        "access_token": token,
    }
    if use_resumable:
        payload["upload_type"] = "resumable"
    elif video_url:
        payload["video_url"] = video_url
    else:
        raise InstagramError("Ne yerel dosya ne de video_url verilebildi")

    # 1. Container oluştur
    created = _req(f"{base}/{uid}/media", data=payload, timeout=90)
    creation_id = created.get("id")
    if not creation_id:
        raise InstagramError(f"Container oluşturulamadı: {created}")

    # 2. Yerel dosyayı doğrudan Meta'ya yükle (resumable)
    if use_resumable:
        upload_uri = created.get("uri")
        if not upload_uri:
            raise InstagramError(f"Upload URI alınamadı: {created}")
        with open(local_path, "rb") as f:
            raw = f.read()
        _req(
            upload_uri,
            data=raw,
            headers={
                "Authorization": f"OAuth {token}",
                "offset": "0",
                "file_size": str(len(raw)),
                "Content-Type": "video/mp4",
            },
            timeout=300,
        )

    # 3. Video işlenene kadar bekle
    for _ in range(60):
        st = _req(
            f"{base}/{creation_id}?{urllib.parse.urlencode({'fields': 'status_code,status', 'access_token': token})}"
        )
        code = st.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise InstagramError(f"Instagram işleme hatası: {st}")
        time.sleep(5)
    else:
        raise InstagramError("Instagram video işleme zaman aşımına uğradı (5 dk)")

    # 4. Yayınla
    pub = _req(
        f"{base}/{uid}/media_publish",
        data={"creation_id": creation_id, "access_token": token},
        timeout=60,
    )
    media_id = pub.get("id")
    if not media_id:
        raise InstagramError(f"Yayınlanamadı: {pub}")

    # 5. Canlı linki al
    info = _req(
        f"{base}/{media_id}?{urllib.parse.urlencode({'fields': 'permalink,shortcode', 'access_token': token})}"
    )
    permalink = info.get("permalink")
    if not permalink and info.get("shortcode"):
        permalink = f"https://www.instagram.com/reel/{info['shortcode']}/"
    return permalink or f"https://www.instagram.com/reel/{media_id}/"
