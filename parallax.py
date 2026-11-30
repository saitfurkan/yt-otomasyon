"""2.5D paralaks: durağan bir görseli derinlik haritasıyla katmanlara ayırıp sanki kamera içinde hareket ediyormuş
gibi canlandırır (belgesellerdeki "fotoğrafın içine girme" etkisi). Ücretsiz: derinlik, Depth-Anything-V2-Small
modeliyle CPU'da çıkarılır; model yoksa basit bir tahmin (alt yakın, üst uzak + kenar/odak) kullanılır."""
import math
import os
import random
import subprocess

import numpy as np
from PIL import Image, ImageFilter

_PIPE = None


def _model():
    global _PIPE
    if _PIPE is None:
        try:
            from transformers import pipeline
            _PIPE = pipeline("depth-estimation", model="depth-anything/Depth-Anything-V2-Small-hf", device="cpu")
        except Exception as e:
            print("derinlik modeli yok, basit tahmin kullanılacak:", str(e)[:120])
            _PIPE = False
    return _PIPE


def depth_map(img):
    """0 (uzak) .. 1 (yakın) arası derinlik, görselle aynı boyutta float32."""
    w, h = img.size
    p = _model()
    if p:
        small = img.copy()
        small.thumbnail((640, 640))
        d = np.asarray(p(small)["depth"].convert("L").resize((w, h), Image.BICUBIC), dtype=np.float32) / 255.0
    else:
        g = np.asarray(img.convert("L").resize((w // 4, h // 4)), dtype=np.float32)
        edges = np.asarray(Image.fromarray(g.astype(np.uint8)).filter(ImageFilter.FIND_EDGES).filter(ImageFilter.GaussianBlur(8)), dtype=np.float32)
        yy = np.linspace(0, 1, h // 4)[:, None] * np.ones((1, w // 4))
        d = 0.65 * yy + 0.35 * (edges / (edges.max() + 1e-6))
        d = np.asarray(Image.fromarray((d * 255).clip(0, 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), dtype=np.float32) / 255.0
    d = np.asarray(Image.fromarray((d * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(max(2, w // 300))), dtype=np.float32) / 255.0
    lo, hi = np.percentile(d, 2), np.percentile(d, 98)
    return ((d - lo) / max(1e-3, hi - lo)).clip(0, 1)


def make(img_path, dur, out, W=1920, H=1080, seed=0, fps=30):
    """Paralaks klibi üretir (mp4, sessiz). Başarısızsa None döner (çağıran eski Ken Burns'e düşer)."""
    import cv2
    rnd = random.Random(seed)
    img = Image.open(img_path).convert("RGB")
    # çıktıyı biraz taşacak şekilde ölçekle (kenarlar görünmesin)
    S = 1.18
    iw, ih = img.size
    sc = max(W * S / iw, H * S / ih)
    img = img.resize((int(iw * sc), int(ih * sc)), Image.LANCZOS)
    bw, bh = img.size
    src = np.asarray(img)
    dep = depth_map(img)
    mode = rnd.choice(["dolly", "dolly", "truck_l", "truck_r", "crane"])
    amp = 0.028 * W                                    # yakın katmanın en fazla kayma miktarı (px)
    xs, ys = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    ox, oy = (bw - W) / 2, (bh - H) / 2
    n = max(2, int(round(dur * fps)))
    proc = subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                             "-crf", "17", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    # derinliği çıktı ızgarasına göre önceden kes (merkez)
    dcrop = cv2.resize(dep[int(oy):int(oy) + H, int(ox):int(ox) + W], (W, H))
    cx, cy = W / 2, H / 2
    try:
        for f in range(n):
            t = f / (n - 1)
            e = 0.5 - 0.5 * math.cos(math.pi * t)          # yumuşak başla-bitir
            if mode == "dolly":                              # kameraya doğru ilerleme: yakınlar daha çok büyür
                z = 1 + (0.035 + 0.07 * dcrop) * e
                mx = cx + (xs - cx) / z
                my = cy + (ys - cy) / z
            elif mode in ("truck_l", "truck_r"):
                s = (1 if mode == "truck_l" else -1) * (e - 0.5) * 2
                mx = xs + s * (amp * (0.25 + dcrop))
                my = ys + 0.0 * dcrop
                z = 1.02
                mx = cx + (mx - cx) / z
                my = cy + (my - cy) / z
            else:                                            # crane: aşağıdan yukarı
                s = (e - 0.5) * 2
                mx = xs + 0.0
                my = ys + s * (amp * 0.7 * (0.25 + dcrop))
                mx = cx + (mx - cx) / 1.02
                my = cy + (my - cy) / 1.02
            frame = cv2.remap(src, (mx + ox).astype(np.float32), (my + oy).astype(np.float32),
                              interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        proc.wait()
        return out if proc.returncode == 0 else None
    except Exception as ex:
        print("paralaks hatası:", ex)
        try:
            proc.stdin.close()
        except Exception:
            pass
        return None
