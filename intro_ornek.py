"""Kanal girişi (intro) için 3 örnek üretir ve Telegram'a yollar. Onaylanan örnek assets/intro.mp4 olur ve
her videoda aynen kullanılır (her videoda yeniden görsel kredisi harcanmaz).

Her örnek: 2 sinematik (gerçekçi, film karesi gibi) FLUX.2 görseli, yavaş kamera itişi, ışık titremesi, film greni,
iki plan arası yumuşak geçiş, sonra harf aralıklı "SON TANIK" ve alt yazı. Ses: mevcut giriş sesi (assets/ident.wav)."""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import video_pipeline as vp

OUT = os.path.join(HERE, "brand", "intro")
WORK = os.path.join(HERE, "intro_work")
os.makedirs(OUT, exist_ok=True)
os.makedirs(WORK, exist_ok=True)
D = vp.IDENT_SECONDS
W, H = 3840, 2160
FONT_T = os.path.join(HERE, "fonts", "Cinzel.ttf")
FONT_S = os.path.join(HERE, "fonts", "CormorantGaramond-Italic.ttf")
PHOTO = ("cinematic film still, photorealistic, shot on 35mm anamorphic lens, low-key lighting, deep black shadows, "
         "warm amber practical light against cold blue darkness, volumetric light rays, dust particles in the air, "
         "fine film grain, shallow depth of field, no people facing camera, no text, no letters, no logos, no watermark")

KONSEPT = {
    "A": ("Tanık kürsüsü",
          "Karanlık boş mahkeme salonu, tek bir ışık boş tanık sandalyesine düşüyor; sonra masadaki tokmağa yakın plan.",
          ["a vast dark empty old courtroom at night, a single spotlight beam from a high window falls on an empty wooden "
           "witness chair in the center, dust floating in the beam, wide symmetrical shot",
           "extreme close-up of an old wooden judge gavel resting on a dark wooden desk, a thin warm beam of light slowly "
           "crossing it, everything else in darkness, centered"]),
    "B": ("Mühürlü dosya",
          "Loş delil odası, raflarda mühürlü kutular; sonra masa lambasının altında kırmızı mumla mühürlü dosya.",
          ["a dim police evidence storage room, long metal shelves with sealed cardboard evidence boxes fading into darkness, "
           "a single bare bulb hanging in the center, cold blue light, centered one-point perspective",
           "close-up of a closed blank manila case folder sealed with a red wax seal on an old wooden desk under a green "
           "banker's desk lamp, smoke curling in the light, centered, the folder has no writing"]),
    "C": ("Gece ve göz",
          "Yağmurlu gece sokağında kapı aralığında bir silüet; sonra sokak lambasını yansıtan bir göze aşırı yakın plan.",
          ["a rain-soaked narrow cobblestone alley at night, a lone silhouetted figure standing in a backlit doorway far "
           "away in the center, wet reflections, fog, street lamp glow",
           "extreme macro close-up of a single human eye in darkness, the iris reflecting a warm street lamp, rain drops "
           "on eyelashes, centered, dramatic"]),
}


def bfl(prompt, dest):
    key = os.environ["BFL_API_KEY"].strip()
    hdr = {"x-key": key, "accept": "application/json", "Content-Type": "application/json", "User-Agent": vp.UA}
    body = {"prompt": prompt + ", " + PHOTO, "width": 1920, "height": 1088, "output_format": "jpeg"}
    for attempt in range(3):
        try:
            req = urllib.request.Request(f"https://api.bfl.ai/v1/{vp.BFL_MODEL}", data=json.dumps(body).encode(),
                                         method="POST", headers=hdr)
            job = json.load(urllib.request.urlopen(req, timeout=60))
            poll = job.get("polling_url") or f"https://api.bfl.ai/v1/get_result?id={job['id']}"
            t0 = time.time()
            while time.time() - t0 < 200:
                time.sleep(2)
                res = json.load(urllib.request.urlopen(urllib.request.Request(poll, headers=hdr), timeout=60))
                if res.get("status") == "Ready":
                    data = urllib.request.urlopen(urllib.request.Request(res["result"]["sample"], headers={"User-Agent": vp.UA}),
                                                  timeout=120).read()
                    open(dest, "wb").write(data)
                    return dest
                if res.get("status") in ("Error", "Failed", "Content Moderated", "Request Moderated"):
                    print("reddedildi:", res.get("status"))
                    break
        except Exception as e:
            print("bfl hata:", str(e)[:200])
            time.sleep(5)
    return None


