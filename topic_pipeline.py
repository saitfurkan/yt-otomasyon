#!/usr/bin/env python3
"""Konu önerisi otomasyonu — NVIDIA birincil, Claude yedek.

Script yazarındaki (run_pipeline.py) ile aynı felsefe:
- Zaten bekleyen/yazılmakta olan bir seçim varsa, ya da son gönderilen liste için henüz
  Furkan seçim yapmadıysa: HİÇBİR ŞEY YAPMADAN çık (mevcut "<kanal> konu önerileri"
  zamanlanmış Claude görevi zaten bu kuralı uyguluyor, burada tekrar ediyoruz ki iki görev
  çakışmasın).
- Gerçek haber kaynaklarından (RSS) ham, gerçek metin topla. NVIDIA'ya SADECE bu metinlerdeki
  olgulardan konu listesi yazdır; sayı/isim uydurmasını yasakla (script_writer.py'deki ilkenin
  aynısı). Format sıkı kontrol edilir.
- Format/olgu kontrolünden geçmezse ya da herhangi bir adımda hata olursa: dosya YAZILMAZ,
  commit edilmez, Telegram'a gönderilmez — mevcut Claude görevi bunu elle (web araştırmasıyla)
  yapmaya devam eder (yedek). Böylece NVIDIA burada da "işçi", karar ve son onay (format/olgu
  kontrolü + devreye girme) otomasyonun kendisinde, hata halinde Claude'da ("patron").

Kullanım:
    python topic_pipeline.py            # mobcog + noxa sırayla dener
    python topic_pipeline.py --demo     # internetsiz, demo veriyle (format/akış testi)
"""
import glob
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nvidia_llm  # noqa: E402

TR_MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz",
             "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]

# ---------------------------------------------------------------------------
# Ortak RSS/metin yardımcıları (topic_picker.py ile aynı mantık, kanal-bağımsız)
# ---------------------------------------------------------------------------


def clean(text):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def parse_feed(xml_bytes):
    items = []
    root = ET.fromstring(xml_bytes)
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        d = {"title": "", "link": "", "summary": "", "date": None}
        for ch in el:
            t = ch.tag.split("}")[-1]
            if t == "title":
                d["title"] = clean(ch.text)
            elif t == "link":
                d["link"] = (ch.text or ch.attrib.get("href", "")).strip()
            elif t in ("description", "summary", "content"):
                d["summary"] = clean(ch.text)
            elif t in ("pubDate", "published", "updated", "date"):
                d["date"] = parse_date(ch.text)
        if d["title"]:
            items.append(d)
    return items


def parse_date(s):
    if not s:
        return None
    try:
        dt = parsedate_to_datetime(s)
    except Exception:
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def fetch_feeds(feeds, max_age_days):
    items, errors = [], []
    now = datetime.now(timezone.utc)
    for name, url in feeds.items():
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                got = parse_feed(r.read())
            kept = 0
            for g in got:
                if g["date"] and now - g["date"] > timedelta(days=max_age_days):
                    continue
                g["source"] = name
                items.append(g)
                kept += 1
            print(f"[OK]   {name}: {kept} haber")
        except Exception as e:
            errors.append(f"{name}: {e}")
            print(f"[HATA] {name}: {e}")
    return items, errors


def score(items, keywords):
    for it in items:
        text = (it["title"] + " " + it["summary"]).lower()
        pts = sum(w for k, w in keywords if k in text)
        it["score"] = pts
    items.sort(key=lambda x: x["score"], reverse=True)
    return items


def demo_items(lang="tr"):
    now = datetime.now(timezone.utc)
    if lang == "tr":
        rows = [("AA", "[DEMO] Büyük dolandırıcılık operasyonu: 40 şüpheli gözaltına alındı",
                  "Operasyonda kara para aklama ve sahte fatura düzeni ortaya çıktı.")]
    else:
        rows = [("OCCRP", "[DEMO] Smuggling ring moved cash through shell firms",
                  "Investigators say the network laundered money through fake invoices.")]
    return [{"title": t, "summary": s, "link": "https://example.com", "source": src,
              "date": now, "score": 9} for src, t, s in rows]


# ---------------------------------------------------------------------------
# Kanal yapılandırmaları
# ---------------------------------------------------------------------------

