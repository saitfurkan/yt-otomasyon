#!/usr/bin/env python3
"""Cowork / zamanlanmış görev koruması.

Bu script, Claude kotası harcamadan "bekliyen bir senaryo var mı" kontrolü yapar.
- konular/secim/ (mobcog) ve noxa/konular/secim/ (noxa) içinde "durum": "bekliyor" olan
  dosya YOKSA: hiçbir API/LLM çağrısı yapmadan, hiçbir çıktı basmadan, hemen (exit 0) çıkar.
  Zamanlanmış görevler bu yüzden yalnızca `python run_pipeline.py` çalıştırmalı; repoyu
  baştan taramaya, dosya dosya okumaya gerek yok.
- Bekleyen bir konu VARSA: durumunu "yaziliyor" yapar, kanalına göre (mobcog: ana_prompt.md +
  senaryo_kurallari.md / noxa: bunlara ek olarak docs/noxa_script_rules.md) kurallarına göre
  senaryoyu ÜCRETSİZ NVIDIA Nemotron 3 Ultra ile (nvidia_llm.py) yazdırır, otomasyonun okuduğu
  kontrol komutuyla (video_pipeline + harita) doğrular; geçmezse ücretsiz 1 otomatik düzeltme
  denemesi daha yapar. Geçerse ilgili hazir/ klasörüne kaydedip commit/push eder ve otomatik.yml
  workflow'unu kanal'ına göre tetikler. İki deneme de geçemezse secim dosyasına "hata" yazar,
  hiçbir şeyi otomasyona sokmaz.

Mevcut Telegram/konu seçim akışını ya da otomatik.py/video_pipeline.py üretim hattını
DEĞİŞTİRMEZ; yalnızca "senaryoyu kim yazıyor" adımına ücretsiz bir alternatif ekler.
"""
import datetime
import glob
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import nvidia_llm

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TG_API = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"

CHANNELS = {
    "mobcog": {
        "secim_dir": os.path.join(HERE, "konular", "secim"),
        "hazir_dir": os.path.join(HERE, "hazir"),
    },
    "noxa": {
        "secim_dir": os.path.join(HERE, "noxa", "konular", "secim"),
        "hazir_dir": os.path.join(HERE, "noxa", "hazir"),
    },
}


TAKILMA_SN = 60 * 60  # run-pipeline işi en fazla 20 dk sürer; 60 dk'dır "yaziliyor" ise takılmıştır


def _takili_mi(path, d):
    # Eski dosyalarda yazim_baslangic yok: seçim zamanı ("zaman") yedek olarak kullanılır.
    bas = d.get("yazim_baslangic") or d.get("zaman")
    try:
        return datetime.datetime.now().timestamp() - int(bas) > TAKILMA_SN
    except (TypeError, ValueError):
        return False


def _siralama_zamani(f, d):
    """GitHub Actions her calismada depoyu SIFIRDAN checkout ediyor; bu yuzden os.path.getmtime(f)
    her dosyada checkout anina esit (ya da hemen hemen esit) oluyor ve 'en eski' karsilastirmasi
    anlamini yitiriyor (18 Aralik teshisi: mobcog'daki TEK bir konu 38 kez ust uste kontrolden
    gecemedi ve her calismada YENIDEN secilip noxa'yi tamamen ac birakti - mtime esitliginde kazanan
    hep CHANNELS sozlugundeki ilk kanal oluyordu). Onun yerine konunun GERCEKTEN secildigi an olan
    JSON icindeki 'zaman' alanini (secim.py'nin yazdigi epoch) kullan; bu git icerigiyle birlikte
    gelir, checkout'tan etkilenmez."""
    z = d.get("zaman")
    if isinstance(z, (int, float)) and z > 0:
        return z
    return os.path.getmtime(f)  # 'zaman' yoksa (eski dosya) eski davranisa dus


def pending_topic():
    """Tüm kanalların secim klasörlerinde en eski "bekliyor" durumundaki dosyayı döner, yoksa None."""
    cands = []
    for kanal, cfg in CHANNELS.items():
        for f in sorted(glob.glob(os.path.join(cfg["secim_dir"], "*.json"))):
            try:
                d = json.load(open(f, encoding="utf-8"))
            except Exception:
                continue
            if d.get("durum") == "bekliyor":
                cands.append((_siralama_zamani(f, d), f, d, d.get("kanal") or kanal))
            elif d.get("durum") == "yaziliyor" and _takili_mi(f, d):
                # Önceki çalışma yarıda kesilmiş (iş akışı zaman aşımı vb.): otomatik yeniden dene.
                # 14 Aralık (Furkan: "hata olunca durmasın, sorunu çözsün ve devam etsin") - artık
                # belirli bir deneme sayısında pes edip kalıcı "hata"ya düşürmüyoruz; süresiz
                # yeniden dener. Çok fazla denemede sadece Telegram'dan haber veriyoruz, konuyu
                # TERK ETMİYORUZ.
                n = int(d.get("deneme_sayisi", 0))
                if n >= 5 and n % 5 == 0:
                    try:
                        telegram_say(
                            f"Not: '{d.get('baslik', os.path.basename(f))}' konusu {n}. kez yeniden "
                            "deneniyor (hep aynı yerde takılıyor olabilir). Durmuyorum, denemeye "
                            "devam ediyorum."
                        )
                    except Exception:
                        pass
                print(f"[takili] {f} 'yaziliyor'da takılmış ({n}. deneme), yeniden deneniyor")
                cands.append((_siralama_zamani(f, d), f, d, d.get("kanal") or kanal))
    if not cands:
        return None
    cands.sort(key=lambda x: x[0])
    _, secim_path, topic, kanal = cands[0]
    return secim_path, topic, kanal


def sh(*args):
    subprocess.run(args, check=True, cwd=HERE)