def esc(t):
    return t.replace("\\", "\\\\").replace("'", "’").replace(":", "\\:")


def render(tag, imgs, wav, out):
    """Plan 1 (0-3.4 sn) yavaş itiş + ışık titremesi, 0.6 sn geçiş, plan 2 (2.8-6 sn) ters yönde hareket + başlık."""
    n1, n2 = round(3.4 * 30), round((D - 2.8) * 30)
    segs = []
    for i, (img, n, z0, z1) in enumerate(((imgs[0], n1, 1.0, 1.10), (imgs[1], n2, 1.12, 1.02))):
        seg = os.path.join(WORK, f"{tag}_{i}.mp4")
        zexp = f"{z0}+({z1 - z0})*on/{n}"
        flick = "eq=brightness='-0.03+0.03*sin(t*9)*sin(t*2.3)':contrast=1.08:saturation=0.9," if i == 0 else "eq=contrast=1.08:saturation=0.9,"
        vf = (f"scale=4224:-2:flags=lanczos,zoompan=z='{zexp}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n + 2}:s={W}x{H}:fps=30,"
              f"{flick}noise=alls=6:allf=t,vignette=PI/4,format=yuv420p")
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-loop", "1", "-framerate", "30", "-i", img,
                        "-frames:v", str(n), "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", seg], check=True)
        segs.append(seg)
    t_in = 3.3
    title = esc("S O N   T A N I K")
    sub = esc("Karar verilmeden önce son sözü tanık söyler")
    fc = (f"[0:v][1:v]xfade=transition=fade:duration=0.6:offset=2.8[x];"
          f"[x]drawbox=x=0:y=0:w=iw:h=ih:color=black@0.35:t=fill:enable='gte(t,{t_in - 0.3})',"
          f"drawtext=fontfile={FONT_T}:text='{title}':fontsize=250:fontcolor=0xF0E8DA:x=(w-text_w)/2:y=h*0.40:"
          f"borderw=10:bordercolor=0xC9A24B@0.25:shadowcolor=black@0.9:shadowx=6:shadowy=6:"
          f"alpha='if(lt(t,{t_in}),0,min(1,(t-{t_in})/0.7))',"
          f"drawbox=x=(iw-900)/2:y=ih*0.40+330:w=900:h=5:color=0xC9A24B@0.9:t=fill:enable='gte(t,{t_in + 0.5})',"
          f"drawtext=fontfile={FONT_S}:text='{sub}':fontsize=96:fontcolor=0xE8DCC8:x=(w-text_w)/2:y=h*0.40+390:"
          f"shadowcolor=black@0.9:shadowx=4:shadowy=4:alpha='if(lt(t,{t_in + 0.7}),0,min(1,(t-{t_in + 0.7})/0.6))',"
          f"fade=t=in:st=0:d=0.4,fade=t=out:st={D - 0.35}:d=0.35,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", segs[0], "-i", segs[1], "-i", wav,
                    "-filter_complex", fc, "-map", "[v]", "-map", "2:a", "-t", f"{D}", "-c:v", "libx264", "-preset", "medium",
                    "-crf", "21", "-maxrate", "20M", "-bufsize", "40M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], check=True)
    return out


KAPAK = {
    "K1": ("Dosya duvarı", "a dark detective investigation wall seen in a wide panoramic shot, blurred old photographs and red strings "
           "connecting pins fading into darkness on the left and right edges, the center is a clean dark empty area lit by a soft "
           "warm lamp glow, cinematic"),
    "K2": ("Gece şehri ve ışık", "a wide panoramic night view of an old Istanbul-like city skyline in fog seen from a dark rooftop, "
           "a single beam of light cutting through the fog from the left, the center of the frame is calm dark sky, cinematic"),
}


def kapak(tag, prompt, dest_img, out):
    """YouTube kanal kapağı 2560x1440. Yazılar her cihazda görünen orta güvenli alanda (1546x423)."""
    if not os.path.exists(dest_img):
        key = os.environ["BFL_API_KEY"].strip()
        hdr = {"x-key": key, "accept": "application/json", "Content-Type": "application/json", "User-Agent": vp.UA}
        body = {"prompt": prompt + ", " + PHOTO, "width": 2560, "height": 1440, "output_format": "jpeg"}
        try:
            job = json.load(urllib.request.urlopen(urllib.request.Request(f"https://api.bfl.ai/v1/{vp.BFL_MODEL}",
                            data=json.dumps(body).encode(), method="POST", headers=hdr), timeout=60))
            poll = job.get("polling_url")
            for _ in range(100):
                time.sleep(2)
                res = json.load(urllib.request.urlopen(urllib.request.Request(poll, headers=hdr), timeout=60))
                if res.get("status") == "Ready":
                    open(dest_img, "wb").write(urllib.request.urlopen(res["result"]["sample"], timeout=120).read())
                    break
                if res.get("status") not in ("Pending", "Processing", "Queued", None):
                    break
        except Exception as e:
            print("kapak hata:", str(e)[:200])
    if not os.path.exists(dest_img):
        return None
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    im = Image.open(dest_img).convert("RGB").resize((2560, 1440), Image.LANCZOS)
    dark = Image.new("RGB", im.size, (0, 0, 0))
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([420, 470, 2140, 970], 80, fill=120)
    im = Image.composite(dark, im, mask.filter(ImageFilter.GaussianBlur(90)))
    d = ImageDraw.Draw(im)
    ft = ImageFont.truetype(FONT_T, 190)
    fs = ImageFont.truetype(FONT_S, 64)
    title = "S O N   T A N I K"
    glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).text((1280, 650), title, font=ft, fill=(201, 162, 75, 160), anchor="mm")
    im.paste(glow.filter(ImageFilter.GaussianBlur(18)), (0, 0), glow.filter(ImageFilter.GaussianBlur(18)))
    d.text((1280, 650), title, font=ft, fill=(240, 232, 218), anchor="mm")
    d.rectangle([1280 - 360, 775, 1280 + 360, 779], fill=(201, 162, 75))
    d.text((1280, 840), "Bilinmeyen suç hikayeleri · Haftada 3 yeni dosya", font=fs, fill=(232, 220, 200), anchor="mm")
    im.save(out, quality=94)
    return out


