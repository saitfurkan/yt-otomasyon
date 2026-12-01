"""Seslendirme yönetmeni: her cümleye anlamına göre bir duygu/okuma talimatı ekler ve videonun
genel havasına göre fon müziği türünü seçer.

- Eleven v4/v3 gibi duygu etiketi anlayan modellerde cümle başına [tense], [whispers] gibi
  İngilizce etiketler eklenir (etiketler okunmaz, sadece okuma biçimini yönlendirir).
- Kelimelere ASLA dokunulmaz: etiketler çıkarıldığında metin birebir aynı kalmalı, kalmazsa o paragraf
  etiketsiz kullanılır.
- Sahne görselleri de aynı cümlelerden üretildiği için ses, görüntü ve müzik aynı duyguyu taşır.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

TAGS = ["serious", "tense", "suspenseful", "whispers", "low voice", "dramatic pause", "shocked", "surprised",
        "sarcastic", "curious", "sad", "angry", "excited", "calm", "matter-of-fact", "ominous", "sighs"]
MOODS = {
    "gerilim": ["suspense soundtrack", "dark tension", "thriller", "dark cinematic"],
    "gizem": ["mystery", "investigation", "dark ambient", "noir"],
    "dram": ["dramatic cinematic", "melancholic", "emotional piano dark"],
    "hüzün": ["sad piano", "melancholic ambient", "elegy"],
    "aksiyon": ["epic tension", "action cinematic", "intense percussion"],
}
TAG_RE = re.compile(r"\[[^\]\n]{1,40}\]\s*")


def strip_tags(t):
    return re.sub(r"\s+", " ", TAG_RE.sub("", t)).strip()


def _same(a, b):
    n = lambda s: re.sub(r"\s+", " ", s).strip()
    return n(strip_tags(a)) == n(b)


def direct(paras, topic=""):
    """Dönüş: (etiketli_paragraflar, müzik_havası). Hata olursa (paras, 'gerilim')."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return list(paras), "gerilim"
    try:
        import script_writer as sw
        models = sorted(sw.model_candidates(key), key=lambda m: "lite" in m)
        listing = "\n\n".join(f"<<{i + 1}>>\n{p}" for i, p in enumerate(paras))
        prompt = (
            f"Konu: {topic}. Aşağıda bir {'İngilizce' if os.environ.get('KANAL', '').lower() == 'noxa' else 'Türkçe'} belgesel/suç hikâyesi anlatımı var. Sen seslendirme yönetmenisin. "
            "Her cümlenin BAŞINA, o cümlenin anlamına ve o anki sahnenin duygusuna uygun TEK bir İngilizce okuma "
            f"talimatı köşeli parantez içinde ekle. Sadece şu etiketleri kullan: {', '.join('[' + t + ']' for t in TAGS)}. "
            "Kurallar: kelimelere, noktalamaya, sıraya ASLA dokunma, hiçbir şey ekleme ya da silme; sadece etiket ekle. "
            "Hikâyenin akışına göre duyguyu değiştir: gerilim yükselirken [tense]/[suspenseful], şok edici bilgide "
            "[shocked], ironide [sarcastic], gizli bir detayda [whispers] ya da [low voice], sakin bilgi cümlelerinde "
            "[matter-of-fact]. Aynı etiketi art arda 3 cümleden fazla kullanma; ama abartma da yapma, doğal bir "
            "anlatıcı gibi olsun. Ayrıca videonun geneline uyan fon müziği havasını seç: "
            f"{', '.join(MOODS)}.\n\n{listing}\n\n"
            "Sadece JSON: {\"mood\": \"gerilim\", \"paragraphs\": [\"[tense] ...\", ...]} "
            f"({len(paras)} paragraf, aynı sırada)")
        _, data = sw.generate(key, models, prompt, json_out=True, temperature=0.4, max_tokens=12000)
        out = data.get("paragraphs") or []
        mood = str(data.get("mood", "gerilim")).strip().lower()
        res, bad = [], 0
        for i, p in enumerate(paras):
            q = out[i] if i < len(out) and isinstance(out[i], str) else ""
            if q and _same(q, p):
                res.append(q.strip())
            else:
                res.append(p)
                bad += 1
        print(f"Yönetmen: {len(paras) - bad}/{len(paras)} paragraf duygu etiketli, müzik havası: {mood}")
        return res, (mood if mood in MOODS else "gerilim")
    except Exception as e:
        print("Yönetmen atlandı:", str(e)[:200])
        return list(paras), "gerilim"