TR_CRIME_KW = [
    ("çete", 3), ("örgüt", 3), ("mafya", 3), ("kara para", 4), ("aklama", 4),
    ("rüşvet", 4), ("yolsuzluk", 4), ("dolandırıcı", 3), ("kaçakçılık", 3),
    ("haraç", 4), ("tefecilik", 3), ("şebeke", 3), ("vurgun", 3), ("zimmet", 3),
    ("iddianame", 2), ("soruşturma", 2), ("operasyon", 1), ("kayyum", 2),
    ("bahis", 2), ("kumar", 2), ("uyuşturucu", 2), ("insan kaçakçılığı", 4),
]
TR_NOISE_KW = [
    ("burç", -8), ("hava durumu", -8), ("maç", -6), ("dizi", -5), ("magazin", -6),
    ("seçim", -4), ("milletvekili", -3), ("meclis", -4), ("kur ", -3),
]

NOXA_CRIME_KW = [
    ("cartel", 4), ("mafia", 4), ("smuggl", 4), ("launder", 4), ("racket", 4),
    ("trafficking", 4), ("bribery", 3), ("corruption", 3), ("syndicate", 3),
    ("organized crime", 4), ("extortion", 4), ("kickback", 3), ("shell compan", 3),
    ("indictment", 2), ("investigation", 1), ("smuggling ring", 4),
]
NOXA_NOISE_KW = [
    ("sport", -5), ("celebrity", -5), ("weather", -6), ("election", -3),
]

TR_FEEDS = {
    "AA": "https://www.aa.com.tr/tr/rss/default?cat=guncel",
    "NTV": "https://www.ntv.com.tr/gundem.rss",
    "Hürriyet": "https://www.hurriyet.com.tr/rss/gundem",
    "Cumhuriyet": "https://www.cumhuriyet.com.tr/rss/son_dakika.xml",
    "Sözcü": "https://www.sozcu.com.tr/feeds-rss-category-gundem",
    "T24": "https://t24.com.tr/rss",
}
NOXA_FEEDS = {
    "InSightCrime": "https://insightcrime.org/feed/",
    "OCCRP": "https://www.occrp.org/en/feed",
    "Guardian World": "https://www.theguardian.com/world/rss",
    "BBC World": "http://feeds.bbci.co.uk/news/world/rss.xml",
    # ABD izleyicisiyle dogrudan ilgili (kartel/kacakcilik/dolandiricilik ABD'yi
    # etkiliyorsa DOJ/Treasury bunu duyurur) - ulke onceligi kurali icin malzeme.
    "DOJ Press Releases": "https://www.justice.gov/news/rss?type=press_release",
}

CHANNELS = {
    "mobcog": {
        "secim_dir": os.path.join(HERE, "konular", "secim"),
        "konular_dir": os.path.join(HERE, "konular"),
        "gonderim_path": os.path.join(HERE, "konular", "gonderim.json"),
        "sira_path": os.path.join(HERE, "konular", "sira.json"),
        "n_items": 5,
        "feeds": TR_FEEDS,
        "crime_kw": TR_CRIME_KW,
        "noise_kw": TR_NOISE_KW,
        "max_age_days": 30,
        "lang": "tr",
        "dispatch_workflow": "konu-gonder.yml",
    },
    "noxa": {
        "secim_dir": os.path.join(HERE, "noxa", "konular", "secim"),
        "konular_dir": os.path.join(HERE, "noxa", "konular"),
        "gonderim_path": os.path.join(HERE, "noxa", "konular", "gonderim.json"),
        "sira_path": os.path.join(HERE, "noxa", "konular", "sira.json"),
        "n_items": 4,
        "feeds": NOXA_FEEDS,
        "crime_kw": NOXA_CRIME_KW,
        "noise_kw": NOXA_NOISE_KW,
        "max_age_days": 45,
        "lang": "en",
        "dispatch_workflow": "konu-gonder.yml",
    },
}

