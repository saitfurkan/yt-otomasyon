"""noponoxen/cr_submit.py
Content Rewards'a klip linkini otomatik gönderir (Playwright).

Content Rewards'ta ayrı şifre yok (hesap Google ile açılmış); giriş e-postaya
gelen 6 haneli tek kullanımlık kodla yapılıyor. Google şifresini otomasyona
vermemek için bu kod, Gmail IMAP üzerinden (GMAIL_APP_PASSWORD — Google hesap
şifresi DEĞİL, sadece posta erişimi için üretilen, istenildiğinde iptal
edilebilen ayrı bir "Uygulama Şifresi") otomatik okunuyor. Tüm akış (kod
gönder → e-postadan oku → gir) tek bir Playwright oturumunda, insansız
tamamlanır.

Oturum noponoxen/.cr_state.json'da saklanır (workflow'da actions/cache ile
çalıştırmalar arası korunur), böylece her seferinde yeniden login/kod
gerekmez — sadece oturum süresi dolunca.

CR_EMAIL / GMAIL_APP_PASSWORD tanımlı değilse ve önbellekte geçerli oturum
yoksa ContentRewardsNotConfigured fırlatılır — çağıran taraf bunu "henüz
kurulmadı" olarak işler, hata saymaz.
"""
import email as email_lib
import imaplib
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.environ.get("CR_STATE_PATH", os.path.join(HERE, ".cr_state.json"))
LOGIN_URL = "https://contentrewards.com/login"
DISCOVER_URL = "https://contentrewards.com/c/discover"


class ContentRewardsError(RuntimeError):
    pass


class ContentRewardsNotConfigured(ContentRewardsError):
    pass


class ContentRewardsCampaignDead(ContentRewardsError):
    """Kampanya bütçesi bitmiş, duraklatılmış veya sona ermiş."""


class ContentRewardsWindowMissed(ContentRewardsError):
    """Video, kampanyanın 'paylaşımdan sonra N dakika içinde gönder' penceresini kaçırdı; kalıcı red."""


DEAD_PATTERNS = (
    "out of budget",
    "campaign ended",
    "campaign has ended",
    "no longer accepting",
    "this campaign is paused",
)


def _join_if_needed(page):
    for name in ("Join campaign", "Join Campaign", "Apply", "Apply to campaign"):
        try:
            btn = page.get_by_role("button", name=name).first
            if btn.is_visible(timeout=1500):
                btn.click(timeout=3000)
                page.wait_for_timeout(1500)
                return True
        except Exception:
            continue
    return False


def _dismiss_popups(page):
    for text in ("Not now", "Skip for now", "Maybe later"):
        try:
            btn = page.get_by_text(text, exact=False).first
            if btn.is_visible(timeout=1000):
                btn.click(timeout=1000)
                page.wait_for_timeout(300)
        except Exception:
            pass


def _is_logged_in(page):
    return "/c/" in page.url and "/login" not in page.url


def _settle(page, timeout_ms=8000):
    """SPA, oturum yoksa domcontentloaded'dan SONRA JS ile /login'e yönlendiriyor.
    _is_logged_in() çağrılmadan önce bu client-side yönlendirmenin oturması için bekle."""
    try:
        page.wait_for_load_state("networkidle", timeout=timeout_ms)
    except Exception:
        pass
    # networkidle her zaman tetiklenmeyebilir; yine de kısa bir ek bekleme ile
    # olası geç bir client-side redirect'in url'e yansımasına şans ver.
    try:
        page.wait_for_timeout(500)
    except Exception:
        pass


def _click_first(page, names, timeout=1500, exact=True):
    for name in names:
        try:
            btn = page.get_by_role("button", name=name, exact=exact).first
            if btn.is_visible(timeout=timeout):
                btn.click(timeout=3000)
                return True
        except Exception:
            continue
    return False


