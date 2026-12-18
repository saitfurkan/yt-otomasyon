"""Kanal ayarı: aynı üretim hattı iki kanal için çalışır.
KANAL=mobcog (varsayılan): MOB&COG, Türkçe.  KANAL=noxa: NOXA, İngilizce, ABD izleyicisi.

Noxa için gizli anahtarlar (GitHub Secrets):
  YT_REFRESH_TOKEN_NOXA      Noxa kanalının YouTube izni (yt-auth iş akışı, kanal=noxa)
  ELEVENLABS_VOICE_ID_NOXA   İsteğe bağlı. Yoksa Furkan'ın klon sesi (MOB&COG ile aynı) İngilizce okur.
Noxa'da YouTube izni yoksa yükleme YAPILMAZ (yanlışlıkla MOB&COG kanalına yüklenmesin diye)."""
import os

KANAL = (os.environ.get("KANAL") or "mobcog").strip().lower()
NOXA = KANAL == "noxa"
LANG = "en" if NOXA else "tr"
HERE = os.path.dirname(os.path.abspath(__file__))

AD = "NOXA" if NOXA else "MOB&COG"
HAZIR = os.path.join(HERE, "noxa", "hazir") if NOXA else os.path.join(HERE, "hazir")
BITENLER = os.path.join(HERE, "assets", "noxa_bitenler.txt") if NOXA else os.path.join(HERE, "assets", "bitenler.txt")
INTRO = os.path.join(HERE, "assets", "noxa", "intro.mp4") if NOXA else os.path.join(HERE, "assets", "intro.mp4")
ETIKET = "[NOXA] " if NOXA else ""          # Telegram mesajlarında hangi kanal olduğu belli olsun

# ElevenLabs'in hazır (premade) anadili İngilizce erkek anlatıcı sesi: Brian (derin, belgesel tonu)
NOXA_VARSAYILAN_SES = "nPczCjzI2devNBz1zQrb"

# Yayın takvimi (UTC). Noxa: ABD izleyicisi; Salı/Perşembe/Cumartesi 12:00 New York (17:00 UTC kışın)
if NOXA:
    YAYIN_GUNLERI = (1, 3, 5)
    MAIN_HM = (17, 0)        # 12:00 ET
    S1_HM = (23, 30)         # 18:30 ET, video günü ilk Short
    SN_HM = (20, 0)          # 15:00 ET, sonraki günler
else:
    YAYIN_GUNLERI = (0, 1, 2, 3, 4, 5, 6)  # MOB&COG: her gün video
    MAIN_HM = (9, 0)         # 12:00 TR
    S1_HM = (18, 30)         # 21:30 TR
    SN_HM = (15, 0)          # 18:00 TR

# Noxa: klasik gerçekçi yapay zeka fotoğrafı YOK. Yapay zeka yalnız el çizimi illüstrasyon olarak, gerçek
# fotoğraf/arşiv videosu yetmediğinde kullanılır (Furkan, 1 Aralık).
NOXA_STIL = ("editorial ink illustration, hand-drawn graphic novel style, bold confident ink lines and cross-hatching, "
             "muted desaturated palette of charcoal, bone white and deep black with a single crimson red accent, "
             "dramatic chiaroscuro lighting, cinematic composition, textured paper grain, investigative documentary mood, "
             "clearly a drawing not a photograph, no text, no letters, no numbers, no logos, no signature")


def setup_env():
    """Kanala göre ses ve YouTube anahtarlarını ayarlar. Üretimden önce bir kez çağrılır."""
    if not NOXA:
        return
    # Furkan (2 Aralık): Noxa'da da kendi klon sesi (İngilizce okur, hafif aksan kalır). ELEVENLABS_VOICE_ID_NOXA
    # eklenirse o ses kullanılır; hazır İngilizce anlatıcıya dönmek için o secret'a NOXA_VARSAYILAN_SES yazılır.
    os.environ["ELEVENLABS_VOICE_ID"] = (os.environ.get("ELEVENLABS_VOICE_ID_NOXA", "").strip()
                                         or os.environ.get("ELEVENLABS_VOICE_ID", "").strip() or NOXA_VARSAYILAN_SES)
    tok = os.environ.get("YT_REFRESH_TOKEN_NOXA", "").strip()
    os.environ["YT_REFRESH_TOKEN"] = tok          # boşsa yükleme atlanır; MOB&COG anahtarına asla düşmez
    os.environ.setdefault("GORSEL_STIL", NOXA_STIL)
    os.environ.setdefault("ALINTI_SES", "1")

setup_env()
