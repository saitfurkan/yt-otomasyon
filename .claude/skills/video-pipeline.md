---
name: video-pipeline
description: MOB&COG/NOXA video üretim hattının (senaryo -> görsel -> ses -> render) kuralları. Hazır bir senaryo dosyası (hazir/NN-ad.md) üzerinde çalışırken veya video_pipeline.py/elevenlabs_tts.py/harita.py/kisiler.py/parallax.py dosyalarına dokunurken oku.
---

# Video üretim hattı kuralları

Bu depo tek bir monolitik `otomatik.py` + yardımcı modül seti ile çalışır (yeni ayrı
`1_storyboard.py` ... `5_render_ffmpeg.py` modülleri YOKTUR, mevcut akışı bozmamak için
eklenmedi). Dosyaların görevleri:

- `video_pipeline.py`: senaryoyu (`hazir/NN-ad.md`) parse eder (`parse_script`,
  `parse_diagrams`), sahne/işaret çıkarır, süre hesaplar.
- `elevenlabs_tts.py`: klon ses üretimi; aynı senaryo+ayar için ücretsiz önbellek
  (`cached_voice`/`voice_key`) kullanır, gereksiz ElevenLabs çağrısı yapmaz.
- `harita.py`: yer adı -> (enlem, boylam); `[HARİTA: ...]` işaretlerindeki her yer
  `harita.locate()` ile bulunabilmeli, yoksa `ALIAS` sözlüğüne eklenmeli.
- `kisiler.py` / `gorsel_kontrol.py`: KİŞİLER ve FOTOLAR meta alanlarından kişi
  görseli bulma/doğrulama.
- `grafik.py`: `[ŞEMA]`, `[BELGE]`, `[BAĞ]` gibi işaretleri kart/animasyona çevirir.
- `yonetmen.py`: paragraf başına duygu/ton ataması.
- `parallax.py`: sabit görsellere Ken Burns zoom/pan ve blurred backdrop efekti.

## Kişi görseli ve telif kuralı
Anlatılan olayda adı geçen her yetişkin kilit kişi (fail, sanık, mağdur, yetkili) için
mümkünse gerçek, özgür/resmî yayımlanmış fotoğraf bulunur (emniyet/jandarma, savcılık,
Europol/Interpol, resmî bakanlık sayfası). Bulunan her görsel senaryonun `FOTOLAR:` meta
satırına `Ad Soyad=https://doğrudan-resim-adresi | Kaynak kurum, tarih` biçiminde yazılır.
Getty Images, Shutterstock, Reuters, AP, Alamy, Anadolu Ajansı (AA), DHA, İHA ve filigranlı
görseller KULLANILMAZ.

## Tekrarsız görsel havuzu
İndirilen her görselin URL'si ve (varsa) hash'i, aynı/çok benzer görselin yeniden
kullanılmasını engellemek için bir önbellek dosyasında (örn. `used_media.json`,
henüz yoksa oluşturulabilir) tutulur. Yeni bir görsel indirmeden önce bu listeye bakılır.

## Harita ve karakter tutarlılığı
`[HARİTA: ...]` işaretindeki her yer adı `harita.locate()` ile çözülebilmeli; çözülemeyen
yer `harita.ALIAS`'a eklenir, uydurulmaz. Tekrar çizilen bir karakter varsa (ör. aynı kişi
birden çok sahnede), aynı stil/görsel referans tutarlı kullanılır.

## FFmpeg kurgu standardı
Sabit kişi/arşiv fotoğrafları asla düz, hareketsiz slayt olarak basılmaz: arkada aynı
görselin büyütülmüş bulanık koyu kopyası (blurred backdrop), düşük doygunluk + koyu
vinyet, 3-4 sn yavaş Ken Burns zoom/pan ve altta sade isim/tarih etiketi olur (`parallax.py`).
Hiçbir kare 3-4 saniyeden uzun sabit kalmaz.

## Ücretsiz NVIDIA Nemotron 3 Ultra
Ağır metin/araştırma/senaryo işleri için `nvidia_llm.generate(user, system=..., max_tokens=...)`
kullanılabilir (`NVIDIA_API_KEY` ortam değişkeni/Secret gerekir). `run_pipeline.py`, bekleyen bir
senaryo olduğunda bunu otomatik çağırır; manuel müdahalede de aynı fonksiyon kullanılabilir,
Claude kotası yalnız Nemotron'un yapamadığı/düşük kaldığı adımlarda harcanır.
