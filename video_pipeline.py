"""Son Tanık: ses + senaryo -> tam video (kanca + ident + ana içerik + altyazı + filigran),
kapak resmi ve Shorts. Sadece ffmpeg, Pillow ve (kelime zamanları için) faster-whisper kullanır.
Dışarıya bağlanan yerler: Pexels (görüntü), Gemini (arama kelimeleri, isteğe bağlı)."""
import base64
import difflib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kanal
EN = kanal.LANG == "en"
if EN:
    import dil
FONT_SANS = "DejaVu Sans"
FONT_BOLD_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf"
FONT_SERIF_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
_FD = os.path.join(HERE, "fonts")
FONT_HEAD = os.path.join(_FD, "Anton-Regular.ttf") if os.path.exists(os.path.join(_FD, "Anton-Regular.ttf")) else FONT_BOLD_PATH
FONT_LABEL = os.path.join(_FD, "BebasNeue-Regular.ttf") if os.path.exists(os.path.join(_FD, "BebasNeue-Regular.ttf")) else FONT_BOLD_PATH
FONT_CINZEL = os.path.join(_FD, "Montserrat.ttf")
FONT_ELEGANT = os.path.join(_FD, "AbrilFatface-Regular.ttf") if os.path.exists(os.path.join(_FD, "AbrilFatface-Regular.ttf")) else FONT_SERIF_BOLD
IDENT_SECONDS = 6.0
try:        # giriş süresi sabit intro dosyasından okunur (Furkan'ın yeni kısa girişi 3 sn)
    _fi = kanal.INTRO
    if os.path.exists(_fi) and not os.environ.get("ESKI_INTRO"):
        import subprocess as _sp
        IDENT_SECONDS = round(float(_sp.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", _fi],
                                            capture_output=True, text=True).stdout.strip()), 2) or 6.0
except Exception:
    IDENT_SECONDS = 6.0
END_TAIL = 3.0          # kapanış cümlesinden sonra görüntü ve fon müziği 3 sn'de yavaşça kararıp susar
UA = "Mozilla/5.0 (X11; Linux x86_64)"
GENERIC_QUERIES = []    # Alakasız genel stok video (yağmurlu cam, boş koridor vb.) tamamen kapatıldı


def log(*a):
    print(*a, flush=True)


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError("komut hatası: " + " ".join(cmd[:6]) + " ...\n" + (r.stderr or "")[-1500:])
    return r


def probe_size(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip().split(",")
    return int(out[0]), int(out[1])


def duration(path):
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path])
    return float(r.stdout.strip())


def tr_lower(s):
    if EN:
        return s.lower()
    return s.replace("İ", "i").replace("I", "ı").lower()


def norm_word(w):
    t = re.sub(r"[^\w]", "", tr_lower(w))
    if EN and t.isdigit() and len(t) <= 6:
        return dil.norm_digit(t)
    if t.isdigit() and len(t) <= 6:           # Whisper rakamla yazarsa tek kelimelik okunuşa çevir (90 -> doksan)
        try:
            ww = tr_num_words(int(t))
            if ww and " " not in ww.strip():
                return tr_lower(ww)
        except Exception:
            pass
    return t



_ONES = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
_TENS = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]


def tr_num_words(n):
    """Tam sayıyı Türkçe okunuşa çevirir (üç yüz yetmiş bir; bir milyon iki yüz elli bin)."""
    if n == 0:
        return "sıfır"
    out = []
    for big, name in ((10 ** 9, "milyar"), (10 ** 6, "milyon")):
        q, n = divmod(n, big)
        if q:
            out.append(tr_num_words(q) + " " + name)
    if n == 0:
        return " ".join(out)
    th, rest = divmod(n, 1000)
    if th:
        out.append(("" if th == 1 else tr_num_words(th) + " ") + "bin")
    h, rest = divmod(rest, 100)
    if h:
        out.append(("" if h == 1 else _ONES[h] + " ") + "yüz")
    t, o = divmod(rest, 10)
    if t:
        out.append(_TENS[t])
    if o:
        out.append(_ONES[o])
    return " ".join(out)


_ORD_SUFFIX = {"bir": "birinci", "iki": "ikinci", "üç": "üçüncü", "dört": "dördüncü", "beş": "beşinci", "altı": "altıncı",
               "yedi": "yedinci", "sekiz": "sekizinci", "dokuz": "dokuzuncu", "on": "onuncu", "yirmi": "yirminci", "otuz": "otuzuncu",
               "kırk": "kırkıncı", "elli": "ellinci", "altmış": "altmışıncı", "yetmiş": "yetmişinci", "seksen": "sekseninci",
               "doksan": "doksanıncı", "yüz": "yüzüncü", "bin": "bininci"}


def spoken_numbers(text):
    """Rakamları okunuşa çevirir (hizalama ve altyazı için); ekranda/Telegram'da rakamlar kalır."""
    if EN:
        return dil.spoken_numbers(text)
    def ordinal(m):
        words = tr_num_words(int(m.group(1))).split()
        words[-1] = _ORD_SUFFIX.get(words[-1], words[-1])
        return " ".join(words) + m.group(2)
    text = re.sub(r"\b\d{1,3}(?:\.\d{3})+(?![\d.,])", lambda m: m.group(0).replace(".", ""), text)   # 1.500 -> 1500
    text = re.sub(r"\b(\d{1,6})\.(\s+)(?=[a-zçğıöşü])", ordinal, text)
    text = re.sub(r"\b(\d{1,3})\.(\s+)(?=(?:Lig|Dünya|Dönem|Bölge|Sınıf|Gün|Hafta|Tur|Kat|Yüzyıl|Sayfa|Madde|Cumhuriyet|Kitap|Sezon)\b)", ordinal, text)
    text = re.sub(r"\b0-0\b", "sıfır sıfır", text)
    # saat: 21.30 / 21:30 -> "yirmi bir otuz" (ekler korunur)
    def _clock(m):
        h, mi = int(m.group(1)), m.group(2)
        return tr_num_words(h) + ("" if mi == "00" else " " + tr_num_words(int(mi)))
    text = re.sub(r"\b([01]?\d|2[0-3])[.:]([0-5]\d)(?!\d)", _clock, text)
    # skor ve aralık: 2-1 / 8-12 -> "iki bir" / "sekiz on iki" (konuşma dilindeki okunuş)
    text = re.sub(r"\b(\d{1,3})\s?[-–]\s?(\d{1,3})\b", lambda m: tr_num_words(int(m.group(1))) + " " + m.group(2), text)
    # yüzde ve para birimleri: %40 -> "yüzde 40", 16 TL -> "16 lira"
    text = re.sub(r"%\s?(\d)", r"yüzde \1", text)
    text = re.sub(r"(\d)\s?TL\b", r"\1 lira", text)
    text = re.sub(r"\bTL\b", "lira", text)
    text = re.sub(r"\$\s?(\d+(?:[.,]\d+)*)((?:\s+(?:bin|milyon|milyar))?)", r"\1\2 dolar", text)
    text = re.sub(r"€\s?(\d+(?:[.,]\d+)*)((?:\s+(?:bin|milyon|milyar))?)", r"\1\2 euro", text)
    text = re.sub(r"\b(\d+),5\b", lambda m: tr_num_words(int(m.group(1))) + " buçuk", text)
    text = re.sub(r"\b(\d+),(\d)\b", lambda m: tr_num_words(int(m.group(1))) + " virgül " + tr_num_words(int(m.group(2))), text)

    def card(m):
        w = tr_num_words(int(m.group(1)))
        suf = m.group(2) or ""
        before = m.string[:m.start()].rstrip()
        if not before or before[-1] in ".!?:":
            w = w[:1].upper() + w[1:] if not w.startswith("i") else "İ" + w[1:]
        return w + suf.lstrip("'’")
    text = re.sub(r"\b(\d{1,12})(['’][a-zçğıöşü]+)?(?![\d])", card, text)
    return text


# ------------------------------------------------------------------ senaryo
def parse_diagrams(path):
    """Senaryodaki [ŞEMA: Başlık | A > B > C] ve [PİRAMİT: ...] işaretleri: [(paragraf_no, tür, başlık, öğeler)].
    paragraf_no, parse_script'in döndürdüğü temiz paragraf listesine göredir; tek başına duran işaret sonraki paragrafa bağlanır."""
    import grafik
    txt = open(path, encoding="utf-8").read()
    m = re.search(r"## OKUMA METNİ\s*\n(.*?)(?=\n## |\Z)", txt, re.S)
    body = m.group(1) if m else txt
    out, pending, n = [], [], 0
    for p in [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]:
        if p.startswith(("[SON TANIK", "[NOXA INTRO", "[MOB&COG")):
            continue
        tags = [grafik.parse_tag(k, b) for k, b in grafik.SEMA_RE.findall(p)]
        rest = re.sub(r"\[[^\]]*\]", "", p).strip()
        if not rest:
            pending += tags
            continue
        for kind, title, items in pending + tags:
            if len(items) >= 2 or (kind == "ifade" and items):
                out.append((n, kind, title, items))
        pending = []
        n += 1
    return out


CHAPTER_RE = re.compile(r"\[\s*(?:BÖLÜM|BOLUM|CHAPTER)\s*:\s*([^\]]+)\]", re.I)


def parse_chapters(path):
    """[CHAPTER: Başlık] / [BÖLÜM: Başlık] işaretleri: [(paragraf_no, başlık)]; işaret, bağlı olduğu paragraf okunmaya
    başlarken tam ekran bölüm kartı olarak görünür."""
    txt = open(path, encoding="utf-8").read()
    m = re.search(r"## OKUMA METNİ\s*\n(.*?)(?=\n## |\Z)", txt, re.S)
    body = m.group(1) if m else txt
    out, pending, n = [], [], 0
    for p in [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]:
        if p.startswith(("[SON TANIK", "[NOXA INTRO", "[MOB&COG")):
            continue
        tags = [t.strip() for t in CHAPTER_RE.findall(p)]
        if not re.sub(r"\[[^\]]*\]", "", p).strip():
            pending += tags
            continue
        for tt in pending + tags:
            out.append((n, tt))
        pending = []
        n += 1
    return out


def parse_script(path, digits=False):
    txt = open(path, encoding="utf-8").read()
    # kanal adı değişti (1 Aralık 2026): sözlü imza yok, sonda yalnız siyahtan beliren MOB&COG yazısı
    txt = re.sub(r"(\s*\[duraklama\])?\s*(Artık son tanık sizsiniz\.|Çark dönmeye devam ediyor\.)", "", txt)
    txt = txt.replace("(Son Tanık)", "(MOB&COG)")
    meta = {}
    for key in ("BAŞLIK", "BAŞLIK B", "BAŞLIK C", "KAPAK", "KAPAK B", "KAPAK C", "AÇIKLAMA", "ETİKETLER", "GÖRSELLER", "KİŞİLER", "FOTOLAR", "ARAMA", "KANCA", "MESAJ"):
        m = re.search(rf"^{key}:\s*(.+)$", txt, re.M)
        if m:
            meta[key] = m.group(1).strip()
    if "BAŞLIK" not in meta:
        m = re.search(r"^# Senaryo:\s*(.+)$", txt, re.M)
        meta["BAŞLIK"] = re.sub(r"\s*\(Son Tanık\)\s*$", "", m.group(1)).strip() if m else "Son Tanık"
    m = re.search(r"## OKUMA METNİ\s*\n(.*?)(?=\n## |\Z)", txt, re.S)
    body = m.group(1) if m else txt
    paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    hook_n = 1
    clean = []
    for i, p in enumerate(paras):
        if p.startswith(("[SON TANIK", "[NOXA INTRO", "[MOB&COG", "[2 SN SESSİZLİK", "[OUTRO")):
            hook_n = len(clean) if not p.startswith(("[2 SN SESSİZLİK", "[OUTRO")) else hook_n
            continue
        p = re.sub(r"\[duraklama\]", "", p, flags=re.I)
        p = re.sub(
            r"\[\s*(ŞEMA|SEMA|PİRAMİT|PIRAMIT|HARİTA|HARITA|BELGE|ZAMAN|BAĞ|BAG|İFADE|IFADE|KARŞILAŞTIR|KARSILASTIR|VS|BÖLÜM|BOLUM|CHAPTER)\s*:[^\]]*\]",
            "",
            p,
            flags=re.I,
        )   # şemalar okunmaz, çizilir
        p = re.sub(
            r"\[\s*(?:KLON\s+SES|ANONİM\s+KALIN\s+SES|ANONIM\s+KALIN\s+SES|2\s*SN\s*SESSİZLİK|SİYAH\s+EKRAN|MOB&COG|NOXA\s+INTRO|SON\s+TANIK)[^\]]*\]",
            "",
            p,
            flags=re.I,
        )   # yanlışlıkla metne sızan ses/sahne direktifleri asla seslendirilmez
        p = re.sub(r"\s+", " ", p).strip()
        if p:
            clean.append(p)
    if not digits:
        clean = [spoken_numbers(p) for p in clean]
    return meta, clean, max(1, hook_n)


# ------------------------------------------------------------------ ses
def clean_voice(inputs, out_wav):
    """Parçaları birleştirir, gürültüyü azaltır, uzun sessizlikleri kısaltır, ses seviyesini sabitler."""
    args = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    for f in inputs:
        args += ["-i", f]
    n = len(inputs)
    pre = "".join(f"[{i}:a]aresample=44100,aformat=channel_layouts=mono[a{i}];" for i in range(n))
    cat = "".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[c];"
    if os.environ.get("TTS_SES") == "1":
        # Klon ses zaten temiz: gürültü azaltma/exciter sesi bozuyor, sert kompresör tonlamayı düzleştiriyor.
        chain = ("[c]highpass=f=70,equalizer=f=320:t=q:w=1:g=-1.5,equalizer=f=3200:t=q:w=1.2:g=1.2,"
                 "acompressor=threshold=-20dB:ratio=1.6:attack=15:release=250:makeup=1,"
                 "silenceremove=start_periods=1:start_threshold=-50dB:stop_periods=-1:"
                 "stop_duration=1.0:stop_threshold=-50dB:stop_silence=0.45,"
                 "loudnorm=I=-16:TP=-1.5:LRA=13[o]")
        run(args + ["-filter_complex", pre + cat + chain, "-map", "[o]", "-ar", "44100", "-ac", "1", out_wav])
        return slow_down(out_wav)
    chain = ("[c]highpass=f=80,lowpass=f=14000,afftdn=nf=-30:nr=12,deesser=i=0.35:m=0.5:f=0.5,"
             "equalizer=f=110:t=q:w=1:g=2.2,equalizer=f=320:t=q:w=1:g=-2.2,"          # sıcaklık, boğukluk kesimi
             "equalizer=f=3200:t=q:w=1.2:g=2.6,highshelf=f=9500:g=2.5,"               # anlaşılırlık ve hava
             "aexciter=level_in=1:level_out=1:amount=1.1:drive=8:blend=0:freq=7000,"
             "acompressor=threshold=-24dB:ratio=2.4:attack=8:release=120:makeup=3,"
             "silenceremove=start_periods=1:start_threshold=-48dB:stop_periods=-1:"
             "stop_duration=1.1:stop_threshold=-48dB:stop_silence=0.4,"
             "loudnorm=I=-16:TP=-1.5:LRA=9[o]")
    run(args + ["-filter_complex", pre + cat + chain, "-map", "[o]", "-ar", "44100", "-ac", "1", out_wav])
    return out_wav


def slow_down(wav):
    """Anlatımı sindirilebilir kılar (kredi harcamadan, mevcut ses üzerinde):
    1) Hafif yavaşlatma (ses tonu değişmez): ANLATIM_TEMPO, varsayılan 0.92.
    2) Duraklamaları uzatma: cümle sonu (~0,3 sn ve üstü) +0,45 sn, paragraf arası (~0,6 sn ve üstü) +0,8 sn,
       kısa nefesler +0,08 sn. İzleyici her cümleyi sindirip öyle bir sonrakine geçer."""
    import numpy as np
    tempo = float(os.environ.get("ANLATIM_TEMPO", "0.96"))
    tmp = wav[:-4] + "_yavas.wav"
    if abs(tempo - 1.0) > 0.005:
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", wav, "-af", f"atempo={tempo}", "-ar", "44100", "-ac", "1", tmp])
    else:
        shutil.copy(wav, tmp)
    log_ = subprocess.run(["ffmpeg", "-hide_banner", "-i", tmp, "-af", "silencedetect=noise=-38dB:d=0.12", "-f", "null", "-"],
                          capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log_)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log_)]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", tmp, "-f", "s16le", "-ac", "1", "-ar", "44100", "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, dtype=np.int16)
    sr = 44100
    total = len(a) / sr
    parts, last, added = [], 0, 0.0
    for st, en in zip(starts, ends):
        if st < 0.3 or en > total - 0.1:
            continue
        d = en - st
        extra = 0.9 if d >= 0.6 else (0.5 if d >= 0.28 else 0.12)
        mid = int((st + d / 2) * sr)
        parts.append(a[last:mid])
        parts.append(np.zeros(int(extra * sr), dtype=np.int16))
        last = mid
        added += extra
    parts.append(a[last:])
    import wave
    with wave.open(wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.concatenate(parts).tobytes())
    os.remove(tmp)
    log(f"Anlatım yavaşlatıldı: tempo {tempo}, duraklamalara +{added:.0f} sn ({(len(parts) - 1) // 2} yer)")
    return wav


