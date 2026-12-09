"""noponoxen/klip_uret.py
noponoxen/kampanyalar.json içindeki aktif kampanyaların kaynak YouTube kanallarından
yeni videoları tarar, ücretsiz NVIDIA Nemotron ile en iyi 25-55 sn'lik kesiti seçer,
9:16 dikey + Montserrat-ExtraBold altyazılı klip keser ve noponoxen/kuyruk.json'a ekler.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import nvidia_llm
import kanal
kanal.LANG = "en"

KUYRUK_DIR = os.path.join(HERE, "kuyruk")
FONTS_DIR = os.path.join(ROOT, "fonts")
KAMP_PATH = os.path.join(HERE, "kampanyalar.json")
KUYRUK_PATH = os.path.join(HERE, "kuyruk.json")
GECMIS_PATH = os.path.join(HERE, "gecmis.json")


def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def run(cmd, check=True):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"Komut hatası ({' '.join(cmd[:4])}): {p.stderr[-400:]}")
    return p


def list_channel_videos(source_url, limit=8):
    cmd = [
        "yt-dlp",
        "--dump-single-json",
        "--flat-playlist",
        "--playlist-end",
        str(limit),
        "--no-warnings",
        source_url,
    ]
    p = run(cmd, check=False)
    if p.returncode != 0 or not p.stdout.strip():
        return []
    data = json.loads(p.stdout)
    entries = data.get("entries") or ([data] if data.get("id") else [])
    out = []
    for e in entries:
        vid = e.get("id")
        if not vid:
            continue
        dur = e.get("duration") or 0
        if dur and (dur < 120 or dur > 7200):
            continue
        out.append({
            "id": vid,
            "url": e.get("url") if str(e.get("url", "")).startswith("http") else f"https://www.youtube.com/watch?v={vid}",
            "title": e.get("title") or vid,
            "duration": dur,
        })
    return out


def ts_to_sec(s):
    parts = s.replace(",", ".").split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    return float(parts[0])


def parse_vtt(path):
    text = open(path, encoding="utf-8", errors="ignore").read()
    text = re.sub(r"<\d{2}:\d{2}:\d{2}\.\d{3}><c>|</c>|<[^>]+>", "", text)
    blocks = re.split(r"\n\s*\n", text)
    cues = []
    last_txt = ""
    for b in blocks:
        m = re.search(r"(\d{1,2}:\d{2}:\d{2}[.,]\d{3}|\d{1,2}:\d{2}[.,]\d{3})\s*-->\s*(\d{1,2}:\d{2}:\d{2}[.,]\d{3}|\d{1,2}:\d{2}[.,]\d{3})", b)
        if not m:
            continue
        s, e = ts_to_sec(m.group(1)), ts_to_sec(m.group(2))
        lines = [ln.strip() for ln in b.splitlines() if "-->" not in ln and not ln.strip().isdigit()]
        txt = " ".join(ln for ln in lines if ln and not ln.startswith(("WEBVTT", "Kind:", "Language:")))
        txt = re.sub(r"\s+", " ", txt).strip()
        if not txt or txt == last_txt:
            continue
        if cues and txt.startswith(last_txt) and (e - cues[-1][0]) < 8:
            cues[-1] = (cues[-1][0], e, txt)
        else:
            cues.append((s, e, txt))
        last_txt = txt
    return cues


def fetch_subtitles(video_url, workdir):
    for f in os.listdir(workdir):
        if f.endswith(".vtt"):
            os.remove(os.path.join(workdir, f))
    cmd = [
        "yt-dlp",
        "--write-auto-sub",
        "--write-sub",
        "--sub-lang",
        "en,en-US",
        "--sub-format",
        "vtt",
        "--skip-download",
        "--no-warnings",
        "-o",
        os.path.join(workdir, "sub.%(ext)s"),
        video_url,
    ]
    run(cmd, check=False)
    for f in os.listdir(workdir):
        if f.endswith(".vtt"):
            return parse_vtt(os.path.join(workdir, f))
    # Hazır altyazı yok (TikTok hiç vermez, yeni YouTube videosunda auto-caption
    # henüz oluşmamış olabilir): ücretsiz faster-whisper ile kendimiz çıkaralım.
    return whisper_subtitles(video_url, workdir)


def whisper_subtitles(video_url, workdir, max_seconds=600):
    """Sesi indirip (ilk ~25 dk ile sınırlı) faster-whisper ile yazıya döker,
    parse_vtt ile aynı (start, end, text) cue formatında döner."""
    wav = os.path.join(workdir, "ses.wav")
    for f in (wav,):
        if os.path.exists(f):
            os.remove(f)
    cmd = [
        "yt-dlp",
        "-x", "--audio-format", "wav",
        "--download-sections", f"*0-{max_seconds}",
        "--no-warnings",
        "-o", os.path.join(workdir, "ses.%(ext)s"),
        video_url,
    ]
    run(cmd, check=False)
    if not os.path.exists(wav):
        return []
    try:
        import video_pipeline as vp
        words = vp.transcribe(wav)
    except Exception as e:
        print(f"whisper hata: {e}")
        return []
    finally:
        try:
            os.remove(wav)
        except OSError:
            pass

    cues = []
    cur, cur_start, son_bitis = [], None, 0.0
    for w, s, e in words:
        if cur_start is None:
            cur_start = s
        cur.append(w)
        son_bitis = e
        if e - cur_start >= 6 or w.strip().endswith((".", "!", "?")):
            cues.append((cur_start, e, " ".join(cur).strip()))
            cur, cur_start = [], None
    if cur:
        cues.append((cur_start, son_bitis, " ".join(cur).strip()))
    return cues


def pick_clip_with_llm(kamp, video_title, cues):
    lines = []
    for s, e, t in cues:
        lines.append(f"[{s:.1f}-{e:.1f}] {t}")
        if sum(len(x) for x in lines) > 9000:
            break
    transcript = "\n".join(lines)
    zorunlu = ", ".join(kamp.get("zorunlu") or []) or "none"
    system = (
        "You are a viral short-form video editor (YouTube Shorts & Instagram Reels). "
        "Pick the single strongest 28-52 second hook-heavy clip from the transcript. "
        "Return ONLY valid JSON with keys: start (number), end (number), baslik (string <= 70 chars), "
        "aciklama (string 2-3 punchy lines in English), etiketler (array of 6-10 lowercase strings without #)."
    )
    user = (
        f"Campaign: {kamp.get('ad', '')}\n"
        f"Mandatory text/hashtags that MUST appear in aciklama: {zorunlu}\n"
        f"Campaign notes: {kamp.get('notlar', '')}\n"
        f"Source video title: {video_title}\n\n"
        f"Transcript:\n{transcript}"
    )
    raw = nvidia_llm.generate(user=user, system=system, max_tokens=1500, temperature=0.5)
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        raise RuntimeError(f"LLM JSON üretmedi: {raw[:200]}")
    data = json.loads(m.group(0))
    start = max(0.0, float(data["start"]))
    end = float(data["end"])
    if end - start < 20:
        end = start + 35
    if end - start > 56:
        end = start + 52
    return {
        "start": start,
        "end": end,
        "baslik": str(data.get("baslik") or video_title)[:75].strip(),
        "aciklama": str(data.get("aciklama") or "").strip(),
        "etiketler": [str(x).lstrip("#").strip() for x in (data.get("etiketler") or ["shorts", "clips"])][:12],
    }


def ass_time(sec):
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def write_ass(cues, start, end, ass_path):
    header = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,Montserrat ExtraBold,64,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,6,2,2,70,70,340,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events = []
    for s, e, txt in cues:
        if e <= start or s >= end:
            continue
        cs = max(0.0, s - start)
        ce = min(end - start, e - start)
        if ce - cs < 0.25:
            continue
        words = txt.upper().split()
        # 4'erli kısa vurucu satırlara böl
        chunks = [" ".join(words[i:i + 4]) for i in range(0, len(words), 4)] or [txt.upper()]
        step = (ce - cs) / len(chunks)
        for idx, ch in enumerate(chunks):
            events.append(f"Dialogue: 0,{ass_time(cs + idx * step)},{ass_time(cs + (idx + 1) * step)},Default,,0,0,0,,{ch}")
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events) + "\n")


def download_and_render(video_url, start, end, cues, out_mp4, stil, workdir):
    raw_mp4 = os.path.join(workdir, "raw.mp4")
    if os.path.exists(raw_mp4):
        os.remove(raw_mp4)
    dur = end - start

    # Sadece kesit aralığını indir (hızlı), olmazsa tam videodan kes
    sec_arg = f"*{int(max(0, start - 2))}-{int(end + 2)}"
    p = run(
        [
            "yt-dlp",
            "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "--merge-output-format", "mp4",
            "--download-sections", sec_arg,
            "--force-keyframes-at-cuts",
            "--no-warnings",
            "-o", raw_mp4,
            video_url,
        ],
        check=False,
    )
    ss_offset = 2.0 if start >= 2 else start
    if p.returncode != 0 or not os.path.exists(raw_mp4):
        run([
            "yt-dlp",
            "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "--merge-output-format", "mp4",
            "--no-warnings",
            "-o", raw_mp4,
            video_url,
        ])
        ss_offset = start

    ass_path = os.path.join(workdir, "subs.ass")
    write_ass(cues, start, end, ass_path)

    if stil == "blur":
        vf = (
            f"split[bg][fg];"
            f"[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:5[b];"
            f"[fg]scale=1080:-2[f];"
            f"[b][f]overlay=(W-w)/2:(H-h)/2,"
            f"subtitles={ass_path}:fontsdir={FONTS_DIR}"
        )
        filter_flag = "-filter_complex"
    else:
        vf = f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,subtitles={ass_path}:fontsdir={FONTS_DIR}"
        filter_flag = "-vf"

    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    run([
        "ffmpeg", "-y",
        "-ss", f"{ss_offset:.2f}",
        "-i", raw_mp4,
        "-t", f"{dur:.2f}",
        filter_flag, vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
        "-movflags", "+faststart",
        out_mp4,
    ])


def main():
    kampanyalar = load_json(KAMP_PATH, {})
    if not kampanyalar:
        print("noponoxen/kampanyalar.json boş veya yok, çıkılıyor.")
        return

    gecmis = set(load_json(GECMIS_PATH, []))
    kuyruk = load_json(KUYRUK_PATH, [])
    workdir = "/tmp/noponoxen_work"
    os.makedirs(workdir, exist_ok=True)
    os.makedirs(KUYRUK_DIR, exist_ok=True)

    yeni_adet = 0
    credit_dead = False
    for cid, kamp in kampanyalar.items():
        if credit_dead:
            break
        if not kamp.get("aktif", True):
            continue
        kaynaklar = kamp.get("kaynaklar") or []
        max_klip = int(kamp.get("max_klip", 1))
        uretilen = 0

        for src in kaynaklar:
            if uretilen >= max_klip or credit_dead:
                break
            videos = list_channel_videos(src, limit=8)
            for v in videos:
                if uretilen >= max_klip or credit_dead:
                    break
                if v["id"] in gecmis:
                    continue
                try:
                    cues = fetch_subtitles(v["url"], workdir)
                    if len(cues) < 8:
                        print(f"[{cid}] altyazı yok, atlanıyor: {v['id']}")
                        continue
                    secim = pick_clip_with_llm(kamp, v["title"], cues)
                    slug = re.sub(r"[^a-z0-9]+", "-", f"{cid}-{v['id']}".lower()).strip("-")
                    rel_mp4 = f"noponoxen/kuyruk/{slug}.mp4"
                    out_mp4 = os.path.join(ROOT, rel_mp4)
                    download_and_render(
                        v["url"], secim["start"], secim["end"], cues, out_mp4, kamp.get("stil", "crop"), workdir
                    )

                    aciklama = secim["aciklama"]
                    for z in kamp.get("zorunlu") or []:
                        if z.lower() not in (secim["baslik"] + "\n" + aciklama).lower():
                            aciklama = (aciklama + " " + z).strip()

                    kuyruk.append({
                        "dosya": rel_mp4,
                        "kampanya_id": cid,
                        "kampanya": kamp.get("ad", cid),
                        "kampanya_url": kamp.get("url", ""),
                        "platformlar": kamp.get("platformlar") or ["youtube", "instagram"],
                        "baslik": secim["baslik"],
                        "aciklama": aciklama,
                        "etiketler": secim["etiketler"],
                        "zorunlu": kamp.get("zorunlu") or [],
                    })
                    gecmis.add(v["id"])
                    uretilen += 1
                    yeni_adet += 1
                    print(f"[{cid}] klip üretildi: {rel_mp4}")
                except nvidia_llm.NvidiaCreditExhausted as e:
                    print(f"[{cid}] NVIDIA kredisi/limiti tükendi, bu çalıştırma durduruluyor: {e}")
                    nvidia_llm.fallback_alert(f"noponoxen/klip_uret.py ({cid}/{v['id']}): {e}", ROOT)
                    credit_dead = True
                    break
                except Exception as e:
                    print(f"[{cid}] {v['id']} hata: {e}")

    shutil.rmtree(workdir, ignore_errors=True)
    save_json(GECMIS_PATH, sorted(gecmis))
    save_json(KUYRUK_PATH, kuyruk)
    print(f"Toplam {yeni_adet} yeni klip kuyruğa eklendi.")


if __name__ == "__main__":
    main()
