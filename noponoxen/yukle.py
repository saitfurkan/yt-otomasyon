"""noponoxen: kuyruktaki klipleri kampanya kurallarına göre YouTube Shorts + Instagram Reels'e yükler.
kuyruk.json yoksa veya boşsa sadece YouTube + Instagram API bağlantı testini yapar ve çıkar.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import kanal
kanal.LANG = "en"
import youtube_upload as yu
import ig_yukle
import cr_submit


def tg(text):
    tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    cf = os.path.join(ROOT, ".chat", "id")
    if not tok or not os.path.exists(cf):
        return
    d = urllib.parse.urlencode({
        "chat_id": open(cf).read().strip(),
        "text": text,
        "disable_web_page_preview": "true",
    }).encode()
    try:
        urllib.request.urlopen(
            urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=d),
            timeout=30,
        ).read()
    except Exception as e:
        print("telegram:", e)


def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_sonuc(sp, sonuc):
    with open(sp, "w", encoding="utf-8") as f:
        json.dump(sonuc, f, indent=2, ensure_ascii=False)


def verify_youtube_channel():
    os.environ["YT_REFRESH_TOKEN"] = os.environ.get("YT_REFRESH_TOKEN_NOPONOXEN", "").strip()
    if not os.environ["YT_REFRESH_TOKEN"]:
        raise RuntimeError("YT_REFRESH_TOKEN_NOPONOXEN eksik")
    t = yu.access_token()
    ch = json.load(urllib.request.urlopen(urllib.request.Request(
        "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
        headers={"Authorization": "Bearer " + t},
    ), timeout=40))
    ad = ch["items"][0]["snippet"]["title"]
    temiz = ad.strip().lower().replace(" ", "")
    if not temiz.startswith(("nopenoxen", "noponoxen", "nopenoxen")):
        tg(f"[noponoxen] DUR: izinli kanal '{ad}', noponoxen değil.")
        raise RuntimeError(f"Yanlış kanal: {ad}")
    return ad


def check_connections():
    durum = []
    try:
        yt_ad = verify_youtube_channel()
        durum.append(f"YouTube OK ({yt_ad})")
    except Exception as e:
        durum.append(f"YouTube HATA ({e})")
    try:
        uid, uname = ig_yukle.get_account()
        durum.append(f"Instagram OK (@{uname}, id={uid})")
    except Exception as e:
        durum.append(f"Instagram HATA ({e})")
    ozet = "[noponoxen test] " + " | ".join(durum)
    print(ozet)
    tg(ozet)


def main():
    kp = os.path.join(HERE, "kuyruk.json")
    kuyruk = load_json(kp, [])
    if not kuyruk:
        check_connections()
        return

    kampanyalar = load_json(os.path.join(HERE, "kampanyalar.json"), {})
    sp = os.path.join(HERE, "sonuc.json")
    sonuc = load_json(sp, [])
    by_file = {s["dosya"]: s for s in sonuc if "dosya" in s}
    yt_checked = False

    for k in kuyruk:
        dosya = k["dosya"]
        kayit = by_file.get(dosya, {**k, "bildirildi": False})

        cid = k.get("kampanya_id")
        kamp = kampanyalar.get(cid, {}) if cid else {}
        platformlar = k.get("platformlar") or kamp.get("platformlar") or ["youtube", "instagram"]
        zorunlu = list(dict.fromkeys((kamp.get("zorunlu") or []) + (k.get("zorunlu") or [])))
        kampanya_adi = k.get("kampanya") or kamp.get("ad") or cid or ""
        kampanya_url = k.get("kampanya_url") or kamp.get("url") or ""

        metin = (k.get("baslik", "") + "\n" + k.get("aciklama", "")).strip()
        eksik = [z for z in zorunlu if z.lower() not in metin.lower()]
        if eksik:
            kayit["hata"] = "eksik zorunlu metin: " + ", ".join(eksik)
            by_file[dosya] = kayit
            continue

        kayit.pop("hata", None)
        kayit["kampanya"] = kampanya_adi
        if kampanya_url:
            kayit["kampanya_url"] = kampanya_url

        yeni_linkler = []
        local_path = os.path.join(ROOT, dosya)

        if "youtube" in platformlar and not kayit.get("youtube_url") and not kayit.get("url"):
            try:
                if not yt_checked:
                    verify_youtube_channel()
                    yt_checked = True
                vid = yu.upload(
                    local_path,
                    k["baslik"],
                    k["aciklama"],
                    k.get("etiketler", []),
                    None,
                    shorts=True,
                    category="24",
                )
                yt_url = f"https://www.youtube.com/shorts/{vid}"
                kayit["youtube_url"] = yt_url
                kayit["url"] = yt_url
                yeni_linkler.append(f"YouTube: {yt_url}")
            except Exception as e:
                kayit["youtube_hata"] = str(e)[:300]

        if "instagram" in platformlar and not kayit.get("instagram_url"):
            try:
                repo = os.environ.get("GITHUB_REPOSITORY", "saitfurkan/yt-otomasyon").strip()
                branch = os.environ.get("GITHUB_REF_NAME", "main").strip()
                raw_url = k.get("video_url") or f"https://raw.githubusercontent.com/{repo}/{branch}/{urllib.parse.quote(dosya.lstrip('/'))}"
                ig_caption = k.get("ig_aciklama") or f"{k.get('baslik', '')}\n\n{k.get('aciklama', '')}".strip()
                ig_url = ig_yukle.upload_reel(local_path=local_path, video_url=raw_url, caption=ig_caption)
                kayit["instagram_url"] = ig_url
                yeni_linkler.append(f"Instagram: {ig_url}")
            except Exception as e:
                kayit["instagram_hata"] = str(e)[:300]

        # Content Rewards'a gönder: yeni yükleme olsun olmasın, henüz CR'ye
        # gönderilmemiş her linki (önceki çalıştırmada CR hatası alınmış olsa
        # bile) tekrar dener.
        cr_sonuc = []
        cr_gonderildi = kayit.setdefault("cr_gonderildi", [])
        if kampanya_url:
            for platform, link in (("youtube", kayit.get("youtube_url")), ("instagram", kayit.get("instagram_url"))):
                if not link or platform in cr_gonderildi:
                    continue
                try:
                    cr_submit.submit_clip(kampanya_url, link)
                    cr_gonderildi.append(platform)
                    kayit.pop("cr_hata", None)
                    cr_sonuc.append(f"✅ CR'ye gönderildi: {platform}")
                except cr_submit.ContentRewardsNotConfigured:
                    cr_sonuc.append("⏱️ CR oturumu yok, 30 dk içinde elle yapıştır!")
                except cr_submit.ContentRewardsCampaignDead as e:
                    if cid and kamp.get("aktif", True):
                        kamp["aktif"] = False
                        kampanyalar[cid] = kamp
                        save_json(os.path.join(HERE, "kampanyalar.json"), kampanyalar)
                    cr_sonuc.append(f"🛑 Kampanya bitmiş/duraklatılmış, aktif:false yapıldı ({e})")
                except cr_submit.ContentRewardsWindowMissed as e:
                    # Kalıcı red: bu klip için bir daha denemeye gerek yok (sonsuz tekrar engelle).
                    cr_gonderildi.append(platform)
                    kayit.pop("cr_hata", None)
                    cr_sonuc.append(f"⏭️ CR'ye gönderilemedi (zaman penceresi kaçmış, tekrar denenmeyecek): {platform}")
                except Exception as e:
                    kayit["cr_hata"] = str(e)[:300]
                    cr_sonuc.append(f"⚠️ CR hatası ({platform}): {str(e)[:200]}")

        if yeni_linkler or cr_sonuc:
            kayit["yuklenme_zamani"] = kayit.get("yuklenme_zamani") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            kayit.setdefault("bildirildi", False)
            uyari = "\n⚠️ Bio linki şartı var!" if kamp.get("bio_link_gerekli") else ""

            baslik_satiri = f"[noponoxen] Yüklendi ({kampanya_adi})" if yeni_linkler else f"[noponoxen] CR tekrar denendi ({kampanya_adi})"
            tg(
                baslik_satiri
                + ("\n" + "\n".join(yeni_linkler) if yeni_linkler else "")
                + (f"\nKampanya: {kampanya_url}" if kampanya_url else "")
                + uyari
                + ("\n" + "\n".join(cr_sonuc) if cr_sonuc else "")
            )

        by_file[dosya] = kayit
        save_sonuc(sp, list(by_file.values()))

    sonuc = list(by_file.values())
    save_sonuc(sp, sonuc)
    print(json.dumps(sonuc, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