def transcribe(wav, prompt=""):
    """faster-whisper ile kelime zamanları: [(kelime, başlangıç, bitiş)]."""
    from faster_whisper import WhisperModel
    model = WhisperModel(os.environ.get("WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(raw, dtype=np.float32)
    segs, _ = model.transcribe(audio, language=kanal.LANG, word_timestamps=True, vad_filter=True,
                               initial_prompt=prompt[:400] or None, beam_size=5,
                               condition_on_previous_text=False, compression_ratio_threshold=2.0,
                               repetition_penalty=1.1, temperature=[0.0, 0.2, 0.4])
    words = []
    for s in segs:
        for w in (s.words or []):
            words.append((w.word.strip(), float(w.start), float(w.end)))
    return words


# ------------------------------------------------------------------ hizalama
def align(script_words, whisper_words, total):
    """Her senaryo kelimesine (başlangıç, bitiş) saniyesi verir. Eşleşmeyenler aradaki
    eşleşmelerden doğrusal ara değerle bulunur."""
    sw_ = [norm_word(w) for w in script_words]
    ww_ = [norm_word(w[0]) for w in whisper_words]
    sm = difflib.SequenceMatcher(None, sw_, ww_, autojunk=False)
    start = [None] * len(sw_)
    end = [None] * len(sw_)
    for i, j, n in sm.get_matching_blocks():
        for k in range(n):
            start[i + k] = whisper_words[j + k][1]
            end[i + k] = whisper_words[j + k][2]
    # kenarlar
    first = next((i for i, v in enumerate(start) if v is not None), None)
    if first is None:       # hiç eşleşme yok: kelimeleri eşit dağıt
        step = total / max(1, len(sw_))
        return [(i * step, (i + 1) * step) for i in range(len(sw_))]
    t0 = whisper_words[0][1] if whisper_words else 0.0
    t1 = whisper_words[-1][2] if whisper_words else total
    known = [(i, start[i], end[i]) for i in range(len(sw_)) if start[i] is not None]
    known = [(-1, t0, t0)] + known + [(len(sw_), t1, t1)]
    out = [None] * len(sw_)
    for a, b in zip(known, known[1:]):
        (ia, _, ea), (ib, sb, _) = a, b
        gap = ib - ia - 1
        for k in range(gap):
            s = ea + (sb - ea) * k / (gap + 0)
            e = ea + (sb - ea) * (k + 1) / (gap + 0)
            out[ia + 1 + k] = (s, max(e, s + 0.05))
    for i in range(len(sw_)):
        if start[i] is not None:
            out[i] = (start[i], end[i])
    return out


# ------------------------------------------------------------------ okuma hatası kontrolü
def plan_takes(script_words, wh):
    """Tekrar okunmuş (yarım bırakılıp baştan alınmış) kısımları ve yutulan kelimeleri bulur.
    Dönüş: (kesilecek [(s,e)] saniye aralıkları, tekrar metinleri, yutulan [(metin, saniye, kelime_no)])"""
    sw_ = [norm_word(w) for w in script_words]
    ww_ = [norm_word(w[0]) for w in wh]
    sm = difflib.SequenceMatcher(None, sw_, ww_, autojunk=False)
    cuts, cut_txt, swallowed = [], [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        extra = (j2 - j1) - (i2 - i1) if tag == "replace" else (j2 - j1 if tag == "insert" else 0)
        if tag in ("insert", "replace") and extra >= 2:
            run = list(range(j1, j2)) if tag == "insert" else list(range(j1, j2))
            run_words = [ww_[j] for j in run if ww_[j]]
            lo, hi = max(0, i1 - len(run) - 3), min(len(sw_), i2 + len(run) + 8)
            near = set(sw_[lo:hi])
            hit = sum(1 for w in run_words if w in near)
            if run_words and hit / len(run_words) >= 0.6:
                s0 = wh[j1][1]
                nxt = wh[j2][1] if j2 < len(wh) else wh[j2 - 1][2] + 0.5
                e0 = min(nxt - 0.12, wh[j2 - 1][2] + 0.4)
                if e0 > s0:
                    cuts.append((max(0.0, s0 - 0.04), e0))
                    cut_txt.append(" ".join(wh[j][0] for j in run))
        if tag in ("delete", "replace") and (i2 - i1) - (j2 - j1) >= 3:
            ta = wh[j1 - 1][2] if j1 > 0 else (wh[0][1] if wh else 0.0)
            tb = wh[j2][1] if j2 < len(wh) else (wh[-1][2] if wh else 0.0)
            miss = (i2 - i1) - (j2 - j1)
            if tb - ta < 0.14 * miss + 0.25:
                swallowed.append((" ".join(script_words[i1:i2]), ta, i1))
    return cuts, cut_txt, swallowed


def apply_cuts(wav, cuts, out_wav):
    """Ses dosyasından aralıkları keser (kısa geçişle), yeni dosyayı yazar."""
    import wave
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-f", "s16le", "-ac", "1", "-ar", "44100", "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    sr = 44100
    keep, pos = [], 0
    for s0, e0 in sorted(cuts):
        s0, e0 = int(s0 * sr), int(e0 * sr)
        if s0 > pos:
            keep.append(a[pos:s0])
        pos = max(pos, e0)
    keep.append(a[pos:])
    fade = int(0.012 * sr)
    for k in range(len(keep)):
        seg = keep[k].copy()
        if len(seg) > 2 * fade:
            if k > 0:
                seg[:fade] *= np.linspace(0, 1, fade)
            if k < len(keep) - 1:
                seg[-fade:] *= np.linspace(1, 0, fade)
        keep[k] = seg
    out = np.concatenate(keep).astype(np.int16)
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(out.tobytes())
    return out_wav


FILLER_RE = re.compile(r"^(u+m+|e+r+m*|ı+h*|i+h+|ı+m+|a+h+|e+h+|e{2,}|u+h*|o{2,}h*|h+m+|m{2,}|hı+|öh+|ah|uh|eh|oh)$")


def find_fillers(wav, wh, script_words):
    """Cümle aralarındaki 'ah, uh, ıı' gibi senaryoda olmayan kısa sesleri bulur. Dönüş: [(baş, son)].
    İki yol: (1) Whisper'ın yazdığı dolgu kelimeleri, (2) noktalamayla biten kelimeden sonraki boşlukta
    hiçbir kelimeye ait olmayan kısa ses adacıkları."""
    sw = {norm_word(w) for w in script_words}
    out = []
    for w, s0, e0 in wh:
        t = norm_word(w)
        if t and t not in sw and FILLER_RE.match(t):
            out.append((s0 - 0.04, e0 + 0.06))
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", wav, "-af", "silencedetect=noise=-38dB:d=0.06",
                        "-f", "null", "-"], capture_output=True, text=True).stderr
    sil = []
    st = None
    for line in r.splitlines():
        m = re.search(r"silence_start: ([\d.]+)", line)
        if m:
            st = float(m.group(1))
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and st is not None:
            sil.append((st, float(m.group(1))))
            st = None
    voiced, pos = [], 0.0
    for a, b in sil:
        if a > pos:
            voiced.append((pos, a))
        pos = b
    voiced.append((pos, duration(wav)))
    for k in range(len(wh) - 1):
        w, _, e_prev = wh[k]
        s_next = wh[k + 1][1]
        if s_next - e_prev < 0.25 or not re.search(r"[.!?…:;,]$", w.strip()):
            continue
        for a, b in voiced:
            if a >= e_prev + 0.04 and b <= s_next - 0.04 and 0.07 <= b - a <= 0.7:
                out.append((a - 0.03, b + 0.05))
    out = sorted((max(0.0, a), b) for a, b in out)
    total = sum(b - a for a, b in out)
    if total > 0.04 * max(1.0, duration(wav)):       # bu kadar çoksa yanlış tespit: dokunma
        log(f"   [dolgu temizliği atlandı: {total:.1f} sn fazla görünüyor]")
        return []
    return out


def voiced_spans(wav, noise="-38dB", d=0.06):
    """Sesin konuşma olan aralıkları [(baş, son)] (silencedetect'in tersi)."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", wav, "-af", f"silencedetect=noise={noise}:d={d}",
                        "-f", "null", "-"], capture_output=True, text=True).stderr
    sil, st = [], None
    for line in r.splitlines():
        m = re.search(r"silence_start: ([\d.]+)", line)
        if m:
            st = float(m.group(1))
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and st is not None:
            sil.append((st, float(m.group(1))))
            st = None
    out, pos = [], 0.0
    for a, b in sil:
        if a > pos:
            out.append((pos, a))
        pos = b
    out.append((pos, duration(wav)))
    return out


def snap_onsets(wav, times):
    """Sessizlikten sonra gelen kelimenin başlangıcını sesin gerçekten başladığı ana oturtur
    (Whisper bu kelimeleri bazen 0,1-0,3 sn erken/geç işaretler; satırın ilk kelimesi olduğu için en çok bunlar göze batar)."""
    try:
        onsets = [a for a, b in voiced_spans(wav) if b - a > 0.08]
    except Exception:
        return times
    out = list(times)
    for i, (s0, e0) in enumerate(times):
        gap = s0 - (times[i - 1][1] if i else 0.0)
        if gap < 0.18:
            continue
        near = [o for o in onsets if abs(o - s0) <= 0.3 and (not i or o >= times[i - 1][1] - 0.02)]
        if near:
            o = min(near, key=lambda x: abs(x - s0))
            out[i] = (o, max(e0, o + 0.08))
    return out


_ALINTI_FIIL = (          # 15 Aralık (Furkan: "kim konuştuğunu biliyorsan değiştir, bilmiyorsan değiştirme"):
    "dedi", "söyledi", "açıkladı", "belirtti", "yazdı", "paylaştı", "ifade etti", "vurguladı",   # TR atıf fiilleri
    "ekledi", "savundu", "itiraz etti", "sordu", "cevapladı", "yanıtladı", "iddia etti", "diyor", "diyerek",
    "said", "says", "stated", "wrote", "told", "added", "argued", "argues", "calls it", "claimed",  # EN
    "according to", "asked", "replied", "answered", "tweeted", "posted",
)


def _alintili_mi(words, start):
    """Tırnağın hemen öncesinde bir atıf fiili ('dedi', 'said'...) ya da 'İsim:' kalıbı var mı? Yoksa bu
    konuşanın kendi vurgu tırnağıdır (gerçekten başka biri konuşmuyor), ses değiştirilmemeli."""
    back = " ".join(words[max(0, start - 8):start]).lower()
    if back.rstrip().endswith(":"):
        return True
    return any(f in back for f in _ALINTI_FIIL)


def quote_spans(words):
    """Tırnak içindeki, KİME AİT OLDUĞU BELLİ (atıf fiili/'İsim:' ile önceden tanıtılmış) sözlerin kelime
    aralıkları: [(ilk, son)]. Atfı belirsiz tırnaklar (anlatıcının kendi vurgusu) artık ses değiştirmiyor."""
    spans, start = [], None
    for i, w in enumerate(words):
        opens = w[:1] in ('"', "“", "«")
        closes = w.rstrip(".,!?;:)…")[-1:] in ('"', "”", "»") if w.rstrip(".,!?;:)…") else False
        if start is None and opens:
            start = i
            if closes and len(w) > 1:
                spans.append((i, i))
                start = None
        elif start is not None and closes:
            spans.append((start, i))
            start = None
    return [(a, b) for a, b in spans if b - a >= 3 and _alintili_mi(words, a)]


def disguise_ranges(wav, ranges, out_wav):
    """Başkasının sözleri: tanınmayan, kalın 'anonim tanık' sesi (perde aşağı, süre aynı, hafif telefon rengi).
    Zamanlama değişmez; altyazı kaymaz."""
    import wave
    import numpy as np
    sr = 44100
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-f", "s16le", "-ac", "1", "-ar", str(sr), "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    f = int(0.03 * sr)
    tmp = wav + ".seg"
    for s0, e0 in ranges:
        i0, i1 = max(0, int(s0 * sr)), min(len(a), int(e0 * sr))
        if i1 - i0 < int(0.3 * sr):
            continue
        seg = a[i0:i1]
        p = subprocess.run(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", str(sr), "-ac", "1", "-i", "-", "-af",
                            "asetrate=44100*0.78,aresample=44100,atempo=1.282,highpass=f=140,lowpass=f=4200,"
                            "equalizer=f=220:t=q:w=1:g=4,acompressor=threshold=-18dB:ratio=3,volume=1.15",
                            "-f", "s16le", "-ac", "1", "-ar", str(sr), "-"],
                           input=np.clip(seg, -32768, 32767).astype(np.int16).tobytes(), capture_output=True)
        if p.returncode != 0:
            continue
        d = np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32)
        d = d[:len(seg)] if len(d) >= len(seg) else np.pad(d, (0, len(seg) - len(d)))
        g = np.ones(len(seg), dtype=np.float32)
        g[:f] = np.linspace(0, 1, f)
        g[-f:] = np.linspace(1, 0, f)
        a[i0:i1] = seg * (1 - g) + d * g                     # kenarlarda yumuşak geçiş
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.clip(a, -32768, 32767).astype(np.int16).tobytes())
    return out_wav


def add_outro(final, workdir, sec=5.0):
    """Videonun sonuna siyah zeminde yavaşça beliren, bir süre kalan ve sönen MOB&COG yazısı (sessiz)."""
    from PIL import Image, ImageDraw, ImageFont
    vw, vh = probe_size(final)
    k = vw / 1920
    im = Image.new("RGB", (vw, vh), (0, 0, 0))
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype(os.path.join(_FD, "BebasNeue-Regular.ttf"), int(150 * k))
    parts = [("MOB", (245, 242, 236)), ("&", (170, 160, 150)), ("COG", (226, 38, 38))]
    tr = int(10 * k)
    if EN:                                          # NOXA: beyaz yazı + kırmızı kare (logo ile aynı)
        return _add_outro_noxa(final, workdir, sec, im, d, vw, vh, k)
    w = sum(d.textlength(c, font=font) + tr for t, _ in parts for c in t) - tr
    x = (vw - w) / 2
    for t, col in parts:
        for c in t:
            d.text((x, vh / 2), c, font=font, fill=col, anchor="lm")
            x += d.textlength(c, font=font) + tr
    png = os.path.join(workdir, "outro.png")
    im.save(png)
    outro = os.path.join(workdir, "outro.mp4")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-loop", "1", "-framerate", "30", "-i", png,
         "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{sec}",
         "-vf", f"fade=t=in:st=0.6:d=1.8,fade=t=out:st={sec - 1.2:.2f}:d=1.1,format=yuv420p",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-b:a", "160k", "-shortest", outro])
    out = final[:-4] + "_son.mp4"
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", final, "-i", outro, "-filter_complex",
         "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
         "-preset", "veryfast", "-crf", "20", "-maxrate", "16M", "-bufsize", "32M", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out])
    shutil.move(out, final)
    return final


def _noxa_wordmark(d, cx, cy, size, white=(242, 242, 244), red=(200, 22, 30)):
    """NOXA yazısı + sağ altta kırmızı kare (kanal logosu ile aynı); (cx, cy) merkez."""
    from PIL import ImageFont
    f = ImageFont.truetype(os.path.join(_FD, "Montserrat.ttf"), size)
    try:
        f.set_variation_by_axes([800])
    except Exception:
        pass
    sp = int(size * 0.13)
    ws = [d.textbbox((0, 0), c, font=f) for c in "NOXA"]
    tw = sum(b[2] - b[0] for b in ws) + sp * 3
    sq, gap = int(size * 0.17), int(size * 0.1)
    bN = ws[0]
    th = bN[3] - bN[1]
    x = cx - (tw + gap + sq) / 2
    y = cy - th / 2
    for c, b in zip("NOXA", ws):
        d.text((x - b[0], y - b[1]), c, font=f, fill=white)
        x += b[2] - b[0] + sp
    x += gap - sp
    d.rectangle([x, y + th - sq, x + sq, y + th], fill=red)


def _add_outro_noxa(final, workdir, sec, im, d, vw, vh, k):
    d.rectangle([0, 0, vw, vh], fill=(12, 12, 14))
    _noxa_wordmark(d, vw / 2, vh / 2, int(170 * k))
    png = os.path.join(workdir, "outro.png")
    im.save(png)
    outro = os.path.join(workdir, "outro.mp4")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-loop", "1", "-framerate", "30", "-i", png,
         "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{sec}",
         "-vf", f"fade=t=in:st=0.6:d=1.8,fade=t=out:st={sec - 1.2:.2f}:d=1.1,format=yuv420p",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-b:a", "160k", "-shortest", outro])
    out = final[:-4] + "_son.mp4"
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", final, "-i", outro, "-filter_complex",
         "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
         "-preset", "veryfast", "-crf", "20", "-maxrate", "16M", "-bufsize", "32M", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out])
    shutil.move(out, final)
    return final


def mute_ranges(wav, ranges, out_wav):
    """Aralıkları yumuşak geçişle sessize alır (zamanlama değişmez, altyazı kaymaz)."""
    import wave
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-f", "s16le", "-ac", "1", "-ar", "44100", "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    sr, f = 44100, int(0.015 * 44100)
    for s0, e0 in ranges:
        i0, i1 = max(0, int(s0 * sr)), min(len(a), int(e0 * sr))
        if i1 - i0 <= 2 * f:
            continue
        g = np.zeros(i1 - i0, dtype=np.float32)
        g[:f] = np.linspace(1, 0, f)
        g[-f:] = np.linspace(0, 1, f)
        a[i0:i1] *= g
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.clip(a, -32768, 32767).astype(np.int16).tobytes())
    return out_wav


def shift_words(wh, cuts):
    """Kesilen aralıklardaki kelimeleri çıkarır, sonrakilerin zamanını geri çeker."""
    cs = sorted(cuts)
    res = []
    for w, s0, e0 in wh:
        if any(a - 0.02 <= s0 and e0 <= b + 0.05 for a, b in cs):
            continue
        d = sum(min(b, s0) - a for a, b in cs if s0 > a)
        d = sum(max(0.0, min(b, s0) - a) for a, b in cs)
        res.append((w, s0 - d, e0 - d))
    return res


def mean_db(path):
    try:
        v = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "volumedetect", "-vn", "-f", "null", "-"],
                           capture_output=True, text=True).stderr
        m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", v)
        return float(m.group(1)) if m else -99.0
    except Exception:
        return -99.0


def qa_check(video, words_all, times, t_hook, transcribe_fn=None):
    """Bitmiş videonun KENDİ ses kanalını dinler: ses var mı, altyazı zamanları sesle tutuyor mu, ses/görüntü süreleri."""
    out = {"ok": True, "notlar": []}
    try:
        vol = subprocess.run(["ffmpeg", "-hide_banner", "-i", video, "-af", "volumedetect", "-vn", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
        m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", vol)
        mean = float(m.group(1)) if m else -99.0
        out["ses_db"] = mean
        if mean < -45:
            out["ok"] = False
            out["notlar"].append(f"ses neredeyse yok ({mean:.0f} dB)")
        dv = float(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration",
                        "-of", "default=nw=1:nk=1", video]).stdout.strip())
        da = float(run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=duration",
                        "-of", "default=nw=1:nk=1", video]).stdout.strip())
        out["fark_sn"] = round(abs(dv - da), 2)
        if abs(dv - da) > 1.0:
            out["ok"] = False
            out["notlar"].append(f"görüntü ({dv:.1f} sn) ile ses ({da:.1f} sn) süresi farklı")
        wav = video + ".qa.wav"
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", video, "-vn", "-ac", "1", "-ar", "16000", wav])
        wh2 = (transcribe_fn or transcribe)(wav, " ".join(words_all[:40]))
        os.remove(wav)
        # yalnızca birebir eşleşen kelimelerin zamanı karşılaştırılır (Whisper'ın kaçırdığı yerler yanlış alarm üretmesin)
        sm = difflib.SequenceMatcher(None, [norm_word(w) for w in words_all], [norm_word(w[0]) for w in wh2], autojunk=False)
        diffs, idxs = [], []
        for i, j, n in sm.get_matching_blocks():
            for k in range(n):
                shown = times[i + k][0] + (IDENT_SECONDS if times[i + k][0] >= t_hook else 0.0)
                diffs.append(wh2[j + k][1] - shown)
                idxs.append(i + k)
        out["eslesen_kelime"] = f"{len(diffs)}/{len(words_all)}"
        out["en_kotu"] = [(idxs[x], words_all[idxs[x]], round(diffs[x], 1), round(times[idxs[x]][0], 1)) for x in
                          sorted(range(len(diffs)), key=lambda x: -abs(diffs[x]))[:12]]
        if len(diffs) < 0.25 * len(words_all):
            out["notlar"].append("uyarı: sesin çoğu yazıya çevrilemedi, altyazı doğrulaması sınırlı kaldı")
        elif len(diffs) < 0.6 * len(words_all):     # seste söylenen metin, altyazıdaki metinle aynı değil (yanlış ses dosyası vb.)
            out["ok"] = False
            out["notlar"].append(f"altyazı metni sesle uyuşmuyor: kelimelerin yalnız {len(diffs)}/{len(words_all)} tanesi seste var")
        diffs_o, idxs_o = list(diffs), list(idxs)
        if diffs:
            diffs.sort()
            med = diffs[len(diffs) // 2]
            tail = diffs[int(len(diffs) * 0.9)]
            out["kayma_medyan"] = round(med, 2)
            out["kayma_p90"] = round(max(abs(diffs[int(len(diffs) * 0.1)]), abs(tail)), 2)
            bad = sum(1 for d in diffs if abs(d) > 2.5) / len(diffs)     # cümle sonlarındaki Whisper uzatmaları sayılmasın
            out["kotu_oran"] = round(bad, 2)
            head = [diffs_o[x] for x in range(len(diffs_o)) if idxs_o[x] < 25]
            if len(head) >= 6 and sorted(abs(x) for x in head)[len(head) // 2] > 1.2:      # videonun başı kaymışsa
                out["ok"] = False
                out["notlar"].append("videonun başında altyazı ile ses tutmuyor")
            if abs(med) > 0.6 or bad > 0.25:
                out["ok"] = False
                out["notlar"].append(f"altyazı ile ses tutmuyor (medyan {med:+.1f} sn, {bad:.0%} kelime 2,5 sn'den fazla kaymış)")
    except Exception as e:
        out["notlar"].append("kalite kontrol çalışamadı: " + str(e)[:120])
    return out


def _spread(cand, t0, t1):
    """cand kelimelerini [t0,t1] aralığına harf sayısına göre yay."""
    t1 = max(t1, t0 + 0.12 * len(cand))
    tot = sum(len(w) + 1 for w in cand)
    out, t = [], t0
    for w in cand:
        d = (t1 - t0) * (len(w) + 1) / tot
        out.append((t, t + d))
        t += d
    return out


def merge_sub_words(script_words, wh, with_idx=False):
    """Altyazı zamanı KAYITTAN (Whisper), yazımı senaryodan: yanlış duyulan kelime altyazıya girmez, kayma olmaz.
    Kayıtta fazladan çıkan sesler (tekrar, Whisper hatası) altyazıya alınmaz; kesilmişlerse zaten sesten atılmıştır."""
    sw = [norm_word(w) for w in script_words]
    ww = [norm_word(w[0]) for w in wh]
    sm = difflib.SequenceMatcher(None, sw, ww, autojunk=False)
    words, times, idxs = [], [], []
    last_end = wh[0][1] if wh else 0.0
    ops = sm.get_opcodes()
    for n, (tag, i1, i2, j1, j2) in enumerate(ops):
        cand = script_words[i1:i2]
        if tag == "equal":
            for k in range(i2 - i1):
                words.append(script_words[i1 + k])
                times.append((wh[j1 + k][1], wh[j1 + k][2]))
                idxs.append(i1 + k)
                last_end = wh[j1 + k][2]
        elif tag == "replace":
            t0, t1 = wh[j1][1], wh[j2 - 1][2]
            for k, (w, tt) in enumerate(zip(cand, _spread(cand, t0, t1))):
                words.append(w)
                times.append(tt)
                idxs.append(i1 + k)
            last_end = t1
        elif tag == "delete":
            if len(cand) >= 4:          # uzun süre söylenmemiş: altyazıya girmez
                continue
            nxt = wh[ops[n + 1][3]][1] if n + 1 < len(ops) and ops[n + 1][3] < len(wh) else last_end + 0.3 * len(cand)
            for k, (w, tt) in enumerate(zip(cand, _spread(cand, last_end, max(nxt, last_end + 0.1 * len(cand))))):
                words.append(w)
                times.append(tt)
                idxs.append(i1 + k)
        # insert: kayıttaki fazladan kelimeler altyazıya alınmaz
    return (words, times, idxs) if with_idx else (words, times)


def display_map(paras_raw, paras_spoken):
    """Okunuş kelimesi -> ekranda gösterilecek yazım. Sayılar okunurken yazıya çevrilir ("12" -> "on iki"), ama altyazıda
    RAKAMLA görünmeli. Dönüş: her okunuş kelimesi için (grup_no, ekrandaki_yazım). Hizalama harf büyüklüğüne ve
    noktalamaya duyarsız; bağlama göre farklı çevrilen yerler de blok olarak eşlenir."""
    out, gid = [], 0
    for raw, sp in zip(paras_raw, paras_spoken):
        sp_words = sp.split()
        toks = raw.split()
        if EN:
            toks = dil.merge_tokens(toks)
        exp, own = [], []                       # açılmış okunuş kelimeleri ve her birinin ait olduğu ham kelime
        for ti, t in enumerate(toks):
            for w in (spoken_numbers(t).split() or [t]):
                exp.append(w)
                own.append(ti)
        sm = difflib.SequenceMatcher(None, [norm_word(w) for w in exp], [norm_word(w) for w in sp_words], autojunk=False)
        row = [None] * len(sp_words)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                for k in range(i2 - i1):
                    row[j1 + k] = own[i1 + k]
            elif tag == "replace" and i2 > i1:
                ts = sorted(set(own[i1:i2]))
                for j in range(j1, j2):
                    row[j] = ("blok", tuple(ts))
        last = object()
        for j, w in enumerate(sp_words):
            r = row[j]
            if r is None:
                gid += 1
                out.append((gid, w))
                last = object()
                continue
            key = r
            if key != last:
                gid += 1
                last = key
            disp = toks[r] if isinstance(r, int) else " ".join(toks[x] for x in r[1])
            out.append((gid, disp))
        gid += 1
    return out


def to_display(words, times, idxs, dmap):
    """Aynı sayıya ait okunuş kelimelerini tek bir rakamlı kelimede birleştirir (zamanı ilk-son kelime)."""
    if not dmap:
        return words, times
    dw, dt, last_g = [], [], None
    for w, t, i in zip(words, times, idxs):
        g, disp = dmap[i] if i < len(dmap) else (None, w)
        if g is not None and g == last_g:
            dt[-1] = (dt[-1][0], t[1])
            continue
        dw.append(disp)
        dt.append(t)
        last_g = g
    return dw, dt


# ------------------------------------------------------------------ altyazı
def ass_time(t):
    t = max(0.0, t)
    h, m = int(t // 3600), int(t % 3600 // 60)
    return f"{h}:{m:02d}:{t % 60:05.2f}"


def _wrap2(ln, pw, safe_w):
    """Satırı en fazla 2 parçaya böler. -1: tek satıra sığar; k: k. kelimeden sonra böl; None: sığmıyor."""
    full = " ".join(x[0] for x in ln)
    if pw(full) <= safe_w:
        return -1
    best = None
    for k in range(len(ln) - 1):
        a = " ".join(x[0] for x in ln[:k + 1])
        b = " ".join(x[0] for x in ln[k + 1:])
        m = max(pw(a), pw(b))
        if m <= safe_w and (best is None or m < best[0]):
            best = (m, k)
    return best[1] if best else None


def build_subtitles(words, times, ass_path, shift_after=None, shift=0.0, t_from=0.0, t_to=1e9,
                    vertical=False, offset=0.0, cta=None):
    """words: senaryo kelimeleri, times: (s,e). Metin senaryodan gelir, zaman sesten."""
    W, H = (1080, 1920) if vertical else (1920, 1080)
    size = 92 if vertical else 68
    marg = 520 if vertical else 125
    maxc = 20 if vertical else 36
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 2\n\n"
            "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,"
            "Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,"
            "MarginL,MarginR,MarginV,Encoding\n"
            f"Style: Default,{FONT_SANS},{size},&H00FFFFFF,&H00A8A8A8,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,"
            f"5,2,2,60,60,{marg},1\n\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    if EN:   # NOXA altyazısı: Montserrat SemiBold, ince kontur + yumuşak gölge, okunmamış kelime koyu gri
        size = 80 if vertical else 58
        head = head.replace(f"Style: Default,{FONT_SANS},{92 if vertical else 68},&H00FFFFFF,&H00A8A8A8,&H00000000,&H64000000,1,",
                            f"Style: Default,Montserrat SemiBold,{size},&H00F4F2F2,&H00808080,&H000E0C0C,&H96000000,0,")
        head = head.replace(f"5,2,2,60,60,{marg},1", f"3,1,2,60,60,{marg - 10},1")
    # Kısa satırlar + kelime kelime yanma (karaoke): her kelime TAM söylendiği anda griden beyaza döner,
    # böylece altyazı ne önden ne geriden gelir; satır, ilk kelimesi söylenmeden hemen önce belirir.
    maxc = 17 if vertical else 40
    if vertical:
        size = 80
        head = head.replace(f"Default,{FONT_SANS},92,", f"Default,{FONT_SANS},{size},")
    try:
        from PIL import ImageFont as _IF
        _sf = _IF.truetype(os.path.join(HERE, "fonts", "Montserrat-SemiBold.ttf") if EN else
                           "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)
    except Exception:
        _sf = None
    safe_w = (W - 2 * 90) / 1.12       # libass harfleri PIL'den biraz geniş çizer: pay bırak

    def pw(t):
        return _sf.getlength(t) if _sf else len(t) * size * 0.62
    lines, cur = [], []
    for w, (s, e) in zip(words, times):
        if e < t_from or s > t_to:
            continue
        if shift_after is not None and cur and cur[-1][1] < shift_after <= s:
            lines.append(cur)          # kanca ile ana bölüm aynı satırda olmasın (aradaki giriş boş kalır)
            cur = []
        cur.append((w, s, e))
        txt = " ".join(x[0] for x in cur)
        limit = maxc * 2 if vertical else maxc
        if vertical and len(cur) > 1 and _wrap2(cur, pw, safe_w) is None:
            last = cur.pop()                 # iki satıra sığmıyor: son kelimeyi yeni satıra taşı
            lines.append(cur)
            cur = [last]
            txt = last[0]
        if (len(txt) >= limit - 4 or re.search(r"[.!?…:]$", w) or (len(txt) > limit * 0.5 and re.search(r"[,;]$", w))):
            lines.append(cur)
            cur = []
    if cur:
        lines.append(cur)
    events = []

    def sh(t):
        t = t - offset
        if shift_after is not None and t >= shift_after:
            t += shift
        return t
    for i, ln in enumerate(lines):
        s = ln[0][1] - 0.06
        e = ln[-1][2] + 0.25
        if i + 1 < len(lines):
            e = min(max(e, s + 0.7), lines[i + 1][0][1] - 0.07)
        else:
            e = max(e, s + 0.9)
        if shift_after is not None and ln[0][1] < shift_after:
            e = min(e, shift_after - 0.02)          # kancanın son satırı girişten önce kapanır
        elif shift_after is not None:
            s = max(s, shift_after + 0.01)          # ana bölümün ilk satırı girişten SONRA açılır
        e = max(e, s + 0.3)
        toks, run_len = [], 0
        split_at = None
        fs_tag = ""
        if vertical:                          # dikey: piksel genişliğine göre en dengeli iki satır
            split_at = _wrap2(ln, pw, safe_w)
            widest = max(pw(x[0]) for x in ln)
            if split_at is None or widest > safe_w:
                fs_tag = "{\\fs%d}" % max(44, int(size * safe_w / max(widest, pw(" ".join(x[0] for x in ln)) / 2)))
            if split_at == -1:
                split_at = None
        lead = max(0, round((ln[0][1] - s) * 100))
        for k, (w, ws, we) in enumerate(ln):
            nxt = ln[k + 1][1] if k + 1 < len(ln) else we
            cs = max(1, round((max(nxt, ws + 0.05) - ws) * 100))
            if k == 0 and lead:
                toks.append("{\\k%d}" % lead)       # boş hece: ilk kelime tam söylendiği anda yansın
            w = w.replace("{", "(").replace("}", ")")
            sep = "\\N" if (split_at is not None and k == split_at and k + 1 < len(ln)) else " "
            toks.append("{\\k%d}%s%s" % (cs, w, sep if k + 1 < len(ln) else ""))
        events.append(f"Dialogue: 0,{ass_time(sh(s))},{ass_time(sh(e))},Default,,0,0,0,,{fs_tag}{''.join(toks)}")
    if cta:      # (metin, başlangıç, bitiş): ekranın üst-ortasında altın renkli, yumuşak giriş/çıkışlı çağrı yazısı
        txt, c0, c1 = cta
        fs = 64 if vertical else 66
        mv = 330 if vertical else 150
        events.append(f"Dialogue: 1,{ass_time(c0)},{ass_time(c1)},Default,,0,0,{mv},,"
                      "{\\an8\\fad(600,600)\\b1\\fs%d\\1c&H00B8E6&\\3c&H000000&\\bord5\\shad2}%s" % (fs, txt.replace("\n", "\\N")))
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(head + "\n".join(events) + "\n")
    return ass_path


# ------------------------------------------------------------------ görüntü (Pexels)
def gemini_queries(paragraphs, topic="", fallback=None):
    """Her paragraf için 2 İngilizce arama cümlesi (önce ücretsiz işçiler, gerekirse Patron)."""
    try:
        import google_ai
        listing = "\n".join(f"{i + 1}. {p[:220]}" for i, p in enumerate(paragraphs))
        prompt = (
            f"Video konusu: {topic}. Aşağıdaki Türkçe YouTube senaryosunun her paragrafı için, yalnızca olayın geçtiği gerçek mekân/bina/kurum için "
            "aranacak 2 İngilizce arama cümlesi yaz. Aramalar paragrafta anlatılan yerle ve video konusuyla DOĞRUDAN ilgili olsun. "
            "Alakasız genel manzara (sokak, deniz, doğa) YAZMA. "
            "Gerçek kişi, marka ya da logo gerektiren cümle yazma. Her cümle 2-4 kelime olsun.\n\n"
            f"{listing}\n\nSadece JSON: {{\"queries\": [[\"a\",\"b\"], ...]}} (paragraf sayısı kadar liste)")
        data = google_ai.generate(prompt, json_out=True, temperature=0.4, max_tokens=3000, tier="flash", role="worker")
        qs = data.get("queries", [])
        out = []
        for i in range(len(paragraphs)):
            q = [x for x in (qs[i] if i < len(qs) else []) if isinstance(x, str) and x.strip()]
            out.append(q[:2] or (fallback[:2] if fallback else []))
        return out
    except Exception as e:
        log(f"   [arama kelimeleri varsayılan] {str(e)[:100]}")
        if fallback:
            return [[fallback[(2 * i) % len(fallback)], fallback[(2 * i + 1) % len(fallback)]] for i in range(len(paragraphs))]
        return [[] for _ in paragraphs]


KREDISIZ = os.environ.get("KREDISIZ") == "1"        # yeniden üretim: sadece kayıtlı ses/görsel, ücretli istek YOK
OLD_STYLE = ("cinematic photograph, photorealistic, shot on 35mm, dramatic low-key lighting with warm practical lights and deep "
             "shadows, rich but natural colors, shallow depth of field, fine film grain, documentary realism, no text, no letters, "
             "no numbers, no logos, no signature")
STYLE = os.environ.get("GORSEL_STIL") or (
    "cinematic investigative documentary still, low-key dark anthracite shadows, cold steel-blue and warm amber rim light, "
    "subtle crimson accent, desaturated realistic film grain, 35mm lens, shallow depth of field, high contrast, "
    "140journos documentary aesthetic, no text, no letters, no numbers, no logos, no signature, 4k quality")
AI_STATE = {"used": 0, "dead": False}


BANNED_SCENE = re.compile(r"newspaper|document|paper|book|screen|monitor|sign\b|signboard|billboard|poster|board|"
                          r"notebook|phone|scoreboard|jersey|shirt number|letter|text|label|banner|bookshel|library|map\b|chart|ticket|banknote|contract|file\b", re.I)


def ai_scene_prompts(paragraphs, topic="", counts=None, groups=None):
    """Her paragraf için anlatım sırasına göre cümleye bağlı İngilizce sahne tarifleri.
    Önce ücretsiz işçiler (NVIDIA/OpenRouter/Cloudflare) üretir, gerekirse Patron (Gemini) devreye girer."""
    try:
        import google_ai
        counts = counts or [3] * len(paragraphs)
        full = "\n".join(paragraphs)[:12000]
        cast = {}
        try:
            cd = google_ai.generate(
                f"Video konusu: {topic}. Aşağıdaki Türkçe belgesel anlatımındaki tekrar eden kişileri ve ana mekânları çıkar. "
                "Her biri için görsel üretim yapay zekasına verilecek SABİT, kısa İngilizce görünüm tarifi yaz (yaş aralığı, yapı, saç, "
                "kıyafet, renkler; mekân için mimari, ışık, renk). Gerçek kişinin yüzünü taklit etme, sadece genel tip. Herkes yetişkin.\n\n"
                f"{full}\n\nSadece JSON: {{\"cast\": {{\"Türkçe ad veya rol\": \"English fixed look\"}}}}",
                json_out=True, temperature=0.3, max_tokens=2000, tier="flash", role="worker")
            cast = {k: v for k, v in (cd.get("cast") or {}).items() if isinstance(v, str)}
        except Exception as e:
            log(f"   [karakter tarifi alınamadı] {str(e)[:100]}")
        cast_txt = "\n".join(f"- {k}: {v}" for k, v in cast.items())
        out = []
        for i in range(0, len(paragraphs), 6):
            chunk = paragraphs[i:i + 6]
            need = [len(g) for g in groups[i:i + 6]] if groups else counts[i:i + 6]
            if groups:
                gch = groups[i:i + 6]
                listing = "\n".join(f"{j + 1}. [{len(gch[j])} sahne] " + " ".join(f"({chr(97 + q)}) {g[:300]}" for q, g in enumerate(gch[j]))
                                     for j in range(len(chunk)))
            else:
                listing = "\n".join(f"{j + 1}. [{need[j]} sahne] {p[:700]}" for j, p in enumerate(chunk))
            prompt = (
                f"Video konusu: {topic}. Aşağıda Türkçe belgesel anlatımının paragrafları var; her paragrafın başında kaç sahne "
                "istendiği yazıyor. Her paragraf için TAM o sayıda İngilizce sahne tarifi yaz. Paragraf (a), (b), (c)... diye cümle "
                "gruplarına bölündüyse HER GRUP İÇİN TAM BİR sahne yaz, aynı sırada: (a) grubunun sahnesi tam (a) okunurken ekranda olacak. "
                "Sahneler anlatım SIRASINI izlesin; her sahne o anda SÖYLENEN şeyi birebir ve SOMUT göstersin: anlatılan NESNE, "
                "YER ya da EYLEM (ör. ATM tuş takımına uzanan el, kart kopyalama aletine takılan kredi kartı, bavula sıkıştırılmış "
                "dolar desteleri, geceleyin Manhattan caddesi, havalimanı terminali, mahkeme binasının dış cephesi, karakol sorgu "
                "odası, kelepçeli eller). Genel ruh hali ya da 'düşünceli adam' sahnesi YASAK.\n"
                "ÇEŞİTLİLİK KURALI: Art arda iki sahne aynı mekânda, aynı kişiyle ve aynı çekim tipinde OLMASIN. Çekim tiplerini "
                "dönüşümlü kullan: geniş kuruluş planı (şehir, bina, sokak), orta plan (eylem), aşırı yakın detay (nesne, el, göz), "
                "üstten/arka plandan silüet. Bütün videoda aynı kompozisyon iki kez geçmesin.\n"
                "BELGESEL DİLİ (140journos gibi büyük belgesel kanallarından): kimliği gizli kişileri (mağdur, tanık, kiralık hesap "
                "sahibi, iç kaynak) KOYU bir odada renkli (mavi, mor ya da magenta) arka ışıkla SİLÜET olarak göster; soruşturma "
                "anlatılırken fotoğrafların, ip ve yapışkan notların asılı olduğu, renkli ışıkla aydınlanmış bir SORUŞTURMA DUVARI; "
                "arada nefes veren DETAY planları (yapraklar arasından süzülen ışık, boş bir malikânenin kapısı, masada duran telefon, "
                "dosya sayfalarını çeviren eller, terk edilmiş bir oda) kullan. Işık sinematik ve renkli olsun; düz, stüdyo gibi değil.\n"
                + ("DETAY: Her tarif 35-60 kelime; özneyi, malzemeyi/dokuyu, mekânı, ışığı ve kompozisyonu yaz. Bu sahneler "
                   "FOTOĞRAF DEĞİL, mürekkep çizimi (editorial ink illustration) olarak çizilecek: kamera/objektif yazma, "
                   "çizgi roman karesi gibi güçlü bir kompozisyon tarif et.\n" if EN else
                "HİÇBİR SAHNEDE SADECE TEK BİR YÜZ VEYA BOŞ PORTRE YAZMA: Her sahne ön plan + orta plan + arka plan derinliği olan, olayın içindeki somut aksiyonu, mekânı, ışığı ve atmosferi detaylıca anlatan sinematik bir kare olmalı (3D parallax katmanlı hareket için ön-arka plan ayrımı net olsun).\n"
                "DETAY: Her tarif 40-65 kelime; özneyi, malzemeyi/dokuyu, mekânı, ışığı (kaynağı ve rengi), kamera açısı ve "
                "objektifi (ör. 35mm, 85mm macro) yaz. Gerçek bir belgesel fotoğrafı gibi.\n") +
                "Kişiler geçtiğinde aşağıdaki SABİT görünüm tarifini kelimesi kelimesine sahnenin içine yaz:\n"
                f"{cast_txt or '- (sabit kişi yok)'}\n"
                "Gerçek kişilerin yüzlerini, ünlüleri, marka ve logoları adıyla anlatma (kişileri arkadan, silüetle, elleriyle göster). "
                "Ekran, kart, ATM, para, belge gibi nesneler KULLANILABİLİR ama üzerlerindeki yazı ve rakamlar okunmasın: "
                "'screen glowing with blurred abstract code, no legible text', 'card with no visible numbers or logo' gibi yaz. "
                "Gazete manşeti, tabela, afiş gibi yazının ana unsur olduğu şeyleri gösterme. "
                "Ana konu her zaman karenin TAM ORTASINDA olsun, çünkü kareler Shorts için ortadan dikey kırpılıyor. "
                "Karakterler her zaman yetişkin.\n\n"
                f"{listing}\n\nSadece JSON: {{\"scenes\": [[\"...\", ...], ...]}} ({len(chunk)} liste)")
            data = google_ai.generate(prompt, json_out=True, temperature=0.5, max_tokens=8000, tier="flash", role="worker")
            sc = data.get("scenes", [])
            for j in range(len(chunk)):
                # yazı taşıyabilecek nesne geçen sahne atılmaz (yoksa paragraf görselsiz kalıp yazılı karta düşüyordu):
                # nesne bulanık ve yazısız istenir
                q = [(x + ", any paper or surface is blank and out of focus, no readable writing") if BANNED_SCENE.search(x) else x
                     for x in (sc[j] if j < len(sc) else []) if isinstance(x, str) and len(x) > 10]
                out.append(q[:max(1, need[j])])
        return out
    except Exception as e:
        log(f"   [sahne tarifleri alınamadı] {str(e)[:120]}")
        return None


def _cf_flux(prompt, orientation, dest):
    """Cloudflare Workers AI (FLUX.1 schnell) ile görsel üretir. Kota/hata olursa None."""
    acc = os.environ.get("CF_ACCOUNT_ID", "").strip()
    tok = os.environ.get("CF_API_TOKEN", "").strip()
    if not acc or not tok or AI_STATE["dead"] or AI_STATE["used"] >= int(os.environ.get("AI_IMAGE_MAX", "100")):
        return None
    import base64
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    w, h = (1280, 720) if orientation == "landscape" else (720, 1280)
    for attempt, extra in enumerate(({},)):
        body = {"prompt": (prompt + ", " + STYLE)[:1900], "steps": 6}
        body.update(extra)
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={
            "Authorization": f"Bearer {tok}", "Content-Type": "application/json", "User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                res = json.load(r)
            img = base64.b64decode(res["result"]["image"])
            with open(dest, "wb") as f:
                f.write(img)
            AI_STATE["used"] += 1
            return dest
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "ignore")[:200]
            if e.code in (429, 402, 403) or "neurons" in msg.lower() or "limit" in msg.lower():
                log(f"   [AI görsel kotası doldu] {e.code} {msg[:100]}")
                AI_STATE["dead"] = True
                return None
            log(f"   [AI görsel hata] {e.code} {msg[:100]}")
        except Exception as e:
            log(f"   [AI görsel hata] {str(e)[:100]}")
    return None


AI_PROV = {"together_dead": False, "poll_used": 0, "poll_last": 0.0, "poll_dead": False}


BFL_MODEL = os.environ.get("BFL_MODEL", "flux-2-pro")                 # sadece kapak görseli (kalite önemli)
BFL_SAHNE_MODEL = os.environ.get("BFL_SAHNE_MODEL", "flux-2-klein-9b")  # sahne görselleri: ~3 kat ucuz
AYLIK_BUTCE = float(os.environ.get("BFL_AYLIK_BUTCE", "10"))            # ayda en fazla bu kadar $ harcanır
BUTCE_DOSYA = os.path.join(HERE, "assets", "bfl_harcama.json")         # harcama kaydı (iş akışı repoya işler)
_BFL_FIYAT = {"flux-2-pro": (0.03, 0.015), "flux-2-max": (0.07, 0.03), "flux-2-flex": (0.05, 0.05),
              "flux-2-klein-9b": (0.015, 0.002), "flux-2-klein-4b": (0.014, 0.001)}   # ilk MP, sonraki her MP


def _bfl_fiyat(model, w, h):
    ilk, ek = _BFL_FIYAT.get(model, (0.05, 0.05))      # bilinmeyen model: temkinli (pahalı) tahmin
    return ilk + ek * max(0.0, math.ceil(w * h / 1e6) - 1)


def _harcama():
    ay = time.strftime("%Y-%m")
    try:
        d = json.load(open(BUTCE_DOSYA))
    except Exception:
        d = {}
    return d, ay


def _harcama_ekle(tutar):
    d, ay = _harcama()
    d[ay] = round(d.get(ay, 0.0) + tutar, 4)
    os.makedirs(os.path.dirname(BUTCE_DOSYA), exist_ok=True)
    json.dump(d, open(BUTCE_DOSYA, "w"), indent=1)


def _tg_uyari(anahtar, metin):
    """Bütçe/kredi uyarısını Telegram'dan bir kez gönderir (aynı çalışmada tekrar etmez)."""
    if AI_PROV.get("uyari_" + anahtar):
        return
    AI_PROV["uyari_" + anahtar] = True
    log("   [UYARI] " + metin)
    try:
        import urllib.parse
        tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        cid_f = os.path.join(HERE, ".chat", "id")
        if tok and os.path.exists(cid_f):
            data = urllib.parse.urlencode({"chat_id": open(cid_f).read().strip(), "text": metin}).encode()
            urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=data), timeout=30).read()
    except Exception as e:
        log(f"   [Telegram uyarısı gönderilemedi] {str(e)[:80]}")


