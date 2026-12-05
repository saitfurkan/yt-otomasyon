#!/usr/bin/env python3
"""Cowork / zamanlanmış görev koruması.

Bu script, Claude kotası harcamadan "bekliyen bir senaryo var mı" kontrolü yapar.
- konular/secim/ içinde "durum": "bekliyor" olan dosya YOKSA: hiçbir API/LLM çağrısı
  yapmadan, hiçbir çıktı basmadan, hemen (exit 0) çıkar. Zamanlanmış görevler bu yüzden
  yalnızca `python run_pipeline.py` çalıştırmalı; repoyu baştan taramaya, dosya dosya
  okumaya gerek yok.
- Bekleyen bir konu VARSA: durumunu "yaziliyor" yapar, docs/ana_prompt.md ve
  docs/senaryo_kurallari.md kurallarına göre senaryoyu ÜCRETSİZ NVIDIA Nemotron 3 Ultra
  ile (nvidia_llm.py) yazdırır, otomasyonun okuduğu kontrol komutuyla (video_pipeline +
  harita) doğrular, geçerse hazir/NN-ad.md olarak kaydedip commit/push eder ve
  otomatik.yml workflow'unu tetikler. Kontrolden geçmezse secim dosyasına "hata" yazar,
  hiçbir şeyi otomasyona sokmaz.

Mevcut Telegram/konu seçim akışını ya da otomatik.py/video_pipeline.py üretim hattını
DEĞİŞTİRMEZ; yalnızca "senaryoyu kim yazıyor" adımına ücretsiz bir alternatif ekler.
"""
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SECIM_DIR = os.path.join(HERE, "konular", "secim")
HAZIR_DIR = os.path.join(HERE, "hazir")


def pending_topic():
    """En eski "bekliyor" durumundaki seçim dosyasını döner, yoksa None."""
    if not os.path.isdir(SECIM_DIR):
        return None
    cands = []
    for f in sorted(glob.glob(os.path.join(SECIM_DIR, "*.json"))):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        if d.get("durum") == "bekliyor":
            cands.append((os.path.getmtime(f), f, d))
    if not cands:
        return None
    cands.sort(key=lambda x: x[0])
    return cands[0][1], cands[0][2]


def sh(*args):
    subprocess.run(args, check=True, cwd=HERE)


def git_commit_push(message, files):
    subprocess.run(["git", "add", *files], check=True, cwd=HERE)
    r = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=HERE)
    if r.returncode == 0:
        return  # değişiklik yok
    sh("git", "commit", "-m", message)
    sh("git", "push", "origin", "main")


def next_hazir_number():
    best = 0
    for f in os.listdir(HAZIR_DIR):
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


def son_hazirlar(n=3):
    files = sorted(glob.glob(os.path.join(HAZIR_DIR, "*.md")),
                    key=lambda p: int(re.match(r"\d+", os.path.basename(p)).group()) if re.match(r"\d+", os.path.basename(p)) else 0)
    out = []
    for f in files[-n:]:
        out.append(f"### {os.path.basename(f)}\n" + open(f, encoding="utf-8").read()[:4000])
    return "\n\n".join(out)


def build_prompt(topic):
    ana_prompt = open(os.path.join(HERE, "docs", "ana_prompt.md"), encoding="utf-8").read()
    kurallar = open(os.path.join(HERE, "docs", "senaryo_kurallari.md"), encoding="utf-8").read()
    kaynak_dosya = topic.get("dosya", "")
    kaynak_metin = ""
    if kaynak_dosya and os.path.exists(os.path.join(HERE, kaynak_dosya)):
        kaynak_metin = open(os.path.join(HERE, kaynak_dosya), encoding="utf-8").read()
    ad = os.path.splitext(os.path.basename(kaynak_dosya))[0] if kaynak_dosya else ""
    kaynak_kaynaklari = ""
    kp = os.path.join(HERE, "konular", "kaynaklar", f"{ad}.md")
    if ad and os.path.exists(kp):
        kaynak_kaynaklari = open(kp, encoding="utf-8").read()

    system = (
        ana_prompt
        + "\n\n---\n\n"
        + kurallar
        + "\n\n---\n\nAŞAĞIDA SON 3 SENARYO ÖRNEĞİ VAR; AÇILIŞ KALIBINI, BENZETMEYİ, GEÇİŞ CÜMLELERİNİ "
          "VE ANLATIM YAPISINI TEKRARLAMA, yalnızca biçim/uzunluk/etiket kurallarına örnek olarak kullan:\n\n"
        + son_hazirlar(3)
    )
    user = (
        f"KONU BAŞLIĞI: {topic.get('baslik', '')}\n"
        f"ÖZET: {topic.get('ozet') or topic.get('baslik', '')}\n\n"
        f"ÖNERİ DOSYASI İÇERİĞİ:\n{kaynak_metin}\n\n"
        f"KAYNAK ARAŞTIRMA NOTLARI:\n{kaynak_kaynaklari}\n\n"
        "GÖREV: Yukarıdaki ANA PROMPT ve senaryo_kurallari.md'ye harfiyen uyarak, Modül 2 (senaryo/okuma "
        "metni), Modül 3 (KURGU TABLOSU) ve Modül 4 (META + SHORTS) içeren TEK bir Markdown dosyası üret. "
        "Çıktı DOĞRUDAN hazir/NN-ad.md dosyasının tam içeriği olmalı: üstte META satırları (BAŞLIK, BAŞLIK B, "
        "BAŞLIK C, KAPAK, KAPAK B, AÇIKLAMA, KİŞİLER, FOTOLAR, GÖRSELLER, KANCA, ARAMA, ETİKETLER), sonra "
        "'## OKUMA METNİ', sonra '## KURGU TABLOSU', sonra '## Kaynaklar' (araştırma notlarındaki linkler), "
        "sonra '## SHORTS'. Başka hiçbir açıklama, giriş cümlesi veya kod bloğu ekleme; sadece dosya içeriğini yaz."
    )
    return system, user


