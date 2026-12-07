"""Günlük güvenlik ağı: hazir/ ve noxa/hazir/ içinde üretilmemiş (bitenler.txt'de olmayan) senaryo
varsa otomatik.yml'i (ElevenLabs klon sesiyle tam otomatik üretim) tetikler ve Telegram'dan kısa bilgi
verir. Furkan'ın senaryoyu kendisinin okuyup sesli mesaj atmasına GEREK YOK; bu sadece run_pipeline.py'nin
kendi dispatch'ini kaçırdığı (ör. Claude yedeği/manuel yazılan senaryo) durumlar için bir güvenlik ağı."""
import json
import os
import subprocess
import urllib.parse
import urllib.request

import video_pipeline as vp

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()

KANALLAR = [
    # (kanal adi, hazir klasoru, biten dosyasi)
    ("mobcog", os.path.join(HERE, "hazir"), os.path.join(HERE, "assets", "bitenler.txt")),
    ("noxa", os.path.join(HERE, "noxa", "hazir"), os.path.join(HERE, "assets", "noxa_bitenler.txt")),
]


def say(chat, text):
    data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
    urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/sendMessage", data=data),
                            timeout=60).read()


def read_list(path):
    return open(path).read().split() if os.path.exists(path) else []


def main():
    cid_file = os.path.join(HERE, ".chat", "id")
    if not TOKEN or not os.path.exists(cid_file):
        print("sohbet kimliği henüz yok, atlandı")
        return
    chat = open(cid_file).read().strip()
    dispatch_p = os.path.join(HERE, "assets", "otomatik_tetiklendi.txt")
    dispatched = set(read_list(dispatch_p))
    yeni = []

    for kanal, hazir_dir, biten_p in KANALLAR:
        if not os.path.isdir(hazir_dir):
            continue
        done = set(read_list(biten_p))
        scripts = sorted(f[:-3] for f in os.listdir(hazir_dir) if f.endswith(".md"))
        for sid in scripts:
            key = f"{kanal}:{sid}"
            if sid in done or key in dispatched:
                continue
            meta, _, _ = vp.parse_script(os.path.join(hazir_dir, sid + ".md"))
            subprocess.run(
                ["gh", "api", "-X", "POST",
                 f"repos/saitfurkan/yt-otomasyon/actions/workflows/otomatik.yml/dispatches",
                 "-f", "ref=main", "-f", f"inputs[senaryo]={sid}", "-f", f"inputs[kanal]={kanal}"],
                check=True, cwd=HERE,
            )
            dispatched.add(key)
            yeni.append((kanal, meta.get("BAŞLIK", sid)))

    if not yeni:
        print("bekleyen senaryo yok")
        return

    etiket = {"mobcog": "", "noxa": "[NOXA] "}
    for kanal, baslik in yeni:
        say(chat, f"{etiket.get(kanal, '')}🎬 \"{baslik}\" için otomatik video üretimi başlatıldı (ElevenLabs "
                  "klon ses). Okuman/kaydetmen gerekmiyor, bitince burada göreceksin.")
    os.makedirs(os.path.join(HERE, "assets"), exist_ok=True)
    open(dispatch_p, "w").write("\n".join(sorted(dispatched)))
    print("otomatik.yml tetiklendi:", yeni)


if __name__ == "__main__":
    main()