def _bfl_image(prompt, orientation, dest, style=None, size=None, model=None):
    """Black Forest Labs FLUX.2. BFL_API_KEY varsa. Sahneler ucuz modelle (klein), kapak pro ile.
    Video başına sayı sınırı (PAID_MAX) + aylık $ bütçesi (AYLIK_BUTCE) aşılmaz; aşılırsa ücretsiz servislere geçilir.
    İstek gönderilir, polling_url ile hazır olana kadar beklenir, imzalı adres 10 dk içinde indirilir."""
    key = os.environ.get("BFL_API_KEY", "").strip()
    if not key or AI_PROV.get("bfl_dead") or AI_PROV.get("butce_doldu"):
        return None
    if not model and AI_PROV.get("paid_used", 0) >= PAID_MAX:     # sahne sınırı; kapak (model verilen) her zaman hakkını alır
        return None
    w, h = size or ((1920, 1088) if orientation == "landscape" else (1088, 1920))      # tam HD, daha çok detay
    mdl = model or (BFL_MODEL if AI_PROV.get("klein_yok") else BFL_SAHNE_MODEL)
    fiyat = _bfl_fiyat(mdl, w, h)
    d, ay = _harcama()
    if d.get(ay, 0.0) + fiyat > AYLIK_BUTCE:
        AI_PROV["butce_doldu"] = True
        _tg_uyari("butce", f"Görsel bütçesi doldu: bu ay {d.get(ay, 0.0):.2f} $ harcandı (sınır {AYLIK_BUTCE:.2f} $). "
                           "Ücretli görsel üretimi durdu, videolar ücretsiz görsellerle devam ediyor.")
        return None
    body = {"prompt": (prompt + ", " + (style or STYLE))[:1800], "width": w, "height": h, "output_format": "jpeg"}
    hdr = {"x-key": key, "accept": "application/json", "Content-Type": "application/json", "User-Agent": UA}
    for attempt in range(4):
        try:
            req = urllib.request.Request(f"https://api.bfl.ai/v1/{mdl}", data=json.dumps(body).encode(), method="POST", headers=hdr)
            with urllib.request.urlopen(req, timeout=60) as r:
                job = json.load(r)
            poll = job.get("polling_url") or f"https://api.bfl.ai/v1/get_result?id={job['id']}"
            t0 = time.time()
            while time.time() - t0 < 180:
                time.sleep(1.5)
                with urllib.request.urlopen(urllib.request.Request(poll, headers=hdr), timeout=60) as r:
                    res = json.load(r)
                st = res.get("status")
                if st == "Ready":
                    url = res["result"]["sample"]
                    data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120).read()
                    with open(dest, "wb") as f:
                        f.write(data)
                    AI_PROV["paid_used"] = AI_PROV.get("paid_used", 0) + 1
                    _harcama_ekle(fiyat)
                    return dest
                if st in ("Error", "Failed") or "Moderated" in str(st) or st == "Content Moderated":
                    log(f"   [BFL görsel reddedildi] {st}")
                    return None
            log("   [BFL zaman aşımı]")
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "ignore")[:200]
            if e.code == 429:
                time.sleep(8 * (attempt + 1))
                continue
            log(f"   [BFL hata] {e.code} {msg[:150]}")
            if e.code == 404 and mdl == BFL_SAHNE_MODEL and not model and not AI_PROV.get("klein_yok"):
                AI_PROV["klein_yok"] = True                  # ucuz model adı bulunamadı: pro ile devam
                return _bfl_image(prompt, orientation, dest, style, size)
            if e.code in (401, 402, 403):
                AI_PROV["bfl_dead"] = True
                if e.code == 402:
                    _tg_uyari("kredi", "Black Forest Labs kredisi bitti. Videolar ücretsiz görsellerle devam ediyor; "
                                       "kredi yüklersen ücretli görsellere kendiliğinden geri döner.")
            return None
        except Exception as e:
            log(f"   [BFL hata] {str(e)[:100]}")
            time.sleep(4)
    return None


TOGETHER_MODEL = os.environ.get("TOGETHER_MODEL", "black-forest-labs/FLUX.2-pro")
PAID_MAX = int(os.environ.get("AI_PAID_MAX", "15"))          # video başına en fazla 15 ücretli görsel (~0,30 $)


def _together_image(prompt, orientation, dest):
    """Together AI ücretli FLUX.2 [pro] (TOGETHER_API_KEY varsa). Görsel başına ~0,03 $."""
    key = os.environ.get("TOGETHER_API_KEY", "").strip()
    if not key or AI_PROV["together_dead"] or AI_PROV.get("paid_used", 0) >= PAID_MAX:
        return None
    import base64
    w, h = (1280, 720) if orientation == "landscape" else (720, 1280)
    body = {"model": TOGETHER_MODEL, "prompt": (prompt + ", " + STYLE)[:1500],
            "width": w, "height": h, "n": 1, "response_format": "b64_json"}
    if "schnell" in TOGETHER_MODEL.lower():
        body["steps"] = 4
    for attempt in range(4):
        req = urllib.request.Request("https://api.together.xyz/v1/images/generations", data=json.dumps(body).encode(),
                                     method="POST", headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                res = json.load(r)
            d0 = res["data"][0]
            if d0.get("b64_json"):
                data = base64.b64decode(d0["b64_json"])
            else:
                data = urllib.request.urlopen(urllib.request.Request(d0["url"], headers={"User-Agent": UA}), timeout=120).read()
            with open(dest, "wb") as f:
                f.write(data)
            AI_PROV["paid_used"] = AI_PROV.get("paid_used", 0) + 1
            return dest
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "ignore")[:200]
            if e.code in (429, 500, 502, 503):
                time.sleep(10 * (attempt + 1))
                continue
            log(f"   [Together hata] {e.code} {msg[:150]}")
            if e.code in (401, 402, 403, 404):
                AI_PROV["together_dead"] = True
            return None
        except Exception as e:
            log(f"   [Together hata] {str(e)[:100]}")
            time.sleep(5)
    return None


def _pollinations_image(prompt, orientation, dest):
    """Pollinations ücretsiz (IP başına 45 sn'de 1 görsel, sağ altta filigran: kırpılır). Son çare."""
    if AI_PROV["poll_dead"] or AI_PROV["poll_used"] >= int(os.environ.get("AI_POLL_MAX", "24")):
        return None
    from PIL import Image
    import io
    w, h = (1280, 720) if orientation == "landscape" else (720, 1280)
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote((prompt + ", " + STYLE)[:900]) +
           f"?model=flux&width={w}&height={h}&nologo=true&seed={random.randint(1, 99999)}")
    for attempt in range(5):
        wait = 46 - (time.time() - AI_PROV["poll_last"])
        if wait > 0:
            time.sleep(wait)
        AI_PROV["poll_last"] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            data = urllib.request.urlopen(req, timeout=180).read()
            im = Image.open(io.BytesIO(data)).convert("RGB")
            iw, ih = im.size
            im = im.crop((0, 0, iw, int(ih * 0.93))).resize((iw, ih), Image.LANCZOS)   # filigranı at
            im.save(dest)
            AI_PROV["poll_used"] += 1
            return dest
        except urllib.error.HTTPError as e:
            if e.code in (402, 429, 503):
                time.sleep(20)
                continue
            AI_PROV["poll_dead"] = True
            return None
        except Exception:
            continue
    AI_PROV["poll_dead"] = True
    return None


GCACHE = os.path.join(HERE, ".gorsel")


def _gkey(*parts):
    import hashlib
    return hashlib.sha256("|".join(str(x) for x in parts).encode()).hexdigest()[:24]


def find_old_plan(paras):
    """Kredisiz yeniden üretim için: bu senaryonun daha önce kullanılmış sahne planı (görselleri kayıtta olan)."""
    import glob
    best, best_hits = None, 0
    for f in glob.glob(os.path.join(GCACHE, "sahne_*.json")):
        try:
            data = json.load(open(f))
        except Exception:
            continue
        if not isinstance(data, list) or len(data) != len(paras):
            continue
        prompts = [x for row in data for x in row]
        hits = sum(os.path.exists(os.path.join(GCACHE, _gkey(x, "landscape", OLD_STYLE) + ".img")) for x in prompts)
        if prompts and hits / len(prompts) >= 0.7 and hits > best_hits:
            best, best_hits = data, hits
    return best


def reuse_pool(scenes, hint, new_max=6):
    """Kredi tasarrufu (Furkan: krediyi minimumda tut): aynı konunun daha önce üretilmiş görsellerini havuz yapar;
    yeni sahne tariflerini havuzdaki en benzer görselle eşler. En az benzeyen en fazla new_max sahne için yeni görsel üretilir."""
    import glob
    hint_w = [h.strip().lower() for h in hint.split(",") if h.strip()]
    pool, seen = [], set()
    for f in sorted(glob.glob(os.path.join(GCACHE, "sahne_*.json")), key=os.path.getmtime, reverse=True):
        try:
            data = json.load(open(f))
        except Exception:
            continue
        if not isinstance(data, list):
            continue
        prompts = [x for row in data if isinstance(row, list) for x in row if isinstance(x, str)]
        if not prompts:
            continue
        hit = sum(any(h in x.lower() for h in hint_w) for x in prompts) / len(prompts)
        if hit < 0.15:
            continue
        for x in prompts:
            if x not in seen and os.path.exists(os.path.join(GCACHE, _gkey(x, "landscape", STYLE) + ".img")):
                pool.append(x)
                seen.add(x)
    if not pool:
        log("Havuz: eşleşen eski görsel yok, normal üretim")
        return scenes
    # birbirine çok benzeyen eski görseller (aynı tariften iki kez üretilmiş) havuzdan çıkar: videoda tekrar hissi olmasın
    try:
        from PIL import Image
        import io

        def ahash(x):
            raw = open(os.path.join(GCACHE, _gkey(x, "landscape", STYLE) + ".img"), "rb").read()
            im = Image.open(io.BytesIO(raw)).convert("L").resize((16, 9), Image.BILINEAR)
            px = list(im.getdata())
            m = sum(px) / len(px)
            return [1 if p > m else 0 for p in px]
        kept, hashes = [], []
        for x in pool:
            h = ahash(x)
            if all(sum(a != b for a, b in zip(h, q)) > 18 for q in hashes):
                kept.append(x)
                hashes.append(h)
        if len(kept) < len(pool):
            log(f"Havuz: {len(pool) - len(kept)} benzer görsel ayıklandı")
        pool = kept
    except Exception as e:
        log(f"Havuz benzerlik kontrolü atlandı: {str(e)[:80]}")

    def words(x):
        return set(re.findall(r"[a-z]{4,}", x.lower())) - {"with", "from", "that", "this", "into", "light", "dark", "shot", "scene"}
    flat = [(k, j, x) for k, row in enumerate(scenes) for j, x in enumerate(row)]
    pw = [words(x) for x in pool]
    cand = []
    for k, j, x in flat:
        w = words(x)
        sims = [(len(w & q) / (len(w | q) or 1), i) for i, q in enumerate(pw)]
        cand.append(sorted(sims, reverse=True))
    order = sorted(range(len(flat)), key=lambda n: -cand[n][0][0])
    used, out, new = set(), [list(r) for r in scenes], 0
    weakest = sorted(range(len(flat)), key=lambda n: cand[n][0][0])[:new_max]
    for n in order:
        k, j, x = flat[n]
        if n in weakest:
            new += 1
            continue                                  # yeni üretilecek (kendi tarifi kalır)
        pick = next((i for _, i in cand[n] if i not in used), None)
        if pick is None:
            pick = cand[n][0][1]                      # havuz bitti: en benzerini tekrar kullan
        used.add(pick)
        out[k][j] = pool[pick]
    log(f"Havuz: {len(pool)} eski görsel; {len(flat) - new} sahne havuzdan, {new} yeni görsel üretilecek")
    return out


def fit_groups(groups, n):
    """Cümle gruplarını en kısa komşu çiftleri birleştirerek n'e indirir (görsel tekrarı olmasın diye)."""
    g = [list(x) for x in groups]
    while len(g) > max(1, n):
        i = min(range(len(g) - 1), key=lambda j: g[j + 1][2] - g[j][1])
        g[i] = [g[i][0] + " " + g[i + 1][0], g[i][1], g[i + 1][2]]
        del g[i + 1]
    return g


def plan_cache(name, key, fn):
    """Senaryoya bağlı planları (sahne tarifleri, stok planı) saklar: aynı senaryo tekrar üretilirse aynı tarifler gelir,
    görseller de önbellekten gelir, kredi harcanmaz."""
    os.makedirs(GCACHE, exist_ok=True)
    path = os.path.join(GCACHE, f"{name}_{key}.json")
    if os.path.exists(path):
        try:
            return json.load(open(path))
        except Exception:
            pass
    val = fn()
    if val is not None:
        json.dump(val, open(path, "w"))
    return val


def cf_image(prompt, orientation, dest):
    """Aynı tarif + stil daha önce üretildiyse önbellekten (0 kredi)."""
    os.makedirs(GCACHE, exist_ok=True)
    c = os.path.join(GCACHE, _gkey(prompt, orientation, STYLE) + ".img")
    if os.path.exists(c):
        shutil.copy(c, dest)
        return dest
    if KREDISIZ:
        return None                       # kayıtta yoksa ücretli/düşük kaliteli üretim yapma
    p = _cf_image_uncached(prompt, orientation, dest)
    if p and os.path.exists(p):
        shutil.copy(p, c)
    return p


def _gemini_image(prompt, orientation, dest, style=None):
    """Birincil görsel üretici: Google Gemini Image / Nano Banana / Imagen (GEMINI_API_KEY)."""
    try:
        import google_ai
        return google_ai.generate_image(prompt, orientation=orientation, dest=dest, style=style or STYLE)
    except Exception as e:
        log(f"   [Gemini görsel üretim hatası] {str(e)[:120]}")
        return None


def _nvidia_nim_image(prompt, orientation, dest, style=None):
    try:
        import nvidia_llm
        return nvidia_llm.generate_image(prompt, orientation=orientation, dest=dest, style=style or STYLE)
    except Exception:
        return None


def _cf_image_uncached(prompt, orientation, dest):
    """Görsel üretim sırası (Gemini birincil + diğerleri destek):
    1) Google Gemini Görsel Üretimi (Nano Banana / Imagen),
    2) NVIDIA NIM Cloud API (flux.1-schnell / flux.1-dev),
    3) Cloudflare Workers AI (FLUX),
    4) BFL / Together yedekleri."""
    res = _gemini_image(prompt, orientation, dest, style=STYLE)
    if res:
        return res
    res = _nvidia_nim_image(prompt, orientation, dest, style=STYLE)
    if res:
        return res
    res = _cf_flux(prompt, orientation, dest)
    if res:
        return res
    res = _bfl_image(prompt, orientation, dest) or _together_image(prompt, orientation, dest)
    if res:
        return res
    if os.environ.get("POLLINATIONS_YEDEK") == "1":
        return _pollinations_image(prompt, orientation, dest)
    return None


def ai_clips(scenes, orientation, workdir, tag, need, stockq=None, used=None):
    """Her sahne için bir görsel: sahneye gerçek görüntü uyuyorsa (stockq) 4K stok video, yoksa yapay zeka çizimi."""
    out = []
    for i, sc in enumerate((scenes or [])[:need]):
        q = (stockq or [])[i] if stockq and i < len(stockq) else ""
        if q and used is not None:
            v = fetch_stock(q, orientation, workdir, used)
            if v:
                out.append(v)
                continue
        p = cf_image(sc, orientation, os.path.join(workdir, f"ai_{tag}_{i}.png"))
        if p:
            out.append({"path": p, "duration": 999, "still": True})
    return out


_STOP = {"a", "an", "the", "of", "in", "on", "at", "with", "and", "to", "old", "close", "up", "view", "shot"}