def main():
    import telegram_intake as ti
    cid = open(os.path.join(HERE, ".chat", "id")).read().strip()
    os.environ["ESKI_INTRO"] = "1"
    # giriş sesi: mevcut ses + vuruş (eski girişin sesi aynen)
    _, wav = vp.make_ident(os.path.join(HERE, "assets", "ident.wav"), os.path.join(WORK, "eski.mp4"),
                           os.path.join(WORK, "ses.wav"), WORK)
    sec = os.environ.get("SECIM", "ABC").upper()
    sent = []
    for tag, (name, desc, prompts) in KONSEPT.items():
        if tag not in sec:
            continue
        imgs = []
        for i, p in enumerate(prompts):
            dest = os.path.join(OUT, f"{tag}_{i}.jpg")
            if not os.path.exists(dest):
                bfl(p, dest)
            if os.path.exists(dest):
                imgs.append(dest)
        if len(imgs) < 2:
            ti.say(cid, f"Intro örneği {tag} yapılamadı (görsel üretilemedi).")
            continue
        out = os.path.join(OUT, f"intro_{tag}.mp4")
        render(tag, imgs, wav, out)
        prev = os.path.join(WORK, f"onizleme_{tag}.mp4")
        ti.make_preview(out, prev)
        ti.send_video(cid, prev, f"Intro örneği {tag}: {name}\n{desc}")
        sent.append(tag)
    for tag, (name, prompt) in KAPAK.items():
        if os.environ.get("KAPAK", "1") != "1":
            break
        out = kapak(tag, prompt, os.path.join(OUT, f"kapak_{tag}_ham.jpg"), os.path.join(OUT, f"kanal_kapak_{tag}.jpg"))
        if out:
            subprocess.run(["curl", "-s", "-m", "120", "-F", f"chat_id={cid}", "-F", f"document=@{out}", "-F",
                            f"caption=Kanal kapağı {tag}: {name} (2560x1440, yazılar her cihazda görünen orta alanda)",
                            f"{ti.API}/sendDocument"], capture_output=True)
            sent.append(tag)
    ti.say(cid, "Intro ve kapak örnekleri: " + ", ".join(sent) + ". Hangisini beğendin? Harfini yaz (değişiklik istersen onu da yaz).")


if __name__ == "__main__":
    main()
