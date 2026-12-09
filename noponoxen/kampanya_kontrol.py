"""noponoxen/kampanya_kontrol.py
Content Rewards'taki her kampanyayı (kampanyalar.json) kontrol eder:
- Henüz katılınmamışsa "Join campaign" butonuna basar.
- Bütçesi bitmiş / duraklatılmış / sona ermiş kampanyaları "aktif": false yapar
  (klip_uret.py bunu atlar, gereksiz klip/upload durur).
- Bütçe eklenip devam ederse otomatik "aktif": true yapar.
- Kalan bütçeyi "kalan_butce" alanına yazar.
2 günde bir workflow'dan çalıştırılır.
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import cr_submit

KAMP_PATH = os.path.join(HERE, "kampanyalar.json")


def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _kalan_butce(metin):
    for pat in (r"\$([\d,]+(?:\.\d+)?)\s*remaining", r"\$([\d,]+(?:\.\d+)?)\s*still up for grabs"):
        m = re.search(pat, metin)
        if m:
            return float(m.group(1).replace(",", ""))
    return None


def check_all():
    kampanyalar = load_json(KAMP_PATH, {})
    if not kampanyalar:
        print("kampanyalar.json boş.")
        return False

    from playwright.sync_api import sync_playwright

    degisti = False
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        have_state = os.path.exists(cr_submit.STATE_PATH)
        ctx = browser.new_context(storage_state=cr_submit.STATE_PATH if have_state else None)
        page = ctx.new_page()

        page.goto(cr_submit.DISCOVER_URL, timeout=45000, wait_until="domcontentloaded")
        if not cr_submit._is_logged_in(page):
            cr_submit._login(page, 45000)
        ctx.storage_state(path=cr_submit.STATE_PATH)

        for cid, kamp in kampanyalar.items():
            url = kamp.get("url")
            if not url:
                continue
            try:
                page.goto(url, timeout=45000, wait_until="domcontentloaded")
                cr_submit._dismiss_popups(page)
                if cr_submit._join_if_needed(page):
                    print(f"[{cid}] kampanyaya katılındı")

                metin = page.inner_text("main").lower()
                olu = any(p_ in metin for p_ in cr_submit.DEAD_PATTERNS)
                kalan = _kalan_butce(metin)

                olmasi_gereken_aktif = not olu and (kalan is None or kalan > 0)
                onceki = kamp.get("aktif", True)
                if onceki != olmasi_gereken_aktif:
                    kamp["aktif"] = olmasi_gereken_aktif
                    degisti = True
                    print(f"[{cid}] durum değişti: {'aktif' if olmasi_gereken_aktif else 'PASİF (bütçe/kampanya bitti)'}")

                kamp["son_kontrol"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                if kalan is not None and kamp.get("kalan_butce") != kalan:
                    kamp["kalan_butce"] = kalan
                    degisti = True
            except Exception as e:
                print(f"[{cid}] kontrol hatası: {e}")

        browser.close()

    save_json(KAMP_PATH, kampanyalar)
    return degisti


if __name__ == "__main__":
    changed = check_all()
    print("DEĞİŞTİ" if changed else "değişiklik yok")