def fetch_stock(query, orientation, workdir, used):
    return None
    key = os.environ.get("PEXELS_API_KEY", "").strip()
    if STOCK_STATE["n"] >= STOCK_MAX:
        return None
    if not key:
        return fetch_stock_pixabay(query, orientation, workdir, used)
    try:
        url = ("https://api.pexels.com/videos/search?" + urllib.parse.urlencode(
            {"query": query, "orientation": orientation, "size": "large", "per_page": 15}))
        req = urllib.request.Request(url, headers={"Authorization": key, "User-Agent": UA})
        with urllib.request.urlopen(req, timeout=40) as r:
            data = json.load(r)
    except Exception as e:
        log(f"   [stok arama hatası] {query}: {str(e)[:80]}")
        return None
    words = [w for w in re.findall(r"[a-z]+", query.lower()) if w not in _STOP and len(w) > 2]
    for v in data.get("videos", []):
        if v["id"] in used or not (5 <= (v.get("duration") or 0) <= 40):
            continue
        slug = (v.get("url") or "").lower()
        if words and not any(w[:5] in slug for w in words):      # alakasız görüntü olmasın
            continue
        files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")]
        big = "width" if orientation == "landscape" else "height"
        files = [f for f in files if f[big] >= 1920 and f[big] <= 4096]
        if not files:
            continue
        f = max(files, key=lambda f: f[big])
        try:
            p = download(f["link"], os.path.join(workdir, f"px_{v['id']}.mp4"))
        except Exception as e:
            log(f"   [stok indirilemedi] {v['id']}: {str(e)[:60]}")
            continue
        used.add(v["id"])
        STOCK_STATE["n"] += 1
        CREDITS.setdefault(p, "Pexels")
        log(f"   gerçek görüntü: '{query}' -> {f['width']}x{f['height']}")
        return {"path": p, "duration": duration(p)}
    return None


def fetch_stock_pixabay(query, orientation, workdir, used):
    """Pixabay'den aramaya GERÇEKTEN uyan (etiketlerinde arama kelimesi geçen) en yüksek çözünürlüklü video."""
    key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not key:
        return None
    try:
        url = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode(
            {"key": key, "q": query[:100], "per_page": 30, "safesearch": "true"})
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=40) as r:
            data = json.load(r)
    except Exception as e:
        log(f"   [pixabay arama hatası] {query}: {str(e)[:80]}")
        return None
    words = [w for w in re.findall(r"[a-z]+", query.lower()) if w not in _STOP and len(w) > 2]
    # Stok olduğu belli olan "ucuz" görüntüleri ele: animasyon/çizim/yeşil perde/ofiste gülümseyen insanlar/yazılı intro vb.
    cheap = re.compile(r"animation|animated|cartoon|3d|render|illustration|green ?screen|chroma|loop|intro|logo|text|"
                       r"presentation|template|abstract|particles|background|wallpaper|smiling|smile|handshake|"
                       r"teamwork|meeting|office|business ?people|thumbs|selfie|vlog|emoji|icon|vector|clipart", re.I)
    cands = []
    for v in data.get("hits", []):
        vid = f"pb{v['id']}"
        if vid in used or v.get("type") == "animation" or not (6 <= (v.get("duration") or 0) <= 40):
            continue
        tags = (v.get("tags") or "").lower() + " " + (v.get("pageURL") or "").lower()
        if cheap.search(tags):
            continue
        hit = sum(1 for w in words if w[:5] in tags)
        if words and hit < min(2, len(words)):
            continue                                   # alakasız görüntü olmasın: en az 2 kelime eşleşsin
        files = [f for f in (v.get("videos") or {}).values() if f.get("url") and f.get("width")]
        big = "width" if orientation == "landscape" else "height"
        files = [f for f in files if f.get(big, 0) >= 1920 and (orientation != "landscape" or f["width"] > f["height"])]
        if not files:
            continue
        f = max(files, key=lambda f: f[big])
        # kalite puanı: konu eşleşmesi + topluluk beğenisi (indirme/beğeni) + 4K + sinematik etiketler
        score = hit * 3 + math.log10(1 + (v.get("downloads") or 0)) + 2 * math.log10(1 + (v.get("likes") or 0))
        score += 3 if f.get(big, 0) >= 3840 else 0
        score += 2 if re.search(r"cinematic|night|aerial|drone|close.?up|macro|slow motion|dark|moody", tags) else 0
        cands.append((score, v, f))
    for score, v, f in sorted(cands, key=lambda c: -c[0])[:3]:
        try:
            p = download(f["url"], os.path.join(workdir, f"pb_{v['id']}.mp4"))
        except Exception as e:
            log(f"   [pixabay indirilemedi] {v['id']}: {str(e)[:60]}")
            continue
        used.add(f"pb{v['id']}")
        STOCK_STATE["n"] += 1
        CREDITS.setdefault(p, "Pixabay")
        log(f"   gerçek görüntü (Pixabay): '{query}' -> {f['width']}x{f['height']}, puan {score:.1f} ({len(cands)} aday)")
        return {"path": p, "duration": duration(p)}
    return None


STOCK_MAX = int(os.environ.get("STOK_MAX", "0"))   # Kesin kural: ucuz stok fotoğraf/video kullanılmaz; anlatıma özel AI görselleri üretilir
STOCK_STATE = {"n": 0}


def stock_plan(groups, topic=""):
    """Yalnızca olayın GERÇEKTEN geçtiği somut yer/şehir/bina/kurum anlatılıyorsa İngilizce stok araması üretir;
    soyut kavramlar, genel sokak/ofis/insan görüntüleri için ASLA stok video araması üretmez."""
    try:
        import google_ai
        key = google_ai.api_key(required=False)
        if not key or os.environ.get("STOK_VIDEO", "0") != "1":
            return None
        if not (os.environ.get("PEXELS_API_KEY", "").strip() or os.environ.get("PIXABAY_API_KEY", "").strip()):
            return None
        out = []
        for i in range(0, len(groups), 7):
            gch = groups[i:i + 7]
            listing = "\n".join(f"{j + 1}. " + " ".join(f"({chr(97 + q)}) {g[:260]}" for q, g in enumerate(gs)) for j, gs in enumerate(gch))
            prompt = (
                f"Video konusu: {topic}. Anlatım cümle gruplarına (a), (b)... bölündü.\n"
                "KESİN KURAL: Yalnızca o cümlede OLAYIN GEÇTİĞİ GERÇEK BİR ŞEHİR, ÜLKE, RESMÎ BİNA veya SOMUT MEKÂN "
                "(ör. 'Istanbul aerial skyline', 'Capitol Hill Washington exterior', 'Central Bank building exterior') "
                "açıkça geçiyorsa 2-4 kelimelik somut İngilizce mekân araması yaz. "
                "Soyut anlatım, para hareketi, genel ofis, sokak, yağmur, telefon, bilgisayar, el sıkışma veya genel ruh hali için "
                "KESİNLİKLE boş \"\" bırak.\n\n"
                f"{listing}\n\nSadece JSON: {{\"stock\": [[\"...\" ya da \"\", ...], ...]}} ({len(gch)} liste)"
            )
            data = google_ai.generate(prompt, json_out=True, temperature=0.2, max_tokens=3000, tier="flash")
            st = data.get("stock", [])
            for j, gs in enumerate(gch):
                row = st[j] if j < len(st) and isinstance(st[j], list) else []
                out.append([(row[q].strip() if q < len(row) and isinstance(row[q], str) else "") for q in range(len(gs))])
        n = sum(1 for r in out for x in r if x)
        log(f"Gerçek mekân stok planı: {n} sahne")
        return out
    except Exception as e:
        log(f"   [stok planı alınamadı] {str(e)[:120]}")
        return None


SCENE_SEC = float(os.environ.get("SCENE_SEC", "3.6"))     # Sadece Enes temposu: ortalama ~3.5 sn'de bir yeni görsel/kesme


def auto_visual_callouts(paras, topic="", covered_paras=None):
    """Şema etiketi olmayan paragraflardaki görselleri Sadece Enes tarzı hareketli mini-şema ([A] -> [B]) ile destekler.
    Dönüş: {paragraf_indeksi: {'badge': '...', 'a': '...', 'b': '...'}}"""
    covered_paras = set(covered_paras or ())
    try:
        import google_ai
        targets = [(i, p) for i, p in enumerate(paras) if i > 0 and i not in covered_paras and len(p) >= 90]
        # Görselleri boğmamak ama hiçbir bölümü de kuru bırakmamak için şemasız paragraflardan dengeli seçim
        selected = targets[::3][:5] if len(targets) > 5 else targets[:5]
        if not selected:
            return {}
        lang_hint = (
            "Write badge (1-2 words, e.g. 'KEY FACT', 'MONEY TRAIL', 'LOCATION') and node labels in crisp UPPERCASE/title English (max 3-4 words per node)."
            if EN
            else "Rozet (1-2 kelime: ör. 'KRİTİK DETAY', 'PARA AKIŞI', 'OLAY YERİ', 'MEKANİZMA') ve kutu metinlerini çok kısa, vurucu Türkçe yaz (kutu başına en fazla 3-4 kelime, alt satır gerekiyorsa 'Başlık: kısa detay' biçiminde)."
        )
        listing = "\n".join(f"[{idx}] {txt[:360]}" for idx, txt in selected[:16])
        prompt = (
            f"Video konusu: {topic}\n"
            "Aşağıdaki belgesel/haber paragrafları ekranda gerçek yer/kişi veya sahne görseliyle oynarken, "
            "görselin üst köşesine Sadece Enes tarzı hareketli bir mini-şema ([A] -> [B] sebep-sonuç / mekanizma / kritik veri kartı) bindireceğiz.\n"
            f"{lang_hint}\n"
            "Her paragraf için o paragrafın en vurucu somut bilgisini 2 bağlantılı kutu ('a' -> 'b') olarak özetle.\n\n"
            f"{listing}\n\n"
            "Sadece JSON döndür: {\"callouts\": [{\"p\": paragraf_no_int, \"badge\": \"...\", \"a\": \"...\", \"b\": \"...\"}]}"
        )
        data = google_ai.generate(prompt, json_out=True, temperature=0.3, max_tokens=3000, tier="flash", role="worker")
        out = {}
        for item in (data.get("callouts") or []):
            try:
                pi = int(item.get("p"))
                a = str(item.get("a") or "").strip()
                b = str(item.get("b") or "").strip()
                badge = str(item.get("badge") or "").strip()
                if a and pi >= 1:
                    out[pi] = {"badge": badge, "a": a, "b": b}
            except Exception:
                continue
        return out
    except Exception as e:
        log(f"   [görsel destek şemaları atlandı] {str(e)[:120]}")
        return {}
LAND_W = int(os.environ.get("LAND_W", "3840"))
LAND_H = LAND_W * 9 // 16
CREDITS = {}


def mix_clips(scenes, queries, orientation, workdir, tag, d, used, search, photos=None, per=8.0, stockq=None):
    """Paragraf süresine göre yapay zeka görselleri ve stok videoyu dönüşümlü dizer (hareket + konu bağı)."""
    total_n = max(1, round(d / per))
    n_ai = min(10, len(scenes)) if scenes else 0          # sahne planındaki her cümle grubu için bir görsel
    if photos:                                             # Furkan: gerçek görsel/video öncelikli, yapay zeka azalır
        n_ai = max(1 if len(photos) < 2 else 0, n_ai - len(photos))
        if len(photos) >= 2:
            n_ai = min(n_ai, 2)
        if EN:                                             # Noxa: gerçek görüntü varsa çizim yalnız eksik kalan süreye
            n_ai = max(0, min(n_ai, total_n - len(photos)))
    ai = ai_clips(scenes, orientation, workdir, tag, n_ai, stockq, used)
    vids = []
    if os.environ.get("STOK_VIDEO") == "1":      # alakasız stok görüntü sorun çıkardı: varsayılan kapalı
        vids = fetch_clips(queries, orientation, workdir, used, need=max(1, total_n - len(ai)) if len(ai) < total_n else 0, search=search)
    out = []
    for i in range(max(len(ai), len(vids))):
        if i < len(vids):
            out.append(vids[i])
        if i < len(ai):
            out.append(ai[i])
    if photos:
        out = photos + out
    return out



def make_fact_card(text, dest, W=3840, H=2160):
    """Görsel bulunamayan paragraf için sade koyu kart: paragrafın ana cümlesi, altın çizgi."""
    from PIL import Image, ImageDraw, ImageFont
    s_ = W / 1920.0
    img = Image.new("RGB", (W, H), (8, 10, 14))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = abs(y / H - 0.5)
        v = int(26 - 30 * t)
        d.line([(0, y), (W, y)], fill=(max(6, v), max(8, v + 1), max(11, v + 4)))
    font = ImageFont.truetype(os.path.join(_FD, "Montserrat.ttf"), int(70 * s_))
    try:
        font.set_variation_by_axes([600])
    except Exception:
        pass
    maxw = W * 0.74
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= maxw:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    lines = lines[:4]
    lh = int(100 * s_)
    y0 = (H - lh * len(lines)) / 2
    for i, l in enumerate(lines):
        d.text((W / 2, y0 + i * lh + lh / 2), l, font=font, fill=(240, 232, 218), anchor="mm")
    cy = y0 + lh * len(lines) + 50 * s_
    d.rectangle([W / 2 - 150 * s_, cy, W / 2 + 150 * s_, cy + 3 * s_], fill=((200, 22, 30) if EN else (201, 162, 75)))
    if EN:                                 # NOXA: sol üstte dosya etiketi, nokta ızgarası
        import noxa_grafik as _nx
        dd = ImageDraw.Draw(img)
        dd.rectangle([110 * s_, 96 * s_, 126 * s_, 112 * s_], fill=(200, 22, 30))
        _nx.spaced(dd, (142 * s_, 92 * s_), "KEY POINT", _nx.M(22 * s_, True), (150, 150, 158), track=5 * s_)
    img.save(dest, quality=93)
    return dest


def main_sentence(par):
    ss = [x.strip() for x in re.split(r"(?<=[.!?])\s+", par.replace("[duraklama]", " ")) if x.strip()]
    best = max(ss[:3] or [par], key=lambda x: (30 <= len(x) <= 90, -abs(len(x) - 60)))
    return best[:110]



def make_message_card(sender, texts, dest, W=3840, H=2160):
    """Telefon ekranında mesaj (canlandırma): karanlık, sinematik zemin; ince çerçeveli modern telefon hafif açılı durur,
    arkasında kırmızı ışık; koyu sohbet arayüzü (avatar, ad, saat, okundu işaretleri). Altta küçük, sade not."""
    import numpy as np
    import cv2
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    s = W / 1920.0
    FD = _FD
    def F(n, wgt=500):
        f_ = ImageFont.truetype(os.path.join(FD, "Montserrat.ttf"), int(n * s))
        try:
            f_.set_variation_by_axes([wgt])
        except Exception:
            pass
        return f_
    rng = np.random.default_rng(5)
    # zemin
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    g = np.clip(1 - np.sqrt(((xx - W * 0.5) / (W * 0.33)) ** 2 + ((yy - H * 0.5) / (H * 0.55)) ** 2), 0, 1) ** 2
    bg = np.stack([7 + 60 * g, 7 + 9 * g, 9 + 10 * g], -1) + rng.normal(0, 2.0, (H, W, 1))
    base = Image.fromarray(bg.clip(0, 255).astype(np.uint8)).convert("RGBA")
    # telefon (düz çizilir, sonra perspektif)
    pw, ph = int(560 * s), int(1140 * s)
    ph_img = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    d = ImageDraw.Draw(ph_img)
    R = int(78 * s)
    d.rounded_rectangle([0, 0, pw - 1, ph - 1], R, fill=(22, 23, 26, 255))
    d.rounded_rectangle([2 * s, 2 * s, pw - 3 * s, ph - 3 * s], R, outline=(70, 72, 78, 255), width=max(1, int(2 * s)))
    m = int(14 * s)
    sx0, sy0, sx1, sy1 = m, m, pw - m, ph - m
    d.rounded_rectangle([sx0, sy0, sx1, sy1], R - m, fill=(11, 20, 26, 255))
    d.rounded_rectangle([pw / 2 - 62 * s, sy0 + 18 * s, pw / 2 + 62 * s, sy0 + 52 * s], int(17 * s), fill=(0, 0, 0, 255))
    d.text((sx0 + 44 * s, sy0 + 35 * s), "23:41", font=F(19), fill=(235, 238, 242, 255), anchor="lm")
    # üst çubuk
    d.rectangle([sx0, sy0 + 76 * s, sx1, sy0 + 176 * s], fill=(22, 32, 39, 255))
    d.text((sx0 + 28 * s, sy0 + 126 * s), "‹", font=F(46), fill=(220, 226, 232, 255), anchor="lm")
    d.ellipse([sx0 + 62 * s, sy0 + 98 * s, sx0 + 118 * s, sy0 + 154 * s], fill=(96, 110, 128, 255))
    d.text((sx0 + 90 * s, sy0 + 126 * s), (sender[:1] or "?").upper(), font=F(26), fill=(240, 244, 248, 255), anchor="mm")
    d.text((sx0 + 136 * s, sy0 + 112 * s), sender[:18], font=F(26, 700), fill=(240, 244, 248, 255), anchor="lm")
    d.text((sx0 + 136 * s, sy0 + 142 * s), ("online" if EN else "çevrimiçi"), font=F(18), fill=(120, 200, 150, 255), anchor="lm")
    # mesaj balonları (gelen)
    y = sy0 + 220 * s
    fnt = F(31, 500)
    maxw = (sx1 - sx0) - 120 * s
    for n_, tx in enumerate(texts):
        words, lines, cur = tx.split(), [], ""
        for w_ in words:
            t_ = (cur + " " + w_).strip()
            if d.textlength(t_, font=fnt) <= maxw:
                cur = t_
            else:
                lines.append(cur)
                cur = w_
        lines.append(cur)
        lh = 44 * s
        bw = max(d.textlength(l, font=fnt) for l in lines) + 96 * s
        bh = lh * len(lines) + 46 * s
        x0 = sx0 + 26 * s
        d.rounded_rectangle([x0, y, x0 + bw, y + bh], int(22 * s), fill=(32, 44, 51, 255))
        d.polygon([(x0, y + 6 * s), (x0 - 12 * s, y), (x0 + 14 * s, y)], fill=(32, 44, 51, 255))
        for i, l in enumerate(lines):
            d.text((x0 + 22 * s, y + 18 * s + i * lh + lh / 2), l, font=fnt, fill=(233, 237, 240, 255), anchor="lm")
        d.text((x0 + bw - 16 * s, y + bh - 14 * s), f"23:{38 + n_:02d}", font=F(15), fill=(140, 152, 160, 255), anchor="rm")
        y += bh + 18 * s
    d.rounded_rectangle([sx0 + 20 * s, sy1 - 100 * s, sx1 - 90 * s, sy1 - 36 * s], int(32 * s), fill=(32, 44, 51, 255))
    d.text((sx0 + 50 * s, sy1 - 68 * s), ("Message" if EN else "Mesaj"), font=F(21), fill=(130, 142, 150, 255), anchor="lm")
    d.ellipse([sx1 - 78 * s, sy1 - 100 * s, sx1 - 18 * s, sy1 - 40 * s], fill=(0, 168, 132, 255))
    # perspektif: hafif sağa dönük, öne eğik
    src = np.float32([[0, 0], [pw, 0], [pw, ph], [0, ph]])
    cx, cy = W * 0.5, H * 0.5
    sc = (H * 0.94) / ph
    hw, hh = pw * sc / 2, ph * sc / 2
    dst = np.float32([[cx - hw * 0.96, cy - hh * 0.97], [cx + hw * 1.0, cy - hh * 1.02],
                      [cx + hw * 1.02, cy + hh * 1.0], [cx - hw * 0.98, cy + hh * 0.95]])
    M = cv2.getPerspectiveTransform(src, dst)
    warped = Image.fromarray(cv2.warpPerspective(np.asarray(ph_img), M, (W, H), flags=cv2.INTER_AREA), "RGBA")
    a_ = warped.getchannel("A")
    glow = Image.new("RGBA", (W, H), (210, 40, 36, 0))
    glow.putalpha(a_.filter(ImageFilter.GaussianBlur(90 * s)).point(lambda v: int(v * 0.55)))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.putalpha(a_.filter(ImageFilter.GaussianBlur(40 * s)).point(lambda v: int(v * 0.9)))
    base.alpha_composite(glow)
    base.alpha_composite(sh, (int(24 * s), int(36 * s)))
    base.alpha_composite(warped)
    dd = ImageDraw.Draw(base)
    lab = "CANLANDIRMA  ·  İDDİANAMEDE GEÇEN MESAJ"
    lf = F(17, 600)
    x = W / 2 - (sum(dd.textlength(c, font=lf) + 5 * s for c in lab)) / 2
    for c in lab:
        dd.text((x, H - 50 * s), c, font=lf, fill=(170, 164, 156, 255), anchor="lm")
        x += dd.textlength(c, font=lf) + 5 * s
    base.convert("RGB").save(dest, quality=94)
    return dest


def make_document_card(title, quote, dest, W=3840, H=2160):
    """Belgeden alıntı (canlandırma): masada lamba altında duran gerçekçi sayfa, alıntı fosforlu kalemle çizilmiş;
    belge kartıyla (grafik.render_document) aynı görünüm, tek kare."""
    import grafik
    tmp = dest + ".mov"
    grafik.render_document(title, ["*" + quote], [0.0], 3.2 if EN else 2.0, 1920, 1080, tmp)
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", "2.5" if EN else "1.35", "-i", tmp, "-frames:v", "1",
         "-vf", f"scale={W}:{H}:flags=lanczos", dest])
    os.remove(tmp)
    return dest


def auto_cards(paras, workdir, W, H):
    """Senaryoda tırnak içinde geçen mesaj ve belge alıntılarını otomatik kart yapar. [(paragraf_no, dosya)]"""
    out = []
    pat = re.compile(r'["“]([^"”]{35,260})["”]')
    for k, p in enumerate(paras):
        low = p.lower()
        marks = [i for i, ch in enumerate(p) if ch in '"“”']
        q = None
        if len(marks) % 2 == 0:
            for a, b in zip(marks[0::2], marks[1::2]):
                seg = p[a + 1:b].strip()
                if 35 <= len(seg) <= 260 and len(seg.split()) >= 6:
                    q = seg
                    break
        if not q:
            continue
        dest = os.path.join(workdir, f"auto_{k}.jpg")
        try:
            nm = re.search(r"\b([A-ZÇĞİÖŞÜ][a-zçğıöşü]{2,})\b[\"”]?\s+diye", p)
            if EN:
                nm = re.search(r"\b([A-Z][a-z]{2,})\s+(?:texted|wrote|messaged)", p)
                if re.search(r"\b(text|texted|message|messaged|whatsapp|wrote)\b", low):
                    make_message_card(nm.group(1) if nm else "Unknown number", [q], dest, W, H)
                elif re.search(r"indictment|report|ruling|verdict|transcript|wiretap|court filing", low):
                    make_document_card("From the indictment" if "indictment" in low else "From the file", q, dest, W, H)
                else:
                    continue
            elif "mesaj" in low or "yazıyor" in low:
                make_message_card(nm.group(1) if nm else "Bilinmeyen numara", [q], dest, W, H)
            elif re.search(r"iddianame|rapor|karar|tutanak", low):
                make_document_card("İddianameden" if "iddianame" in low else "Belgeden", q, dest, W, H)
            else:
                continue
            out.append((k, dest))
        except Exception as e:
            log(f"   [otomatik kart yapılamadı] {str(e)[:100]}")
    return out

IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")
VID_EXT = (".mp4", ".mov", ".mkv", ".webm")


_CAPTION_STOP = {"için", "görsel", "video", "fotoğraf", "fotograf", "olan", "ile", "bir", "bu", "şu"}


