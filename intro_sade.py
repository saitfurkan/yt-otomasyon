"""Sade MOB&COG girişi: siyah arka plan, ortada yavaşça beliren (fade-in) beyaz+kırmızı kanal
yazısı. intro2.py/intro_ornek.py'deki eski sinematik (olay yeri/CCTV) giriş yerine; Furkan'ın
"daha temiz bir görüntü" isteği üzerine. assets/intro.mp4'ü (ve NOXA ise assets/noxa/intro.mp4'ü)
üretir; video_pipeline.py / kanal.INTRO bunu olduğu gibi kullanır, başka bir şey değişmedi.

Kullanım: python intro_sade.py            (mobcog)
          python intro_sade.py noxa       (noxa; "SON TANIK" yerine "NOXA" yazar)
"""
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 3840, 2160
FPS = 30
D = 3.0                      # mevcut intro.mp4 ile aynı süre
N = int(FPS * D)
FONT = os.path.join(HERE, "fonts", "BebasNeue-Regular.ttf")
RED = (226, 38, 38)
WHITE = (250, 247, 240)
GREY = (150, 140, 132)
WORK = os.path.join(HERE, "intro_work_sade")


def ease(t):
    """Yavaş başlayıp yavaşlayarak biten yumuşak geliş (cubic ease-in-out)."""
    return t * t * (3 - 2 * t)


def build(noxa=False):
    os.makedirs(WORK, exist_ok=True)
    for f in os.listdir(WORK):
        os.remove(os.path.join(WORK, f))

    if noxa:
        parts = [("NOXA", WHITE)]
        size = 320
    else:
        parts = [("MOB", WHITE), ("&", GREY), ("COG", RED)]
        size = 300

    font = ImageFont.truetype(FONT, size)
    tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    widths = [td.textlength(p, font=font) for p, _ in parts]
    gap = size * 0.03
    total_w = sum(widths) + gap * (len(parts) - 1)
    x0 = (W - total_w) / 2
    y0 = (H - size * 1.05) / 2 - size * 0.18

    base = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    text_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(text_layer)
    x = x0
    for (p, col), w in zip(parts, widths):
        td.text((x, y0), p, font=font, fill=col + (255,))
        x += w + gap

    for i in range(N):
        t = i / (N - 1)
        # Önceki 0.8 oranı yazıyı 3 sn'nin neredeyse tamamında hâlâ silik/karanlık bırakıyordu
        # (Furkan: "intro eklenmemiş" - aslında vardı ama görünmeyecek kadar yavaş beliriyordu).
        # Artık ~%25'te (0.75 sn) tam parlaklığa ulaşıp geri kalan ~2.25 sn boyunca net görünür kalıyor.
        a = ease(min(1.0, t / 0.25))
        layer = text_layer.copy()
        r, g, b, al = layer.split()
        al = al.point(lambda v: int(v * a))
        layer.putalpha(al)
        frame = Image.alpha_composite(base, layer).convert("RGB")
        frame.save(os.path.join(WORK, f"f{i:04d}.png"))

    out_video = os.path.join(WORK, "video.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-framerate", str(FPS), "-i",
         os.path.join(WORK, "f%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", out_video],
        check=True,
    )

    # yumuşak, çok kısık bir alçak frekans "riser" - sinematik ama göze batmayan bir giriş sesi
    out_audio = os.path.join(WORK, "audio.wav")
    hold_at = D * 0.8
    vol_expr = f"if(lt(t,{hold_at}),(t/{hold_at})*0.35,0.35*(1-(t-{hold_at})/{D - hold_at}))"
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
         "-i", f"sine=frequency=45:duration={D}",
         "-af", f"lowpass=f=320,volume='{vol_expr}':eval=frame",
         out_audio],
        check=True,
    )

    out_path = os.path.join(HERE, "assets", "noxa", "intro.mp4") if noxa else os.path.join(HERE, "assets", "intro.mp4")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", out_video, "-i", out_audio,
         "-c:v", "copy", "-c:a", "aac", "-shortest", out_path],
        check=True,
    )
    print("yazildi:", out_path)


if __name__ == "__main__":
    build(noxa=(len(sys.argv) > 1 and sys.argv[1] == "noxa"))
