"""Referans video örnekleme: assets/referans/ klasörüne BIRAKILMIŞ (Furkan tarafından yüklenmiş)
bir video dosyası ve/veya transkript/açıklama metninden tempo/kanca/sahne-akışı ÖRÜNTÜSÜNÜ
çıkarıp reference_blueprint.json'a yazar. Bu bir ESİN şablonudur; sabit bir kart olarak
kopyalanmaz (çıkarılan JSON yalnızca soyut yapısal ilkeler içerir, olay örgüsü/cümle değil).

Materyal YouTube'dan otomatik İNDİRİLMEZ (ToS/telif): Furkan videoyu/transkripti doğrudan
assets/referans/ klasörüne koymalı ya da Telegram'dan göndermeli. Materyal yoksa ensure()
Telegram'dan ister (günde en fazla 1 kez) ve sessizce, pipeline'ı bloke etmeden çıkar.
"""
import datetime
import glob
import json
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REF_DIR = os.path.join(HERE, "assets", "referans")
OUT_PATH = os.path.join(HERE, "reference_blueprint.json")
ASK_MARKER = os.path.join(HERE, "assets", ".referans_istendi")
ASK_COOLDOWN_H = 24

VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm")
TEXT_EXT = (".txt", ".md")


def _find():
    if not os.path.isdir(REF_DIR):
        return None, None
    vids = sorted(sum((glob.glob(os.path.join(REF_DIR, f"*{e}")) for e in VIDEO_EXT), []),
                  key=os.path.getmtime, reverse=True)
    texts = sorted(sum((glob.glob(os.path.join(REF_DIR, f"*{e}")) for e in TEXT_EXT), []),
                   key=os.path.getmtime, reverse=True)
    return (vids[0] if vids else None), (texts[0] if texts else None)


def _duration(video_path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                         "-of", "default=noprint_wrappers=1:nokey=1", video_path],
                        capture_output=True, text=True, timeout=30)
    try:
        return float(p.stdout.strip())
    except ValueError:
        return None


def _scene_cuts(video_path, threshold=0.3):
    """ffmpeg'in sahne-değişimi filtresiyle kaba kesim zamanlarını (saniye) döner."""
    cmd = ["ffmpeg", "-i", video_path, "-filter:v", f"select='gt(scene,{threshold})',showinfo",
           "-an", "-f", "null", "-"]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    return [float(m) for m in re.findall(r"pts_time:([\d.]+)", p.stderr)]


def _video_metrics(video_path):
    dur = _duration(video_path)
    if dur is None:
        return None
    cuts = _scene_cuts(video_path)
    scene_count = len(cuts) + 1
    return {
        "toplam_sn": round(dur, 1),
        "kanca_sn": round(cuts[0], 1) if cuts else None,
        "sahne_sayisi": scene_count,
        "ortalama_sahne_sn": round(dur / scene_count, 1) if scene_count else None,
    }


