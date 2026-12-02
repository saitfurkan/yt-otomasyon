"""Bir videonun A/B kapaklarını yeniden üret: özgür lisanslı ham fotoğraf + kişi fotoğrafı ile farklı stiller.
Ortam değişkenleri:
  VID      YouTube video kimliği (kapaklar ab/<VID>/ altına yazılır)
  KANAL    mobcog | noxa (video_pipeline içe aktarılmadan önce okunur)
  SORGU    B (ve YAZI_A verilmişse A) arka planı için Commons aramaları; "A sorguları || B sorguları" biçiminde
           ayrı verilebilir, her grupta '|' ile yedek aramalar
  KISI     virgülle kişi adları (ilki kapakta)
  FOTO     özgür fotoğrafı olmayan kişi için resmî/basın fotoğrafı: "Ad Soyad=https://... | Kaynak, tarih"
  YAZI_A   verilirse A kapağı da (MOB&COG düzeni) üretilir
  YAZI_B, YAZI_C"""
import os

import commons
import kisiler
import video_pipeline as vp

vid = os.environ["VID"]
q = os.environ.get("SORGU", "Istanbul police car night")
kisi = [x.strip() for x in os.environ.get("KISI", "").split(",") if x.strip()]
ta, tb, tc = os.environ.get("YAZI_A", ""), os.environ.get("YAZI_B", ""), os.environ.get("YAZI_C", "")

foto = os.environ.get("FOTO", "").strip()
if foto:
    nm, _, rest = foto.partition("=")
    url, _, src = rest.partition("|")
    print("resmî fotoğraf:", kisiler.from_url(nm.strip(), url.strip(), src.strip()))


def bg(group, key, raw=False):
    for i, qq in enumerate([x.strip() for x in group.split("|") if x.strip()]):
        m = commons.fetch_map([(f"{key}{i}", qq, False)], "/tmp/abbg", per_query=1)
        got = m.get(f"{key}{i}") or []
        if got:
            p = got[0]["path"]
            print(f"arka plan {key}: {qq} -> {got[0]['credit']}")
            r = p[:-4] + "_raw.jpg"
            return r if raw and os.path.exists(r) else p
    return None


qa, _, qb = q.partition("||") if "||" in q else (q, "", q)
ppl = [p for p in (kisiler.auto(k) or kisiler.find(k) for k in kisi) if p]
print("kişiler:", ppl)
d = os.path.join("ab", vid)
os.makedirs(d, exist_ok=True)
bgb = bg(qb, "b")
if ta:
    bga = bg(qa, "a", raw=True) or bgb
    vp.make_thumbnail(bga, ta, os.path.join(d, "a.jpg"), people=ppl[:1], style="klasik")
vp.make_thumbnail_alt("serit", bgb, tb, os.path.join(d, "b.jpg"), people=ppl[:1])
vp.make_thumbnail_alt("cerceve", bgb, tc, os.path.join(d, "c.jpg"), people=ppl[:1])
print("tamam")