def qc(path):
    """Orijinal kontrol komutunun otomasyon sürümü. (paragraf, hook, karakter, işaret, harita, fotolar)"""
    import video_pipeline as vp
    import harita
    try:
        meta, paras, hook_n = vp.parse_script(path)
    except Exception as e:
        return False, f"parse_script hatası: {e}"
    chars = sum(len(x) for x in paras)
    problems = []
    if not (16 <= len(paras) <= 24):
        problems.append(f"paragraf sayısı {len(paras)} (beklenen 16-24)")
    if hook_n != 1:
        problems.append(f"hook_n {hook_n} (beklenen 1)")
    if not (7000 <= chars <= 12000):
        problems.append(f"karakter {chars} (beklenen 7000-12000)")
    diagrams = vp.parse_diagrams(path)
    kinds = {k for _, k, _, _ in diagrams}
    if len(kinds) < 4:
        problems.append(f"işaret türü {len(kinds)} (en az 4 gerekli): {kinds}")
    if "bag" not in kinds and "BAĞ" not in kinds:
        problems.append("en az 1 [BAĞ] işareti yok")
    for _, kind, _, items in diagrams:
        if kind in ("harita", "HARİTA"):
            for it in items:
                yer = it.split(":")[0]
                if harita.locate(yer) is None:
                    problems.append(f"harita'da bulunamayan yer: {yer}")
    leftover = [p for p in paras if "[" in p]
    if leftover:
        problems.append(f"okunacak etiket kalmış: {leftover[:2]}")
    if not meta.get("FOTOLAR"):
        problems.append("FOTOLAR boş")
    yasak = ["sonuç olarak", "bu bağlamda", "gelin birlikte inceleyelim", "karanlık bir dünya"]
    low = open(path, encoding="utf-8").read().lower()
    for y in yasak:
        if y in low:
            problems.append(f"yasak klişe: {y}")
    return (len(problems) == 0), "; ".join(problems)


def main():
    pend = pending_topic()
    if not pend:
        return  # sessizce çık, hiçbir şey yapma

    secim_path, topic = pend

    # İki görev aynı işi yapmasın: hemen "yaziliyor" yap ve pushla.
    topic["durum"] = "yaziliyor"
    json.dump(topic, open(secim_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    git_commit_push(
        f"Senaryo yazımı başladı: {os.path.basename(secim_path)}\n\nCo-Authored-By: run_pipeline.py <noreply@anthropic.com>",
        [secim_path],
    )

    try:
        system, user = build_prompt(topic)
        import nvidia_llm
        content = nvidia_llm.generate(user=user, system=system, max_tokens=16000, temperature=0.8)
        content = re.sub(r"^```[a-z]*\n|\n```$", "", content.strip())

        nn = next_hazir_number()
        slug = slugify(topic.get("baslik", "konu"))
        out_path = os.path.join(HAZIR_DIR, f"{nn:02d}-{slug}.md")
        open(out_path, "w", encoding="utf-8").write(content)

        ok, problems = qc(out_path)
        if not ok:
            os.remove(out_path)
            topic["durum"] = "hata"
            topic["hata"] = f"Nemotron taslağı kontrolden geçmedi: {problems}"[:500]
            json.dump(topic, open(secim_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            git_commit_push(
                f"Senaryo kontrolden geçmedi: {os.path.basename(secim_path)}\n\nCo-Authored-By: run_pipeline.py <noreply@anthropic.com>",
                [secim_path],
            )
            return

        topic["durum"] = "tamam"
        topic["senaryo"] = f"{nn:02d}-{slug}"
        json.dump(topic, open(secim_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        git_commit_push(
            f"Senaryo (Nemotron): {nn:02d}-{slug}\n\nCo-Authored-By: run_pipeline.py <noreply@anthropic.com>",
            [secim_path, out_path],
        )

        subprocess.run(
            ["gh", "api", "-X", "POST",
             "repos/saitfurkan/yt-otomasyon/actions/workflows/otomatik.yml/dispatches",
             "-f", "ref=main", "-f", f"inputs[senaryo]={nn:02d}-{slug}"],
            check=True, cwd=HERE,
        )
    except Exception as e:
        topic["durum"] = "hata"
        topic["hata"] = str(e)[:500]
        json.dump(topic, open(secim_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        git_commit_push(
            f"run_pipeline hata: {os.path.basename(secim_path)}\n\nCo-Authored-By: run_pipeline.py <noreply@anthropic.com>",
            [secim_path],
        )


if __name__ == "__main__":
    main()