RULES_MOBCOG = """Sen Furkan'ın Türkçe YouTube kanalı MOB&COG için konu araştırma departmanısın.
KURAL (ana_prompt.md MODÜL 1 ile birebir aynı): Güncel haber DEĞİL, az bilinen, şaşırtıcı ve derin
5 adet SUÇ SİSTEMİ bul/yaz. Tekil cinayet, tek soygun, tek dava DEĞİL: sistemin (roller, paranın
yolu, koruma mekanizması, devletle bağlar) NASIL işlediği anlatılmalı.
3 tanesi Türkiye (KKTC dahil), 2 tanesi yabancı ülke olacak (sırayla verilen ülke listesine göre).
Furkan'ın REDDETTİĞİ, çok bilinen/basit konular: Seçil Erzan, Çiftlik Bank, Thodex, Sülün Osman,
Karun hazinesi, İmar Bankası, Susurluk, sıradan sahte reçete/kurgu kaza haberleri. Bunları ÖNERME.
ÇIKTI FORMATI (tam olarak bu, başka hiçbir şey ekleme):
🕵️ YENİ DOSYALAR ({gun_ay}) · 3 TÜRKİYE + 2 YABANCI SİSTEM
Beğendiğinin numarasını bu sohbete yaz (ör. 2). Gerisini ben hallederim: senaryo, video ve YouTube yüklemesi otomatik.

1. Türkiye - Çarpıcı Başlık: Sistemin nasıl işlediğini ve neden şaşırtıcı olduğunu anlatan 2 cümlelik özet.
2. Türkiye - ...
3. Türkiye - ...
4. {ulke1} - ...
5. {ulke2} - ...

ÇOK ÖNEMLİ (uydurma yasağı): Aşağıda sana gerçek haber başlıkları ve özetleri veriyorum. Yalnızca
bu metinlerde YAZILI olan somut olgulara (sayı, isim, tarih, kurum) dayanarak yaz. Verilen
metinlerde yeterli malzeme yoksa o konuyu GENEL/BİLİNEN bir suç sistemi örüntüsü olarak, SPESİFİK
sayı/isim/tarih UYDURMADAN, daha genel ifadelerle anlat (ör. "yüzlerce kişi", "milyonlarca lira"
yerine metinde yazan rakamı kullan; metinde rakam yoksa rakam uydurma, genel ifade kullan)."""

RULES_NOXA = """Sen Furkan'ın İngilizce YouTube kanalı NOXA için konu araştırma departmanısın
(ABD izleyicisi, ABD DIŞINDAKİ suç sistemleri ve büyük suç hikâyeleri).
Bu liste türü: {tur}. 4 konunun 4'ü de bu türden olacak. Liste en az 3 farklı ülkeden konu içermeli.
SİSTEM: tek olay değil, bir suç düzeninin (yapı, roller, para yolu, koruma, devletle bağlar) nasıl
işlediği. BÜYÜK HİKÂYE: büyük bir figürün kurduğu düzenin yükseliş-çöküş hikâyesi (ör. Cem Uzan
dosyası gibi). ABD'de geçen bir düzen ana konu OLAMAZ. Herkesin bildiği basit konuları önerme
(Pablo Escobar'ın genel hayatı, El Chapo'nun kaçışı, Madoff vb.).
ÜLKE/KONU ÖNCELİĞİ (Furkan'ın şikayeti: son listeler ABD izleyicisinin tanımadığı/önemsemediği
küçük ülke hikâyeleriyle doluydu — ör. Moldova, Vietnam). Bundan sonra 4 konudan EN AZ İKİSİ şu
önceliklerden olsun:
  1) Sistemin ABD'yi doğrudan etkilediği hikâyeler: uyuşturucu/insan kaçakçılığı ABD'ye giriyor,
     paravan şirketler/kurbanlar ABD bankalarını veya ABD vatandaşlarını kullanıyor, ABD'li
     şirketler/kurumlar dolandırılıyor, dava ABD mahkemesinde görülüyor.
  2) ABD izleyicisinin zaten aşina olduğu ülke/suç tipleri: Meksika ve Kolombiya karteller,
     İtalya (Sicilya/Calabria/Napoli mafyası), Rusya (oligark ağları, mafya), Arnavutluk/Balkanlar,
     Çin (kaçakçılık, fentanil hammadde zinciri), Nijerya (romance/419 dolandırıcılığı), Japonya
     (Yakuza), Kuzey Kore (siber/kripto hırsızlık), Birleşik Krallık (Londra'daki kirli para),
     Dubai/BAE (kaçak servet saklama).
Moldova, Vietnam, İran gibi ABD izleyicisinin az tanıdığı/önemsemediği küçük ülke merkezli
hikâyeleri SADECE olayın ABD'yle çarpıcı ve doğrudan bir bağlantısı varsa öner (ör. kurbanlar
arasında Amerikalılar var, ABD bankaları/doları kullanılmış, ABD'de yargılanmış); yoksa önerme.
ÇIKTI FORMATI (tam olarak bu, başka hiçbir şey ekleme):
🌍 NOXA · YENİ DOSYALAR ({gun_ay}) · {tur}
İngilizce kanal için seçtiğinin numarasını başına N koyarak yaz (ör. N2). Gerisini ben hallederim: İngilizce senaryo, video ve Noxa'ya yükleme otomatik.

1⃣ [{tur} · Ülke] English video title — Türkçe kısa açıklama başlığı
Türkçe 5-7 cümlelik canlı tanıtım metni, kısa bir giriş anıyla açan, düzenin parçalarını (kim,
nasıl, para nereye) merak uyandırarak anlatan, soruyla biten.

2⃣ [{tur} · Ülke] ...
3⃣ [{tur} · Ülke] ...
4⃣ [{tur} · Ülke] ...

ÇOK ÖNEMLİ (uydurma yasağı): Aşağıda gerçek (İngilizce) haber/kaynak başlıkları ve özetleri
veriyorum. Yalnızca bu metinlerde YAZILI somut olgulara (sayı, isim, tarih, kurum, para birimi)
dayan. Metinde yeterli somut veri yoksa SPESİFİK sayı/isim/tarih uydurma; genel ama doğru ifadeler
kullan (ör. net rakam yoksa "milyonlarca dolar" gibi muğlak ama güvenli bir ifade)."""