def _fetch_otp_from_gmail(since_ts, timeout_s=90, poll_interval=4):
    """Gmail IMAP'tan (GMAIL_APP_PASSWORD ile) since_ts'den sonra gelen,
    6 haneli doğrulama kodu içeren en yeni e-postayı bulur."""
    user = os.environ.get("CR_EMAIL", "").strip()
    app_pw = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not user or not app_pw:
        return None

    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            M = imaplib.IMAP4_SSL("imap.gmail.com")
            try:
                M.login(user, app_pw)
                M.select("INBOX")
                typ, data = M.search(None, "(UNSEEN)")
                ids = data[0].split() if data and data[0] else []
                for num in reversed(ids[-15:]):
                    typ, msg_data = M.fetch(num, "(RFC822)")
                    if not msg_data or not msg_data[0]:
                        continue
                    raw = msg_data[0][1]
                    msg = email_lib.message_from_bytes(raw)
                    subj = msg.get("Subject", "") or ""
                    body = ""
                    if msg.is_multipart():
                        for part in msg.walk():
                            if part.get_content_type() == "text/plain":
                                try:
                                    body += part.get_payload(decode=True).decode(errors="ignore")
                                except Exception:
                                    pass
                    else:
                        try:
                            body = (msg.get_payload(decode=True) or b"").decode(errors="ignore")
                        except Exception:
                            body = str(msg.get_payload())
                    text = f"{subj}\n{body}"
                    low = text.lower()
                    if "contentrewards" in low or "content rewards" in low or "verification code" in low or "your code" in low:
                        m = re.search(r"\b(\d{6})\b", text)
                        if m:
                            M.logout()
                            return m.group(1)
            finally:
                try:
                    M.logout()
                except Exception:
                    pass
        except Exception as e:
            print("imap hata:", e)
        time.sleep(poll_interval)
    return None


def _login(page, timeout_ms):
    """Google yerine e-posta + 6 haneli koda otomatik giriş yapar (GMAIL_APP_PASSWORD, IMAP)."""
    email = os.environ.get("CR_EMAIL", "").strip()
    if not email or not os.environ.get("GMAIL_APP_PASSWORD", "").strip():
        raise ContentRewardsNotConfigured("CR_EMAIL / GMAIL_APP_PASSWORD tanımlı değil ve kayıtlı oturum yok")

    page.goto(LOGIN_URL, timeout=timeout_ms, wait_until="domcontentloaded")
    _settle(page)
    print(f"[cr_login] login sayfasına gidildi: {page.url}")
    if _is_logged_in(page):
        print("[cr_login] zaten giriş yapılmış, çıkılıyor")
        return

    # NOT: "Continue" gibi genel adlarla substring eşleşme "Continue with Google"
    # butonunu da yakalayıp yanlışlıkla Google OAuth'a sürükleyebiliyordu.
    # _click_first artık exact=True kullanıyor; Google butonuna asla tıklanmamalı.
    _click_first(page, ("Continue with email", "Use email instead", "Email"), exact=False)

    email_input = page.get_by_placeholder("Email").first
    email_input.wait_for(state="visible", timeout=timeout_ms)
    email_input.fill(email)
    print(f"[cr_login] e-posta dolduruldu: {email}")

    gonderim_zamani = time.time()
    tiklandi = _click_first(page, ("Send code", "Send Code", "Continue", "Send"))
    if not tiklandi:
        email_input.press("Enter")
    print(f"[cr_login] send-code tıklandı={tiklandi}, url şimdi={page.url}")

    if "google" in page.url.lower() or "accounts.google.com" in page.url.lower():
        raise ContentRewardsError(f"Yanlışlıkla Google OAuth'a yönlendirildi: {page.url}")

    code = _fetch_otp_from_gmail(gonderim_zamani, timeout_s=90)
    print(f"[cr_login] IMAP'tan kod bulundu mu={bool(code)}")
    if not code:
        raise ContentRewardsError("E-postadan doğrulama kodu okunamadı (IMAP/GMAIL_APP_PASSWORD kontrol et)")

    code_input = None
    for sel in ("input[inputmode=numeric]", "input[type=tel]", "input[autocomplete='one-time-code']"):
        loc = page.locator(sel).first
        if loc.count() > 0:
            code_input = loc
            break
    if code_input is None:
        raise ContentRewardsError(f"Kod girişi alanı bulunamadı, sayfa: {page.url}")

    code_input.wait_for(state="visible", timeout=timeout_ms)
    code_input.fill(code)
    tiklandi2 = _click_first(page, ("Verify", "Continue", "Submit", "Confirm"))
    print(f"[cr_login] kod dolduruldu, verify tıklandı={tiklandi2}, url={page.url}")

    try:
        page.wait_for_url("**/c/**", timeout=timeout_ms)
    except Exception:
        try:
            page.screenshot(path=os.path.join(HERE, "cr_debug_login.png"))
        except Exception:
            pass
        print(f"[cr_login] HATA: kod sonrası url hala={page.url}")
        raise ContentRewardsError(
            f"Kod girildikten sonra giriş tamamlanmadı (yanlış/eski kod olabilir). "
            f"url={page.url} kod={code}"
        )
    print(f"[cr_login] başarılı, final url={page.url}")
    if not _is_logged_in(page):
        raise ContentRewardsError(f"Login sonrası beklenmeyen sayfa: {page.url}")