def _auto_caption(path, topic, is_video=False):
    """Furkan elle caption yazmadıysa: Gemini vision ile görseli otomatik 'tara' — kısa açıklama,
    kapak (thumbnail) için uygun mu, hangi anahtar kelimelerle sahneye eşlenmeli. Sonucu
    path + '.caption.txt'e yazar (bir daha asla yeniden çağrılmaz, ücretsiz kotayı boşa harcamaz)."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return
    tmp_frame = None
    try:
        import script_writer as sw
        img_path = path
        if is_video:
            tmp_frame = path + "._frame.jpg"
            run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", "1", "-i", path,
                 "-frames:v", "1", tmp_frame])
            img_path = tmp_frame
        b64 = base64.b64encode(open(img_path, "rb").read()).decode()
        mime = "image/png" if img_path.lower().endswith(".png") else "image/jpeg"
        prompt = (
            f"Bu görsel/video karesi bir belgesel/suç videosu için Furkan'ın kendi arşivinden yüklendi. "
            f"Konu: {topic}\n"
            "1) Görseli TEK kısa cümleyle tanımla (kim/ne/nerede; varsa ilgili kişinin adını kullan).\n"
            "2) Bu görsel bir YouTube kapak (thumbnail) görseli olarak uygun mu? (net yüz, dramatik an, "
            "dikey/yatay kırpılabilir kompozisyon = evet; bulanık/alakasız/çok kalabalık = hayır)\n"
            "Sadece JSON döndür: {\"aciklama\": \"...\", \"kapak_uygun\": true/false, "
            "\"anahtar_kelimeler\": [\"...\", \"...\"]}"
        )
        payload = {"contents": [{"role": "user", "parts": [
            {"text": prompt}, {"inline_data": {"mime_type": mime, "data": b64}}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
        data = None
        for model in sw.model_candidates(key)[:3]:
            try:
                resp = sw.http("POST", f"{sw.API}/models/{model}:generateContent", key, payload)
                data = sw.parse_json(sw.extract_text(resp))
                break
            except Exception:
                continue
        if not data:
            log(f"   [otomatik görsel analizi başarısız, genel havuza düşüyor] {os.path.basename(path)}")
            return
        parts = [str(data.get("aciklama", ""))] + [str(k) for k in (data.get("anahtar_kelimeler") or [])]
        if data.get("kapak_uygun"):
            parts.append("kapak")
        cap = " ".join(p for p in parts if p).strip()
        if cap:
            open(path + ".caption.txt", "w", encoding="utf-8").write(cap)
            log(f"   [otomatik tarandı] {os.path.basename(path)}: {cap[:80]}")
    except Exception as e:
        log(f"   [otomatik görsel analizi atlandı] {os.path.basename(path)}: {str(e)[:100]}")
    finally:
        if tmp_frame and os.path.exists(tmp_frame):
            os.remove(tmp_frame)


def _caption_info(p):
    """p + '.caption.txt' varsa (elle ya da otomatik tarama) oku: (kapak_mi, anahtar_kelimeler)."""
    cp = p + ".caption.txt"
    if not os.path.exists(cp):
        return False, []
    try:
        cap = open(cp, encoding="utf-8").read().strip().lower()
    except Exception:
        return False, []
    kapak = "kapak" in cap
    words = re.findall(r"[a-zçğıöşü0-9]+", cap)
    keys = [w for w in words if len(w) >= 4 and w != "kapak" and w not in _CAPTION_STOP]
    return kapak, keys


def local_media(dirpath, topic=""):
    """Furkan'ın bir konu klasörüne (bekleyen_konular/.../medya/) yüklediği gerçek görsel/videolar.
    Her videoyu/telifsiz görseli (Furkan'ın kendi arşivi) sahne havuzunda EN ÖNCELİKLİ kaynak yapar.
    Furkan elle caption yazdıysa (Telegram'da 'kapak' / 'Fatih mahallesi' gibi) onu kullanır; yazmadıysa
    Gemini vision ile görseli KENDİSİ tarar (_auto_caption) — elle etiketleme ŞART DEĞİL."""
    out = []
    if not dirpath or not os.path.isdir(dirpath):
        return out
    for f in sorted(os.listdir(dirpath)):
        p = os.path.join(dirpath, f)
        low = f.lower()
        if not os.path.isfile(p) or low.startswith(".") or low.endswith(".caption.txt"):
            continue
        try:
            is_video = low.endswith(VID_EXT)
            if not (is_video or low.endswith(IMG_EXT)):
                continue
            if not os.path.exists(p + ".caption.txt"):
                _auto_caption(p, topic, is_video=is_video)
            kapak, keys = _caption_info(p)
            if is_video:
                out.append({"path": p, "credit": "Furkan'ın kendi arşivi", "video": True, "duration": duration(p),
                            "local": True, "kapak": kapak, "keys": keys})
            else:
                out.append({"path": p, "credit": "Furkan'ın kendi arşivi", "local": True, "kapak": kapak, "keys": keys})
        except Exception as e:
            log(f"   [yüklenen dosya okunamadı] {f}: {str(e)[:80]}")
    return out


def pick_photos(photo_map, text, uses, limit=3):
    """Paragrafa gerçek görüntü seç: önce anahtar kelimesi paragrafta geçen yer/nesne fotoğrafı ya da videosu, sonra
    konunun genel havuzundan henüz kullanılmamış olanlar. Hiçbir gerçek görüntü videoda iki kez kullanılmaz."""
    low = text.lower()
    got = []

    def take(it, stem):
        uses[it["path"]] = uses.get(it["path"], 0) + 1
        if it.get("video"):
            got.append({"path": it["path"], "duration": it["duration"], "key": stem, "video": True})
        else:
            got.append({"path": it["path"], "duration": 999, "still": True, "photo": True, "key": stem})
        CREDITS.setdefault(it["path"], it["credit"])

    for key, items in photo_map.items():
        stem = key.lower().strip()[:6]
        if not stem or stem not in low:
            continue
        for it in items:
            if not uses.get(it["path"]):
                take(it, stem)
                break
        if len(got) >= limit:
            return got
    # genel havuz: konuyla ilgili ama bu paragrafta adı geçmeyen gerçek görüntüler (video öncelikli)
    pool = [it for items in photo_map.values() for it in items if not uses.get(it["path"])]
    pool.sort(key=lambda it: (0 if it.get("local") else 1, 0 if it.get("video") else 1))
    for it in pool:
        if len(got) >= (limit if EN else min(limit, 2)):
            break
        take(it, "")
    return got


def pexels_search(query, orientation, key):
    url = ("https://api.pexels.com/videos/search?" + urllib.parse.urlencode(
        {"query": query, "orientation": orientation, "size": "medium", "per_page": 12}))
    req = urllib.request.Request(url, headers={"Authorization": key, "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=40) as r:
        data = json.load(r)
    out = []
    for v in data.get("videos", []):
        files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")]
        if orientation == "portrait":
            ok = [f for f in files if f["height"] >= 1280]
            ok.sort(key=lambda f: f["height"])
        else:
            ok = [f for f in files if f["width"] >= 1280]
            ok.sort(key=lambda f: f["width"])
        if ok and 4 <= (v.get("duration") or 0) <= 60:
            out.append({"id": v["id"], "url": ok[0]["link"], "duration": v.get("duration", 10)})
    return out


def pixabay_search(query, orientation, key):
    url = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode({"key": key, "q": query[:100], "per_page": 20})
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=40) as r:
        data = json.load(r)
    out = []
    for v in data.get("hits", []):
        pick = None
        for size in ("medium", "small", "large"):
            f = (v.get("videos") or {}).get(size) or {}
            if f.get("url") and f.get("width"):
                ok = f["height"] >= 1280 if orientation == "portrait" else f["width"] >= 1280
                is_portrait = f["height"] > f["width"]
                if ok and is_portrait == (orientation == "portrait"):
                    pick = f
                    break
        if pick and 4 <= (v.get("duration") or 0) <= 60:
            out.append({"id": "pb%s" % v["id"], "url": pick["url"], "duration": v.get("duration", 10)})
    return out


def stock_search(query, orientation, key):
    """Pexels anahtarı varsa Pexels, yoksa Pixabay."""
    if os.environ.get("PEXELS_API_KEY", "").strip():
        return pexels_search(query, orientation, os.environ["PEXELS_API_KEY"].strip())
    return pixabay_search(query, orientation, os.environ.get("PIXABAY_API_KEY", "").strip())


def download(url, dest):
    if os.path.exists(dest):
        return dest
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)
    return dest


def fetch_clips(queries, orientation, workdir, used, need=3, search=None):
    search = search or stock_search
    key = os.environ.get("PEXELS_API_KEY", "").strip() or os.environ.get("PIXABAY_API_KEY", "").strip()
    clips = []
    for q in queries + random.sample(GENERIC_QUERIES, 3):
        if len(clips) >= need:
            break
        try:
            res = search(q, orientation, key)
        except Exception as e:
            log(f"   [pexels hata] {q}: {str(e)[:80]}")
            continue
        random.shuffle(res)
        for v in res:
            if v["id"] in used:
                continue
            try:
                p = download(v["url"], os.path.join(workdir, f"px_{v['id']}.mp4"))
            except Exception as e:
                log(f"   [indirilemedi] {v['id']}: {str(e)[:60]}")
                continue
            used.add(v["id"])
            clips.append({"path": p, "duration": duration(p)})
            if len(clips) >= need:
                break
    if not clips and used:          # yeni klip kalmadıysa eskileri tekrar kullan
        used_copy = set()
        return fetch_clips(queries, orientation, workdir, used_copy, need, search)
    return clips


MONTHS = "ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık"


def key_caption(text):
    """Paragraftan ekrana yazılacak kısa künye: tarih ya da büyük rakam."""
    if EN:
        return dil.caption(text)
    m = re.search(rf"\b(\d{{1,2}}\s+)?({MONTHS})\s+(\d{{4}})", text, re.I)
    if m:
        return tr_upper(m.group(0))
    m = re.search(r"\b(\d[\d.,]*)\s+(milyar|milyon|bin)\s*(lira|dolar|euro|TL|\w+)?", text, re.I)
    if m:
        return tr_upper(m.group(1) + " " + m.group(2) + (" " + m.group(3) if m.group(3) else ""))
    m = re.search(r"\b(19|20)\d{2}\b", text)
    if m:
        return m.group(0)
    return None


def key_counter(text):
    if EN:
        return dil.counter(text)
    m = re.search(r"\b(\d{1,3})\s+(milyar|milyon|bin)\b\s*(lira|dolar|euro|TL)?", text, re.I)
    if m and "," not in text[m.start():m.end() + 1]:
        return ("sayac", int(m.group(1)), tr_upper((m.group(2) + (" " + m.group(3) if m.group(3) else ""))))
    return None


def tr_upper(s):
    if EN:
        return s.upper()
    return s.replace("i", "İ").replace("ı", "I").upper()


def grade_filter(W, H, each, idx=0, caption=None, letterbox=False, still=False, geom=None, photo=False):
    """Belgesel görünümü: yavaş kamera hareketi, renk düzeltme, film greni, sinema bantları, künye yazısı."""
    k = W / 1920.0 if W > H else 1.0       # yatay çıktıda ölçek (4K = 2.0)
    zoom = 1.14
    ww, hh = int(W * zoom), int(H * zoom)
    mode = idx % 4
    xe = ["(iw-ow)*t/%f" % each, "(iw-ow)*(1-t/%f)" % each, "(iw-ow)/2", "(iw-ow)/2"][mode]
    ye = ["(ih-oh)/2", "(ih-oh)/2", "(ih-oh)*t/%f" % each, "(ih-oh)*(1-t/%f)" % each][mode]
    if still:      # kare çizimi baştan sona tarayan kamera: tüm kompozisyon görünür
        if W > H:
            sc, xe, ye = f"scale={W}:-2:flags=lanczos,unsharp=5:5:0.8:3:3:0.0", "0", ("(ih-oh)*t/%f" % each) if idx % 2 == 0 else ("(ih-oh)*(1-t/%f)" % each)
        else:
            sc, ye, xe = f"scale=-2:{H}:flags=lanczos,unsharp=5:5:0.8:3:3:0.0", "0", ("(iw-ow)*t/%f" % each) if idx % 2 == 0 else ("(iw-ow)*(1-t/%f)" % each)
    else:
        sc = f"scale={ww}:{hh}:force_original_aspect_ratio=increase"
    head = geom if geom else f"{sc},crop={W}:{H}:x='{xe}':y='{ye}'"
    # renk ve tane kaynak çözünürlüğünde uygulanır (4K'da 3-4 kat hızlı); ölçeklenince film greni gibi görünür
    if photo:      # gerçek fotoğraf: doğal ton, hafif belgesel renk, ince tane
        pre = ("eq=brightness=0.0:saturation=0.92:contrast=1.06,"
               "colorbalance=rs=-0.02:bs=0.04:rh=0.04:bh=-0.03,noise=alls=4:allf=t,")
        vig = "vignette=PI/6"
    else:
        pre = ("eq=brightness=-0.05:saturation=0.85:contrast=1.1,"
               "colorbalance=rs=-0.04:bs=0.07:rh=0.07:bh=-0.05,noise=alls=7:allf=t,")
        vig = "vignette=PI/4.5"
    f = f"{pre}{head},setsar=1,fps=30,{vig}"
    if letterbox and W > H:
        bar = int(H * 0.095)
        f += f",drawbox=x=0:y=0:w=iw:h={bar}:color=black@1:t=fill,drawbox=x=0:y={H - bar}:w=iw:h={bar}:color=black@1:t=fill"
    if isinstance(caption, tuple):       # animasyonlu sayaç: ("sayac", sayı, birim)
        _, num, unit = caption
        size = int(150 * k) if W > H else 130
        y = int(H * 0.38)
        suffix = (" " + unit).replace("'", "").replace(":", "\\:")
        f += (f",drawtext=fontfile={FONT_HEAD}:text='%{{eif\\:min({num}\\,trunc(t/1.5*{num}))\\:d}}{suffix}':"
              f"fontsize={size}:fontcolor=0xE6B800:x=(w-text_w)/2:y={y}:box=1:boxcolor=black@0.55:boxborderw={int(34 * k)}:"
              f"shadowcolor=black@0.9:shadowx={int(4 * k)}:shadowy={int(4 * k)}:"
              "alpha='if(lt(t,0.3),0,if(lt(t,0.6),(t-0.3)/0.3,if(lt(t,3.6),1,max(0,(4.0-t)/0.4))))'")
    elif caption:
        cap = caption.replace("'", "").replace(":", "\\:")
        size = int(58 * k) if W > H else 70
        y = int(H * 0.15) if W > H else int(H * 0.2)
        f += (f",drawbox=x={int(60 * k)}:y={y - 8}:w={int(10 * k)}:h={size + 16}:color=0xE6B800@1:t=fill:enable='between(t,0.5,4.2)',"
              f"drawtext=fontfile={FONT_LABEL}:text='{cap}':fontsize={int(size * 1.35)}:fontcolor=white:"
              f"x={int(86 * k)}:y={y}:shadowcolor=black@0.8:shadowx={int(3 * k)}:shadowy={int(3 * k)}:"
              "alpha='if(lt(t,0.5),0,if(lt(t,0.9),(t-0.5)/0.4,if(lt(t,3.8),1,max(0,(4.2-t)/0.4))))'")
    f += f",fade=t=in:st=0:d=0.35,fade=t=out:st={max(0.0, each - 0.35):.2f}:d=0.35,format=yuv420p"
    return f


def sentence_groups(words, wtimes, p_start, p_end, target):
    """Paragrafı ardışık cümle gruplarına böler (~target sn). Dönüş: [(metin, baş, son)] paragraf başına göre (0..süre).
    Bir grubun görseli, o grubun ilk cümlesi başlamadan 0,15 sn önce gelir ve sonraki grup başlayana kadar kalır."""
    sents, cur = [], []
    for w, t in zip(words, wtimes):
        cur.append((w, t))
        if re.search(r"[.!?…]$", w):
            sents.append(cur)
            cur = []
    if cur:
        sents.append(cur)
    groups, g = [], []
    for st in sents:
        g.append(st)
        span = g[-1][-1][1][1] - g[0][0][1][0]
        if span >= target * 0.75:
            groups.append(g)
            g = []
    if g:
        if groups and (g[-1][-1][1][1] - g[0][0][1][0]) < target * 0.4:
            groups[-1].extend(g)          # çok kısa son grubu bir öncekine kat
        else:
            groups.append(g)
    d = p_end - p_start
    out = []
    for i, gg in enumerate(groups):
        txt = " ".join(w for st in gg for w, _ in st)
        a = 0.0 if i == 0 else max(0.0, gg[0][0][1][0] - p_start - 0.15)
        out.append([txt, a, d])
    for i in range(len(out) - 1):
        out[i][2] = max(out[i][1] + 0.4, out[i + 1][1])
    return [tuple(x) for x in out] or [(" ".join(words), 0.0, d)]


def timed_clips(clips, groups, d):
    """Her cümle grubuna kendi yapay zeka görselini oturtur; fotoğraf ve mesaj kartları, adı/tetikleyicisi geçen
    grubun süresini paylaşır. Dönüş: süresi ('dur') belli klipler listesi (toplam = d)."""
    ai = [c for c in clips if not c.get("photo") and not c.get("card") and not c.get("video")]
    extras = [c for c in clips if c.get("photo") or c.get("card") or c.get("video")]
    slots = [[] for _ in groups]
    loose = []
    for c in extras:
        gi = None
        key = (c.get("key") or c.get("trig") or "").lower()
        if key:
            gi = next((i for i, g in enumerate(groups) if key in g[0].lower()), None)
        if gi is None and c.get("card"):
            gi = len(groups) - 1
        if gi is None:
            loose.append(c)
        else:
            slots[gi].append(c)
    # adı geçmeyen gerçek görüntüler: kendi görseli olmayan gruplara sırayla dağıt
    empty = [i for i in range(len(groups)) if i >= len(ai) and not slots[i]]
    for j, c in enumerate(loose):
        tgt = empty[j] if j < len(empty) else (j % max(1, len(groups)))
        slots[tgt].append(c)
    out = []
    for i, (txt, a, b) in enumerate(groups):
        base = ai[i] if i < len(ai) else None
        items = ([base] if base else []) + slots[i]
        span = max(0.1, b - a)
        if not items:                     # bu grubun görseli yok: önceki görüntü biraz daha uzun kalır (tekrar yok)
            if out:
                out[-1]["dur"] += span
            continue
        if base and slots[i]:
            shares = [0.5] + [0.5 / len(slots[i])] * len(slots[i])
        else:
            shares = [1.0 / len(items)] * len(items)
        for c, sh in zip(items, shares):
            cc = dict(c)
            cc["dur"] = span * sh
            out.append(cc)
    if not out and clips:
        out = [dict(clips[0], dur=d)]
    tot = sum(c["dur"] for c in out) or 1.0
    for c in out:
        c["dur"] *= d / tot
    return out


def render_visual(clips, total, out_path, W, H, workdir, tag, caption=None):
    """Süre kadar klibi belgesel tonuyla birleştirir (ses yok). clips boşsa koyu animasyonlu zemin."""
    parts = []
    if not clips:
        base = f"gradients=s={W}x{H}:c0=0x0b0d12:c1=0x1b2433:speed=0.01:d={total:.2f}:r=30"
        vf = f"noise=alls=5:allf=t,format=yuv420p"
        if isinstance(caption, tuple):
            caption = f"{caption[1]} {caption[2]}"
        if caption:
            cap = caption.replace("'", "").replace(":", "\\:")
            vf = f"drawtext=fontfile={FONT_BOLD_PATH}:text='{cap}':fontsize={int(64 * W / 1920)}:fontcolor=white:x={int(86 * W / 1920)}:y=h*0.15," + vf
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", base, "-vf", vf,
             "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-pix_fmt", "yuv420p", out_path])
        return out_path
    any_still = any(c.get("still") for c in clips)
    timed = all(c.get("dur") for c in clips)          # cümleye bağlı süreler verilmişse onlara uy
    n = len(clips) if (any_still or timed) else max(1, math.ceil(total / 6.0))
    each = total / n
    specs = []
    for i in range(n):
        c = clips[i % len(clips)]
        if timed:
            each = c["dur"]
        if c.get("card"):                         # mesaj kartı: kırpma ve renk oyunu yok, olduğu gibi göster
            specs.append((c, each, "card"))
        elif c.get("photo"):                        # gerçek fotoğraf: tek parça, yavaş yaklaşma (Ken Burns)
            specs.append((c, each, "punch"))
        elif c.get("still") and each >= 3.0:        # her çizim iki plan: önce tarama, sonra yakın plan (kesme hissi)
            specs.append((c, each * 0.55, "pan"))
            specs.append((c, each * 0.45, "punch"))
        else:
            specs.append((c, each, "pan"))
    # kare hassasiyeti: süreler 30 fps karelere birikimli yuvarlanır, böylece parça parça kayma birikmez
    tot = sum(x[1] for x in specs) or 1.0
    scale_ = total / tot
    frames, acc, prev = [], 0.0, 0
    for x in specs:
        acc += x[1] * scale_
        f_ = max(1, round(acc * 30) - prev)
        frames.append(f_)
        prev += f_
    specs = [(c, frames[i] / 30.0, kind) for i, (c, _, kind) in enumerate(specs)]
    for i, (c, dur, kind) in enumerate(specs):
        p = os.path.join(workdir, f"seg_{tag}_{i}.mp4")
        cap = caption if i == 0 else None
        px = None
        if kind != "card" and (c.get("still") or c.get("photo")) and os.environ.get("PARALAKS", "1") != "0":
            try:                                   # 2.5D paralaks: fotoğrafın içine girer gibi derinlikli kamera hareketi
                import parallax
                pw_, ph_ = (1920, 1080) if W > H else (1080, 1920)
                px = parallax.make(c["path"], dur + 0.1, os.path.join(workdir, f"px_{tag}_{i}.mp4"), pw_, ph_, seed=hash((tag, i)) & 0xffff)
            except Exception as e:
                log(f"paralaks atlandı: {e}")
                px = None
        if px:
            vf = grade_filter(W, H, dur, i, cap, geom=f"scale={W}:{H}:flags=lanczos", photo=bool(c.get("photo")))
            src = ["-i", px]
        elif kind == "card":
            vf = (f"scale={W}:{H}:flags=lanczos,zoompan=z='1+0.03*on/{max(2, round(dur * 30))}':d={max(2, round(dur * 30)) + 2}:"
                  f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps=30,fade=t=in:st=0:d=0.25,format=yuv420p")
            src = ["-i", c["path"]]
        elif kind == "punch":
            fx, fy = random.choice([0.28, 0.5, 0.72]), random.choice([0.3, 0.5, 0.7])
            N = max(2, round(dur * 30))
            za = 0.16 if c.get("photo") else 0.4
            if c.get("photo") and W < H:
                fx = 0.5
            if W > H:
                kk = W / 1920.0
                bw, bh = int(3200 * kk / 2) * 2, int(1800 * kk / 2) * 2
                g = (f"scale={bw}:-2:flags=lanczos,unsharp=5:5:0.8:3:3:0.0,crop={bw}:{bh}:0:(ih-{bh})*{fy},zoompan=z='1+{za}*on/{N}':"
                     f"x='{fx}*(iw-iw/zoom)':y='{fy}*(ih-ih/zoom)':d={N + 2}:s={W}x{H}:fps=30")
            else:
                g = (f"scale=-2:3200:flags=lanczos,unsharp=5:5:0.8:3:3:0.0,crop=1800:3200:(iw-1800)*{fx}:0,zoompan=z='1+{za}*on/{N}':"
                     f"x='{fx}*(iw-iw/zoom)':y='{fy}*(ih-ih/zoom)':d={N + 2}:s={W}x{H}:fps=30")
            vf = grade_filter(W, H, dur, i, cap, geom=g, photo=bool(c.get("photo")))
            src = ["-i", c["path"]]
        else:
            vf = grade_filter(W, H, dur, i + random.randint(0, 3), cap, still=bool(c.get("still")), photo=bool(c.get("photo")))
            if c.get("still"):
                src = ["-loop", "1", "-framerate", "30", "-i", c["path"]]
            else:
                room = max(0.0, c["duration"] - dur - 0.2)
                ss = random.uniform(0, room) if room > 0 else 0.0
                src = ["-stream_loop", "-1", "-ss", f"{ss:.2f}", "-i", c["path"]]
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"] + src +
            ["-frames:v", str(frames[i]), "-an", "-vf", vf, "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", p])
        parts.append(p)
    lst = os.path.join(workdir, f"list_{tag}.txt")
    with open(lst, "w") as f:
        f.write("".join(f"file '{p}'\n" for p in parts))
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
         "-c", "copy", out_path])
    return out_path


# ------------------------------------------------------------------ ident
def make_ident(ident_voice, out_mp4, out_wav, workdir):
    """Karanlık ekran, yankılı ses, dalga formu -> 'SON TANIK' + sentetik vuruş. ident_voice yoksa sadece vuruş."""
    D = IDENT_SECONDS
    fixed = kanal.INTRO          # onaylanmış sabit giriş varsa her videoda o kullanılır
    if os.path.exists(fixed) and not os.environ.get("ESKI_INTRO"):
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", fixed, "-vn", "-ac", "1", "-ar", "44100",
             "-af", f"apad", "-t", f"{D}", out_wav])
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", fixed, "-an", "-t", f"{D}", "-vf",
             f"scale={LAND_W}:{LAND_H}:flags=lanczos,fps=30,format=yuv420p,tpad=stop_mode=clone:stop_duration=1",
             "-frames:v", str(round(D * 30)), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", out_mp4])
        return out_mp4, out_wav
    voice = os.path.join(workdir, "ident_voice.wav")
    if ident_voice and os.path.exists(ident_voice):
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", ident_voice, "-af",
             "highpass=f=100,deesser=i=0.4:m=0.5:f=0.5,equalizer=f=150:t=q:w=1:g=2,"
             "acompressor=threshold=-20dB:ratio=2:attack=10:release=200,volume=2.2,"
             "alimiter=limit=0.8:attack=5:release=60,afade=t=in:d=0.04,adelay=1100|1100,apad", "-t", "5.6", "-ar", "44100", "-ac", "1", voice])
    else:
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
             "anullsrc=r=44100:cl=mono", "-t", "5.6", voice])
    hit = os.path.join(workdir, "ident_hit.wav")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "sine=f=48:d=1.8", "-f", "lavfi", "-i", "anoisesrc=d=1.8:c=brown:a=0.5",
         "-filter_complex",
         "[0:a]afade=t=out:st=0.05:d=1.7,volume=1.4[s];[1:a]lowpass=f=300,afade=t=out:st=0:d=0.9[n];"
         "[s][n]amix=inputs=2:duration=longest,adelay=700|700,apad,aresample=44100[o]",
         "-map", "[o]", "-t", f"{D}", hit])
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", voice, "-i", hit, "-filter_complex",
         "[0:a]apad=whole_dur=%s[v];[v][1:a]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95[o]" % D,
         "-map", "[o]", "-t", f"{D}", "-ar", "44100", out_wav])
    import ident_gorsel
    base = os.path.join(workdir, "ident_base.mp4")
    ident_gorsel.render_ident_base(base, D, 0.7, FONT_CINZEL)
    fc = ("[1:a]showwaves=s=1040x110:mode=cline:rate=30:colors=0xF0E8DA@0.9,format=yuva420p,"
          f"fade=t=out:st={D - 0.8}:d=0.4:alpha=1[w];[0:v][w]overlay=(W-w)/2:740:shortest=0,"
          f"noise=alls=7:allf=t,fade=t=out:st={D - 0.3}:d=0.3,scale={LAND_W}:{LAND_H}:flags=lanczos,fps=30,format=yuv420p[v]")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", base, "-i", out_wav, "-filter_complex", fc, "-map", "[v]",
         "-t", f"{D}", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
         "-maxrate", "6M", "-bufsize", "12M", out_mp4])
    return out_mp4, out_wav


def make_watermark(path, w=150):
    """Köşe filigranı: göz + ses çubukları (yarı saydam)."""
    from PIL import Image, ImageDraw
    SS = 4
    W, H = w * SS, int(w * 0.5 * SS) + 8 * SS
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy, ww, hh = W / 2, H / 2, W - 8 * SS, (W - 8 * SS) * 0.5
    pts = lambda: ([(cx + (-1 + 2 * i / 200) * ww / 2, cy - (1 - (-1 + 2 * i / 200) ** 2) ** 0.9 * hh / 2) for i in range(201)]
                   + [(cx + (-1 + 2 * i / 200) * ww / 2, cy + (1 - (-1 + 2 * i / 200) ** 2) ** 0.9 * hh / 2) for i in range(200, -1, -1)])
    d.polygon(pts(), fill=(255, 255, 255, 255))
    t = 3.2 * SS
    inner = Image.new("L", (W, H), 0)
    ImageDraw.Draw(inner).polygon([(cx + (x - cx) * (1 - 2 * t * 1.6 / ww), cy + (y - cy) * (1 - 2 * t * 1.2 / hh)) for x, y in pts()], fill=255)
    im.paste((0, 0, 0, 0), mask=inner)
    d = ImageDraw.Draw(im)
    bw, gap = ww * 0.055, ww * 0.105
    for k, f in enumerate((0.28, 0.5, 0.82, 0.5, 0.28)):
        x = cx + (k - 2) * gap
        ph = f * hh * 0.9 / 2
        d.rounded_rectangle([x - bw / 2, cy - ph, x + bw / 2, cy + ph], radius=bw / 2,
                            fill=(214, 40, 40, 255) if k == 2 else (255, 255, 255, 255))
    im = im.resize((W // SS, H // SS), Image.LANCZOS)
    a = im.getchannel("A").point(lambda v: int(v * 0.65))
    im.putalpha(a)
    im.save(path)
    return path


# ------------------------------------------------------------------ kapak
THUMB_STYLE = ("YouTube thumbnail, cinematic photograph, photorealistic, dramatic high contrast lighting, rich saturated "
               "colors with deep shadows, sharp focus, main subject large and close on the RIGHT half of the frame, the LEFT "
               "40 percent of the frame is darker and simple with no important details, no text, no letters, no logos")
if EN:      # Noxa: gerçekçi yapay zeka fotoğrafı yok, kapak da çizim (kişiler gerçek fotoğraftan çıkartma olarak eklenir)
    THUMB_STYLE = ("YouTube thumbnail, " + kanal.NOXA_STIL + ", main subject large and close on the RIGHT half of the frame, "
                   "the LEFT 40 percent of the frame is darker and simple with no important details")


def thumb_prompt(meta, paras, scenes=None):
    """Kapak görseli için İngilizce sahne: Sadece Enes'in 4 farklı kapak kompozisyonundan birini dönüşümlü seçer."""
    title = meta.get("BAŞLIK", "")
    styles = [
        "split-screen dramatic composition: cold steel-blue left side vs deep crimson-red right side, intense confrontation mood, dark vignette",
        "minimalist bright off-white / light grey studio background, clean editorial contrast, dramatic subject on the right half",
        "dark investigative newsroom / crime board background, blurred documents and red connecting string behind a sharp foreground object",
        "cinematic low-key night scene, high contrast dramatic rim light, symbolic object huge in foreground, dark moody atmosphere",
    ]
    chosen = styles[sum(map(ord, title)) % len(styles)]
    try:
        import google_ai
        d = google_ai.generate(
            f"YouTube suç/gündem belgeseli: '{title}'. Kapak yazısı: '{meta.get('KAPAK', '')}'. Özet: {' '.join(paras[:4])[:1500]}\n"
            f"Seçilen kapak kompozisyonu: {chosen}.\n"
            "Bu video için tıklatan, tek bakışta konuyu anlatan bir kapak görseli tarif et (İngilizce, 25-45 kelime): konunun "
            "simgesi olan nesne ya da an, yakın ve büyük. Gerçek kişinin yüzü yok, yazı, belge, gazete yok. Sadece JSON: {\"prompt\": \"...\"}",
            json_out=True, temperature=0.7, max_tokens=600, tier="flash", role="worker")
        if isinstance(d.get("prompt"), str) and len(d["prompt"]) > 20:
            return d["prompt"]
    except Exception as e:
        log(f"   [kapak tarifi alınamadı] {str(e)[:100]}")
    if scenes and scenes[0]:
        return scenes[0][0]
    return f"dramatic symbolic still life about {title}"


def _keyhole_icon(size, color):
    from PIL import Image, ImageDraw
    S = size * 4
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = S * 0.26
    cx, cy = S / 2, S * 0.36
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    d.polygon([(cx - S * 0.12, cy + r * 0.4), (cx + S * 0.12, cy + r * 0.4), (cx + S * 0.22, S * 0.95), (cx - S * 0.22, S * 0.95)], fill=color)
    return im.resize((size, size), Image.LANCZOS)


def _thumb_people(im, people):
    """Kapağın sağ yarısına en fazla 3 kişi. Arka planı silinebilen fotoğraf: büyük kesik figür, kalın beyaz kontur,
    arkasında kırmızı ışık; silinemeyen: siyah-beyaz çıkartma kartı."""
    from PIL import Image, ImageFilter, ImageDraw
    import numpy as np
    import grafik
    import kisiler as _ks
    W, H = im.size
    n = len(people)
    cuts = [_ks.cutout(p, os.path.join(GCACHE, "kesik")) for p in people]
    # kırmızı ışık
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    g = np.clip(1 - np.sqrt(((xx - W * 0.75) / (W * 0.35)) ** 2 + ((yy - H * 0.55) / (H * 0.6)) ** 2), 0, 1) ** 2
    glow = Image.fromarray(np.dstack([np.full((H, W), 200, np.uint8), np.full((H, W), 20, np.uint8),
                                      np.full((H, W), 20, np.uint8), (g * 120).astype(np.uint8)]), "RGBA")
    im.alpha_composite(glow)
    xs = {1: [0.76], 2: [0.66, 0.86], 3: [0.60, 0.78, 0.93]}[n]
    hs = {1: [0.98], 2: [0.92, 0.86], 3: [0.84, 0.92, 0.80]}[n]
    order = sorted(range(n), key=lambda i: hs[i])            # büyük olan önde
    for i in order:
        path, cut = people[i], cuts[i]
        if cut:
            p = Image.open(cut).convert("RGBA")
            ph = int(H * hs[i])
            p = p.resize((max(1, int(p.width * ph / p.height)), ph), Image.LANCZOS)
            arr = np.asarray(p).astype(np.float32)
            l = arr[..., :3].mean(-1, keepdims=True) / 255
            l = np.clip((l - 0.5) * 1.2 + 0.5, 0, 1)
            arr[..., :3] = (1 - l) * np.array([16, 16, 20]) + l * np.array([240, 232, 220])
            p = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
            a = p.getchannel("A")
            st = a.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MaxFilter(7))
            card = Image.new("RGBA", p.size, (0, 0, 0, 0))
            card.paste((245, 242, 236, 255), (0, 0), st)
            card.alpha_composite(p)
            x, y = int(W * xs[i] - card.width / 2), H - card.height + 10
        else:
            card = grafik._sticker(path, int(H * 0.38), 1.0, seed=i + 3)
            x, y = int(W * xs[i] - card.width / 2), int(H * (0.30 + 0.25 * (i % 2)) - card.height / 2)
        sh = Image.new("RGBA", card.size, (0, 0, 0, 0))
        sh.putalpha(card.getchannel("A").filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.85)))
        im.alpha_composite(sh, (x + 12, y + 12))
        im.alpha_composite(card, (x, y))
    return im


