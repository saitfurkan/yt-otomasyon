"""noponoxen/cr_submit.py
Content Rewards'a klip linkini otomatik gönderir (Playwright, kayıtlı oturumla).
Tarayıcı girişi gerektirmez: CR_STORAGE_STATE ortam değişkeninde (GitHub Secret)
saklanan Playwright storage_state JSON'u kullanılır. Bu değişken boşsa submit_clip
sessizce atlar (ContentRewardsNotConfigured) — çağıran taraf bunu "henüz kurulmadı"
olarak işler, hata saymaz.
"""
import json
import os
import tempfile
import time

STORAGE_STATE_ENV = "CR_STORAGE_STATE"


class ContentRewardsError(RuntimeError):
    pass


class ContentRewardsNotConfigured(ContentRewardsError):
    pass


def _dismiss_popups(page):
    for text in ("Not now", "Skip for now", "Maybe later"):
        try:
            btn = page.get_by_text(text, exact=False).first
            if btn.is_visible(timeout=1000):
                btn.click(timeout=1000)
                page.wait_for_timeout(300)
        except Exception:
            pass


def submit_clip(kampanya_url, video_url, timeout_ms=45000):
    """kampanya_url sayfasında 'Submit clip' akışını tamamlar.
    Başarılıysa True döner; CR_STORAGE_STATE yoksa ContentRewardsNotConfigured fırlatır.
    """
    raw_state = os.environ.get(STORAGE_STATE_ENV, "").strip()
    if not raw_state:
        raise ContentRewardsNotConfigured("CR_STORAGE_STATE tanımlı değil (henüz oturum kaydedilmedi)")

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise ContentRewardsError(f"playwright kurulu değil: {e}") from None

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        f.write(raw_state)
        state_path = f.name

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(storage_state=state_path)
            page = ctx.new_page()
            page.goto(kampanya_url, timeout=timeout_ms, wait_until="domcontentloaded")
            _dismiss_popups(page)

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
            browser.close()
            return True
    finally:
        try:
            os.unlink(state_path)
        except OSError:
            pass


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 3:
        print("Kullanım: python cr_submit.py KAMPANYA_URL VIDEO_URL")
        raise SystemExit(1)
    ok = submit_clip(sys.argv[1], sys.argv[2])
    print("OK" if ok else "BAŞARISIZ")
