"""Ücretsiz klon ses (Furkan, 3 Aralık 2026: "kredi almayacağız, sesimi sen klonla").

ElevenLabs kredisi yetmediğinde otomatik.py bunu kullanır. Açık kaynak Chatterbox Multilingual modeli (Resemble AI,
MIT lisansı, Türkçe destekli) GitHub sunucusunda, CPU üzerinde, ücretsiz çalışır. Örnek ses: .tts önbelleğindeki
önceki videoların (Furkan'ın klon sesi) temiz bir parçası. Furkan Telegram'dan kendi kaydını gönderirse
(.tts/referans.wav) o kullanılır.

Model ve bağımlılıkları ana ortamı bozmasın diye ayrı bir sanal ortama kurulur (/tmp/cbv).
"""
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, ".tts")
VENV = os.environ.get("CB_VENV", "/tmp/cbv")
PY = os.path.join(VENV, "bin", "python")

PKGS = [
    ["torch==2.6.0", "torchaudio==2.6.0", "--index-url", "https://download.pytorch.org/whl/cpu"],
    ["--no-deps", "chatterbox-tts==0.1.4"],
    ["librosa==0.11.0", "s3tokenizer", "transformers==4.46.3", "diffusers==0.29.0", "huggingface_hub==0.25.2",
     "resemble-perth==1.0.1", "conformer==0.3.2", "safetensors==0.5.3", "numpy<2.3", "soundfile"],
]


def log(*a):
    print("[bedava ses]", *a, flush=True)


def ensure_env():
    if os.path.exists(PY) and subprocess.run([PY, "-c", "import chatterbox.mtl_tts"], capture_output=True).returncode == 0:
        return
    subprocess.run([sys.executable, "-m", "venv", VENV], check=True)
    subprocess.run([PY, "-m", "pip", "install", "-q", "-U", "pip"], check=True)
    for p in PKGS:
        log("kuruluyor:", " ".join(p)[:120])
        subprocess.run([PY, "-m", "pip", "install", "-q"] + p, check=True)
    subprocess.run([PY, "-c", "import chatterbox.mtl_tts"], check=True)


def reference(workdir):
    """Örnek ses: Furkan'ın kendi kaydı varsa o; yoksa önbellekteki en yeni ElevenLabs çıktısından 15 sn."""
    out = os.path.join(workdir, "referans.wav")
    own = os.path.join(CACHE, "referans.wav")
    oto = os.path.join(CACHE, "referans_oto.wav")      # ilk seçilen örnek sabit kalsın (sonraki ücretsiz çıktılar örnek olmasın)
    if not os.path.exists(own) and os.path.exists(oto):
        import shutil
        shutil.copy(oto, out)
        log("örnek ses: kayıtlı referans_oto.wav")
        return out
    cands = [own] if os.path.exists(own) else []
    cands += sorted(glob.glob(os.path.join(CACHE, "ses_*_0.mp3")) + glob.glob(os.path.join(CACHE, "*.mp3")),
                    key=os.path.getmtime, reverse=True)
    for src in cands:
        try:
            d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src],
                                     capture_output=True, text=True).stdout.strip())
        except ValueError:
            continue
        if d < 12:
            continue
        start = 0 if src == own else min(8.0, d - 16)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(max(0, start)), "-t", "15", "-i", src,
                        "-ac", "1", "-ar", "24000", "-af", "loudnorm=I=-18:TP=-2", out], check=True)
        log("örnek ses:", os.path.basename(src), f"({d:.0f} sn kaynaktan 15 sn)")
        if src != own:
            import shutil
            shutil.copy(out, oto)
        return out
    raise RuntimeError("Klon için örnek ses bulunamadı (.tts önbelleği boş). Telegram'dan 20-30 sn ses kaydı gönder.")


def chunks(par, limit=220):
    """Paragrafı cümlelere böl; kısa cümleleri birleştir (model uzun metinde sapıtabiliyor)."""
    sents = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", par) if s.strip()]
    out, cur = [], ""
    for s in sents:
        if cur and len(cur) + len(s) + 1 > limit:
            out.append(cur)
            cur = s
        else:
            cur = (cur + " " + s).strip()
    if cur:
        out.append(cur)
    return out