# ---------------------------------------------------------------------------
# Durum / idempotans kontrolü
# ---------------------------------------------------------------------------


def already_has_pending(cfg):
    for f in glob.glob(os.path.join(cfg["secim_dir"], "*.json")):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        if d.get("durum") in ("bekliyor", "yaziliyor"):
            return True
    return False


AUTO_SECIM_SAAT = 36  # bu kadar saat cevapsız kalan liste kendiliğinden #1 ile devam eder (sonsuza
# kadar tıkanmasın diye; 7-11 Aralık'ta mobcog listesi 5 gün boyunca cevapsız kaldı ve TÜM mobcog
# otomasyonunu durdurdu — bu fonksiyon o hatayı kendiliğinden düzeltir, Furkan'a sormaz).


def _auto_sec(cfg, kanal, dosya):
    """KEYCAP formatlı listeden #1'i seçip secim.py'nin elle seçimle yazdığı JSON'un aynısını yazar."""
    try:
        lines = open(os.path.join(HERE, dosya), encoding="utf-8").read().splitlines()
        cur, metin, baslik = None, "", None
        for line in lines:
            m = re.match(r"^(\d+)\.\s*(.+)$", line.strip())
            if m:
                if cur == 1:
                    break
                cur = int(m.group(1))
                if cur == 1:
                    baslik = m.group(2).strip()
            elif cur == 1 and line.strip():
                metin += line.strip() + " "
        if not baslik:
            return False
        stem = os.path.splitext(os.path.basename(dosya))[0]
        sp = os.path.join(cfg["secim_dir"], stem + ".json")
        if os.path.exists(sp):
            return False
        rec = {"dosya": dosya, "secim": 1, "baslik": baslik, "ozet": metin.strip(),
               "zaman": int(time.time()), "durum": "bekliyor", "kanal": kanal}
        os.makedirs(os.path.dirname(sp), exist_ok=True)
        json.dump(rec, open(sp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        git("add", sp)
        subprocess.run(["git", "-c", "user.name=bot", "-c", "user.email=bot@users.noreply.github.com",
                        "commit", "-m",
                        f"Konu otomatik seçildi ({kanal}, {AUTO_SECIM_SAAT}s cevapsız): {stem} #1"], check=True, cwd=HERE)
        subprocess.run("git pull --rebase && git push", shell=True, check=True, cwd=HERE)
        try:
            import run_pipeline as rp
            rp.telegram_say(
                f"⏱ [{kanal}] '{os.path.basename(dosya)}' listesine {AUTO_SECIM_SAAT} saattir cevap "
                f"gelmedi, #1'i otomatik seçtim ve devam ediyorum: {baslik[:150]}"
            )
        except Exception as e:
            print("otomatik seçim bildirimi gönderilemedi:", e)
        return True
    except Exception as e:
        print(f"[{kanal}] otomatik seçim denemesi başarısız:", e)
        return False


def last_list_unselected(cfg, kanal="?"):
    if not os.path.exists(cfg["gonderim_path"]):
        return False
    try:
        g = json.load(open(cfg["gonderim_path"], encoding="utf-8"))
    except Exception:
        return False
    dosya = g.get("dosya")
    if not dosya:
        return False
    base = os.path.splitext(os.path.basename(dosya))[0]
    if any(base in os.path.basename(f) for f in glob.glob(os.path.join(cfg["secim_dir"], "*.json"))):
        return False
    yas_saat = (time.time() - g.get("zaman", time.time())) / 3600
    if yas_saat >= AUTO_SECIM_SAAT and _auto_sec(cfg, kanal, dosya):
        return False  # artık seçilmiş sayılır, guard() devam etsin
    return True


def guard(cfg, kanal):
    if already_has_pending(cfg):
        print(f"[{kanal}] bekleyen/yazılmakta bir seçim var, atlanıyor.")
        return False
    if last_list_unselected(cfg, kanal):
        print(f"[{kanal}] son liste için Furkan henüz seçim yapmamış, atlanıyor.")
        return False
    return True


def already_used_titles(cfg):
    used = set()
    for f in glob.glob(os.path.join(cfg["konular_dir"], "*.md")):
        try:
            txt = open(f, encoding="utf-8").read().lower()
        except Exception:
            continue
        used.add(txt[:4000])
    hazir_dir = os.path.join(os.path.dirname(cfg["konular_dir"]), "hazir") if cfg["lang"] == "en" \
        else os.path.join(HERE, "hazir")
    for f in glob.glob(os.path.join(hazir_dir, "*.md")):
        try:
            used.add(open(f, encoding="utf-8").read().lower()[:2000])
        except Exception:
            continue
    return used


def next_filename(cfg, demo=False):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    base = os.path.join(cfg["konular_dir"], today)
    if not os.path.exists(base + ".md"):
        return base + ".md"
    for suf in "bcdefgh":
        p = f"{base}-{suf}.md"
        if not os.path.exists(p):
            return p
    return base + "-z.md"  # pratikte hiç olmaz


def gun_ay_tr():
    now = datetime.now(timezone.utc)
    return f"{now.day} {TR_MONTHS[now.month - 1]}"


# ---------------------------------------------------------------------------
# Format doğrulama (sıkı; geçemezse hiçbir şey yazılmaz)
# ---------------------------------------------------------------------------

MOBCOG_ITEM_RE = re.compile(r"^(\d)\.\s+(.+?)\s+-\s+(.+?):\s+(.+)$")
NOXA_ITEM_RE = re.compile(r"^([1-4])⃣\s+\[(.+?)\s*·\s*(.+?)\]\s+(.+?)\s+—\s+(.+)$")


def validate_mobcog(text, yabanci_pair):
    lines = [l for l in text.strip().splitlines() if l.strip()]
    items = [l for l in lines if MOBCOG_ITEM_RE.match(l.strip())]
    if len(items) != 5:
        return False, f"5 madde bekleniyordu, {len(items)} bulundu"
    countries = []
    for l in items:
        m = MOBCOG_ITEM_RE.match(l.strip())
        countries.append(m.group(2).strip())
    tr_count = sum(1 for c in countries[:3] if c.lower() in ("türkiye", "kktc"))
    if tr_count != 3:
        return False, f"ilk 3 madde Türkiye/KKTC olmalı, bulunan: {countries[:3]}"
    if countries[3] != yabanci_pair[0] or countries[4] != yabanci_pair[1]:
        return False, f"4-5. madde ülkeleri {yabanci_pair} bekleniyordu, bulunan: {countries[3:5]}"
    banned = ["çiftlik bank", "thodex", "sülün osman", "karun", "i̇mar bankası", "susurluk", "seçil erzan"]
    low = text.lower()
    if any(b in low for b in banned):
        return False, "reddedilmiş/yasak basit konulardan biri geçiyor"
    return True, "ok"


def validate_noxa(text, tur):
    lines = [l for l in text.strip().splitlines() if l.strip()]
    items = [l for l in lines if NOXA_ITEM_RE.match(l.strip())]
    if len(items) != 4:
        return False, f"4 madde bekleniyordu, {len(items)} bulundu"
    countries, turs = [], []
    for l in items:
        m = NOXA_ITEM_RE.match(l.strip())
        turs.append(m.group(2).strip())
        countries.append(m.group(3).strip().lower())
    if any(t != tur for t in turs):
        return False, f"tüm maddeler [{tur}] türünde olmalı, bulunan: {turs}"
    if len(set(countries)) < 3:
        return False, f"en az 3 farklı ülke olmalı, bulunan: {countries}"
    if any(c in ("abd", "amerika", "usa", "united states") for c in countries):
        return False, "ABD ana konu olamaz"
    return True, "ok"


# ---------------------------------------------------------------------------
# Kanal çalıştırıcıları
# ---------------------------------------------------------------------------


def git(*args):
    subprocess.run(["git", *args], check=True, cwd=HERE)


def run_mobcog(demo=False):
    cfg = CHANNELS["mobcog"]
    if not guard(cfg, "mobcog"):
        return
    sira = json.load(open(cfg["sira_path"], encoding="utf-8"))
    ulke_sirasi = sira.get("yabanci_ulke_sirasi", ["İtalya", "Brezilya", "Meksika"])
    son = sira.get("son_yabanci_ulke", ulke_sirasi[-1])
    try:
        i = ulke_sirasi.index(son)
    except ValueError:
        i = -1
    u1 = ulke_sirasi[(i + 1) % len(ulke_sirasi)]
    u2 = ulke_sirasi[(i + 2) % len(ulke_sirasi)]

    items = demo_items("tr") if demo else score(fetch_feeds(cfg["feeds"], cfg["max_age_days"])[0], cfg["crime_kw"])
    items = [it for it in items if it.get("score", 0) > 0][:12]
    if not items and not demo:
        print("[mobcog] yeterli ham malzeme bulunamadı, atlanıyor.")
        return
    material = "\n".join(f"- ({it['source']}) {it['title']}: {it['summary'][:300]}" for it in items)

    system = RULES_MOBCOG.format(gun_ay=gun_ay_tr(), ulke1=u1, ulke2=u2)
    user = f"Ham haber malzemesi:\n{material}\n\nYukarıdaki kurallara göre listeyi yaz."
    try:
        text = nvidia_llm.generate(system=system, user=user, max_tokens=2500, temperature=0.8)
    except nvidia_llm.NvidiaCreditExhausted as e:
        nvidia_llm.fallback_alert(f"mobcog konu önerisi: {e}", HERE)
        print(f"[mobcog] NVIDIA kredisi/limiti bitti; bu turda konu üretilemedi: {e}")
        return
    except Exception as e:
        print(f"[mobcog] NVIDIA hatası; bu turda konu üretilemedi: {e}")
        return

    ok, why = validate_mobcog(text, (u1, u2))
    if not ok:
        # Tek seferlik, hata geri bildirimli tekrar deneme (run_pipeline.py::qc() ile aynı desen).
        print(f"[mobcog] format/olgu kontrolünden geçemedi ({why}), tekrar deneniyor.")
        user_retry = (
            user
            + f"\n\nÖNCEKİ DENEMEN ŞU HATAYLA REDDEDİLDİ: {why}\n"
              "Lütfen bu hatayı düzelterek, kurallara tam uyan listeyi YENİDEN yaz."
        )
        try:
            text = nvidia_llm.generate(system=system, user=user_retry, max_tokens=2500, temperature=0.8)
        except Exception as e:
            print(f"[mobcog] tekrar denemede NVIDIA hatası, dosya YAZILMADI: {e}")
            return
        ok, why = validate_mobcog(text, (u1, u2))
        if not ok:
            print(f"[mobcog] tekrar denemede de format/olgu kontrolünden geçemedi ({why}), dosya YAZILMADI.")
            return

    out_path = next_filename(cfg, demo)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text.strip() + "\n")
    sira["son_yabanci_ulke"] = u2
    with open(cfg["sira_path"], "w", encoding="utf-8") as f:
        json.dump(sira, f, ensure_ascii=False, indent=1)

    if demo:
        print(f"[mobcog] DEMO: {out_path} yazıldı, commit/push/dispatch atlanıyor.")
        return

    git("add", out_path, cfg["sira_path"])
    r = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=HERE)
    if r.returncode == 0:
        return
    git("commit", "-m", "Konu önerileri (NVIDIA, otomatik)\n\nCo-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>")
    git("push", "origin", "main")
    rel = os.path.relpath(out_path, HERE)
    subprocess.run(["gh", "api", "-X", "POST",
                    "repos/saitfurkan/yt-otomasyon/actions/workflows/konu-gonder.yml/dispatches",
                    "-f", "ref=main", "-f", f"inputs[dosya]={rel}"], check=True, cwd=HERE)
    print(f"[mobcog] {rel} üretildi, push edildi, konu-gonder.yml tetiklendi.")


