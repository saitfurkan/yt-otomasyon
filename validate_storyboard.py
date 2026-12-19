"""Sahne/konu tekrarını önleyen kontrol kapısı.

run_pipeline.py'nin mevcut qc() fonksiyonu TEK bir senaryonun içini kontrol eder (paragraf sayısı,
işaret çeşitliliği, karakter sayısı...). Bu modül ise senaryolar ARASI tekrarı kontrol eder:
  - Aynı [işaret] (ŞEMA/HARİTA/BELGE/BAĞ/ZAMAN/İFADE) art arda 3+ kez kullanılmış mı?
  - Bu senaryonun sahne-işaret dizilimi, SON yayınlanan senaryoyla (aynı kanalda) birebir aynı mı?
  - Bu konunun başlığı, son yayınlanan birkaç konudan biriyle aynı olay/iddianame temasını mı
    anlatıyor (topic_picker.py'deki aynı token/benzer-başlık mantığıyla)?

Geçmiş yalnızca GERÇEKTEN üretilip commit'lenen senaryolarla güncellenir (record()), başarısız
taslaklarla değil. Dosya: assets/sahne_gecmisi.json (kanal başına ayrı liste).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

DEFAULT_HISTORY_PATH = os.path.join(HERE, "assets", "sahne_gecmisi.json")
KEEP_LAST = 20          # geçmişte kanal başına en fazla bu kadar kayıt saklanır
COMPARE_LAST_TOPIC = 6  # konu/tema tekrarı için son kaç kayıtla karşılaştırılsın


def _load(history_path):
    if not os.path.exists(history_path):
        return []
    try:
        return json.load(open(history_path, encoding="utf-8"))
    except Exception:
        return []


def _save(history_path, data):
    os.makedirs(os.path.dirname(history_path), exist_ok=True)
    json.dump(data, open(history_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def _kinds_sequence(path):
    import video_pipeline as vp
    diagrams = vp.parse_diagrams(path)
    return [k.strip().upper() for _, k, _, _ in diagrams]


def _title_tokens(title):
    import topic_picker as tp
    return sorted(tp.tokens(title))


def check(path, kanal, topic_title, history_path=None, keep_last_topic=COMPARE_LAST_TOPIC):
    """Dönüş: (ok: bool, problems: str). video_pipeline/topic_picker importları burada yapılır
    (run_pipeline.py'nin CLAUDE.md kuralı: ağır modülleri yalnız gerekince içe aktar)."""
    history_path = history_path or DEFAULT_HISTORY_PATH
    problems = []

    try:
        kinds = _kinds_sequence(path)
    except Exception as e:
        return False, f"validate_storyboard: işaret dizisi okunamadı: {e}"

    # 1) Art arda 3+ aynı işaret
    run_len, prev = 0, None
    for k in kinds:
        run_len = run_len + 1 if k == prev else 1
        prev = k
        if run_len >= 3:
            problems.append(f"art arda {run_len}+ kez aynı işaret: [{k}]")
            break

    hist = [h for h in _load(history_path) if h.get("kanal") == kanal]

    # 2) Son videoyla birebir aynı sahne dizilimi
    if hist and hist[-1].get("kinds") == kinds:
        problems.append(f"sahne-işaret dizilimi son videoyla ({hist[-1].get('senaryo')}) birebir aynı")

    # 3) Konu/tema tekrarı (son N video başlığıyla — yalnızca gerçekten aynı olaysa reddet)
    try:
        this_tok = set(_title_tokens(topic_title))
        for h in hist[-keep_last_topic:]:
            prev_tok = set(h.get("title_tokens") or [])
            if this_tok and prev_tok:
                overlap = len(this_tok & prev_tok) / max(1, min(len(this_tok), len(prev_tok)))
                if overlap >= 0.45:
                    problems.append(f"konu teması son videolardan biriyle ({h.get('senaryo')}) çok benziyor")
                    break
    except Exception as e:
        problems.append(f"konu tekrarı kontrolü yapılamadı: {e}")

    return (len(problems) == 0), "; ".join(problems)


def record(path, kanal, topic_title, history_path=None, keep_last=KEEP_LAST):
    """Yalnızca BAŞARIYLA üretilip commit'lenen bir senaryo için çağrılır."""
    history_path = history_path or DEFAULT_HISTORY_PATH
    try:
        kinds = _kinds_sequence(path)
    except Exception:
        kinds = []
    entry = {
        "senaryo": os.path.splitext(os.path.basename(path))[0],
        "kanal": kanal,
        "kinds": kinds,
        "title_tokens": _title_tokens(topic_title),
    }
    data = _load(history_path)
    data.append(entry)
    # kanal başına son keep_last kayıt
    by_kanal = {}
    out = []
    for h in data:
        by_kanal.setdefault(h.get("kanal"), []).append(h)
    for k, items in by_kanal.items():
        out.extend(items[-keep_last:])
    _save(history_path, out)
