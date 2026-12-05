# yt-otomasyon · Claude talimatları

- Repoyu baştan tarama, dosya dosya inceleme döngüsüne girme. Zamanlanmış/Cowork görevlerinde
  önce `python run_pipeline.py` çalıştır: bekleyen bir senaryo yoksa script sessizce çıkar (0 maliyet),
  hiçbir ek inceleme yapma ve bitir. Bekleyen varsa script'in kendisi yazar/kontrol eder/pushlar; sonucunu
  (konular/secim/*.json içindeki "durum") kontrol edip kısaca raporla.
- Ağır metin/araştırma gerektirmeyen, script'in halledemediği işler için (konu listesi üretimi, Telegram
  gönderimi, video tetikleme, hata teşhisi) normal akışına devam et.
- `.mp4 .mov .mp3 .wav` ve görsel/log dosyalarını okuma (`.claudeignore`'da zaten hariç); gerekirse yalnızca
  ilgili script'in ürettiği `.md`/`.json` çıktısına bak.
- Basit/orta işler (dosya adı değişikliği, tek satır düzeltme, commit mesajı) için ağır modelle uzun
  düşünmeye gerek yok; doğrudan yap.
- NVIDIA_API_KEY'i asla koda yazma veya commit etme; yalnızca ortam değişkeni / GitHub Secret olarak kullan.
- Bu repodaki tüm otomasyon, zamanlanmış görev, konu/dosya kontrolü ve düzenleme işleri her zaman
  Sonnet (veya varsa Haiku) ile çalışmalı; ağır Opus modelleri ve uzun düşünme/tarama döngüleri
  kesinlikle kullanılmamalı.
