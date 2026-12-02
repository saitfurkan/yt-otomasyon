"""Bir videonun A/B kapaklarını (B, C) yeniden üret: özgür lisanslı ham fotoğraf + kişi fotoğrafı ile farklı stiller."""
import os
import commons
import kisiler
import video_pipeline as vp

vid = os.environ["VID"]
q = os.environ.get("SORGU", "Istanbul police car night")
kisi = [x.strip() for x in os.environ.get("KISI", "").split(",") if x.strip()]
tb, tc = os.environ.get("YAZI_B", ""), os.environ.get("YAZI_C", "")
m = commons.fetch_map([("bg", q, False)], "/tmp/abbg", per_query=2)
bg = (m.get("bg") or [{}])[0].get("path")
print("arka plan:", bg)
ppl = [p for p in (kisiler.auto(k) or kisiler.find(k) for k in kisi) if p]
print("kişiler:", ppl)
d = os.path.join("ab", vid)
os.makedirs(d, exist_ok=True)
vp.make_thumbnail_alt("serit", bg, tb, os.path.join(d, "b.jpg"), people=ppl[:1])
vp.make_thumbnail_alt("cerceve", bg, tc, os.path.join(d, "c.jpg"), people=ppl[:1])
print("tamam")