def make_thumbnail_alt(style, frame_png, text, out_jpg, people=None):
    """A/B testi için A'dan bambaşka görünen kapaklar.
    'serit': tam ekran canlı renkli fotoğraf, çapraz sarı polis şeridi, ortada altta kalın beyaz-siyah konturlu yazı,
             solda büyük kesik kişi.
    'cerceve': simsiyah zemin, sağda kırmızı çerçeveli kare fotoğraf (kişi ya da yer), solda alt alta dev yazı,
             tek kelime kırmızı; minimal."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps
    import kisiler as _ks
    W, H = 1280, 720
    RED, WHITE, YEL = (226, 38, 38), (250, 247, 240), (247, 205, 40)
    FB = os.path.join(_FD, "BebasNeue-Regular.ttf")
    words = (text.upper() if EN else text.replace("i", "İ").upper()).split()
    tape_txt = "CRIME SCENE  •  DO NOT CROSS  •" if EN else "SUÇ MAHALLİ  •  GİRİLMEZ  •"

    def photo(path, w, h):
        im = Image.open(path).convert("RGB")
        r = max(w / im.width, h / im.height)
        im = im.resize((int(im.width * r + 1), int(im.height * r + 1)), Image.LANCZOS)
        return im.crop(((im.width - w) // 2, (im.height - h) // 2, (im.width - w) // 2 + w, (im.height - h) // 2 + h))

    def outlined(d, xy, s, font, fill, stroke=8, anchor="mm"):
        d.text(xy, s, font=font, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=(0, 0, 0))

    if style == "serit":
        base = photo(frame_png, W, H) if frame_png and os.path.exists(frame_png) else Image.new("RGB", (W, H), (40, 30, 30))
        base = ImageEnhance.Color(base).enhance(1.35)
        base = ImageEnhance.Contrast(base).enhance(1.2)
        im = base.convert("RGBA")
        dark = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dd = ImageDraw.Draw(dark)
        for y in range(H // 2, H):
            dd.line([(0, y), (W, y)], fill=(0, 0, 0, int(200 * (y - H / 2) / (H / 2))))
        im.alpha_composite(dark)
        if people:
            cp = _ks.cutout(people[0], os.path.join(GCACHE, "kesik"))
            if cp:
                p = Image.open(cp).convert("RGBA")
                ph = int(H * 1.0)
                p = p.resize((int(p.width * ph / p.height), ph), Image.LANCZOS)
                st = p.getchannel("A").filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.MaxFilter(9))
                card = Image.new("RGBA", p.size, (0, 0, 0, 0))
                card.paste((255, 255, 255, 255), (0, 0), st)
                card.alpha_composite(p)
                im.alpha_composite(card, (-20, H - card.height + 30))
        # çapraz polis şeridi
        tape = Image.new("RGBA", (int(W * 1.6), 70), YEL + (255,))
        td = ImageDraw.Draw(tape)
        ft = ImageFont.truetype(FB, 46)
        x = 10
        while x < tape.width:
            td.text((x, 35), tape_txt, font=ft, fill=(15, 15, 15), anchor="lm")
            x += int(td.textlength(tape_txt + "  ", font=ft))
        tape = tape.rotate(-14, expand=True, resample=Image.BICUBIC)
        sh = Image.new("RGBA", tape.size, (0, 0, 0, 0))
        sh.putalpha(tape.getchannel("A").filter(ImageFilter.GaussianBlur(8)).point(lambda v: int(v * 0.6)))
        im.alpha_composite(sh, (-200 + 6, -60 + 10))
        im.alpha_composite(tape, (-200, -60))
        d = ImageDraw.Draw(im)
        lines, cur = [], ""
        f = ImageFont.truetype(FB, 150)
        for w in words:
            if f.getlength((cur + " " + w).strip()) > W * 0.62 and cur:
                lines.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip()
        lines.append(cur)
        y = H - 40 - 135 * (len(lines) - 1)
        for i, l in enumerate(lines[-3:]):
            outlined(d, (W * 0.64, y + i * 135), l, f, YEL if i == len(lines[-3:]) - 1 else WHITE, stroke=9, anchor="ms")
    else:  # cerceve
        im = Image.new("RGBA", (W, H), (8, 8, 9, 255))
        sq = 520
        src = people[0] if people else frame_png
        if src and os.path.exists(src):
            ph_ = photo(src, sq, sq)
            ph_ = ImageOps.grayscale(ph_).convert("RGB")
            ph_ = ImageEnhance.Contrast(ph_).enhance(1.25)
            fr = Image.new("RGBA", (sq + 24, sq + 24), RED + (255,))
            fr.paste(ph_, (12, 12))
            fr = fr.rotate(3, expand=True, resample=Image.BICUBIC)
            im.alpha_composite(fr, (W - fr.width - 50, (H - fr.height) // 2))
        d = ImageDraw.Draw(im)
        fs = 170
        while True:                       # uzun tek kelime fotoğraf çerçevesine taşmasın: sığana kadar küçült
            f = ImageFont.truetype(FB, fs)
            lines, cur = [], ""
            for w in words:
                if f.getlength((cur + " " + w).strip()) > W * 0.46 and cur:
                    lines.append(cur)
                    cur = w
                else:
                    cur = (cur + " " + w).strip()
            lines.append(cur)
            lines = lines[:3]
            if max(f.getlength(l) for l in lines) <= W * 0.46 or fs <= 90:
                break
            fs -= 8
        lh = int(fs * 0.88)
        y0 = H / 2 - (len(lines) * lh) / 2 + lh / 2
        for i, l in enumerate(lines):
            d.text((60, y0 + i * lh), l, font=f, fill=RED if i == len(lines) - 1 else WHITE, anchor="lm")
        d.rectangle([60, y0 + len(lines) * lh - 40, 200, y0 + len(lines) * lh - 32], fill=WHITE)
    im.convert("RGB").save(out_jpg, quality=93)
    return out_jpg


def _thumb_noxa(frame_png, text, out_jpg, people=None):
    """NOXA kapağı (MOB&COG'dan farklı): siyah-beyaz, sert kontrastlı zemin; sağda siyah-beyaz kesik kişiler ve
    arkalarında kırmızı dikdörtgen blok; solda Montserrat ExtraBold beyaz başlık, son satır kırmızı kutu içinde;
    sol üstte NOXA■ imzası."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps
    import kisiler as _ks
    W, H = 1280, 720
    RED, WHITE = (200, 22, 30), (244, 244, 246)
    if frame_png and os.path.exists(frame_png):
        im = Image.open(frame_png).convert("RGB")
        r = max(W / im.width, H / im.height)
        im = im.resize((int(im.width * r + 1), int(im.height * r + 1)), Image.LANCZOS)
        im = im.crop(((im.width - W) // 2, (im.height - H) // 2, (im.width - W) // 2 + W, (im.height - H) // 2 + H))
        im = ImageEnhance.Contrast(ImageOps.grayscale(im)).enhance(1.35).convert("RGB")
        im = ImageEnhance.Brightness(im).enhance(0.62)
    else:
        im = Image.new("RGB", (W, H), (14, 14, 16))
    im = im.convert("RGBA")
    sh = Image.new("RGBA", (W, H))
    sd = ImageDraw.Draw(sh)
    for x in range(W):
        sd.line([(x, 0), (x, H)], fill=(8, 8, 10, int(235 * max(0.0, 1 - x / (W * 0.66)) ** 1.3)))
    im = Image.alpha_composite(im, sh)
    d = ImageDraw.Draw(im)
    people = [p for p in (people or []) if p][:3]
    if people:
        cuts = [_ks.cutout(p, os.path.join(GCACHE, "kesik")) for p in people]
        d.rectangle([int(W * 0.60), int(H * 0.14), int(W * 0.94), H], fill=RED + (255,))
        xs = {1: [0.77], 2: [0.69, 0.87], 3: [0.64, 0.79, 0.92]}[len(people)]
        hs = {1: [0.96], 2: [0.90, 0.80], 3: [0.80, 0.92, 0.76]}[len(people)]
        for i in sorted(range(len(people)), key=lambda i: hs[i]):
            if cuts[i]:
                pimg = Image.open(cuts[i]).convert("RGBA")
                ph = int(H * hs[i])
                pimg = pimg.resize((max(1, int(pimg.width * ph / pimg.height)), ph), Image.LANCZOS)
                g = ImageEnhance.Contrast(ImageOps.grayscale(pimg.convert("RGB"))).enhance(1.25)
                pimg = Image.merge("RGBA", (g, g, g, pimg.getchannel("A")))
                x, y = int(W * xs[i] - pimg.width / 2), H - pimg.height + 4
            else:
                sz = int(H * 0.40)
                src = Image.open(people[i]).convert("RGB")
                s_ = min(src.size)
                src = src.crop(((src.width - s_) // 2, 0, (src.width - s_) // 2 + s_, s_)).resize((sz, sz), Image.LANCZOS)
                g = ImageEnhance.Contrast(ImageOps.grayscale(src)).enhance(1.25)
                pimg = Image.new("RGBA", (sz + 12, sz + 12), WHITE + (255,))
                pimg.paste(g.convert("RGB"), (6, 6))
                x, y = int(W * xs[i] - pimg.width / 2), int(H * (0.24 + 0.22 * (i % 2)))
            shd = Image.new("RGBA", pimg.size, (0, 0, 0, 0))
            shd.putalpha(pimg.getchannel("A").filter(ImageFilter.GaussianBlur(12)).point(lambda v: int(v * 0.7)))
            im.alpha_composite(shd, (x + 10, y + 6))
            im.alpha_composite(pimg, (x, y))
    d = ImageDraw.Draw(im)
    fp = os.path.join(_FD, "Montserrat-ExtraBold.ttf")
    words = text.upper().split()
    size = 112
    while True:
        f = ImageFont.truetype(fp, size)
        lines, cur = [], ""
        for w in words:
            if cur and f.getlength(cur + " " + w) > W * 0.54:
                lines.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip()
        lines.append(cur)
        if len(lines) <= 3 or size <= 64:
            break
        size -= 8
    lh = int(size * 1.08)
    y = int(H * 0.56 - lh * len(lines) / 2)
    for i, ln in enumerate(lines):
        x = 64
        if i == len(lines) - 1 and len(lines) > 1:
            tw = f.getlength(ln)
            d.rectangle([x - 14, y + 6, x + tw + 14, y + lh - 2], fill=RED + (255,))
        d.text((x + 3, y + 4), ln, font=f, fill=(0, 0, 0, 160))
        d.text((x, y), ln, font=f, fill=WHITE + (255,))
        y += lh
    _noxa_wordmark(d, 64 + 80, 58, 40)
    im.convert("RGB").save(out_jpg, quality=94)
    return out_jpg


def _thumb_dev(frame_png, text, out_jpg, people):
    """"Dev kelime" kapağı (Furkan, 3 Aralık: Sadece ENES kanalının kapak formülü): konuyla ilgili fotoğraf koyu ve tek renge
    (kırmızı) boyanmış zemin; üstte bütün genişliği kaplayan 1-2 kelimelik dev yazı; kişi(ler) büyük, renkli ve kesik olarak
    yazının ÖNÜNDE durur (yazının alt kısmını kapatır). Kesik kişi yoksa None döner (eski düzene geçilir)."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
    import numpy as np
    import kisiler as _ks
    W, H = 1280, 720
    RED, WHITE = (226, 38, 38), (250, 247, 240)
    cuts = []
    for p_ in (people or [])[:2]:
        c = _ks.cutout(p_, os.path.join(GCACHE, "kesik"))
        if c:
            cuts.append(c)
    if not cuts:
        return None
    # zemin: konu görseli, hafif bulanık, koyu, kırmızıya boyanmış, kenarları kararmış
    if frame_png and os.path.exists(frame_png):
        bg = Image.open(frame_png).convert("RGB")
        r = max(W / bg.width, H / bg.height)
        bg = bg.resize((int(bg.width * r + 1), int(bg.height * r + 1)), Image.LANCZOS)
        x0, y0 = (bg.width - W) // 2, (bg.height - H) // 2
        bg = bg.crop((x0, y0, x0 + W, y0 + H)).filter(ImageFilter.GaussianBlur(2.5))
    else:
        bg = Image.new("RGB", (W, H), (30, 10, 10))
    a = np.asarray(bg).astype(np.float32) / 255
    lum = (a @ np.array([0.3, 0.59, 0.11], np.float32))[..., None]
    tint = np.array([0.95, 0.16, 0.14], np.float32)
    a = (lum * 0.55) * tint + (lum * 0.25)               # tek renk (kırmızı) ton, koyu
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    v = np.clip(1 - (((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H * 0.55) / (H * 0.8)) ** 2), 0.15, 1)[..., None]
    im = Image.fromarray((np.clip(a * v * 1.15, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
    # dev yazı: 1 kelime tek satır kırmızı, ortada; 2+ kelime iki satır (üst beyaz, alt kırmızı), solda, kişi sağda
    words = (text.upper() if EN else text.replace("i", "İ").replace("ı", "I").upper()).split()
    one = len(words) <= 1 or (len(" ".join(words)) <= 9 and len(cuts) == 1)
    lines = [" ".join(words)] if one else \
        [" ".join(words[:max(1, len(words) // 2)]), " ".join(words[max(1, len(words) // 2):])]
    side = (not one) and len(cuts) == 1                    # iki satır + tek kişi: yazı solda, kişi sağda
    fpath = os.path.join(_FD, "Anton-Regular.ttf")
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(txt)
    y = 18
    maxw = (W * 0.64) if side else (W - 60)
    cap = 290 if one else 210
    top = None
    for i, ln in enumerate(lines):
        size = cap
        font = ImageFont.truetype(fpath, size)
        while td.textlength(ln, font=font) > maxw and size > 60:
            size -= 4
            font = ImageFont.truetype(fpath, size)
        x = 40 if side else W / 2
        anc = "lt" if side else "mt"
        bb = td.textbbox((x, y), ln, font=font, anchor=anc)
        col = RED if (len(lines) == 1 or i == len(lines) - 1) else WHITE
        td.text((x, y - (bb[1] - y)), ln, font=font, fill=col + (255,), anchor=anc)
        top = y if top is None else top
        y += (bb[3] - bb[1]) + 18
    text_bottom = y - 18
    # yazıya hafif doku (eskimiş baskı) ve koyu gölge
    al = np.asarray(txt.getchannel("A")).astype(np.float32)
    rng = np.random.default_rng(3)
    noise = Image.fromarray((rng.random((H // 4, W // 4)) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)
    tex = np.asarray(noise).astype(np.float32) / 255
    al = al * (0.82 + 0.18 * tex)
    txt.putalpha(Image.fromarray(al.clip(0, 255).astype(np.uint8)))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.putalpha(txt.getchannel("A").filter(ImageFilter.GaussianBlur(16)).point(lambda q: int(q * 0.9)))
    im.alpha_composite(sh, (6, 10))
    im.alpha_composite(txt)
    # kişiler: yazının önünde; baş, yazının alt yarısına biner (yazı okunur kalır)
    n = len(cuts)
    if side:
        xs, tops = [0.78], [top + 10]
    elif n == 1:
        xs, tops = [0.5], [top + (text_bottom - top) * 0.55]
    else:
        xs, tops = [0.18, 0.82], [top + (text_bottom - top) * 0.25] * 2
    for i, c in enumerate(cuts):
        p = Image.open(c).convert("RGBA")
        ph = int(H - tops[i])
        p = p.resize((max(1, int(p.width * ph / p.height)), ph), Image.LANCZOS)
        lim = W * (0.48 if n == 1 else 0.36)
        if p.width > lim:
            s_ = lim / p.width
            p = p.resize((int(p.width * s_), int(p.height * s_)), Image.LANCZOS)
        rgb = ImageEnhance.Sharpness(ImageEnhance.Contrast(ImageEnhance.Color(p.convert("RGB")).enhance(1.15)).enhance(1.12)).enhance(1.3)
        p = Image.merge("RGBA", rgb.split() + (p.getchannel("A"),))
        x, y = int(W * xs[i] - p.width / 2), H - p.height
        x = min(max(x, -int(p.width * 0.1)), W - int(p.width * 0.9))
        glow = Image.new("RGBA", p.size, (255, 80, 60, 0))
        glow.putalpha(p.getchannel("A").filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(24)).point(lambda q: int(q * 0.8)))
        im.alpha_composite(glow, (x, y))
        rim = Image.new("RGBA", p.size, (255, 240, 230, 0))
        rim.putalpha(p.getchannel("A").filter(ImageFilter.MaxFilter(3)).point(lambda q: int(q * 0.55)))
        im.alpha_composite(rim, (x, y))
        im.alpha_composite(p, (x, y))
    # küçük imza: sol alt
    d = ImageDraw.Draw(im)
    fs = ImageFont.truetype(os.path.join(_FD, "BebasNeue-Regular.ttf"), 40)
    x0 = 26
    for part, col in (("MOB", WHITE), ("&", (170, 160, 150)), ("COG", RED)):
        d.text((x0 + 2, H - 58), part, font=fs, fill=(0, 0, 0))
        d.text((x0, H - 60), part, font=fs, fill=col)
        x0 += d.textlength(part, font=fs) + 2
    im.convert("RGB").save(out_jpg, quality=94)
    return out_jpg


def make_thumbnail(frame_png, text, out_jpg, tag=None, keep_color=True, people=None, style=None):
    if EN and style != "klasik":     # style="klasik": MOB&COG düzeni (renkli fotoğraf + kesik kişi), NOXA imzasıyla
        return _thumb_noxa(frame_png, text, out_jpg, people)
    if not EN and style is None and people and os.environ.get("KAPAK_STIL", "dev") == "dev":
        try:                         # Furkan, 3 Aralık: dev kelime + önünde büyük kişi (Sadece ENES formülü)
            r_ = _thumb_dev(frame_png, text, out_jpg, people)
            if r_:
                return r_
        except Exception as e:
            log(f"   [dev kelime kapağı olmadı, klasik düzen] {str(e)[:100]}")
    """Kanalın sabit kapak stili (intro ile aynı): konuya özel gerçekçi görsel; solda kalın modern başlık
    (Bebas Neue, son satır kırmızı), altında kırmızı çizgi; sol üstte çark ikonu + 'MOB&COG' imzası. Siyah kutu yok:
    okunurluk yalnızca soldan sağa yumuşak gölge ve yazı gölgesiyle sağlanır."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
    W, H = 1280, 720
    RED, WHITE = (226, 38, 38), (250, 247, 240)
    FB = os.path.join(_FD, "BebasNeue-Regular.ttf")
    if frame_png and os.path.exists(frame_png):
        im = Image.open(frame_png).convert("RGB")
        r = max(W / im.width, H / im.height)
        im = im.resize((int(im.width * r + 1), int(im.height * r + 1)), Image.LANCZOS)
        x0, y0 = (im.width - W) // 2, (im.height - H) // 2
        im = im.crop((x0, y0, x0 + W, y0 + H))
    else:
        im = Image.new("RGB", (W, H), (22, 22, 26))
    im = ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1.12)).enhance(1.12).convert("RGBA")
    sh = Image.new("RGBA", (W, H))
    sd = ImageDraw.Draw(sh)
    for x in range(W):
        sd.line([(x, 0), (x, H)], fill=(0, 0, 0, int(200 * max(0.0, 1 - x / (W * 0.62)) ** 1.6)))
    im = Image.alpha_composite(im, sh)
    if people:
        im = _thumb_people(im, people)
    words = (text.upper() if EN else text.replace("i", "İ").replace("ı", "I").upper()).split()
    lines, cur = [], ""
    for w in words:
        if len(cur) + len(w) + 1 > 12 and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    if len(lines) == 1 and len(words) >= 2:          # her kapak aynı düzende: üst satır beyaz, alt satır kırmızı
        best = min(range(1, len(words)), key=lambda k: abs(len(" ".join(words[:k])) - len(" ".join(words[k:]))))
        lines = [" ".join(words[:best]), " ".join(words[best:])]
    lines = lines[:3]
    size = {1: 260, 2: 210, 3: 165}.get(len(lines), 150)
    probe = ImageDraw.Draw(im)
    font = ImageFont.truetype(FB, size)
    while size > 90 and max(probe.textlength(l, font=font) + 0.04 * size * len(l) for l in lines) > 640:
        size -= 6
        font = ImageFont.truetype(FB, size)
    track = int(size * 0.04)
    lh = int(size * 0.92)
    # 15 Aralık (Furkan: "kapak hep aynı tarzda, hep bunu yap demedik"): metin bloğunun dikey konumu
    # video bazlı (metne göre sabit/deterministik) 3 düzen arasında dönsün; standartlar (yazı tipi/renk/okunurluk) sabit.
    import zlib
    _variant = zlib.crc32(text.encode("utf-8")) % 3
    y = {0: (H - lh * len(lines)) // 2 + 40, 1: int(H * 0.62) - lh * len(lines) // 2, 2: int(H * 0.30)}[_variant]
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(txt)
    maxw = 0
    for i, ln in enumerate(lines):
        col = RED if (i == len(lines) - 1 and len(lines) > 1) else WHITE
        x = 70
        for ch in ln:
            td.text((x, y), ch, font=font, fill=col + (255,))
            x += td.textlength(ch, font=font) + track
        maxw = max(maxw, x - 70)
        y += lh
    td.rectangle([72, y + 18, 72 + min(maxw, 520), y + 26], fill=RED + (255,))
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shadow.putalpha(txt.split()[3].filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.9)))
    im = Image.alpha_composite(im, shadow)
    im = Image.alpha_composite(im, txt)
    # imza: 3 boyutlu çark ikonu + MOB&COG, intro ve logo ile aynı
    d = ImageDraw.Draw(im)
    if EN:                                  # NOXA imzası: beyaz yazı + kırmızı kare, sol üst
        _noxa_wordmark(d, 64 + 95, 72, 46)
        im.convert("RGB").save(out_jpg, quality=94)
        return out_jpg
    fs = ImageFont.truetype(FB, 60)
    ik = os.path.join(HERE, "brand", "cark", "ikon.png")
    x0 = 64
    if os.path.exists(ik):
        icon = Image.open(ik).convert("RGBA")
        icon.thumbnail((84, 84), Image.LANCZOS)
        im.alpha_composite(icon, (x0 - 6, 72 - icon.height // 2))
        x0 += icon.width + 4
    for part, col in (("MOB", WHITE), ("&", (170, 160, 150)), ("COG", RED)):
        d.text((x0, 44), part, font=fs, fill=col)
        x0 += d.textlength(part, font=fs) + 3
    im.convert("RGB").save(out_jpg, quality=94)
    return out_jpg


# ------------------------------------------------------------------ ana akış
def make_ambient(seconds, out_wav, seed=0):
    """Telifsiz, sentezlenmiş karanlık fon: alçak drone + rüzgâr + yavaş kalp atışı. Konuşmanın altında kısık durur."""
    d = f"{seconds + 2:.2f}"
    fc = ("[0:a]volume=0.5[d1];[1:a]volume=0.32[d2];[2:a]volume=0.22[d3];"
          "[3:a]lowpass=f=420,highpass=f=60,tremolo=f=0.15:d=0.8,volume=0.9[wind];"
          "[4:a]lowpass=f=140,apulsator=hz=1.05:amount=0.9:mode=sine,volume=0.55[beat];"
          "[d1][d2][d3][wind][beat]amix=inputs=5:duration=longest:normalize=0,"
          "lowpass=f=900,aecho=0.7:0.6:900|1700:0.3|0.2,volume=1.6[o]")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", f"sine=f=55:d={d}", "-f", "lavfi", "-i", f"sine=f=82.5:d={d}",
         "-f", "lavfi", "-i", f"sine=f=110.4:d={d}", "-f", "lavfi", "-i", f"anoisesrc=d={d}:c=pink:a=0.4:seed={seed + 7}",
         "-f", "lavfi", "-i", f"sine=f=48:d={d}", "-filter_complex", fc, "-map", "[o]", "-ar", "44100", "-ac", "1", out_wav])
    return out_wav


def mix_ambient(voice_wav, ambient_wav, out_wav, quiet_from=None, quiet_to=None, level=0.55, tail=0.0):
    """Sesi fonla birleştirir; konuşma varken fon otomatik kısılır (sidechain). quiet aralığında fon yok (ident).
    tail > 0: son sözden sonra fon 'tail' saniye daha sürer ve yavaşça sessizliğe iner (video birden kesilmesin)."""
    amb = f"[1:a]apad,volume={level}"
    if quiet_from is not None:
        amb += f",volume=enable='between(t,{quiet_from:.2f},{quiet_to:.2f})':volume=0"
        amb += f",afade=t=in:st={quiet_to:.2f}:d=3"
    vin = "[0:a]"
    if tail > 0:
        vl = duration(voice_wav)
        amb += f",afade=t=out:st={vl + 0.2:.2f}:d={tail - 0.3:.2f}"
        vin = "[v]"
    amb += "[amb];"
    pre = f"[0:a]apad=pad_dur={tail:.2f},asplit=2[v][vs];" if tail > 0 else "[0:a]asplit=2[v][vs];"
    fc = (pre + amb + "[amb][vs]sidechaincompress=threshold=0.03:ratio=5:attack=25:release=700[duck];"
          "[v][duck]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[o]")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", voice_wav, "-i", ambient_wav,
         "-filter_complex", fc, "-map", "[o]", "-ar", "44100", "-ac", "1", out_wav])
    return out_wav