WORKER = r'''
import json, sys, torch, torchaudio as ta
_load = torch.load
torch.load = lambda *a, **k: _load(*a, **{**k, "map_location": k.get("map_location") or "cpu"})   # model GPU'da kaydedilmiş olabilir
torch.set_num_threads(max(1, __import__("os").cpu_count()))
from chatterbox.mtl_tts import ChatterboxMultilingualTTS
job = json.load(open(sys.argv[1]))
m = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
m.prepare_conditionals(job["ref"], exaggeration=job["exag"])
for i, (txt, out) in enumerate(job["items"]):
    best = None
    for k in range(3):
        torch.manual_seed(1234 + k)
        wav = m.generate(txt, language_id="tr", exaggeration=job["exag"], cfg_weight=job["cfg"], temperature=0.75)
        dur = wav.shape[-1] / m.sr
        # Türkçe sakin anlatım: saniyede ~10-17 karakter. Çok uzun ya da kısa çıktı = model sapıttı, tekrar dene.
        ok = len(txt) / 24 < dur < len(txt) / 7 + 1.5
        if best is None or ok:
            best = wav
        if ok:
            break
        print(f"  tekrar ({k + 1}): {dur:.1f} sn / {len(txt)} karakter", flush=True)
    ta.save(out + ".tmp.wav", best, m.sr)
    __import__("os").replace(out + ".tmp.wav", out)   # yarım dosya önbelleğe girmesin
    print(f"{i + 1}/{len(job['items'])} {dur:.1f} sn", flush=True)
'''


def synth_all(paras, workdir):
    """Her paragraf için bir mp3. otomatik.py'deki et.synth_all ile aynı dönüş: (dosyalar, harcanan kredi=0)."""
    ensure_env()
    os.makedirs(workdir, exist_ok=True)
    ref = reference(workdir)
    parts = os.path.join(workdir, "bedava")
    os.makedirs(parts, exist_ok=True)
    keep = os.path.join(CACHE, "bedava")             # okunan parçalar kalıcı önbellekte: iş yarıda kalırsa baştan okunmaz
    os.makedirs(keep, exist_ok=True)
    import hashlib
    exag, cfg = float(os.environ.get("CB_EXAG", "0.45")), float(os.environ.get("CB_CFG", "0.4"))
    refkey = hashlib.sha1(open(ref, "rb").read()).hexdigest()[:10]
    items, plan = [], []
    for pi, p in enumerate(paras):
        p = re.sub(r"\[[^\]]*\]", " ", p)                # duygu etiketleri / işaretler okunmasın
        p = re.sub(r"\s+", " ", p).strip()
        names = []
        for ci, c in enumerate(chunks(p)):
            f = os.path.join(keep, hashlib.sha1(f"{refkey}|{exag}|{cfg}|{c}".encode()).hexdigest()[:20] + ".wav")
            if not os.path.exists(f):
                items.append([c, f])
            names.append(f)
        plan.append(names)
    job = os.path.join(workdir, "bedava_is.json")
    json.dump({"ref": ref, "items": items, "exag": exag, "cfg": cfg}, open(job, "w"), ensure_ascii=False)
    wk = os.path.join(workdir, "bedava_worker.py")
    open(wk, "w").write(WORKER)
    log(f"{len(items)} parça seslendiriliyor (CPU, ücretsiz; {sum(len(x) for x in plan) - len(items)} parça önbellekten)")
    if items:
        subprocess.run([PY, wk, job], check=True)
    files = []
    for pi, names in enumerate(plan):
        lst = os.path.join(parts, f"p{pi:03d}.txt")
        sil = os.path.join(parts, "sus.wav")
        if not os.path.exists(sil):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                            "-t", "0.22", sil], check=True)
        with open(lst, "w") as fh:
            for n in names:
                fh.write(f"file '{n}'\nfile '{sil}'\n")
        out = os.path.join(workdir, f"bedava{pi:03d}.mp3")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                        "-af", "highpass=f=70,loudnorm=I=-16:TP=-1.5", "-ar", "44100", "-b:a", "192k", out], check=True)
        files.append(out)
    return files, 0


def sample(files, out, sec=30):
    """Telegram'a gönderilecek kısa örnek."""
    lst = out + ".txt"
    with open(lst, "w") as fh:
        for f in files[:4]:
            fh.write(f"file '{f}'\n")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-t", str(sec),
                    "-b:a", "128k", out], check=True)
    return out