def git_commit_push(message, files, retries=5):
    """Commit + push; push cakisirsa (baska bir workflow araya girmisse) once
    `git pull --rebase` ile yerel commit'i tasiyip tekrar dener. Boylece uzun
    suren (senaryo yazimi/kontrolu gibi) calismalar sirasinda baska bir
    workflow main'e push ederse script comup konuyu "yaziliyor" durumunda
    asili birakmaz."""
    subprocess.run(["git", "add", *files], check=True, cwd=HERE)
    r = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=HERE)
    if r.returncode == 0:
        return  # degisiklik yok
    sh("git", "commit", "-m", message)
    for attempt in range(1, retries + 1):
        push = subprocess.run(
            ["git", "push", "origin", "main"], cwd=HERE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        if push.returncode == 0:
            return
        print(f"[git_commit_push] push basarisiz (deneme {attempt}/{retries}):\n{push.stdout}")
        rebase = subprocess.run(
            ["git", "pull", "--rebase", "origin", "main"], cwd=HERE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        if rebase.returncode == 0:
            continue
        # Furkan (14 Aralık): rebase gercek bir celiskiye (ayni dosyada cakisma) girdiyse
        # pipeline DURMASIN - bu commit'i (cogunlukla durum/deneme_sayisi gibi ikincil bir
        # bilgi) vazgecip origin'e hizalanir, is akisina devam eder. Kritik uretim zaten
        # kendi commit'inde ayrica gidiyor.
        print(f"[git_commit_push] rebase cakisti, bu commit vazgeciliyor (deneme {attempt}/{retries}):\n{rebase.stdout}")
        subprocess.run(["git", "rebase", "--abort"], cwd=HERE)
        subprocess.run(["git", "fetch", "origin", "main"], cwd=HERE, check=True)
        subprocess.run(["git", "reset", "--hard", "origin/main"], cwd=HERE, check=True)
        return
    # 5 denemede de push basarisiz oldu (ag vb.): yerel degisikligi birak, origin'e hizalan,
    # pipeline yine de calismaya devam etsin.
    print("[git_commit_push] tum denemeler tukendi, bu commit vazgecilip devam ediliyor.")
    subprocess.run(["git", "fetch", "origin", "main"], cwd=HERE, check=True)
    subprocess.run(["git", "reset", "--hard", "origin/main"], cwd=HERE, check=True)


def next_hazir_number(hazir_dir):
    best = 0
    for f in os.listdir(hazir_dir):
        m = re.match(r"(\d+)-", f)
        if m:
            best = max(best, int(m.group(1)))
    return best + 1


def slugify(text):
    text = text.lower()
    repl = {"ı": "i", "ğ": "g", "ü": "u", "ş": "s", "ö": "o", "ç": "c"}
    for a, b in repl.items():
        text = text.replace(a, b)
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return "-".join(text.split("-")[:4]) or "konu"


def son_hazirlar(hazir_dir, n=3):
    files = sorted(glob.glob(os.path.join(hazir_dir, "*.md")),
                    key=lambda p: int(re.match(r"\d+", os.path.basename(p)).group()) if re.match(r"\d+", os.path.basename(p)) else 0)
    out = []
    for f in files[-n:]:
        out.append(f"### {os.path.basename(f)}\n" + open(f, encoding="utf-8").read()[:4000])
    return "\n\n".join(out)


def tg(method, **params):
    if not TELEGRAM_TOKEN:
        return None
    try:
        data = urllib.parse.urlencode(params).encode()
        with urllib.request.urlopen(urllib.request.Request(f"{TG_API}/{method}", data=data), timeout=30) as r:
            return json.load(r)["result"]
    except Exception as e:
        print("telegram hatasi:", e)
        return None


def chat_id():
    cidf = os.path.join(HERE, ".chat", "id")
    return open(cidf).read().strip() if os.path.exists(cidf) else None


def telegram_say(text):
    cid = chat_id()
    if not cid:
        print("[telegram yok]", text)
        return
    tg("sendMessage", chat_id=cid, text=text[:3900])


def medya_folder_name(topic, kanal):
    tarih = datetime.date.today().isoformat()
    slug = slugify(topic.get("baslik", "konu"))
    return f"{kanal}-{tarih}_{slug}"


def ensure_medya_folder(topic, kanal, secim_name):
    """Konu secilir secilmez acilir; ureteme AKMAYA DEVAM EDER, bu sadece ek medya icin bir klasor/not.
    (Furkan, 7 Aralik: sistem dosya yuklemesini bekleyip DURMASIN, kesintisiz devam etsin.)"""
    ad = medya_folder_name(topic, kanal)
    rel = os.path.join("aktif_projeler", ad)
    medya = os.path.join(HERE, rel, "medya")
    os.makedirs(medya, exist_ok=True)
    open(os.path.join(medya, ".gitkeep"), "w").close()
    not_path = os.path.join(HERE, rel, "NOT.md")
    if not os.path.exists(not_path):
        open(not_path, "w", encoding="utf-8").write(
            f"# {topic.get('baslik', '')}\n\n{topic.get('ozet') or ''}\n\n"
            "Bu konuyla ilgili elindeki gercek fotograf/video, haber kesiti, belge, harita gorselini "
            "`medya/` klasorune yukle (push et ya da Telegram'dan bota gonder). Sistem bunu BEKLEMEZ: "
            "senaryo ve uretim hemen devam eder; klasore ne zaman bir sey eklersen o an isleniyorsa "
            "sahnelere harmanlanir, isleme basladiysa/bittiyse eksik kalanlar kendi bulduklariyla "
            "(Wikimedia Commons, Internet Archive, AI gorsel) tamamlanir.\n"
        )
        # Furkan: "her videoda görsel isteyecek şekilde tasarladık, neden istemedi" — klasör sessizce
        # açılıp beklemek yetersizdi. Üretimi DURDURMADAN (7 Aralık kararı korunuyor), en azından
        # tek seferlik bir Telegram bildirimiyle haber ver.
        link = f"https://github.com/saitfurkan/yt-otomasyon/tree/main/{rel}/medya"
        telegram_say(
            f"📸 [{kanal}] '{topic.get('baslik', '')}' için medya klasörü açıldı: {rel}/medya\n{link}\n\n"
            "Gerçek fotoğraf/video/belge varsa bu klasöre at (ya da bota direkt gönder). "
            "Üretim beklemiyor, hemen devam ediyor; eklediğin görseller yetişirse sahnelere girer, "
            "yetişmezse AI/stok görselle tamamlanır."
        )
    # en son acilan proje: Telegram'dan dogrudan atilan medyanin nereye gidecegini bilmek icin
    os.makedirs(os.path.join(HERE, "aktif_projeler"), exist_ok=True)
    open(os.path.join(HERE, "aktif_projeler", ".son"), "w", encoding="utf-8").write(rel.replace(os.sep, "/"))
    return rel.replace(os.sep, "/")


def telegram_intake():
    """Hic bloklamadan: bota dogrudan atilan foto/video/belgeleri en son acilan aktif proje klasorune
    indirir (idempotent) ve /simdi_yap yazildiysa pipeline'i hemen (bu calismayi beklemeden) tekrar
    tetikler. Konu secimi/video akisini DURDURMAZ, sadece yan etkidir."""
    if not TELEGRAM_TOKEN:
        return
    son_path = os.path.join(HERE, "aktif_projeler", ".son")
    medya_klasoru = open(son_path, encoding="utf-8").read().strip() if os.path.exists(son_path) else ""
    # 14 Aralık: offset'i hic ilerletmiyoruz (secim.py de ayni gelen kutusunu okuyor), bu yuzden
    # "/simdi_yap" gibi tek seferlik komutlar kendi basina tekrar tekrar islenip ayni Telegram
    # mesajini sonsuza kadar spamliyordu. Sadece bu tetikleyici icin ayri bir "en son islenen id"
    # kaydi tutup aynisini bir daha tetiklemiyoruz.
    son_id_path = os.path.join(HERE, "aktif_projeler", ".son_simdi_yap_id")
    son_id = int(open(son_id_path, encoding="utf-8").read().strip() or 0) if os.path.exists(son_id_path) else 0
    max_id = son_id
    ups = tg("getUpdates", timeout=0, allowed_updates=json.dumps(["message"])) or []
    for u in ups:
        uid_num = u.get("update_id", 0)
        m = u.get("message") or {}
        txt = (m.get("text") or m.get("caption") or "").strip().lower()
        if ("/simdi_yap" in txt or "/şimdi_yap" in txt) and uid_num > son_id:
            max_id = max(max_id, uid_num)
            try:
                subprocess.run(
                    ["gh", "api", "-X", "POST",
                     "repos/saitfurkan/yt-otomasyon/actions/workflows/run-pipeline.yml/dispatches",
                     "-f", "ref=main"],
                    check=True, cwd=HERE,
                )
                telegram_say("Tamam, bekleme yok; pipeline'i simdi calistiriyorum.")
            except Exception as e:
                print("simdi_yap tetiklenemedi:", e)
        if not medya_klasoru:
            continue
        fid, ext = None, ".jpg"
        if m.get("photo"):
            fid, ext = m["photo"][-1]["file_id"], ".jpg"
        elif m.get("video"):
            fid, ext = m["video"]["file_id"], ".mp4"
        elif m.get("document"):
            d = m["document"]
            name = (d.get("file_name") or "").lower()
            if name.endswith((".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov", ".mkv")):
                fid, ext = d["file_id"], os.path.splitext(name)[1]
        if not fid:
            continue
        uid = re.sub(r"[^A-Za-z0-9_-]", "", fid)[:40]
        medya_dir = os.path.join(HERE, medya_klasoru, "medya")
        dest = os.path.join(medya_dir, f"tg_{uid}{ext}")
        if os.path.exists(dest):
            continue
        try:
            info = tg("getFile", file_id=fid)
            url = f"https://api.telegram.org/file/bot{TELEGRAM_TOKEN}/{info['file_path']}"
            os.makedirs(medya_dir, exist_ok=True)
            with urllib.request.urlopen(url, timeout=120) as r, open(dest, "wb") as f:
                f.write(r.read())
            # Furkan'ın caption'ı (ör. "kapak" ya da "Fatih mahallesi") korunuyor; local_media() bunu
            # okuyup görseli kapakta ya da doğru sahnede kullanmak için kullanacak.
            caption = (m.get("caption") or "").strip()
            if caption:
                open(dest + ".caption.txt", "w", encoding="utf-8").write(caption)
            print("indirildi:", dest, f"(not: {caption})" if caption else "")
            commit_files = [medya_dir]
            git_commit_push(
                f"Ek medya eklendi: {os.path.basename(dest)}\n\nCo-Authored-By: run_pipeline.py <noreply@anthropic.com>",
                commit_files,
            )
        except Exception as e:
            print("telegram medya indirilemedi:", e)
    if max_id > son_id:
        os.makedirs(os.path.dirname(son_id_path), exist_ok=True)
        open(son_id_path, "w", encoding="utf-8").write(str(max_id))
        try:
            git_commit_push("simdi_yap islendi, tekrar tetiklenmesin", [son_id_path])
        except Exception as e:
            print("son_simdi_yap_id commit edilemedi (bir sonraki calismada tekrar dener):", e)


def build_prompt(topic, kanal, hazir_dir):
    ana_prompt = open(os.path.join(HERE, "docs", "ana_prompt.md"), encoding="utf-8").read()
    anlatim_dna = open(os.path.join(HERE, "docs", "anlatim_dna.md"), encoding="utf-8").read()
    kurallar = open(os.path.join(HERE, "docs", "senaryo_kurallari.md"), encoding="utf-8").read()
    kurallar_bolumu = kurallar
    if kanal == "noxa":
        noxa_kurallar = open(os.path.join(HERE, "docs", "noxa_script_rules.md"), encoding="utf-8").read()
        kurallar_bolumu = kurallar + "\n\n---\n\n" + noxa_kurallar

    kaynak_dosya = topic.get("dosya", "")
    kaynak_metin = ""
    if kaynak_dosya and os.path.exists(os.path.join(HERE, kaynak_dosya)):
        kaynak_metin = open(os.path.join(HERE, kaynak_dosya), encoding="utf-8").read()
    ad = os.path.splitext(os.path.basename(kaynak_dosya))[0] if kaynak_dosya else ""
    kaynak_kaynaklari = ""
    if ad and kaynak_dosya:
        kp = os.path.join(os.path.dirname(os.path.join(HERE, kaynak_dosya)), "kaynaklar", f"{ad}.md")
        if os.path.exists(kp):
            kaynak_kaynaklari = open(kp, encoding="utf-8").read()

    system = (
        ana_prompt
        + "\n\n---\n\n"
        + anlatim_dna
        + "\n\n---\n\n"
        + kurallar_bolumu
        + "\n\n---\n\nAŞAĞIDA SON 3 SENARYO ÖRNEĞİ VAR; AÇILIŞ KALIBINI, BENZETMEYİ, GEÇİŞ CÜMLELERİNİ "
          "VE ANLATIM YAPISINI TEKRARLAMA, yalnızca biçim/uzunluk/etiket kurallarına örnek olarak kullan:\n\n"
        + son_hazirlar(hazir_dir, 3)
    )

    # Referans video örneklemesi (varsa): ESİN kaynağı, sabit kart olarak kopyalanmaz.
    # Materyal yoksa/üretilemezse ensure() sessizce False döner, sistemi engellemez.
    try:
        import reference_blueprint as rb
        rb.ensure()
        if os.path.exists(rb.OUT_PATH):
            bp = json.load(open(rb.OUT_PATH, encoding="utf-8"))
            system += (
                "\n\n---\n\nREFERANS TEMPO/KANCA ESİNİ (bu videonun olay örgüsünü, kişilerini ya da "
                "cümlelerini KOPYALAMA; yalnızca aşağıdaki soyut yapısal örüntüyü esin olarak kullan, "
                "sabit bir kalıp gibi tekrarlama):\n" + json.dumps(bp, ensure_ascii=False, indent=1)
            )
    except Exception as e:
        print("reference_blueprint uygulanamadı (üretim engellenmedi):", e)
    dil_notu = "Senaryo dili kusursuz, doğal Amerikan İngilizcesi olmalı.\n\n" if kanal == "noxa" else ""
    hedef = topic.get("hedef_karakter")
    uzunluk_notu = (
        f"ÖNEMLİ UZUNLUK KISITI: 'OKUMA METNİ' bölümündeki tüm paragrafların TOPLAM karakter sayısı "
        f"{hedef} karakteri GEÇMESİN (ElevenLabs kredisi sınırlı; biraz altında kalmak sorun değil, "
        "üstüne çıkma). Bunu sahne/Short sayısını azaltarak değil, anlatımı daha yoğun/öz tutarak sağla; "
        "KURGU TABLOSU ve SHORTS bölümleri yine de tam ve tutarlı olmalı (son sahne dahil, kapanış eksik kalmasın).\n\n"
        if hedef else ""
    )
    user = (
        f"KONU BAŞLIĞI: {topic.get('baslik', '')}\n"
        f"ÖZET: {topic.get('ozet') or topic.get('baslik', '')}\n\n"
        f"ÖNERİ DOSYASI İÇERİĞİ:\n{kaynak_metin}\n\n"
        f"KAYNAK ARAŞTIRMA NOTLARI:\n{kaynak_kaynaklari}\n\n"
        + dil_notu + uzunluk_notu +
        "GÖREV: Yukarıdaki ANA PROMPT ve kurallara harfiyen uyarak, Modül 2 (senaryo/okuma "
        "metni), Modül 3 (KURGU TABLOSU) ve Modül 4 (META + SHORTS) içeren TEK bir Markdown dosyası üret. "
        "Çıktı DOĞRUDAN hazir/NN-ad.md dosyasının tam içeriği olmalı: üstte META satırları (BAŞLIK, BAŞLIK B, "
        "BAŞLIK C, KAPAK, KAPAK B, AÇIKLAMA, KİŞİLER, FOTOLAR, GÖRSELLER, KANCA, ARAMA, ETİKETLER), sonra "
        "'## OKUMA METNİ', sonra '## KURGU TABLOSU', sonra '## Kaynaklar' (araştırma notlarındaki linkler), "
        "sonra '## SHORTS'. Başka hiçbir açıklama, giriş cümlesi veya kod bloğu ekleme; sadece dosya içeriğini yaz."
    )
    return system, user


def qc(path, kanal=None, topic_title=None):
    """Orijinal kontrol komutunun otomasyon sürümü. (paragraf, hook, karakter, işaret, harita, fotolar)
    kanal/topic_title verilirse validate_storyboard ile senaryolar ARASI tekrar da kontrol edilir
    (art arda aynı işaret, son videoyla birebir aynı sahne dizilimi, aynı konu/tema tekrarı)."""
    import video_pipeline as vp
    import harita
    try:
        meta, paras, hook_n = vp.parse_script(path)
    except Exception as e:
        return False, f"parse_script hatası: {e}"
    chars = sum(len(x) for x in paras)
    problems = []
    # Furkan talebi: paragraf/karakter sayısı doğal çıktığı kadar olsun, sabit bir pencereye
    # zorlanmasın; yalnızca gerçekten bozuk/çok kısa bir taslağı (örn. yarıda kesilmiş) eleyecek
    # gevşek bir taban bırakıyoruz.
    if len(paras) < 8:
        problems.append(f"paragraf sayısı {len(paras)} (çok kısa, en az 8 bekleniyor)")
    if hook_n != 1:
        problems.append(f"hook_n {hook_n} (beklenen 1)")
    if chars < 3000:
        problems.append(f"karakter {chars} (çok kısa, en az 3000 bekleniyor)")
    diagrams = vp.parse_diagrams(path)
    kinds = {k for _, k, _, _ in diagrams}
    if len(kinds) < 4:
        problems.append(f"işaret türü {len(kinds)} (en az 4 gerekli): {kinds}")
    if "bag" not in kinds and "BAĞ" not in kinds:
        problems.append("en az 1 [BAĞ] işareti yok")
    for _, kind, _, items in diagrams:
        if kind in ("harita", "HARİTA"):
            # harita.render_route zaten bulunamayan tek tük yeri atlayıp devam ediyor (en az 2 nokta
            # kaldıysa sorun yok); qc de aynı toleransla ölçsün — tek bir obskür yer adı yüzünden
            # koca senaryo "hata"ya düşmesin. Sadece 2'den az yer çözülürse gerçekten sorun var demektir.
            resolved = [it for it in items if harita.locate(it.split(":")[0]) is not None]
            if len(resolved) < 2:
                unresolved = [it.split(":")[0] for it in items if it not in resolved]
                problems.append(f"haritada yeterli yer bulunamadı (çözülen: {len(resolved)}): {unresolved}")
    leftover = [p for p in paras if "[" in p]
    if leftover:
        problems.append(f"okunacak etiket kalmış: {leftover[:2]}")
    if not meta.get("FOTOLAR"):
        problems.append("FOTOLAR boş")
    # 15 Aralık (Furkan: "yapay zeka görselleri konuşulana uymuyor, alakasız görsel giriyor"): bir videoda
    # (17-turkiye-ci-nsi-yet) GÖRSELLER alanı 377 anahtara kadar şişmiş, konuyla hiç alakası olmayan
    # (ör. araba turbo/ECU/karbon parça anahtar kelimeleri) yüzlerce fazladan satır içeriyordu — üretim
    # modelinin bir döngüye girip aynı kalıbı (ör. "ECU2","ECU3"...) art arda üretmesinden kaynaklanıyor.
    # Bu görseller gerçek görüntü havuzuna indirilip paragrafla alakasız sahnelerde çıkabiliyordu.
    gparts = [p for p in (meta.get("GÖRSELLER") or "").split(";") if p.strip()]
    if len(gparts) > 70:
        problems.append(f"GÖRSELLER anormal uzun ({len(gparts)} anahtar, >70 — üretim döngüye girmiş, "
                         "konuyla alakasız anahtar kelimeler sahneye karışabilir)")
    yasak = ["sonuç olarak", "bu bağlamda", "gelin birlikte inceleyelim", "karanlık bir dünya"]
    low = open(path, encoding="utf-8").read().lower()
    for y in yasak:
        if y in low:
            problems.append(f"yasak klişe: {y}")
    if kanal and topic_title:
        try:
            import validate_storyboard as vs
            vok, vproblems = vs.check(path, kanal, topic_title)
            if not vok:
                problems.append(vproblems)
        except Exception as e:
            problems.append(f"validate_storyboard çalışmadı: {e}")
    return (len(problems) == 0), "; ".join(problems)


def generate_and_check(system, user, out_path, previous=None, problems=None, kanal=None, topic_title=None):
    """Nemotron'dan taslak üretir, yazar, qc eder. previous/problems verilirse düzeltme denemesidir.
    NVIDIA kalıcı olarak kullanılamazsa (kredi/kota) nvidia_llm.NvidiaCreditExhausted fırlatır;
    bunu çağıran (main) yakalayıp fallback'e geçer."""
    if previous is not None:
        user = (
            user
            + "\n\n---\n\nÖNCEKİ TASLAK KONTROLDEN GEÇMEDİ. Aşağıdaki SORUNLARI düzelt, biçimi ve tüm "
              "kuralları koru, dosyanın TAM içeriğini (baştan sona) yeniden üret:\n\n"
            + f"SORUNLAR: {problems}\n\nÖNCEKİ TASLAK:\n{previous}"
        )
    content = nvidia_llm.generate(user=user, system=system, max_tokens=16000, temperature=0.8)
    content = re.sub(r"^```[a-z]*\n|\n```$", "", content.strip())
    open(out_path, "w", encoding="utf-8").write(content)
    ok, problems = qc(out_path, kanal=kanal, topic_title=topic_title)
    return content, ok, problems


GORSEL_BEKLEME_SAAT = 5  # Furkan onayı (9 Aralık): karakter/görsel listesi gönderilir, bu kadar
# saat içinde gerçek foto gelirse video onunla, gelmezse eski usul (AI/stok) ile üretilir.


def extract_kisiler(content, topic, kanal):
    """Senaryo metninden gerçek kişi listesi + sahne-tipi görsel ihtiyacını çıkarır (Gemini, metin
    tabanlı; _auto_caption ile aynı http()/model_candidates()/parse_json() altyapısı). GEMINI_API_KEY
    yoksa ya da çağrı başarısız olursa None döner — üretim ASLA bloke edilmez, eski usule düşülür."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return None
    try:
        import script_writer as sw
        prompt = (
            "Aşağıda bir belgesel/suç videosu senaryosu var. Bu olayla ilgili ÖNEMLİ GERÇEK kişileri "
            "çıkar: ana protagonist(ler), suç ortağı/yakın çevre, kurban(lar), görevli (polis/savcı/"
            "hakim), tanık, iş ortağı/rakip, siyasi/kurumsal temsilci (ilgiliyse). Sadece olay akışını "
            "gerçekten etkileyen kişileri listele; sayıyı şişirtmek için isim ekleme.\n\n"
            "Her kişi için şu alanları ver: ad, takma_ad, rol, iliski (ana protagonistle), onem "
            "(1-2 cümle), yas_tahmini (biliniyorsa, yoksa boş), gorsel_kaynagi (nerede otantik "
            "fotoğraf bulunabilir, tahmini kaynak adı), dogrulama (\"doğrulanmış\" ya da \"belirsiz\").\n\n"
            "Ayrıca senaryonun gerektirdiği sahne-tipi görselleri belirle (gerçekten metinde geçenler): "
            "tarihi_fotograf, mekan_bina, belge_kanit, nesne_arsiv (her biri kısa liste).\n\n"
            "Sadece JSON döndür: {\"kisiler\": [...], \"gorsel_ihtiyaclari\": {\"tarihi_fotograf\": [...], "
            "\"mekan_bina\": [...], \"belge_kanit\": [...], \"nesne_arsiv\": [...]}}\n\n"
            f"SENARYO:\n{content[:12000]}"
        )
        payload = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                   "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
        data = None
        last_err = None
        models = sw.model_candidates(key)[:3]
        for model in models:
            try:
                resp = sw.http("POST", f"{sw.API}/models/{model}:generateContent", key, payload)
                data = sw.parse_json(sw.extract_text(resp))
                break
            except Exception as e:
                last_err = f"{model}: {str(e)[:200]}"
                continue
        if not data or not data.get("kisiler"):
            print(f"[karakter tespiti: sonuç yok, eski usule devam] denenen modeller={models} son_hata={last_err}")
            return None
        return data
    except Exception as e:
        print("[karakter tespiti atlandı, eski usule devam]", str(e)[:200])
        return None


def gorsel_mesaji(data, kanal, baslik, medya_rel):
    kisiler = data.get("kisiler") or []
    dogrulanan = [k for k in kisiler if str(k.get("dogrulama", "")).lower().startswith(("doğ", "dog"))]
    belirsiz = [k for k in kisiler if k not in dogrulanan]

    def blok(k):
        satir = f"• {k.get('ad', '')}"
        if k.get("takma_ad"):
            satir += f" ({k['takma_ad']})"
        satir += f" — {k.get('rol', '')}\n  {k.get('onem', '')}"
        if k.get("gorsel_kaynagi"):
            satir += f"\n  kaynak: {k['gorsel_kaynagi']}"
        return satir

    parts = [f"👥 [{kanal}] '{baslik}' için karakter/görsel listesi:"]
    if dogrulanan:
        parts.append("Doğrulanmış kimlikler:\n" + "\n".join(blok(k) for k in dogrulanan))
    if belirsiz:
        parts.append("Kimliği netleşmemiş:\n" + "\n".join(blok(k) for k in belirsiz))
    ihtiyac = data.get("gorsel_ihtiyaclari") or {}
    ek = [f"{ad}: {', '.join(v)}" for ad, v in [
        ("Tarihi fotoğraf", ihtiyac.get("tarihi_fotograf") or []),
        ("Mekan/bina", ihtiyac.get("mekan_bina") or []),
        ("Belge/kanıt", ihtiyac.get("belge_kanit") or []),
        ("Nesne/arşiv", ihtiyac.get("nesne_arsiv") or []),
    ] if v]
    if ek:
        parts.append("Ayrıca gerekebilir:\n" + "\n".join(ek))
    link = f"https://github.com/saitfurkan/yt-otomasyon/tree/main/{medya_rel}/medya"
    parts.append(
        f"Varsa foto/belge gönder (kişi adını caption olarak yaz) — bu klasöre at ya da bota direkt "
        f"gönder:\n{link}\n\n"
        f"{GORSEL_BEKLEME_SAAT} saat içinde gelirse videoya işlenir, gelmezse sistem eski usulüyle "
        "(AI/stok görsel) devam eder; beklemeden şimdi devam etmemi istersen /simdi_yap yaz."
    )
    return "\n\n".join(parts)[:3900]


def check_gorsel_bekleyenler():
    """'gorsel_bekleniyor' durumundaki konularda GORSEL_BEKLEME_SAAT dolduysa render'ı tetikler.
    Hiçbir LLM/API çağrısı yapmaz (ucuz dosya taraması); yüklenen gerçek fotoğraf varsa
    otomatik.py/video_pipeline zaten local_media() ile onu kullanır, yoksa eski usul (AI/stok) işler."""
    for kanal, cfg in CHANNELS.items():
        for f in sorted(glob.glob(os.path.join(cfg["secim_dir"], "*.json"))):
            try:
                d = json.load(open(f, encoding="utf-8"))
            except Exception:
                continue
            if d.get("durum") != "gorsel_bekleniyor" or not d.get("senaryo"):
                continue
            try:
                t0 = datetime.datetime.fromisoformat(d.get("gorsel_bekleme_baslangic", ""))
            except Exception:
                t0 = None
            if t0 and (datetime.datetime.utcnow() - t0) < datetime.timedelta(hours=GORSEL_BEKLEME_SAAT):
                continue
            d["durum"] = "tamam"
            d.pop("gorsel_bekleme_baslangic", None)
            json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            git_commit_push(
                f"Görsel bekleme süresi doldu, render tetikleniyor: {os.path.basename(f)}\n\nCo-Authored-By: run_pipeline.py <noreply@anthropic.com>",
                [f],
            )
            try:
                subprocess.run(
                    ["gh", "api", "-X", "POST",
                     "repos/saitfurkan/yt-otomasyon/actions/workflows/otomatik.yml/dispatches",
                     "-f", "ref=main", "-f", f"inputs[senaryo]={d['senaryo']}", "-f", f"inputs[kanal]={kanal}",
                     "-f", f"inputs[medya_klasoru]={d.get('medya_klasoru', '')}"],
                    check=True, cwd=HERE,
                )
                telegram_say(
                    f"⏱ [{kanal}] {GORSEL_BEKLEME_SAAT} saat doldu, '{d.get('baslik', '')}' için render "
                    "başlatıldı (gelen gerçek görseller varsa kullanılıyor, yoksa eski usul)."
                )
            except Exception as e:
                print("otomatik.yml tetiklenemedi (gorsel bekleme sonu):", e)


def main():
    check_gorsel_bekleyenler()  # yan etki: 5 saati dolan bekleyenleri tetikler; LLM çağırmaz, ucuz
    telegram_intake()  # yan etki: /simdi_yap + bota atilan medya; HICBIR SEYI BEKLETMEZ

    pend = pending_topic()
    if not pend:
        return  # sessizce çık, hiçbir şey yapma

    secim_path, topic, kanal = pend
    hazir_dir = CHANNELS.get(kanal, CHANNELS["mobcog"])["hazir_dir"]

    if not topic.get("medya_klasoru"):
        # Konu ilk kez islenirken: klasoru ac, Telegram'dan haber ver; AMA DURMA, hemen asagida devam et.
        rel = ensure_medya_folder(topic, kanal, os.path.basename(secim_path))
        topic["medya_klasoru"] = rel
        link = f"https://github.com/saitfurkan/yt-otomasyon/tree/main/{rel}/medya"
        telegram_say(
            f"Konu: {topic.get('baslik', '')}\n{topic.get('ozet') or ''}\n\n"
            "Istersen bu klasore ya da dogrudan Telegram'a ek gorsel/kesit atabilirsin; atmazsan sistem "
            "kendi bulduklariyla (Wikimedia Commons, Internet Archive, AI gorsel) devam edecek.\n\n"
            f"Klasor: {rel}/medya\n{link}\n\n"
            "Simdi beklemeden uretmemi istersen Telegram'dan /simdi_yap yaz."
        )
        # not: uretim burada DURMUYOR, asagidaki senaryo yazimina hemen geciyor.

    # İki görev aynı işi yapmasın: hemen "yaziliyor" yap ve pushla.
    topic["durum"] = "yaziliyor"
    topic["yazim_baslangic"] = int(datetime.datetime.now().timestamp())
    topic["deneme_sayisi"] = int(topic.get("deneme_sayisi", 0)) + 1
    json.dump(topic, open(secim_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    git_commit_push(
        f"Senaryo yazımı başladı: {os.path.basename(secim_path)}\n\nCo-Authored-By: run_pipeline.py <noreply@anthropic.com>",
        [secim_path, topic.get("medya_klasoru", "")],
    )

    try:
        system, user = build_prompt(topic, kanal, hazir_dir)

        nn = next_hazir_number(hazir_dir)
        slug = slugify(topic.get("baslik", "konu"))
        out_path = os.path.join(hazir_dir, f"{nn:02d}-{slug}.md")

        baslik = topic.get("baslik", "")
        try:
            content, ok, problems = generate_and_check(system, user, out_path, kanal=kanal, topic_title=baslik)
            # ücretsiz, toplam 3 deneme: ilk + 2 düzeltme. "yasak klişe" gibi hatalar bazen tek
            # düzeltmede de tekrarlanabiliyor; ekstra deneme "hata"ya düşüp elle müdahale
            # gerektiren durumları azaltır.
            for _ in range(2):
                if ok:
                    break
                content, ok, problems = generate_and_check(
                    system, user, out_path, previous=content, problems=problems, kanal=kanal, topic_title=baslik)
        except nvidia_llm.NvidiaCreditExhausted as e:
            if os.path.exists(out_path):
                os.remove(out_path)
            nvidia_llm.fallback_alert(f"run_pipeline.py ({kanal}, {os.path.basename(secim_path)}): {e}", HERE)
            # Otomatik yazım durduruldu; konu "bekliyor"ya döner ki mevcut (manuel/Claude destekli)
            # akış onu normal şekilde yakalasın. "hata" DEĞİL: bu bir kredi/kota durumu, senaryo sorunu değil.
            topic["durum"] = "bekliyor"
            topic["nvidia_fallback"] = str(e)[:300]
            json.dump(topic, open(secim_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            git_commit_push(
                f"NVIDIA kredisi/kota tükendi, konu bekliyor durumuna alındı: {os.path.basename(secim_path)}\n\nCo-Authored-By: run_pipeline.py <noreply@anthropic.com>",
                [secim_path],
            )
            return

        if not ok:
            os.remove(out_path)
            deneme = topic.get("deneme_sayisi", 0) + 1
            topic["deneme_sayisi"] = deneme
            # Her denemenin asil sorun listesi (Telegram'a gitse de gitmese de) log'da da gorunsun:
            # 17 Aralik'tan once bu hicbir yerde goruntulenmiyordu, "neden hep ayni sey oluyor"
            # teshisi imkansizdi (gh Actions log'u sessiz, deneme sayisi 38'e kadar cikmisti).
            print(f"[qc] {kanal} '{baslik}' deneme {deneme}: {problems}", flush=True)
            # 18 Aralik (Furkan: "videolari yapmadin", teshis: ayni konu 38 kez ust uste kontrolden
            # gecemiyor, kanal boylece TAMAMEN tikaniyor cunku baska bekleyen konu yok): belirli bir
            # sayidan sonra "hep ayni sekilde basarisiz oluyorsa sorun muhtemelen duzeltmeyle degil,
            # konunun kendisiyle ilgili" (ornegin MOB&COG icin suc sistemi degil siyasi/diplomatik bir
            # konu secilmis olabilir, boylece kurallardaki zorunlu sartlari hicbir taslak saglayamaz).
            # "Hata olunca durmasin, sorunu cozsun devam etsin" ilkesi burada "ayni duvara sonsuza kadar
            # carpma" degil, "bu konuyu birak, yeni (gecerli) bir konuyla devam et" anlamina geliyor:
            # konuyu iptal edip kanalin konu-onerisi dongusunun yerine taze bir liste gondermesine izin
            # veriyoruz (already_has_pending yalniz 'bekliyor'/'yaziliyor' durumlarina bakiyor).
            if deneme >= 18:
                topic["durum"] = "iptal"
                topic["hata"] = f"{deneme} denemede kontrolden geçemedi (son sorun: {problems})"[:500]
                json.dump(topic, open(secim_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                telegram_say(
                    f"[{kanal}] '{baslik}' konusunu {deneme} denemeden sonra İPTAL ettim — muhtemelen bu "
                    f"konu kanalın kurallarıyla (ör. suç sistemi yerine siyasi/güncel haber) uyuşmuyor, "
                    f"hiçbir taslak kontrolden geçemiyor. Son sorun: {problems}\n\n"
                    "Durmuyorum: bir sonraki konu-önerisi turunda bu kanal için otomatik yeni bir liste "
                    "gelecek."[:1800]
                )
                git_commit_push(
                    f"Konu iptal edildi ({deneme} denemede kontrolden geçemedi, kanal tıkanmasın diye): {os.path.basename(secim_path)}\n\nCo-Authored-By: run_pipeline.py <noreply@anthropic.com>",
                    [secim_path],
                )
                return
            # 14 Aralık (Furkan: "hata olunca durmasın, sorunu çözsün ve devam etsin"): artık
            # belirli bir deneme sayısında kalıcı "hata"ya düşüp konuyu terk etmiyoruz. Her
            # başarısızlıkta "bekliyor"ya dönüp bir sonraki otomatik koşuda yeni bir taslakla
            # tekrar denenir; sadece çok uzadıysa (5'in katları) Telegram'dan bilgi veriyoruz.
            topic["durum"] = "bekliyor"
            topic.pop("hata", None)
            json.dump(topic, open(secim_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            if deneme >= 5 and deneme % 5 == 0:
                telegram_say(
                    f"Not: [{kanal}] '{baslik}' {deneme} denemede de kontrolden geçemedi "
                    f"(son sorun: {problems}). Durmuyorum, yeni taslakla denemeye devam ediyorum."[:1500]
                )
            git_commit_push(
                f"Senaryo kontrolden geçmedi (deneme {deneme}), otomatik tekrar denenecek: {os.path.basename(secim_path)}\n\nCo-Authored-By: run_pipeline.py <noreply@anthropic.com>",
                [secim_path],
            )
            return

        topic["durum"] = "tamam"
        topic["senaryo"] = f"{nn:02d}-{slug}"
        json.dump(topic, open(secim_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        try:
            import validate_storyboard as vs
            vs.record(out_path, kanal, baslik)
        except Exception as e:
            print("validate_storyboard geçmişi güncellenemedi (üretim engellenmedi):", e)
        commit_files = [secim_path, out_path]
        tarihce_path = os.path.join(HERE, "assets", "sahne_gecmisi.json")
        if os.path.exists(tarihce_path):
            commit_files.append(tarihce_path)

        # Karakter tespiti + görsel bekleme (Furkan onayı, 9 Aralık): senaryo yazımı durmadı (üstte
        # "tamam" zaten yazıldı); yalnızca RENDER, gerçek foto gelsin diye GORSEL_BEKLEME_SAAT kadar
        # ertelenir. Tespit başarısız/kapalıysa (GEMINI_API_KEY yok, hata vb.) hiçbir şey değişmez,
        # render eskisi gibi hemen tetiklenir.
        kisiler_data = None
        try:
            kisiler_data = extract_kisiler(content, topic, kanal)
        except Exception as e:
            print("[karakter tespiti hata, eski usule devam]", str(e)[:150])

        bekletildi = False
        if kisiler_data:
            try:
                medya_dir = os.path.join(HERE, topic.get("medya_klasoru", ""), "medya")
                os.makedirs(medya_dir, exist_ok=True)
                kisiler_path = os.path.join(medya_dir, "kisiler.json")
                ihtiyac_path = os.path.join(medya_dir, "gorsel_ihtiyaclari.json")
                json.dump(kisiler_data.get("kisiler") or [], open(kisiler_path, "w", encoding="utf-8"),
                          ensure_ascii=False, indent=1)
                json.dump(kisiler_data.get("gorsel_ihtiyaclari") or {}, open(ihtiyac_path, "w", encoding="utf-8"),
                          ensure_ascii=False, indent=1)
                topic["durum"] = "gorsel_bekleniyor"
                topic["gorsel_bekleme_baslangic"] = datetime.datetime.utcnow().isoformat()
                json.dump(topic, open(secim_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                git_commit_push(
                    f"Senaryo (Nemotron, {kanal}): {nn:02d}-{slug} — karakter/görsel bekleniyor "
                    f"({GORSEL_BEKLEME_SAAT}s)\n\nCo-Authored-By: run_pipeline.py <noreply@anthropic.com>",
                    commit_files + [kisiler_path, ihtiyac_path],
                )
                telegram_say(gorsel_mesaji(kisiler_data, kanal, baslik, topic.get("medya_klasoru", "")))
                bekletildi = True
            except Exception as e:
                print("[gorsel bekleme kurulamadı, eski usule devam]", str(e)[:150])
                topic["durum"] = "tamam"  # geri al, aşağıda normal akışla devam

        if bekletildi:
            return  # render burada tetiklenmiyor; check_gorsel_bekleyenler() süre dolunca tetikler

        git_commit_push(
            f"Senaryo (Nemotron, {kanal}): {nn:02d}-{slug}\n\nCo-Authored-By: run_pipeline.py <noreply@anthropic.com>",
            commit_files,
        )

        subprocess.run(
            ["gh", "api", "-X", "POST",
             "repos/saitfurkan/yt-otomasyon/actions/workflows/otomatik.yml/dispatches",
             "-f", "ref=main", "-f", f"inputs[senaryo]={nn:02d}-{slug}", "-f", f"inputs[kanal]={kanal}",
             "-f", f"inputs[medya_klasoru]={topic.get('medya_klasoru', '')}"],
            check=True, cwd=HERE,
        )
    except Exception as e:
        deneme = topic.get("deneme_sayisi", 0) + 1
        topic["deneme_sayisi"] = deneme
        # 14 Aralık (Furkan: "hata olunca durmasın, sorunu çözsün ve devam etsin"): kalıcı
        # "hata"ya düşürmüyoruz, her zaman "bekliyor"ya dönüp tekrar dener.
        topic["durum"] = "bekliyor"
        topic.pop("hata", None)
        json.dump(topic, open(secim_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        if deneme >= 5 and deneme % 5 == 0:
            telegram_say(
                f"Not: [{kanal}] {deneme} denemede de başarısız:\n"
                f"{topic.get('baslik', '')}\n\nHata: {e}\n\nDurmuyorum, tekrar deniyorum."[:1500]
            )
        git_commit_push(
            f"run_pipeline hata (deneme {deneme}), otomatik tekrar denenecek: {os.path.basename(secim_path)}\n\nCo-Authored-By: run_pipeline.py <noreply@anthropic.com>",
            [secim_path],
        )


if __name__ == "__main__":
    main()