SHORT_AF = "loudnorm=I=-14:TP=-1.5:LRA=11"      # telefonda yüksek ve net: Shorts için standart ses seviyesi


def short_has_voice(path, transcribe_fn=None):
    """Short'un ses kanalında gerçekten konuşma var mı (yalnız müzik değil)? Dosyadan sesi çıkarıp yazıya döker."""
    try:
        wav = path + ".chk.wav"
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-t", "20", wav])
        fn = transcribe_fn or transcribe
        words = fn(wav)
        os.remove(wav)
        n = len(words or [])
        log(f"   [short ses kontrolü] {n} kelime duyuldu")
        return n >= 8
    except Exception as e:
        log(f"   [short ses kontrolü yapılamadı] {str(e)[:100]}")
        return True


def pick_shorts(paras, para_times, hook_n, count=3, lo=35.0, hi=55.0):   # Viral Shorts: 35-55 sn en vurucu kesitler
    """(başlangıç_paragraf, bitiş_paragraf) pencereleri: kanca ile başlayan 1, sonra 'bence/derim' yoğun yerler."""
    wins = []
    # 1) kanca penceresi
    i, j = 0, 0
    while j < len(paras) and para_times[j][1] - para_times[0][0] < hi:
        j += 1
    wins.append((0, max(0, j - 1)))
    # 2) puanlı pencereler
    cands = []
    for a in range(hook_n, len(paras)):
        b = a
        while b + 1 < len(paras) and para_times[b][1] - para_times[a][0] < lo:
            b += 1
        span = para_times[b][1] - para_times[a][0]
        if span < lo - 5 or span > hi:
            continue
        txt = " ".join(paras[a:b + 1]).lower()
        score = 3 * len(re.findall(r"\bbence\b|\bderim\b|işte mesele|bilirim", txt)) + len(re.findall(r"\d", txt)) / 6
        cands.append((score, a, b))
    cands.sort(reverse=True)
    for _, a, b in cands:
        if len(wins) >= count:
            break
        if all(b < x or a > y for x, y in wins):
            wins.append((a, b))
    return wins[:count]


