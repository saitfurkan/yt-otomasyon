"""Noxa uçtan uca deneme (ücretsiz): İngilizce örnek senaryoyu espeak ile okur, tüm hattı KANAL=noxa ile çalıştırır.
ElevenLabs ve ücretli görsel servisi KULLANILMAZ."""
import os, re, subprocess
os.environ["KANAL"] = "noxa"
import video_pipeline as vp
src = "noxa/deneme.md"
meta, paras, hook_n = vp.parse_script(src)
open("_selftest.txt", "w", encoding="utf-8").write(" ".join(paras))
subprocess.run(["espeak-ng", "-v", "en-us", "-s", "155", "-f", "_selftest.txt", "-w", "_selftest.wav"], check=True)
info = vp.render_all(src, ["_selftest.wav"], None, "_out", "_work", shorts_count=1)
print("SONUC", info["minutes"], "dk", [s["file"] for s in info["shorts"]], "ai", vp.AI_STATE, "qa", info.get("qa"))
