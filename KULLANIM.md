# MOB&COG · NOXA · noponoxen — Google Gemini Video Otomasyonu

## 1. Hızlı Kurulum (.env ve GitHub Secrets)
Tüm metin yazımı, konu seçimi, görsel üretimi, stok/kişi görseli doğrulama ve (isteğe bağlı) ses klonlama **tek bir `GEMINI_API_KEY`** üzerinden çalışır:

- Yerel bilgisayarda `.env.example` dosyasını `.env` olarak kopyalayıp içine `GEMINI_API_KEY=...` yazman yeterli.
- Bulutta (7/24 GitHub Actions) `Settings -> Secrets and variables -> Actions` altında `GEMINI_API_KEY` güncel olmalı.

## 2. Google Gemini ile Kendi Sesini Klonlama
ElevenLabs kredi sınırına takılmadan kendi sesini Google Gemini üzerinde bir kez klonlamak için:
```bash
python3 ses_klonla.py ornek_ses.wav onay_sesi.wav --ad "Furkan"
```
- `ornek_ses.wav`: Kendi sesinle 15-60 saniyelik doğal okuma kaydı.
- `onay_sesi.wav`: Kendi sesinle *"Ben Sait Furkan, sesimin Google yapay zeka tarafından klonlanmasına ve kullanılmasına izin veriyorum."* kaydı.
- Dönen `GEMINI_VOICE_ID` (`voice_...`) otomatik olarak `.env` dosyasına yazılır; GitHub Secrets'a da `GEMINI_VOICE_ID` adıyla eklendiğinde bulut otomasyonu da doğrudan Google klon sesini kullanır.

## 3. Otomatik Akış (Telegram + 7/24 Bulut & Yerel)
1. **Konu Önerisi (`topic_pipeline.py`):** Güncel haberlerden `MOB&COG` (Türkiye gündem & suç dünyası) ve `NOXA` (ABD gündem & suç dünyası) için konu listesi üretip Telegram'a atar.
2. **Konu Seçimi (`secim.py`):** Telegram botuna beğendiğin konunun numarasını (ör. `2`) yazman yeterlidir.
3. **Senaryo & Kurgu Planı (`run_pipeline.py`):** Google Gemini senaryoyu, kurgu tablosunu ve şema işaretlerini üretir, kalite kontrolünden geçirir ve karakter/mekân listesini Telegram'a bildirir. Hemen üretmek istersen Telegram'dan `/simdi_yap` yazabilirsin.
4. **Şema Destekli Dinamik Video Üretimi (`otomatik.py` + `video_pipeline.py` + `grafik.py`):**
   - Sadece Enes temposuyla (kancada ~2,5 sn, gövdede ~3,6 sn plan değişimi) kurgulanır.
   - Alakasız genel stok videolar kapalıdır; yalnızca gerçek kişi ve olayın geçtiği gerçek yer görselleri **Gemini Vision** onayından geçerek kullanılır.
   - Görseller ekranda boş durmaz: tam ekran şemalar yarı saydam cam katman üzerinde oynar, şemasız görsellerin üzerine ise konuşmayla eşzamanlı hareketli mini-şema (`[A] -> [B]`) ve editoryal kadraj katmanı bindirilir.
   - Ana video, A/B kapakları ve 3 adet Shorts üretilip ilgili YouTube kanalına zamanlanmış olarak yüklenir ve Telegram'dan raporlanır.