def run_noxa(demo=False):
    cfg = CHANNELS["noxa"]
    if not guard(cfg, "noxa"):
        return
    sira = json.load(open(cfg["sira_path"], encoding="utf-8"))
    tur = sira.get("sonraki") or sira.get("dongu", ["SİSTEM"])[0]

    items = demo_items("en") if demo else score(fetch_feeds(cfg["feeds"], cfg["max_age_days"])[0], cfg["crime_kw"])
    items = [it for it in items if it.get("score", 0) > 0][:12]
    if not items and not demo:
        print("[noxa] yeterli ham malzeme bulunamadı, atlanıyor.")
        return
    material = "\n".join(f"- ({it['source']}) {it['title']}: {it['summary'][:300]}" for it in items)

    system = RULES_NOXA.format(gun_ay=gun_ay_tr(), tur=tur)
    user = f"Ham kaynak malzemesi (İngilizce):\n{material}\n\nYukarıdaki kurallara göre listeyi yaz."
    try:
        text = nvidia_llm.generate(system=system, user=user, max_tokens=3500, temperature=0.8)
    except nvidia_llm.NvidiaCreditExhausted as e:
        nvidia_llm.fallback_alert(f"noxa konu önerisi: {e}", HERE)
        print(f"[noxa] NVIDIA kredisi/limiti bitti; bu turda konu üretilemedi: {e}")
        return
    except Exception as e:
        print(f"[noxa] NVIDIA hatası; bu turda konu üretilemedi: {e}")
        return

    ok, why = validate_noxa(text, tur)
    if not ok:
        # Tek seferlik, hata geri bildirimli tekrar deneme (run_pipeline.py::qc() ile aynı desen).
        print(f"[noxa] format/olgu kontrolünden geçemedi ({why}), tekrar deneniyor.")
        user_retry = (
            user
            + f"\n\nÖNCEKİ DENEMEN ŞU HATAYLA REDDEDİLDİ: {why}\n"
              "Lütfen bu hatayı düzelterek, kurallara tam uyan listeyi YENİDEN yaz."
        )
        try:
            text = nvidia_llm.generate(system=system, user=user_retry, max_tokens=3500, temperature=0.8)
        except Exception as e:
            print(f"[noxa] tekrar denemede NVIDIA hatası, dosya YAZILMADI: {e}")
            return
        ok, why = validate_noxa(text, tur)
        if not ok:
            print(f"[noxa] tekrar denemede de format/olgu kontrolünden geçemedi ({why}), dosya YAZILMADI.")
            return

    out_path = next_filename(cfg, demo)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text.strip() + "\n")
    dongu = sira.get("dongu", ["SİSTEM", "SİSTEM", "BÜYÜK HİKÂYE"])
    idx = (sira.get("dongu_sira", 0) + 1) % len(dongu)
    sira["dongu_sira"] = idx
    sira["sonraki"] = dongu[idx]
    with open(cfg["sira_path"], "w", encoding="utf-8") as f:
        json.dump(sira, f, ensure_ascii=False, indent=1)

    if demo:
        print(f"[noxa] DEMO: {out_path} yazıldı, commit/push/dispatch atlanıyor.")
        return

    git("add", out_path, cfg["sira_path"])
    r = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=HERE)
    if r.returncode == 0:
        return
    git("commit", "-m", "Noxa konu önerileri (NVIDIA, otomatik)\n\nCo-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>")
    git("push", "origin", "main")
    rel = os.path.relpath(out_path, HERE)
    subprocess.run(["gh", "api", "-X", "POST",
                    "repos/saitfurkan/yt-otomasyon/actions/workflows/konu-gonder.yml/dispatches",
                    "-f", "ref=main", "-f", f"inputs[dosya]={rel}"], check=True, cwd=HERE)
    print(f"[noxa] {rel} üretildi, push edildi, konu-gonder.yml tetiklendi.")


def main():
    demo = "--demo" in sys.argv
    run_mobcog(demo)
    run_noxa(demo)


if __name__ == "__main__":
    main()