def _qualitative(text, video_metrics):
    import nvidia_llm
    system = (
        "Sen bir YouTube video editörü ve senaryo danışmanısın. Sana bir referans videonun "
        "transkripti/açıklaması veriliyor. Görevin: bu videonun TEMPOSUNU, AÇILIŞ KANCASINI ve "
        "SAHNE AKIŞI kalıbını SOYUT ilkeler olarak çıkarmak (ör. 'ilk 8 saniyede çelişkili bir soru "
        "sorup cevabı erteliyor', 'her 20-30 saniyede bir yeni somut ayrıntı/dönemeç ekliyor'). "
        "Bu videonun İÇERİĞİNİ, olay örgüsünü, kişi adlarını ya da cümlelerini KOPYALAMA ya da "
        "ÖZETLEME; yalnızca başka herhangi bir videoya uygulanabilecek YAPISAL/TEMPO ilkelerini çıkar. "
        'SADECE şu JSON şemasıyla cevap ver: {"kanca_oruntusu": "...", "tempo_notlari": "...", '
        '"sahne_akisi_notlari": "..."}'
    )
    user = (
        f"VİDEO METRİKLERİ: {json.dumps(video_metrics, ensure_ascii=False) if video_metrics else 'yok'}\n\n"
        f"METİN (ilk 12000 karakter):\n{text[:12000]}"
    )
    raw = nvidia_llm.generate(user=user, system=system, max_tokens=1200, temperature=0.4)
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        return {"kanca_oruntusu": "", "tempo_notlari": "", "sahne_akisi_notlari": "", "ham_yanit": raw[:500]}
    try:
        data = json.loads(m.group(0))
        return {
            "kanca_oruntusu": str(data.get("kanca_oruntusu", ""))[:800],
            "tempo_notlari": str(data.get("tempo_notlari", ""))[:800],
            "sahne_akisi_notlari": str(data.get("sahne_akisi_notlari", ""))[:800],
        }
    except Exception:
        return {"kanca_oruntusu": "", "tempo_notlari": "", "sahne_akisi_notlari": "", "ham_yanit": raw[:500]}


def _ask_telegram():
    if os.path.exists(ASK_MARKER):
        age_h = (datetime.datetime.utcnow().timestamp() - os.path.getmtime(ASK_MARKER)) / 3600
        if age_h < ASK_COOLDOWN_H:
            return
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    cid_file = os.path.join(HERE, ".chat", "id")
    if token and os.path.exists(cid_file):
        import urllib.parse
        import urllib.request
        chat = open(cid_file, encoding="utf-8").read().strip()
        text = (
            "Referans video örneklemesi için elimde materyal yok. assets/referans/ klasörüne bir "
            "video dosyası ya da transkript/açıklama metni eklersen, tempo/kanca/sahne-akışı "
            "örüntüsünü çıkarıp reference_blueprint.json'a yazarım (sabit kart olarak kopyalanmaz, "
            "yalnızca esin kaynağı olur)."
        )
        data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
        try:
            urllib.request.urlopen(
                urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data),
                timeout=30,
            ).read()
        except Exception as e:
            print("Telegram referans isteği gönderilemedi:", e)
    os.makedirs(os.path.dirname(ASK_MARKER), exist_ok=True)
    open(ASK_MARKER, "w", encoding="utf-8").write(datetime.datetime.utcnow().isoformat())


def ensure():
    """reference_blueprint.json güncelse dokunmaz; kaynak materyal yoksa Telegram'dan ister ve
    False döner; üretirse True döner. Hiçbir durumda exception fırlatmaz (pipeline'ı bloke etmez)."""
    try:
        video_path, text_path = _find()
        if not video_path and not text_path:
            if os.path.exists(OUT_PATH):
                return True  # elde zaten bir blueprint var (ör. elle hazırlanmış); tekrar istemeye gerek yok
            _ask_telegram()
            return False
        newest_src = max(p for p in (video_path, text_path) if p)
        if os.path.exists(OUT_PATH) and os.path.getmtime(OUT_PATH) >= os.path.getmtime(newest_src):
            return True  # zaten güncel

        video_metrics = _video_metrics(video_path) if video_path else None
        text = open(text_path, encoding="utf-8").read() if text_path else os.path.basename(video_path)
        qualitative = _qualitative(text, video_metrics)

        blueprint = {
            "kaynak": os.path.basename(newest_src),
            "olusturuldu": datetime.datetime.utcnow().isoformat() + "Z",
            "video_metrikleri": video_metrics,
            **qualitative,
            "_not": "Bu bir ESİN şablonudur; sabit kart olarak kopyalanmaz, her senaryoda uyarlanır.",
        }
        json.dump(blueprint, open(OUT_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return True
    except Exception as e:
        print("reference_blueprint.ensure() başarısız (pipeline engellenmedi):", e)
        return False


if __name__ == "__main__":
    print("ensure():", ensure())