def submit_clip(kampanya_url, video_url, timeout_ms=45000):
    """kampanya_url sayfasında 'Submit clip' akışını tamamlar. Başarılıysa True döner."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise ContentRewardsError(f"playwright kurulu değil: {e}") from None

    have_state = os.path.exists(STATE_PATH)
    if not have_state and not (os.environ.get("CR_EMAIL") and os.environ.get("GMAIL_APP_PASSWORD")):
        raise ContentRewardsNotConfigured("CR_EMAIL / GMAIL_APP_PASSWORD tanımlı değil ve kayıtlı oturum yok")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(storage_state=STATE_PATH if have_state else None)
        page = ctx.new_page()

        page.goto(DISCOVER_URL, timeout=timeout_ms, wait_until="domcontentloaded")
        _settle(page)
        print(f"[cr_submit] discover sonrası url={page.url}, girişli={_is_logged_in(page)}")
        if not _is_logged_in(page):
            _login(page, timeout_ms)

        # Oturumu (yenilenmiş olabilir) her durumda kaydet, sonraki çalıştırma yeniden login yapmasın
        ctx.storage_state(path=STATE_PATH)

        page.goto(kampanya_url, timeout=timeout_ms, wait_until="domcontentloaded")
        _settle(page)
        print(f"[cr_submit] kampanya sayfası sonrası url={page.url}, girişli={_is_logged_in(page)}")
        if not _is_logged_in(page):
            # Oturum süresi dolmuş: yeniden login olup kampanya sayfasına geri dön.
            _login(page, timeout_ms)
            ctx.storage_state(path=STATE_PATH)
            page.goto(kampanya_url, timeout=timeout_ms, wait_until="domcontentloaded")
            _settle(page)
            print(f"[cr_submit] yeniden-login sonrası url={page.url}, girişli={_is_logged_in(page)}")
        _dismiss_popups(page)
        _join_if_needed(page)
        _settle(page, timeout_ms=4000)

        # Önbellekteki çerez geçerliymiş GİBİ görünüp (url-bazlı kontrolü kandırıp)
        # sonradan (popup/join tıklamaları sırasında) gerçekte geçersiz çıkabiliyor.
        # Submit butonunu aramadan hemen önce son bir kez daha kontrol et.
        if not _is_logged_in(page):
            print(f"[cr_submit] son kontrolde oturum düşmüş, yeniden giriş deneniyor: {page.url}")
            _login(page, timeout_ms)
            ctx.storage_state(path=STATE_PATH)
            page.goto(kampanya_url, timeout=timeout_ms, wait_until="domcontentloaded")
            _settle(page)
            _dismiss_popups(page)
            _join_if_needed(page)
            print(f"[cr_submit] son yeniden-giriş sonrası url={page.url}, girişli={_is_logged_in(page)}")

        metin = page.inner_text("main").lower()
        if any(p in metin for p in DEAD_PATTERNS):
            raise ContentRewardsCampaignDead(f"Kampanya bitmiş/duraklatılmış görünüyor: {kampanya_url}")

        submit_btn = page.get_by_role("button", name="Submit clip").first
        try:
            submit_btn.wait_for(state="visible", timeout=timeout_ms)
        except Exception:
            debug_png = os.path.join(HERE, "cr_debug.png")
            try:
                page.screenshot(path=debug_png)
            except Exception:
                debug_png = None
            raise ContentRewardsError(
                f"'Submit clip' butonu bulunamadı. url={page.url} title={page.title()!r} "
                f"ilk200={metin[:200]!r} screenshot={'kaydedildi: ' + debug_png if debug_png else 'alınamadı'}"
            )
        submit_btn.click()
        page.wait_for_timeout(500)
        _dismiss_popups(page)

        link_input = page.get_by_placeholder("Paste a link").first
        link_input.wait_for(state="visible", timeout=timeout_ms)
        link_input.fill(video_url)
        link_input.press("Enter")
        page.wait_for_timeout(500)

        try:
            checkbox = page.get_by_text("I've read the requirements", exact=False).first
            checkbox.click(timeout=3000)
        except Exception:
            pass

        on_metin = ""
        try:
            on_metin = page.inner_text("body").lower()
        except Exception:
            pass
        if "past that window" in on_metin or ("submitted within" in on_metin and "minutes" in on_metin):
            raise ContentRewardsWindowMissed(
                "Video, kampanyanın 'paylaşımdan sonra N dakika içinde gönder' penceresini kaçırmış "
                "(ör. 30 dakika kuralı); bu klip bu kampanyaya artık gönderilemez."
            )

        confirm_btn = page.get_by_role("button", name="Submit clip").last
        confirm_btn.click(timeout=timeout_ms)
        print(f"[cr_submit] onay tıklandı, url={page.url}")

        try:
            page.get_by_text("Clip submitted", exact=False).first.wait_for(
                state="visible", timeout=timeout_ms
            )
        except Exception:
            debug_png2 = os.path.join(HERE, "cr_debug_confirm.png")
            try:
                page.screenshot(path=debug_png2)
            except Exception:
                debug_png2 = None
            try:
                son_metin = page.inner_text("main")[:400]
            except Exception:
                son_metin = "?"
            raise ContentRewardsError(
                f"Onay sonrası 'Clip submitted' görünmedi. url={page.url} "
                f"metin={son_metin!r} screenshot={'kaydedildi: ' + debug_png2 if debug_png2 else 'alınamadı'}"
            )
        ctx.storage_state(path=STATE_PATH)
        browser.close()
        return True


if __name__ == "__main__":
    import sys

    if len(sys.argv) == 1:
        # Bağlantı/giriş testi: sadece login akışını dener.
        from playwright.sync_api import sync_playwright

        have_state = os.path.exists(STATE_PATH)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(storage_state=STATE_PATH if have_state else None)
            page = ctx.new_page()
            page.goto(DISCOVER_URL, timeout=45000, wait_until="domcontentloaded")
            if not _is_logged_in(page):
                _login(page, 45000)
            ctx.storage_state(path=STATE_PATH)
            print("GİRİŞ OK" if _is_logged_in(page) else "GİRİŞ BAŞARISIZ")
            browser.close()
        raise SystemExit(0)

    if len(sys.argv) != 3:
        print("Kullanım: python cr_submit.py [KAMPANYA_URL VIDEO_URL]")
        raise SystemExit(1)
    ok = submit_clip(sys.argv[1], sys.argv[2])
    print("OK" if ok else "BAŞARISIZ")
