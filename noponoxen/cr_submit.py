"""noponoxen/cr_submit.py
Content Rewards'a klip linkini otomatik gönderir (Playwright).

Oturum: noponoxen/.cr_state.json içinde saklanır (workflow'da actions/cache ile
çalıştırmalar arası korunur), böylece CR_EMAIL/CR_PASSWORD'la her seferinde
yeniden login gerekmez. Dosya yoksa veya oturum süresi dolmuşsa CR_EMAIL/
CR_PASSWORD (GitHub Secret) ile tek seferlik login yapılır.

CR_EMAIL/CR_PASSWORD tanımlı değilse ve önbellekte geçerli oturum yoksa
ContentRewardsNotConfigured fırlatılır — çağıran taraf bunu "henüz kurulmadı"
olarak işler, hata saymaz.
"""
import os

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


def _login(page, timeout_ms):
    email = os.environ.get("CR_EMAIL", "").strip()
    password = os.environ.get("CR_PASSWORD", "").strip()
    if not email or not password:
        raise ContentRewardsNotConfigured("CR_EMAIL / CR_PASSWORD tanımlı değil ve kayıtlı oturum yok")

    page.goto(LOGIN_URL, timeout=timeout_ms, wait_until="domcontentloaded")
    if _is_logged_in(page):
        return

    email_input = None
    for sel in ("input[type=email]", "input[name=email]", "input[autocomplete=username]"):
        loc = page.locator(sel).first
        if loc.count() > 0:
            email_input = loc
            break
    if email_input is None:
        email_input = page.get_by_placeholder("mail", exact=False).first

    password_input = page.locator("input[type=password]").first

    email_input.wait_for(state="visible", timeout=timeout_ms)
    email_input.fill(email)
    password_input.wait_for(state="visible", timeout=timeout_ms)
    password_input.fill(password)

    submitted = False
    for name in ("Log in", "Sign in", "Login", "Continue"):
        try:
            btn = page.get_by_role("button", name=name).first
            if btn.is_visible(timeout=500):
                btn.click(timeout=3000)
                submitted = True
                break
        except Exception:
            continue
    if not submitted:
        password_input.press("Enter")

    page.wait_for_url("**/c/**", timeout=timeout_ms)
    if not _is_logged_in(page):
        raise ContentRewardsError(f"Login sonrası beklenmeyen sayfa: {page.url}")


def _click_first(page, names, timeout=1500):
    for name in names:
        try:
            btn = page.get_by_role("button", name=name).first
            if btn.is_visible(timeout=timeout):
                btn.click(timeout=3000)
                return True
        except Exception:
            continue
    return False


def start_email_login(timeout_ms=45000):
    """Google yerine e-posta ile giriş: CR_EMAIL'e 6 haneli kod gönderir.
    Bekleyen doğrulama durumu .cr_state.json'a kaydedilir; ardından
    complete_email_login(kod) ile tamamlanır."""
    from playwright.sync_api import sync_playwright

    email = os.environ.get("CR_EMAIL", "").strip()
    if not email:
        raise ContentRewardsNotConfigured("CR_EMAIL tanımlı değil")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context()
        page = ctx.new_page()
        page.goto(LOGIN_URL, timeout=timeout_ms, wait_until="domcontentloaded")

        _click_first(page, ("Continue with email", "Use email instead", "Email"))

        email_input = page.get_by_placeholder("Email").first
        email_input.wait_for(state="visible", timeout=timeout_ms)
        email_input.fill(email)

        if not _click_first(page, ("Send code", "Continue", "Send")):
            email_input.press("Enter")

        page.wait_for_timeout(2000)
        ctx.storage_state(path=STATE_PATH)
        browser.close()


def complete_email_login(code, timeout_ms=45000):
    """start_email_login'den sonra e-postaya gelen 6 haneli kodu girip girişi tamamlar."""
    from playwright.sync_api import sync_playwright

    if not os.path.exists(STATE_PATH):
        raise ContentRewardsError("Önce start_email_login çağrılmalı (bekleyen durum yok)")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(storage_state=STATE_PATH)
        page = ctx.new_page()
        page.goto(LOGIN_URL, timeout=timeout_ms, wait_until="domcontentloaded")

        if _is_logged_in(page):
            browser.close()
            return True

        code_input = None
        for sel in ("input[inputmode=numeric]", "input[type=tel]", "input[autocomplete='one-time-code']"):
            loc = page.locator(sel).first
            if loc.count() > 0:
                code_input = loc
                break
        if code_input is None:
            raise ContentRewardsError(f"Kod girişi bulunamadı, sayfa: {page.url}")

        code_input.wait_for(state="visible", timeout=timeout_ms)
        code_input.fill(code)
        _click_first(page, ("Verify", "Continue", "Submit", "Confirm"))

        page.wait_for_url("**/c/**", timeout=timeout_ms)
        ok = _is_logged_in(page)
        ctx.storage_state(path=STATE_PATH)
        browser.close()
        return ok


def submit_clip(kampanya_url, video_url, timeout_ms=45000):
    """kampanya_url sayfasında 'Submit clip' akışını tamamlar. Başarılıysa True döner."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise ContentRewardsError(f"playwright kurulu değil: {e}") from None

    have_state = os.path.exists(STATE_PATH)
    if not have_state and not (os.environ.get("CR_EMAIL") and os.environ.get("CR_PASSWORD")):
        raise ContentRewardsNotConfigured("CR_EMAIL / CR_PASSWORD tanımlı değil ve kayıtlı oturum yok")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(storage_state=STATE_PATH if have_state else None)
        page = ctx.new_page()

        page.goto(DISCOVER_URL, timeout=timeout_ms, wait_until="domcontentloaded")
        if not _is_logged_in(page):
            _login(page, timeout_ms)

        # Oturumu (yenilenmiş olabilir) her durumda kaydet, sonraki çalıştırma yeniden login yapmasın
        ctx.storage_state(path=STATE_PATH)

        page.goto(kampanya_url, timeout=timeout_ms, wait_until="domcontentloaded")
        _dismiss_popups(page)
        _join_if_needed(page)

        metin = page.inner_text("main").lower()
        if any(p in metin for p in DEAD_PATTERNS):
            raise ContentRewardsCampaignDead(f"Kampanya bitmiş/duraklatılmış görünüyor: {kampanya_url}")

        submit_btn = page.get_by_role("button", name="Submit clip").first
        submit_btn.wait_for(state="visible", timeout=timeout_ms)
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

        confirm_btn = page.get_by_role("button", name="Submit clip").last
        confirm_btn.click(timeout=timeout_ms)

        page.get_by_text("Clip submitted", exact=False).first.wait_for(
            state="visible", timeout=timeout_ms
        )
        ctx.storage_state(path=STATE_PATH)
        browser.close()
        return True


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 3:
        print("Kullanım: python cr_submit.py KAMPANYA_URL VIDEO_URL")
        raise SystemExit(1)
    ok = submit_clip(sys.argv[1], sys.argv[2])
    print("OK" if ok else "BAŞARISIZ")