def render_all(script_path, voice_files, ident_voice, outdir, workdir, search=None,
               transcribe_fn=None, shorts_count=3):
    outdir, workdir = os.path.abspath(outdir), os.path.abspath(workdir)
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(workdir, exist_ok=True)
    meta, paras, hook_n = parse_script(script_path)
    _, paras_raw, _ = parse_script(script_path, digits=True)      # başlıklarda rakamlı yazım (19 Şubat, 40 milyon)
    log(f"Senaryo: {len(paras)} paragraf, kanca {hook_n} paragraf")
    wav = clean_voice(voice_files, os.path.join(workdir, "voice.wav"))
    total = duration(wav)
    log(f"Temiz ses: {total:.0f} sn")
    words_all = [w for p in paras for w in p.split()]
    wh = (transcribe_fn or transcribe)(wav, "" if os.environ.get("NO_WHISPER_PROMPT") else " ".join(words_all[:60]))
    log(f"Whisper: {len(wh)} kelime")
    kontrol = []
    try:        # kayıt, senaryodan farklı bir "deneme okumasıyla" başlıyorsa baştan at
        _sm = difflib.SequenceMatcher(None, [norm_word(w) for w in words_all[:60]],
                                      [norm_word(w[0]) for w in wh], autojunk=False)
        _bl = [b for b in _sm.get_matching_blocks() if b.size >= 4 and b.a <= 12]
        if _bl:
            b0 = min(_bl, key=lambda b: b.b)
            _t = wh[b0.b][1] - b0.a * 0.4 - 0.5
            _sw = {norm_word(w) for w in words_all[:60]}
            _head = [norm_word(w[0]) for w in wh[:10]]
            _ov = sum(1 for w in _head if w in _sw) / max(1, len(_head))
            if _t > 6.0 and b0.b > 12 and _ov < 0.4:      # kayıt zaten senaryoyla başlıyorsa dokunma
                wav = apply_cuts(wav, [(0.0, _t)], os.path.join(workdir, "voice_bas.wav"))
                wh = shift_words(wh, [(0.0, _t)])
                total = duration(wav)
                log(f"Baştaki {_t:.0f} sn senaryo dışı okuma atıldı")
                kontrol.append(f"Kaydın başındaki {int(_t)} sn senaryoyla uyuşmadığı için (deneme okuması) attım.")
    except Exception as e:
        log("Baş kırpma atlandı: " + str(e)[:120])
    try:
        cuts, cut_txt, swallowed = plan_takes(words_all, wh)
        def _ratio(ws):
            return difflib.SequenceMatcher(None, [norm_word(w) for w in words_all], [norm_word(w[0]) for w in ws],
                                           autojunk=False).ratio()
        if cuts:
            new_wh = shift_words(wh, cuts)
            if _ratio(new_wh) < _ratio(wh) + 0.003:      # kesim metne uyumu artırmıyorsa güvenme
                log("   [kesim geri alındı: uyum artmadı]")
                cuts, cut_txt = [], []
        if cuts:
            wav = apply_cuts(wav, cuts, os.path.join(workdir, "voice_kesilmis.wav"))
            wh = new_wh
            total = duration(wav)
            kontrol.append(f"{len(cuts)} yerde tekrar/yarım okuma bulup otomatik kestim:")
            kontrol += [f"  • «{t[:70]}»" for t in cut_txt[:6]]
        if swallowed:
            kontrol.append("Şu kısımlarda kelime yutulmuş olabilir (istersen o cümleyi tekrar okuyup yeni bir videoda ekle):")
            kontrol += [f"  • {int(t // 60)}:{int(t % 60):02d} civarı: «{m[:80]}»" for m, t, _ in swallowed[:8]]
        log("Okuma kontrolü: %d kesim, %d yutulan" % (len(cuts), len(swallowed)))
    except Exception as e:
        log("Okuma kontrolü atlandı: " + str(e)[:120])
    try:        # cümle aralarındaki "ah, uh, ıı" seslerini sustur
        fills = find_fillers(wav, wh, words_all)
        if fills:
            wav = mute_ranges(wav, fills, os.path.join(workdir, "voice_dolgusuz.wav"))
            fset = [(a, b) for a, b in fills]
            wh = [w for w in wh if not (FILLER_RE.match(norm_word(w[0]) or "-") and any(a <= w[1] and w[2] <= b for a, b in fset))]
            kontrol.append(f"Cümle aralarında {len(fills)} 'ah/uh' benzeri ses bulup susturdum.")
        log(f"Dolgu sesi temizliği: {len(fills)} yer")
    except Exception as e:
        log("Dolgu temizliği atlandı: " + str(e)[:120])
    times = align(words_all, wh, total)
    # paragraf zamanları
    idx, para_idx = 0, []
    for p in paras:
        n = len(p.split())
        para_idx.append((idx, idx + n - 1))
        idx += n
    ptimes = []
    for k, (a, b) in enumerate(para_idx):
        s = times[a][0] if k else 0.0
        e = times[b][1]
        ptimes.append([s, e])
    for k in range(1, len(ptimes)):          # birbirine bitişik, boşluk ortadan bölünür
        mid = (ptimes[k - 1][1] + ptimes[k][0]) / 2
        ptimes[k - 1][1] = mid
        ptimes[k][0] = mid
    ptimes[-1][1] = total
    t_hook = ptimes[hook_n - 1][1]
    # Kesim noktası son hecenin tam bitişi değil, kanca ile ana bölüm arasındaki SESSİZLİĞİN içi olsun
    # (aksi halde son hece/nefes yarıda kesiliyor ve intro'dan önce "ses kopması" duyuluyor).
    try:
        spans = voiced_spans(wav)
        last_end = max((e for s_, e in spans if s_ < t_hook - 0.05), default=t_hook)
        nxt = min((s_ for s_, e in spans if s_ > last_end + 0.02), default=None)
        if nxt is not None and nxt - last_end > 0.15:
            t_cut = last_end + min(0.45, (nxt - last_end) * 0.6)
            log(f"Kanca kesimi sessizliğe taşındı: {t_hook:.2f} -> {t_cut:.2f} sn")
            t_hook = t_cut
            ptimes[hook_n - 1][1] = t_hook
            if hook_n < len(ptimes):
                ptimes[hook_n][0] = t_hook
    except Exception as e:
        log(f"   [kanca kesimi ayarlanamadı] {str(e)[:100]}")
    log(f"Kanca bitişi: {t_hook:.1f} sn")
    log("Whisper-1: " + " ".join(f"{w[0]}@{w[1]:.0f}" for w in wh))
    log("Senaryo: " + " ".join(f"{w}@{t[0]:.0f}" for w, t in zip(words_all, times)))

    # başkalarının sözleri (tırnak içi): farklı, tanınmayan ses (Furkan, 1 Aralık)
    if os.environ.get("ALINTI_SES", "1") == "1":
        try:
            qs = quote_spans(words_all)
            if qs:
                rng = [(max(0.0, times[a][0] - 0.04), times[b][1] + 0.12) for a, b in qs]
                wav = disguise_ranges(wav, rng, os.path.join(workdir, "voice_alinti.wav"))
                log(f"Alıntı sesi: {len(qs)} söz farklı sesle (" + "; ".join(" ".join(words_all[a:b + 1])[:40] for a, b in qs) + ")")
        except Exception as e:
            log(f"Alıntı sesi atlandı: {str(e)[:120]}")

    # ses parçaları
    hook_wav, main_wav = os.path.join(workdir, "hook.wav"), os.path.join(workdir, "main.wav")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", wav, "-t", f"{t_hook:.3f}",
         "-af", f"afade=t=out:st={max(0.0, t_hook - 0.12):.3f}:d=0.12", hook_wav])           # yumuşak kapanış
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{t_hook:.3f}", "-i", wav,
         "-af", "afade=t=in:d=0.05", main_wav])
    ident_mp4, ident_wav = make_ident(ident_voice, os.path.join(workdir, "ident.mp4"),
                                      os.path.join(workdir, "ident.wav"), workdir)
    cat = os.path.join(workdir, "audio_full.wav")
    lst = os.path.join(workdir, "alist.txt")
    with open(lst, "w") as f:
        f.write("".join(f"file '{p}'\n" for p in (hook_wav, ident_wav, main_wav)))
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
         "-ar", "44100", "-ac", "1", os.path.join(workdir, "audio_dry.wav")])
    dry_len = duration(os.path.join(workdir, "audio_dry.wav"))
    bed, music_credits, music_level = None, [], 0.55
    try:
        import commons
        bed, music_credits = commons.music_bed(dry_len + 6, os.path.join(workdir, "muzik_yatagi.wav"), workdir,
                                                seed=sum(map(ord, meta.get("BAŞLIK", ""))))
        if bed:
            music_level = 1.0
            log(f"Fon müziği: {len(music_credits)} parça (Commons)")
    except Exception as e:
        log(f"   [fon müziği alınamadı] {str(e)[:150]}")
        bed = None
    try:
        amb = bed or make_ambient(dry_len, os.path.join(workdir, "ambient.wav"))
        mix_ambient(os.path.join(workdir, "audio_dry.wav"), amb, cat, t_hook, t_hook + IDENT_SECONDS, level=music_level,
                    tail=END_TAIL)
    except Exception as e:
        log(f"   [fon sesi eklenemedi] {str(e)[:150]}")
        shutil.copy(os.path.join(workdir, "audio_dry.wav"), cat)

    # görüntüler
    topic = meta.get("BAŞLIK", "")
    fb = [x.strip() for x in (meta.get("ARAMA") or "").split(";") if x.strip()]
    queries = gemini_queries(paras, topic, fb or None)
    # sahne planı: her paragraf, okunuş zamanlarına göre ~SCENE_SEC'lik cümle gruplarına bölünür; her gruba tek görsel
    pgroups = []
    for k, (a, b) in enumerate(para_idx):
        pgroups.append(sentence_groups(words_all[a:b + 1], times[a:b + 1], ptimes[k][0], ptimes[k][1],
                                       2.5 if k < hook_n else SCENE_SEC))
    scene_counts = [len(g) for g in pgroups]
    skey = _gkey("\n".join(paras), scene_counts, STYLE)
    old_plan = find_old_plan(paras) if KREDISIZ else None
    if old_plan:
        globals()["STYLE"] = OLD_STYLE
        pgroups = [fit_groups(gs, len(old_plan[k])) for k, gs in enumerate(pgroups)]
        scenes = [row[:len(pgroups[k])] for k, row in enumerate(old_plan)]
        scene_counts = [len(g) for g in pgroups]
        log(f"Kredisiz: kayıtlı sahne planı kullanılıyor ({sum(scene_counts)} görsel, tekrar yok)")
    elif KREDISIZ:
        scenes = None
        log("Kredisiz: kayıtlı sahne planı bulunamadı")
    else:
        scenes = plan_cache("sahne", skey, lambda: ai_scene_prompts(paras, topic, scene_counts,
                                                                  groups=[[g[0] for g in gs] for gs in pgroups]))
    if scenes and os.environ.get("HAVUZ"):
        scenes = reuse_pool(scenes, os.environ["HAVUZ"], int(os.environ.get("YENI_GORSEL", "6")))
    log(f"Sahne planı: {sum(scene_counts)} görsel, her biri kendi cümle grubu okunurken ekranda")
    stockq = plan_cache("stok", skey, lambda: stock_plan([[g[0] for g in gs] for gs in pgroups], topic)) if scenes else None
    used = set()
    photo_map, photo_uses, person_keys = {}, {}, set()
    CREDITS.clear()
    medya_dir = os.environ.get("MEDYA_KLASORU", "").strip()
    kapak_adaylari = []
    if medya_dir:
        m_sub = os.path.join(HERE, medya_dir, "medya")
        m_root = os.path.join(HERE, medya_dir)
        local_items = local_media(m_sub if os.path.isdir(m_sub) else m_root, topic=topic)
        if not local_items and os.path.isdir(m_root) and m_sub != m_root:
            local_items = local_media(m_root, topic=topic)
        if local_items:
            # caption'ında anahtar kelime varsa (Furkan'ın Telegram notu) o kelimenin geçtiği sahneye
            # öncelikli eşlensin; kelimesiz olanlar eskisi gibi genel öncelikli havuza düşer.
            for it in local_items:
                if it.get("kapak"):
                    kapak_adaylari.append(it)
                for kw in it.get("keys") or []:
                    photo_map.setdefault(kw, []).insert(0, it)
                if not it.get("keys"):
                    photo_map.setdefault("_yuklenen", []).append(it)
            log(f"Yüklenen görsel/video: {len(local_items)} dosya (öncelikli kullanılacak, {len(kapak_adaylari)} kapak adayı)")
    try:
        import commons
        spec = []
        for hdr, person in (("GÖRSELLER", False), ("KİŞİLER", True)):
            for part in (meta.get(hdr) or "").split(";"):
                if part.strip():
                    key, _, q = part.partition("=")
                    spec.append((key.strip(), (q or key).strip(), person))
        person_keys = {k_ for k_, _, pp in spec if pp}
        if spec:
            cmap_ = commons.fetch_map(spec, workdir, per_query=6 if EN else 4)
            for kk, vv in cmap_.items():
                photo_map.setdefault(kk, []).extend(vv)
            log("Commons fotoğrafları: " + ", ".join(f"{k}:{len(v)}" for k, v in cmap_.items()))
            if os.environ.get("ARSIV_VIDEO", "0") == "1":       # stok ve arşiv videoları tamamen kapalı
                vmap_ = commons.fetch_videos(spec, os.path.join(workdir, "arsiv"), per_query=4 if EN else 3)
                for kk, vv in vmap_.items():
                    photo_map[kk] = vv + photo_map.get(kk, [])   # önce video, sonra fotoğraf
                log("Arşiv/kurum videoları: " + (", ".join(f"{k}:{len(v)}" for k, v in vmap_.items()) or "yok"))
    except Exception as e:
        log(f"   [Commons atlandı] {str(e)[:150]}")
    cards = []
    for part in (meta.get("MESAJ") or "").split(";"):
        if "=" in part and "|" in part:
            trig, _, rest = part.partition("=")
            bits = [b.strip() for b in rest.split("|") if b.strip()]
            if len(bits) >= 2:
                try:
                    cp = os.path.join(workdir, f"mesaj_{len(cards)}.jpg")
                    make_message_card(bits[0], bits[1:], cp, LAND_W, LAND_H)
                    cards.append((trig.strip().lower(), cp))
                except Exception as e:
                    log(f"   [mesaj kartı yapılamadı] {str(e)[:120]}")
    auto = {}
    try:
        for k, cp in auto_cards(paras, workdir, LAND_W, LAND_H):
            if not any(t and t in paras[k].lower() for t, _ in cards):
                auto[k] = cp
    except Exception as e:
        log(f"   [otomatik kartlar atlandı] {str(e)[:100]}")
    seg_files, first_clip = [], None
    hook_video = os.path.join(workdir, "hook_v.mp4")
    main_video = os.path.join(workdir, "main_v.mp4")

    last_ai = []

    def visuals_for(plist, out, tag):
        parts = []
        for k in plist:
            d = (round(ptimes[k][1] * 30) - round(ptimes[k][0] * 30)) / 30.0     # kare hassasiyetli paragraf süresi
            if d < 0.3:
                continue
            nonlocal first_clip
            # kişi fotoğrafları tam ekran konmaz (Furkan); yalnız bağlantı panosunda çıkartma gibi kullanılır
            ph = pick_photos({kk: vv for kk, vv in photo_map.items() if kk not in person_keys}, paras[k], photo_uses)
            yuklenen = photo_map.get("_yuklenen") or []
            if yuklenen and not ph:
                it_y = yuklenen[k % len(yuklenen)]
                ph.insert(0, {"path": it_y["path"], "duration": 999, "still": True, "photo": True})
            if tag == "h":              # kanca: belirtilen kişi/yer fotoğrafları sırayla, hızlı kesme
                for key in [x.strip() for x in (meta.get("KANCA") or "").split(";") if x.strip() and x.strip() not in person_keys]:
                    for it in photo_map.get(key, [])[:1]:
                        ph.append({"path": it["path"], "duration": 999, "still": True, "photo": True})
                        CREDITS.setdefault(it["path"], it["credit"])
            clips = mix_clips(scenes[k] if scenes else None, queries[k], "landscape", workdir, f"{tag}{k}", d, used, search,
                              ph, per=2.5 if tag == "h" else SCENE_SEC,
                              stockq=None)
            if not clips:          # görsel üretilemediyse: stok veya metin kartı yerine önceki AI sahneyi uzat
                if last_ai:
                    clips = [dict(c) for c in last_ai[-2:]]
            ai_only = [c for c in clips if c.get("still") and not c.get("photo")]
            if ai_only:
                last_ai[:] = ai_only
            for trig, cp in cards:
                if trig and trig in paras[k].lower():
                    clips.insert(min(1, len(clips)), {"path": cp, "duration": 999, "still": True, "photo": True, "card": True, "trig": trig})
            if k in auto and not any(c.get("card") for c in clips):
                clips.insert(min(1, len(clips)), {"path": auto[k], "duration": 999, "still": True, "photo": True, "card": True})
            if scenes and any(not c.get("photo") for c in clips):
                clips = timed_clips(clips, pgroups[k], d)          # her görsel kendi cümlesi okunurken
            if clips and first_clip is None:
                first_clip = clips[0]["path"]
            p = os.path.join(workdir, f"{tag}_{k}.mp4")
            render_visual(clips, d, p, LAND_W, LAND_H, workdir, f"{tag}{k}", key_counter(paras[k]) or key_caption(paras[k]))
            parts.append(p)
            log(f"   paragraf {k + 1}/{len(paras)}: {d:.0f} sn, {len(clips)} klip")
        lf = os.path.join(workdir, f"v_{tag}.txt")
        with open(lf, "w") as f:
            f.write("".join(f"file '{p}'\n" for p in parts))
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lf,
             "-c", "copy", out])

    visuals_for(range(0, hook_n), hook_video, "h")
    visuals_for(range(hook_n, len(paras)), main_video, "m")
    ident_silent = os.path.join(workdir, "ident_silent.mp4")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", ident_mp4, "-an", "-c", "copy", ident_silent])
    vlist = os.path.join(workdir, "vlist.txt")
    with open(vlist, "w") as f:
        f.write("".join(f"file '{p}'\n" for p in (hook_video, ident_silent, main_video)))
    video_full = os.path.join(workdir, "video_full.mp4")
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", vlist,
         "-c", "copy", video_full])

    # altyazı + filigran + son birleştirme
    sub_words, sub_times, sub_idx = merge_sub_words(words_all, wh, with_idx=True)   # altyazı: kayıttaki gerçek söyleyişten
    sub_times = snap_onsets(wav, sub_times)                    # duraklamadan sonraki kelime: sesin başladığı an
    try:                                                       # ekranda sayılar RAKAMLA (12, 1968, 40 milyon)
        disp_words, disp_times = to_display(sub_words, sub_times, sub_idx, display_map(paras_raw, paras))
    except Exception as e:
        log(f"   [rakamlı altyazı kurulamadı] {str(e)[:100]}")
        disp_words, disp_times = sub_words, sub_times
    vid_len = duration(video_full)
    ass = build_subtitles(disp_words, disp_times, os.path.join(workdir, "subs.ass"),
                          shift_after=t_hook - 0.01, shift=IDENT_SECONDS)       # sonda ayrıca sarı çağrı yazısı yok (sesle söyleniyor)
    t_main_start = t_hook + IDENT_SECONDS
    final = os.path.join(outdir, "video.mp4")
    ass_esc = ass.replace("\\", "/").replace(":", "\\:")
    # hareketli grafikler: büyük rakam sayaçları + tarih/yer damgaları (yalnızca ana bölümde)
    g_ins, g_fc, g_last = [], [], "[0:v]"
    if os.environ.get("GRAFIK", "1") != "0":
        try:
            import grafik
            vmap = lambda t: t + IDENT_SECONDS if t >= t_hook else t
            # şemalar: paragraf okunurken, düğümler adı söylendiği anda belirir
            sema_clips, spans = [], []
            diag_list = parse_diagrams(script_path)
            for si, (pi, kind, title, items) in enumerate(diag_list):
                if pi >= len(ptimes) or pi < hook_n or kind == "piramit":
                    continue
                t0, t1 = ptimes[pi]
                t1 = min(t1, t0 + 40.0)
                # 15 Aralık (Furkan: "tablo yapıyorsun yine akıp gidiyor"): sabit 3 sn eşiği, düğüm sayısından
                # bağımsızdı — ör. 5 öğeli bir [ŞEMA] paragrafı yalnız 5 sn sürünce düğümler okunamayacak
                # hızda art arda beliriyordu. Artık gereken minimum süre öğe sayısına göre hesaplanıyor; paragraf
                # yetmezse, bir sonraki şemanın başlangıcını geçmeden bir sonraki paragrafın içine taşınıyor.
                min_dur = 3.0 if kind == "ifade" else max(6.0, 1.7 * len(items) + 2.0)
                if t1 - t0 < min_dur:
                    sonraki_pi = next((p2 for p2, _, _, _ in diag_list[si + 1:] if p2 > pi), None)
                    taban = (ptimes[sonraki_pi][0] - 0.3) if sonraki_pi is not None and sonraki_pi < len(ptimes) \
                        else (ptimes[-1][1] if ptimes else t1)
                    yeni_t1 = min(t0 + min_dur, taban)
                    if yeni_t1 - t0 >= 3.0:
                        log(f"Şema süresi uzatıldı ({t1 - t0:.1f} -> {yeni_t1 - t0:.1f} sn, {len(items)} öğe): {kind} '{title}'")
                        t1 = yeni_t1
                    else:
                        log(f"Şema atlandı (paragraf çok kısa, {len(items)} öğe için {min_dur:.1f} sn gerekiyor): {kind} '{title}'")
                        continue
                app = grafik.appear_times(items, disp_words, disp_times, t0, t1, kind)
                gp = os.path.join(workdir, "grafik", f"sema{si}.mov")
                os.makedirs(os.path.dirname(gp), exist_ok=True)
                if kind == "piramit":
                    continue                          # Furkan piramidi istemedi
                try:                                  # bir şema bozulursa yalnız o atlanır, diğer grafikler kalır
                    if kind == "harita":
                        import harita
                        harita.render_route(title, items, [a - t0 for a in app], t1 - t0, 1920, 1080, gp)
                    elif kind == "belge":
                        grafik.render_document(title, items, [a - t0 for a in app], t1 - t0, 1920, 1080, gp)
                    elif kind == "ifade":
                        # söz paragrafta geçtiği anda başlar; kart en fazla 12 sn
                        words_q = " ".join(items).strip('"“” ').split()
                        a0 = grafik.appear_times([" ".join(words_q[:2])], disp_words, disp_times, t0, t1, "akis")[0]
                        t1 = min(t1, a0 + max(6.0, len(words_q) * 0.45 + 2.5))
                        grafik.render_quote(title, items, [a0 - a0 + 0.3], t1 - a0 + 0.3, 1920, 1080, gp)
                        t0 = a0 - 0.3
                    elif kind == "bag":
                        people, _ = grafik.parse_board(items)
                        app = grafik.appear_times([p_ for p_, _ in people], disp_words, disp_times, t0, t1, "akis")
                        phs = {}
                        import kisiler as _ks
                        for nm, _ in people:                 # önce Furkan'ın eklediği fotoğraf, yoksa özgür lisanslı
                            if _ks.find(nm):
                                phs[nm] = _ks.find(nm)
                                continue
                            for key, lst in (photo_map or {}).items():
                                if lst and key.lower() == nm.lower():
                                    phs[nm] = lst[0]["path"] if isinstance(lst[0], dict) else lst[0]
                        grafik.render_board(title, items, [a - t0 for a in app], t1 - t0, 1920, 1080, gp, photos=phs)
                    elif kind == "zaman":
                        grafik.render_timeline(title, items, [a - t0 for a in app], t1 - t0, 1920, 1080, gp)
                    elif kind == "vs":
                        l_items = [x[2:] for x in items if x.startswith("L:")]
                        r_items = [x[2:] for x in items if x.startswith("R:")]
                        l_app = [a - t0 for a, x in zip(app, items) if x.startswith("L:")]
                        r_app = [a - t0 for a, x in zip(app, items) if x.startswith("R:")]
                        grafik.render_vs(title, l_items, r_items, l_app, r_app, t1 - t0, 1920, 1080, gp)
                    else:
                        grafik.render_flow(title, items, [a - t0 for a in app], t1 - t0, 1920, 1080, gp)
                except Exception as e_:
                    log(f"Şema atlandı (hata): {kind} '{title}': {str(e_)[:120]}")
                    continue
                sema_clips.append((gp, vmap(t0)))
                spans.append((t0, t1))
                log(f"Şema çizildi: {kind} '{title}' {len(items)} öğe, {t0:.0f}-{t1:.0f} sn")
            # bölüm kartları ([CHAPTER: ...] / [BÖLÜM: ...]): paragraf başlarken 2,6 sn tam ekran
            if hasattr(grafik, "render_chapter"):
                for ci, (pi, ctitle) in enumerate(parse_chapters(script_path)):
                    if pi >= len(ptimes) or pi < hook_n:
                        continue
                    c0 = max(t_hook + 0.5, ptimes[pi][0] - 0.25)
                    gp = os.path.join(workdir, "grafik", f"bolum{ci}.mov")
                    os.makedirs(os.path.dirname(gp), exist_ok=True)
                    grafik.render_chapter(ci + 1, ctitle, 1920, 1080, gp, dur=2.6)
                    sema_clips.append((gp, vmap(c0)))
                    spans.append((c0, c0 + 2.6))
                    log(f"Bölüm kartı: {ci + 1} '{ctitle}' @{c0:.0f}s")
            # kişi tanıtımları: özgür lisanslı (ya da Furkan'ın eklediği) fotoğraflar, kişinin adı ilk geçtiği anda 4 sn
            try:
                import kisiler as _ks
                roles = {}
                for _, kd, _, its in parse_diagrams(script_path):
                    if kd == "bag":
                        for nm, rl in grafik.parse_board(its)[0]:
                            roles[_ks.slug(nm)] = rl
                            _ks.auto(nm)
                # senaryo yazarının araştırmada bulduğu resmî/basın fotoğrafları (polis, bakanlık, Europol, mahkeme)
                for part in (meta.get("FOTOLAR") or "").split(";"):
                    nm, _, rest = part.partition("=")
                    url, _, src = rest.partition("|")
                    if nm.strip() and url.strip().startswith("http"):
                        _ks.from_url(nm.strip(), url.strip(), src.strip())
                # KİŞİLER "Ad Soyad=Ad Soyad" biçiminde: aranacak ad '=' işaretinden önceki kısım (eskiden bütün satır
                # aranıyordu, hiçbir fotoğraf bulunamıyordu)
                for nm in [x.partition("=")[0].strip() for x in re.split(r"[;,]", meta.get("KİŞİLER") or "") if x.strip()]:
                    _ks.auto(nm)
                for kn, (tm, ph, nm, sira) in enumerate(_ks.all_mentions(disp_words, disp_times, t_hook + 1.0, vid_len)[:25]):
                    blk = [b for a, b in spans if a - 1 <= tm <= b + 1]
                    if blk:                        # o an bir şema ekrandaysa, şema biter bitmez göster
                        tm2 = max(blk) + 1.3
                        tm0 = min(a for a, b in spans if a - 1 <= tm <= b + 1) - 5.2   # ya da şemadan hemen önce
                        free = lambda x: x > t_hook + 1 and x < vid_len - 6 and not any(a - 1 <= x <= b + 1 or a - 1 <= x + 4 <= b + 1 for a, b in spans)
                        if free(tm0) and tm - tm0 <= 45:
                            tm = tm0
                        elif free(tm2) and tm2 - tm <= 60:
                            tm = tm2
                        else:
                            log(f"Kişi atlandı (ekran dolu): {nm} @{tm:.0f}s")
                            continue
                    cp = _ks.cutout(ph, os.path.join(GCACHE, "kesik"))
                    gp = os.path.join(workdir, "grafik", f"kisi{kn}.mov")
                    os.makedirs(os.path.dirname(gp), exist_ok=True)
                    if sira == 0:                  # ilk geçiş: tam ekran tanıtım
                        grafik.render_person(ph, cp, nm, roles.get(_ks.slug(nm), ""), 4.0, 1920, 1080, gp)
                        sema_clips.append((gp, vmap(tm - 0.2)))
                        spans.append((tm - 0.2, tm + 3.8))
                    else:                          # sonraki geçişler: görüntünün üstüne çıkartma
                        grafik.render_person_sticker(ph, cp, nm, 4.0, 1920, 1080, gp)
                        sema_clips.append((gp, vmap(tm - 0.2)))
                        spans.append((tm - 0.2, tm + 3.8))
                    log(f"Kişi {'tanıtımı' if sira == 0 else 'çıkartması'}: {nm} @{tm:.0f}s ({'arka plan silindi' if cp else 'kart'})")
            except Exception as e:
                log(f"Kişi tanıtımı atlandı: {e}")
            # konum haritaları: anlatımda bir şehir/ülke adı geçtiği anda harita o yere uçarak yakınlaşır, ülke boyanır,
            # iğne düşer (Furkan, 3 Aralık: "haritalar, oklar, kişiler; millet nasıl yapıyorsa"). Senaryoda işaret gerekmez.
            if os.environ.get("KONUM", "1") != "0":
                try:
                    import harita
                    skip = set()
                    for _, kd, _, its in parse_diagrams(script_path):
                        if kd == "bag":
                            for nm, _ in grafik.parse_board(its)[0]:
                                skip.update(nm.split())
                    for x in re.split(r"[;,=]", meta.get("KİŞİLER") or ""):
                        skip.update(x.split())
                    n_k = 0
                    for tm, yer in harita.mentions(disp_words, disp_times, t_hook + 1.0, vid_len - 8, skip=skip,
                                                   gap=22.0, limit=12):
                        if n_k >= 6:
                            break
                        t0k = tm - 0.4
                        if any(a - 1 <= t0k <= b + 1 or a - 1 <= t0k + 4.6 <= b + 1 for a, b in spans):
                            continue
                        gp = os.path.join(workdir, "grafik", f"konum{n_k}.mov")
                        os.makedirs(os.path.dirname(gp), exist_ok=True)
                        harita.render_pin(yer, 4.6, 1920, 1080, gp)
                        sema_clips.append((gp, vmap(t0k)))
                        spans.append((t0k, t0k + 4.6))
                        n_k += 1
                        log(f"Konum haritası: {yer} @{tm:.0f}s")
                except Exception as e:
                    log(f"Konum haritaları atlandı: {str(e)[:120]}")
            # anlatılan şeyler (yer, kurum, nesne, marka): adı geçtiği anda gerçek fotoğrafı çıkartma olarak (Furkan, 2 Aralık)
            try:
                import kisiler as _ks
                toks = [_ks.slug(w) for w in disp_words]
                tt = [x[0] if isinstance(x, (tuple, list)) else x for x in disp_times]
                n_st, last_t = 0, -99.0
                cands = []
                for key, items in photo_map.items():
                    if key in person_keys or not items:
                        continue
                    photos_ = [it for it in items if not it.get("video")]
                    if not photos_:
                        continue
                    parts = [p for p in _ks.slug(key).split("-") if len(p) >= 4][:2]
                    if not parts:
                        continue
                    hit = next((tt[i] for i in range(len(toks)) if toks[i].startswith(parts[0][:6]) and tt[i] > t_hook + 2), None)
                    if hit is not None:
                        cands.append((hit, key, photos_[-1]))
                for tm, key, it in sorted(cands):
                    if n_st >= 12 or tm - last_t < 14 or tm > vid_len - 8:
                        continue
                    if any(a - 1 <= tm <= b + 1 or a - 1 <= tm + 3.6 <= b + 1 for a, b in spans):
                        continue
                    gp = os.path.join(workdir, "grafik", f"sey{n_st}.mov")
                    os.makedirs(os.path.dirname(gp), exist_ok=True)
                    grafik.render_thing_sticker(it["path"], key, 3.6, 1920, 1080, gp,
                                                side="right" if n_st % 2 == 0 else "left", seed=n_st)
                    CREDITS.setdefault(it["path"], it["credit"])
                    sema_clips.append((gp, vmap(tm - 0.1)))
                    spans.append((tm - 0.1, tm + 3.5))
                    n_st += 1
                    last_t = tm
                    log(f"Çıkartma: {key} @{tm:.0f}s")
            except Exception as e:
                log(f"Çıkartmalar atlandı: {str(e)[:120]}")
            # Görsel destekleyici mini-şemalar (Sadece Enes tarzı): tam ekran şema/harita/çıkartma olmayan
            # sahnelerde görselin üzerine 2 kutulu hareketli mekanizma/bilgi şeması bindirir (görsel boş kalmaz).
            if os.environ.get("GORSEL_SEMA_KATMANI", "0") != "0" and hasattr(grafik, "render_visual_callout"):
                try:
                    diag_paras = {pi for pi, _, _, _ in diag_list}
                    callouts = plan_cache(
                        "katman",
                        _gkey("\n".join(paras), sorted(diag_paras)),
                        lambda: auto_visual_callouts(paras, topic=topic, covered_paras=diag_paras),
                    ) or {}
                    n_co = 0
                    for pi_str, cdata in sorted(callouts.items(), key=lambda x: int(x[0])):
                        pi = int(pi_str)
                        if pi < hook_n or pi >= len(ptimes):
                            continue
                        t0c, t1c = ptimes[pi]
                        dur_c = min(5.4, max(3.4, (t1c - t0c) * 0.65))
                        if t1c - t0c < 3.6 or t0c + dur_c > vid_len - 6:
                            continue
                        start_c = t0c + 0.45
                        if any(a - 0.8 <= start_c <= b + 0.8 or a - 0.8 <= start_c + dur_c <= b + 0.8 for a, b in spans):
                            continue
                        gp = os.path.join(workdir, "grafik", f"katman{n_co}.mov")
                        os.makedirs(os.path.dirname(gp), exist_ok=True)
                        grafik.render_visual_callout(
                            cdata.get("badge", ""),
                            cdata.get("a", ""),
                            cdata.get("b", ""),
                            dur_c,
                            1920,
                            1080,
                            gp,
                            side="left" if n_co % 2 == 0 else "right",
                        )
                        sema_clips.append((gp, vmap(start_c)))
                        spans.append((start_c, start_c + dur_c))
                        n_co += 1
                        log(f"Görsel destek şeması: [{cdata.get('badge', '')}] {cdata.get('a', '')} -> {cdata.get('b', '')} @{start_c:.0f}s")
                except Exception as e:
                    log(f"Görsel destek şemaları atlandı: {str(e)[:120]}")
            gev = [(k, vmap(t), d) for k, t, d in grafik.detect(disp_words, disp_times)
                   if t >= t_hook + 1.0 and not any(a - 2 <= t <= b + 2 for a, b in spans)]
            gclips = sema_clips + grafik.build(gev, 1920, 1080, os.path.join(workdir, "grafik"))
            vw, vh = probe_size(video_full)
            # çok sayıda bindirme tek ffmpeg komutunda bellek taşırıyor (2 Aralık: 28 bindirmede iş öldü):
            # 10'luk gruplar halinde ara dosyaya bindir, son grup aşağıdaki son birleştirmede eklenir
            first_pass = True
            comp_src = video_full
            while len(gclips) > 10:
                chunk, gclips = gclips[:10], gclips[10:]
                ins_, fc_, last_ = [], [], "[0:v]"
                if EN and first_pass:
                    fc_.append("[0:v]eq=saturation=0.82:contrast=1.06:brightness=-0.012,"
                               "colorbalance=bs=0.025:bm=0.012:rh=-0.01,vignette=angle=PI/5[gb]")
                    last_ = "[gb]"
                for i, (gp, gt) in enumerate(chunk, start=1):
                    ins_ += ["-i", gp]
                    fc_.append(f"[{i}:v]scale={vw}:{vh},setpts=PTS-STARTPTS+{gt:.3f}/TB[s{i}];"
                               f"{last_}[s{i}]overlay=0:0:eof_action=pass[g{i}]")
                    last_ = f"[g{i}]"
                mid = os.path.join(workdir, f"bindirme_{len(gclips)}.mp4")
                run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", comp_src] + ins_ +
                    ["-filter_complex", ";".join(fc_), "-map", last_, "-an", "-c:v", "libx264", "-preset", "veryfast",
                     "-crf", "14", "-pix_fmt", "yuv420p", mid])
                comp_src = mid                      # Short'lar temiz video_full'dan kesilmeye devam eder
                first_pass = False
            graded = not first_pass
            for i, (gp, gt) in enumerate(gclips, start=2):
                g_ins += ["-i", gp]
                g_fc.append(f"[{i}:v]scale={vw}:{vh},setpts=PTS-STARTPTS+{gt:.3f}/TB[s{i}];"
                            f"{g_last}[s{i}]overlay=0:0:eof_action=pass[g{i}]")
                g_last = f"[g{i}]"
            log(f"Hareketli grafik: {len(gclips)} (" + ", ".join(f"{k}@{t:.0f}s" for k, t, _ in gev) + ")")
        except Exception as e:
            log(f"Hareketli grafik atlandı: {e}")
            g_ins, g_fc, g_last = [], [], "[0:v]"
    tail_v = max(0.0, duration(cat) - vid_len)            # sondaki sessizliğe iniş: son kare durur, yavaşça kararır
    endf = f",tpad=stop_mode=clone:stop_duration={tail_v + 0.1:.2f},fade=t=out:st={vid_len + 0.3:.2f}:d={max(0.5, tail_v - 0.4):.2f}" if tail_v > 0.5 else ""
    fc = ";".join(g_fc + [f"{g_last}ass='{ass_esc}'{endf}[vout]"])
    if EN:
        fdir = os.path.join(HERE, "fonts").replace("\\", "/").replace(":", "\\:")
        fc = fc.replace(f"ass='{ass_esc}'", f"ass='{ass_esc}':fontsdir='{fdir}'")
        # NOXA tonu: hafif soğutulmuş, doygunluğu kısılmış, siyahları derin, kenarları kararan (ara geçişte
        # uygulandıysa tekrar uygulanmaz)
        if not locals().get("graded"):
            fc = ("[0:v]eq=saturation=0.82:contrast=1.06:brightness=-0.012,colorbalance=bs=0.025:bm=0.012:rh=-0.01,"
                  "vignette=angle=PI/5[gb];" + fc.replace("[0:v]", "[gb]"))
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", locals().get("comp_src") or video_full, "-i", cat] + g_ins + [
         "-filter_complex", fc, "-map", "[vout]", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-maxrate", "16M", "-bufsize", "32M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", final])
    try:                                                   # kapanış: siyahtan yavaşça beliren MOB&COG
        final = add_outro(final, workdir)
    except Exception as e:
        log(f"Kapanış yazısı eklenemedi: {str(e)[:120]}")
    log(f"Video hazır: {duration(final) / 60:.1f} dk")
    qa_res = qa_check(final, sub_words, sub_times, t_hook, transcribe_fn)
    log("Kalite kontrol: " + json.dumps(qa_res, ensure_ascii=False))

    # kapak
    frame = os.path.join(workdir, "frame.png")
    if first_clip and first_clip.endswith(".png"):
        shutil.copy(first_clip, frame)
    elif first_clip:
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", "1", "-i", first_clip, "-vframes", "1", frame])
    cover_text = meta.get("KAPAK") or meta["BAŞLIK"].split(":")[0]
    tpath = frame if os.path.exists(frame) else None
    try:                    # konuya özel, gerçekçi, çarpıcı kapak görseli (yazı alanı solda boş)
        tq = plan_cache("kapak", _gkey("\n".join(paras)), lambda: thumb_prompt(meta, paras, scenes))
        tc = os.path.join(GCACHE, _gkey(tq, THUMB_STYLE) + ".img")
        tp = os.path.join(workdir, "thumb_ai.jpg")
        if os.path.exists(tc):
            shutil.copy(tc, tp)
        elif not KREDISIZ:
            tp = _gemini_image(tq, "landscape", tp, style=THUMB_STYLE) or _bfl_image(tq, "landscape", tp, style=THUMB_STYLE, size=(1920, 1088), model=BFL_MODEL)
            if tp:
                shutil.copy(tp, tc)
        if tp:
            tpath = tp
    except Exception as e:
        log(f"   [kapak görseli üretilemedi] {str(e)[:100]}")
    if kapak_adaylari:
        # Furkan Telegram'da caption'a "kapak" yazarak gönderdiği görsel(ler) her şeyin önüne geçer
        # (AI görseli ve ilk sahne karesi yerine).
        aday = kapak_adaylari[0]
        try:
            if aday.get("video"):
                kframe = os.path.join(workdir, "kapak_secilen.png")
                run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", "1", "-i", aday["path"],
                     "-vframes", "1", kframe])
                tpath = kframe
            else:
                tpath = aday["path"]
            log(f"Kapak: Furkan'ın işaretlediği görsel kullanılıyor ({os.path.basename(aday['path'])})")
        except Exception as e:
            log(f"   [işaretli kapak görseli kullanılamadı, AI/kare ile devam] {str(e)[:100]}")
    try:
        import kisiler as _ks
        kapak_kisi = [p for p, _ in _ks.people_in("\n".join(paras), 3)]
    except Exception:
        kapak_kisi = []
    thumb = make_thumbnail(tpath, cover_text, os.path.join(outdir, "kapak.jpg"), people=kapak_kisi)
    # A/B testi için 2 farklı kapak daha (Furkan, 2 Aralık): B = videonun içinden gerçek bir kare + farklı yazı,
    # C = kişisiz, yalnız güçlü yazı. Başlıklar META'daki BAŞLIK B / BAŞLIK C'den.
    ab_thumbs = [thumb]
    try:
        real = [p for p in CREDITS if os.path.exists(p) and p.lower().endswith((".jpg", ".jpeg", ".png"))]
        fb = os.path.join(workdir, "ab_b.png")
        if real:
            shutil.copy(real[len(real) // 3], fb)
        else:
            run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{duration(final) * 0.4:.1f}", "-i", final,
                 "-vframes", "1", fb])
        tb = meta.get("KAPAK B") or (meta["BAŞLIK"].split(":")[-1].strip() if ":" in meta["BAŞLIK"] else cover_text)
        tc_ = meta.get("KAPAK C") or cover_text
        ab_thumbs.append(make_thumbnail_alt("serit", fb, tb, os.path.join(outdir, "kapak_b.jpg"), people=kapak_kisi[:1]))
        ab_thumbs.append(make_thumbnail_alt("cerceve", fb if not kapak_kisi else tpath, tc_, os.path.join(outdir, "kapak_c.jpg"),
                                            people=kapak_kisi[1:2] or kapak_kisi[:1]))
    except Exception as e:
        log(f"A/B kapakları üretilemedi: {str(e)[:100]}")

    # shorts
    shorts = []
    for n, (a, b) in enumerate(pick_shorts(paras, ptimes, hook_n, shorts_count), 1):
        t0, t1 = ptimes[a][0], ptimes[b][1]
        sdir = os.path.join(workdir, f"s{n}")
        os.makedirs(sdir, exist_ok=True)
        swav = os.path.join(sdir, "a.wav")
        sdry = os.path.join(sdir, "a_dry.wav")

        def _vt(t):
            return t if t < t_hook else t + IDENT_SECONDS
        spans = [(t0, min(t1, t_hook)), (max(t0, t_hook), t1)] if t0 < t_hook < t1 else [(t0, t1)]
        # Ses, görüntünün kesildiği ana videonun konuşma izinden (audio_dry: kanca + giriş + ana bölüm) AYNI saniyelerden
        # kesilir; böylece görüntüyle aynı zaman çizelgesindedir ve boş kalamaz.
        dry_full = os.path.join(workdir, "audio_dry.wav")
        aparts = []
        for q, (x0, x1) in enumerate(spans):
            if x1 - x0 < 0.05:
                continue
            ap = os.path.join(sdir, f"a{q}.wav")
            run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{_vt(x0):.3f}", "-t", f"{x1 - x0:.3f}",
                 "-i", dry_full, "-ar", "44100", "-ac", "1", ap])
            aparts.append(ap)
        alf = os.path.join(sdir, "al.txt")
        with open(alf, "w") as f:
            f.write("".join(f"file '{p}'\n" for p in aparts))
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", alf,
             "-af", "afade=t=in:d=0.05,afade=t=out:st=%.2f:d=0.4" % max(0, t1 - t0 - 0.4), "-ar", "44100", "-ac", "1", sdry])
        log(f"   short{n} aralık {t0:.1f}-{t1:.1f} sn, konuşma izi {mean_db(sdry):.1f} dB")
        try:
            if bed:
                sl = os.path.join(sdir, "bed.wav")
                run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{_vt(t0):.2f}", "-t", f"{t1 - t0 + 1:.2f}", "-i", bed,
                     "-af", "afade=t=in:d=1.5", sl])
                mix_ambient(sdry, sl, swav, level=music_level)
            else:
                mix_ambient(sdry, make_ambient(t1 - t0, os.path.join(sdir, "amb.wav"), n), swav)
        except Exception as e:
            log(f"   [short fon sesi eklenemedi] {str(e)[:120]}")
            shutil.copy(sdry, swav)
        # Sadece Enes Shorts şablonu: koyu #0C0E14 zemin (1080x1920), ortada kesilmemiş tam 16:9 sahne (1080x608),
        # üstte kalın beyaz/kırmızı kanca başlığı; hiçbir kişi veya şema kenardan kırpılmaz.
        hook_lbl = (meta.get("KAPAK") or meta.get("BAŞLIK", "")).split(":")[0].strip().upper()[:26]
        hook_esc = hook_lbl.replace("'", "\\'").replace(":", "\\:")
        short_vf = (
            f"scale=1080:608:flags=lanczos,pad=1080:1920:0:656:color=#0C0E14,"
            f"drawtext=fontfile='{FONT_HEAD}':text='{hook_esc}':fontcolor=white:fontsize=66:"
            f"x=(w-text_w)/2:y=340:shadowcolor=black@0.8:shadowx=3:shadowy=3,"
            f"setsar=1,fps=30"
        )
        parts = []
        for q, (x0, x1) in enumerate(spans):
            if x1 - x0 < 0.05:
                continue
            p = os.path.join(sdir, f"k{q}.mp4")
            run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{_vt(x0):.3f}", "-to", f"{_vt(x1 - 0.001) + 0.001:.3f}",
                 "-i", video_full, "-an", "-vf", short_vf,
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", p])
            parts.append(p)
        lf = os.path.join(sdir, "l.txt")
        with open(lf, "w") as f:
            f.write("".join(f"file '{p}'\n" for p in parts))
        sv = os.path.join(sdir, "v.mp4")
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lf, "-c", "copy", sv])
        sass = build_subtitles(disp_words, disp_times, os.path.join(sdir, "s.ass"), t_from=t0, t_to=t1,
                               vertical=True, offset=t0,
                               cta=(("Full story\\Nin the long video on my profile" if EN else "Hikâyenin tamamı\\Nprofildeki uzun videoda"), max(0.0, t1 - t0 - 5.5), t1 - t0 - 0.2))
        out = os.path.join(outdir, f"short{n}.mp4")
        sa = sass.replace("\\", "/").replace(":", "\\:")
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", sv, "-i", swav,
             "-vf", (f"ass='{sa}'" + (":fontsdir='" + os.path.join(HERE, "fonts").replace(":", "\\:") + "'" if EN else "")), "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
             "-maxrate", "5M", "-bufsize", "10M", "-pix_fmt", "yuv420p", "-af", SHORT_AF, "-ac", "2", "-ar", "48000",
             "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out])
        src_p = paras_raw[a] if a < len(paras_raw) else paras[a]
        first = " ".join(src_p.split()[:9])
        db = mean_db(out)
        voiced = db >= -40 and short_has_voice(out, transcribe_fn)
        if not voiced:   # ses ya da konuşma yoksa: yalnızca konuşmayla yeniden birleştir
            log(f"   [short{n} sessiz ({db:.0f} dB), konuşma sesiyle onarılıyor]")
            run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", sv, "-i", sdry, "-vf", (f"ass='{sa}'" + (":fontsdir='" + os.path.join(HERE, "fonts").replace(":", "\\:") + "'" if EN else "")), "-map", "0:v", "-map", "1:a",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-af", SHORT_AF, "-ac", "2", "-ar", "48000",
                 "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out])
            db = mean_db(out)
            voiced = db >= -40 and short_has_voice(out, transcribe_fn)
        if not voiced:
            log(f"   [short{n} hâlâ konuşmasız: YÜKLENMEYECEK]")
            continue
        shorts.append({"file": out, "from": round(t0, 1), "to": round(t1, 1), "hint": first, "db": round(db, 1)})
        log(f"   short{n}: {t1 - t0:.0f} sn, ses {db:.1f} dB, süre farkı {abs(duration(out) - (t1 - t0)):.2f} sn")
    info = {"credits": music_credits + sorted(set(CREDITS.values())), "video": final, "thumbnail": thumb, "shorts": shorts, "meta": meta,
            "ab_thumbs": ab_thumbs if "ab_thumbs" in dir() else [thumb],
            "minutes": round(duration(final) / 60, 1), "kontrol": "\n".join(kontrol), "qa": qa_res}
    json.dump(info, open(os.path.join(outdir, "info.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return info


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("kullanım: video_pipeline.py senaryo.md çıktı_klasörü ses1 [ses2 ...] [--ident dosya]")
        sys.exit(1)
    args = sys.argv[1:]
    ident = None
    if "--ident" in args:
        i = args.index("--ident")
        ident = args[i + 1]
        del args[i:i + 2]
    render_all(args[0], args[2:], ident, args[1], os.path.join(args[1], "work"))
