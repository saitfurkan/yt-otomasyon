# MOB&COG senaryo kuralları

## ÖNCE BUNU OKU: ANA PROMPT (Furkan, 2 Aralık 2026)
Furkan'ın yeni ana prompt'u `docs/ana_prompt.md` dosyasında. O dosya ile bu dosyanın aşağısı çelişirse ANA PROMPT geçerli.
İş akışı: konu istenince yalnız Modül 1 (konu listesi) yapılır ve durulur; Furkan numara seçince Modül 2, 3 ve 4 tek seferde teslim edilir.
Ana prompt'un bu sisteme uyarlanmış hâli:

**Modül 1, konu listesi (`konular/YYYY-AA-GG.md`, Telegram'a gider):** 5 konu, her satır
`[Numara]. [Ülke] - [Çarpıcı Başlık]: [neden şimdi konuşulduğunu ve neden önemli olduğunu anlatan 2 cümle]`.
14 Aralık pivotu (Furkan: "mob&cog sadece türkiyede olan gündemler olsun"): HEPSİ (5/5) Türkiye
gündemi — dünya gündemi artık YOK, bunu zaten NOXA karşılıyor.
**14 ARALIK PİVOTU (Furkan: "Sadece ENES gibi bir kanala dönüştüreceğiz, hep güncelde kalacağız, eski
olayları boşvereceğiz" + düzeltme: "suç dünyası da var yani işin içinde, hepsini bir arada tut" — bu,
3 Aralık'taki "5'te 1 güncel" kuralının YERİNE geçer, onu geçersiz kılar):** Artık eski/az bilinen/
kapanmış suç SİSTEMİ değil, ama suç dünyası DIŞLANMIYOR — gündem (siyaset, ekonomi, kripto, jeopolitik)
VE güncel suç dünyası (çete, yolsuzluk, operasyon, dolandırıcılık) karışık kullanılır. TEK ŞART: liste
5/5 HER ZAMAN güncel olsun (son birkaç gün); "GÜNCEL" etiketine gerek yok çünkü artık varsayılan bu.
Konuda da mekanizmayı anlat (kimin işine yarıyor, kim kazanıyor/kaybediyor, bundan sonra ne olacak);
kaynakta olmayanı uydurma, bilinmeyeni "henüz bilinmiyor" diye söyle.

**Modül 2, senaryo (`hazir/NN-ad.md`, OKUMA METNİ):**
- Yakın bir arkadaşa çok gizli bir sırrı anlatan, zeki, cesur ve akıcı konuşma dili. Ara sıra ince mizah ve keskin yorum.
- YASAK kalıplar: "Sonuç olarak", "Bu bağlamda", "Gelin birlikte inceleyelim", "Karanlık bir dünya" ve benzeri yapay zekâ klişeleri.
- Kısa, dil dolaştırmayan cümleler. TÜM sayılar rakamla ("16 milyar", "2024").
- Suçun mekanizması adım adım. Kilit kişilerin gerçek adları, geçmiş davaları, bugünkü durumları, gördükleri farklı muamele.
- Süre 10-12 dakika (okuma metni ~10.000-12.000 karakter) — 14 Aralık (Furkan: "10-12 dakika olsun").
- Kanca 10-45 saniye: ilk paragraf en fazla ~90 kelime, ilk cümlede yakalayan soru ya da çelişki.
- Intro 3 saniye, seslendirmesiz: kanca paragrafından sonra tek başına `[MOB&COG 3 SN PREMIUM INTRO]` satırı (okunmaz; sistem intro'yu buraya koyar). Eski `[SON TANIK AÇILIŞ SESİ...]` satırı ve "Artık son tanık sizsiniz." artık KULLANILMAZ.
- Ana hikâye tarih, yer ve atmosferle açılır; sistemin kuruluşu, para/güç ağları ve çöküşü merak kancalarıyla bağlanır.
- Abone çağrısı 4. dakika civarı (metnin yaklaşık %35-45'i), akışı bozmadan TEK cümle:
  "Buraya kadar geldiyseniz abone olup beğenirseniz destek olmuş olursunuz." Sona abone çağrısı YOK.
- Kapanış: hikâyenin içinden vurucu, gerçekçi TEK son cümle. Soru ya da "yorumlara yaz" eklenmez. Sonrasını sistem yapar (2 sn sessizlik + siyahtan beliren MOB&COG).
- Ses etiketleri (`[KLON SES - Hız 0.8 - Duygu: ...]`, `[ANONİM KALIN SES]`) OKUMA METNİNE YAZILMAZ, yazılırsa seslendirilir.
  Okuma metninde: anlatıcının duygusunu `yonetmen.py` her cümleye otomatik verir; başkasının sözü çift tırnak içinde yazılır, sistem onu anonim kalın sese çevirir.
  Etiketler aşağıdaki KURGU TABLOSU'nda yer alır.

**Modül 3, kurgu tablosu (aynı dosyada, Kaynaklar'dan önce `## KURGU TABLOSU` bölümü):**
```
| Sahne No & Süre | Ses Tipi & Duygu | Seslendirme Metni (Rakamla) | Dinamik Görsel, Çizim ve Animasyon Direktifi (4K Hareketli Kurgu) | Ses Efekti & Müzik |
| :--- | :--- | :--- | :--- | :--- |
| 1 (0:00-0:06) | [KLON SES - Hız 0.8 - Duygu: merak] | ... | ... | ... |
```
- Sahneler yaklaşık 3-6 saniyelik; hiçbir görsel 3 saniyeden uzun hareketsiz kalmaz (sistem her görsele yavaş zoom uygular).
- Adı geçen her kişi/şirket/para/uygulama/nesne, söylendiği anda arka planı silinmiş, beyaz kenarlı sticker olarak düşer. Sistem otomatik olarak
  kişilerin yüzünü elle çizilmiş kırmızı daireye alır, nesnelerin yanından ok çıkarıp adını daktiloyla yazar. Bunun çalışması için
  GÖRSELLER ve KİŞİLER satırlarına adı geçen HER şey yazılmalı (aşağıdaki kurallar).
- Belgelerde kritik satır `*` ile işaretlenir (fosforlu kalemle çizilir). Kişi ağları `[BAĞ]`, rotalar `[HARİTA]`, para akışı `[ŞEMA]`, rakamlar sayaç.
- `[KARŞILAŞTIR: Başlık | İDDİA > madde1 > madde2 > madde3 | GERÇEK > madde1 > madde2 > madde3]` (16 Aralık, yeni): iki taraflı
  karşılaştırma — iddia/gerçek, önce/sonra, resmi açıklama/ortaya çıkan gerçek gibi zıtlıklar için. Her taraf en fazla 8 madde,
  ilk madde o tarafın başlığı (İDDİA/GERÇEK gibi). Uygun olduğu HER konuda (çoğu "gündem" videosunda bir iddia-gerçek ya da
  önce-sonra zıtlığı vardır) kullan, tek düze akış/zaman şemasına sıkışıp kalma.
- Arşiv/gerçek görüntü önce, yapay zekâ görseli en son. Düz siyah ekrana yazı yok.
- STOK GÖRÜNTÜ SINIRI (16 Aralık, Furkan: "stock videoları kenara bırakacağız, hazır şablon kullanma, kendini geliştir"):
  GÖRSELLER satırı yalnız GERÇEK KİŞİ (zaten KİŞİLER'de), GERÇEK YER/BİNA (adliye, hastane, şehir, harita) ve somut tek bir
  NESNE/BELGE için kullanılır. Soyut kavramlar (para akışı, süreç, zaman çizelgesi, karşılaştırma, yapı/ağ) ASLA jenerik stok
  görüntüyle anlatılmaz — bunlar için yukarıdaki şema araçlarından (ŞEMA/ZAMAN/BELGE/BAĞ/KARŞILAŞTIR) biri kullanılır.
- ŞABLONLAR DONUK KALMASIN: yeni şema türleri (KARŞILAŞTIR gibi) zamanla eklenecek; var olan türleri de aynı videoda
  tekdüze/hep aynı düzende kullanma (ör. akış şemasını hep yatay sırayla değil bazen değişik aralıklarla). Furkan'ın
  "hep aynı şey, kendini geliştir" uyarısını ciddiye al: bu doküman ve `grafik.py` zamanla yeni şablon türleriyle büyümeli.
- Tablo, okuma metnindeki işaretlerle (GÖRSELLER, KİŞİLER, [ŞEMA], [HARİTA], [BELGE], [BAĞ], [ZAMAN], [İFADE], [KARŞILAŞTIR]) birebir tutarlı olmalı: videoyu bu işaretler üretir, tablo kurgunun saniye saniye planıdır ve Furkan'ın kontrolü içindir.

**Modül 4, yayın paketi:**
- META'da `BAŞLIK`, `BAŞLIK B`, `BAŞLIK C` (3 başlık, A/B testi) ve `KAPAK`, `KAPAK B`. Kapakta konunun 1-2 kilit figürü.
- KAPAK (A) yazısı 1, en fazla 2 kelime: tek bir duygusal, şok edici kelime (Furkan, 3 Aralık; Sadece ENES kapak formülü: BİTİYOR, REZİLLİK, ŞEYTANİ). Bu kelime kapakta bütün genişliği kaplayan dev kırmızı harflerle yazılır, kilit kişinin kesik fotoğrafı yazının ÖNÜNDE durur. Kelime başlığı tekrar etmez, duyguyu verir (ör. başlık "Kasadaki 2 milyon nereye gitti?" → KAPAK: İHANET). Kesik kişi fotoğrafı yoksa sistem eski düzene geçer. KAPAK B ve KAPAK C 2-4 kelime kalabilir.
- Dosyanın sonunda `## SHORTS` bölümü: ana videonun en vurucu 3 anı, 45-60 saniyelik aralıklar (ek görsel yok). Sistem Shorts'ları
  45-60 saniye keser ve sonuna "Hikâyenin tamamı profildeki uzun videoda" yazar.

---

Örnek alınacak senaryo: `hazir/08-segate-sinirsiz-operasyon.md` (biçim, ton, uzunluk, kaynak ve kontrol bölümleri).

## Furkan'ın istedikleri
- Haber bülteni değil: karşındaki bir arkadaşa anlatır gibi. İzleyiciye doğrudan seslen ("şimdi şunu düşün", "biliyor musun?"), merak uyandır, her paragrafın sonu bir sonrakine çeksin ("ama iş burada bitmiyor").
- Derin ve içine çeken anlatım: olayın içine in, karakterlerin hayatına, kararlarına, korkularına dokun; gerilimi kademe kademe yükselt; beklenmedik dönemeci sakla ve doğru anda aç. "Anlatıp geçme".
- Araya Furkan'ın ağzından kısa kendi yorumları ("Bence...", "İçimi burkan bir detay var...") ama abartısız, dramatize etmeden.
- Sahne açılışları canlı: tarih, yer, an. AMA kaynakta olmayan ayrıntı (hava durumu, kıyafet, duygu) uydurma.
- Sade, günlük, sıcak konuşma Türkçesi. Kısa, söylemesi kolay cümleler; dili dolandıran kelime yok; dolgu yok.
- Bütün sayılar rakamla (2013, 40 milyon dolar, 10 saat, 7'yi). Ondalıkta virgül (2,4 milyon). Binlik ayırıcı nokta (2.904).
- ABONE ÇAĞRISI VİDEONUN ORTASINDA (sonunda DEĞİL): metnin yaklaşık %40-60'ında, bir merak/gerilim anının hemen ardından, tek-iki kısa cümle, doğal ve samimi; sonra hikâyeye hemen dön. Örnek: "Bu arada buraya kadar geldiysen, kanala abone olup videoyu beğenirsen bana çok destek olursun. Neyse, kaldığımız yerden devam edelim: ..." Her videoda kelimeleri biraz değiştir, kalıp gibi durmasın.
- KAPANIŞ gerçekçi ve hikâyenin içinden: son bir düşündüren cümle/ironi, izleyiciye tek bir soru ("Sen olsan...? Yorumlara yaz.") ve imza: (sözlü imza YOK; video siyahtan beliren MOB&COG yazısıyla biter) Kapanışta abone/beğen/destek çağrısı YOK.

## İki format (14 Aralık pivotundan sonra: ikisi de GÜNCEL gündem konusu üzerine)
1. TEK DOSYA: tek bir güncel olayın/kişinin hikâyesi (ör. bir skandal, bir kriz anı).
2. GÜNDEM SİSTEMİ: güncel bir meselenin perde arkası (ör. "Zam neden bu kadar büyüdü, parayı kim kazanıyor?"). Akış: izleyicinin hayatına dokunan giriş → meselenin parçaları (kim ne yaptı, para/güç nasıl hareket ediyor, kim kazanır) → gerçek gelişmeler (tarih, rakam, açıklama) → bedel/sonuç (kim ne kaybetti/kazandı) → izleyiciye soru. Kişileri yalnızca haberde geçtiği kadarıyla, hüküm vermeden an.

## Anlaşılırlık (Furkan: "çok hızlı ilerliyor, bir şey anlaşılmıyor")
- Her paragraf TEK bir fikir/olay anlatsın. Bir paragrafa en fazla 2-3 rakam. Rakam yığma.
- Önemli her bilgiden sonra ne anlama geldiğini söyle: "Yani...", "Bunu şöyle düşün...", gündelik bir benzetmeyle (ör. "bankanın kasası değil, kasanın anahtarını basan matbaa").
- Teknik/hukuki kavramları ilk geçtiği yerde tek cümleyle, sade açıkla.
- Konu değişirken köprü kur: "Peki bu sırada ... ne yapıyordu?", "Şimdi bir adım geri çekilelim." Bir sahneden ötekine atlama.
- Büyük dönemeçlerden önce kısa bir toparlama: "Bir hatırlayalım: ...".
- İzleyiciyle konuş: soru sor, tahmin ettir ("Sence ne oldu?"), sonra cevabı ver.
- Yerinde, hafif espri ve ironi ("40 milyon doları 10 saatte kaldıran adam, bir araba alışverişinde yakalanıyor. Hayatın mizah anlayışı bu işte."). Mağdurlarla, ölümle, acıyla dalga geçme; espri suçlunun beceriksizliğine, ironik tesadüflere, absürt ayrıntılara olsun.
- Paragraf başına 4-7 cümle; daha az bilgi, daha çok anlatım. Uzunluk sınırını aşmamak için ayrıntı seç, her şeyi anlatma.
- CÜMLE RİTMİ (14 Aralık, Furkan: "videolar sıkıcı, bir yerde akmıyor"): art arda hep kısa-kısa-kısa cümle dizme, bu monoton/robotik bir tempo yaratıyor. Bir paragrafta kısa-uzun-kısa karışsın: 1-2 kısa vurgu cümlesi + "çünkü", "ama", "-dığı için", "hatta", "üstelik" gibi bağlaçlarla birbirine bağlanan, nefeste akan 1-2 daha uzun cümle. Amaç hâlâ netlik (tek fikir/paragraf, az rakam) ama cümleler birbirine bağlı hikaye anlatan biri gibi aksın, madde okur gibi değil.
- STİL ÇEŞİTLİLİĞİ (15 Aralık, Furkan: "hep aynı tarzda yapıyorsun, hep bunu yap demedik"): yukarıdaki kurallar SINIR/standart, tek bir kalıp değil. Her senaryoda şunlardan birini SEÇ ve o videoya göre uygula, art arda aynısını tekrarlama:
  - Kanca tarzı: ya çarpıcı bir SORU ile aç, ya şok edici bir RAKAM/OLGU ile aç, ya da doğrudan bir SAHNE/AN'ın içine düşerek aç (üçü de geçerli, hangisi o konuya daha çok yakışıyorsa).
  - Anlatı temposu: bazı videolarda gerilim yavaş yavaş, sakin bir inşa ile yükselsin; bazılarında daha ilk dakikadan çarpıcı bir ayrıntıyla başlayıp geriye dönüşle anlatılsın (flashback). İkisi de doğru, konuya göre seç.
  - Ton dengesi: bazı videolarda ironi/mizah biraz daha öne çıksın, bazılarında daha ciddi/soğukkanlı bir ton olsun (konunun ağırlığına göre).
  - Amaç: art arda izleyen biri "hep aynı kalıp" demesin. Ama uzunluk, kaynak/doğruluk, yasak kalıplar, abone çağrısı yeri gibi SAYILAN standartlardan sapma.

## Suç NASIL işlendi? (Furkan: "haber sunucusu gibi anlatma")
- "Kart kopyaladı", "sisteme sızdı", "sahtesini koydu" deyip geçme. İzleyiciye işin MEKANİZMASINI anlat: sistem normalde nasıl işliyordu, açık neredeydi, suçlu bu açığı neden fark etti, plan adım adım nasıl ilerledi, neyi hesaplamıştı, nerede risk aldı, sonunda nerede patladı ve nasıl yakalandı.
- Her mekanizmayı gündelik bir benzetmeyle somutlaştır ("bankanın kasası sağlam ama kasanın anahtarını basan matbaa açıkta"). İzleyici "vay be, demek böyle olmuş" demeli.
- Bu kısım videonun merak motoru: genelde orta bölümde, en az 2-3 paragraf.
- Mekanizmayı anlattıktan sonra doğal, kısa ve vaaz vermeyen bir uyarı ekle; tercihen bedeli üzerinden ("Ve hemen söyleyeyim: bu işin sonu hep aynı yere çıkıyor, birazdan göreceksin." / "Kulağa zekice geliyor, değil mi? Ama bunu yapan herkesin hikâyesi bir mahkeme salonunda bitti."). Suçu özendirme; yakalanma ve ödenen bedeli mutlaka net anlat.
- SINIR: Anlamaya yetecek kavramsal düzeyde kal; uygulanabilir tarif verme. Kullanılan alet/yazılım adları, kod, ayarlar, ölçüler, malzeme listesi, "şunu şuraya bağla" gibi adım adım teknik talimat YOK (YouTube'un tehlikeli içerik kuralı kanalı kapatır; ayrıca kimseye suç kılavuzu yazmıyoruz). Ayrıntı merakı, tarif değil zekâ ve ironi üzerinden kurulsun.

## Doğruluk
- Her önemli bilgi en az 1 güvenilir kaynağa dayansın; tek kaynaklı ya da tartışmalı bilgiler "bir habere göre", "iddiaya göre" diye verilsin.
- Mahkûm olmamış kişiler için "suçlanıyor / iddia ediliyor" dili. Mahkûm olmuşsa kararı aynen yaz.
- Kaynaklar bölümünde her bilginin dayandığı kaynak; KONTROL ET bölümünde çelişkili ya da tek kaynaklı noktalar.
- Çocuk istismarı ayrıntısı, intihar yöntemi, şiddetin grafik tarifi yok.

## Biçim (video sistemi bunu okur)
```
# Senaryo: <kısa başlık> (MOB&COG)

BAŞLIK: <YouTube başlığı, 70 karakteri geçmesin>
KAPAK: <kapak yazısı, 1 (en fazla 2) duygusal kelime, BÜYÜK HARF>
AÇIKLAMA: <3-5 cümle YouTube açıklaması; sonunda "Videodaki bilgiler ... dayanır.">
GÖRSELLER: <Anahtar=İngilizce arama; ...> (gerçek yer/kurum görselleri için)
KANCA: <hikâyenin anahtar kelimesi>
ARAMA: <6-8 İngilizce stok video araması; ; ile ayrılmış, insan yüzü gerektirmeyen mekân/nesne>
ETİKETLER: <virgülle 8-10 etiket, sonuncusu mob&cog>

Süre: yaklaşık N dakika okuma. [duraklama] kısa nefes payı. Kaynaklar ve kontrol listesi sonda.

## OKUMA METNİ

<1. paragraf: kanca. En çarpıcı an, merak sorusuyla biter.> [duraklama]

[SON TANIK AÇILIŞ SESİ: "Karar verilmeden önce, son sözü tanık söyler."]

<20-28 paragraf, her biri 4-9 cümle. ÇOĞU (ama hepsi değil) [duraklama] ile biter — 14 Aralık düzeltmesi:
her paragrafın sonuna otomatik [duraklama] koyma, bu sabit tempo yaratıp monotonlaştırıyor. Gerçek bir
anlatıcı gibi düşün: büyük bir bilgiden, şok edici bir rakamdan, sahne değişiminden hemen sonra nefes
payı için [duraklama] koy; ama bir düşünceyi tamamlayan/bir sonraki cümleye doğal akan paragraflarda
[duraklama] koymadan devam et. Ortalama her 2-3 paragrafta bir [duraklama] atla.>

<kapanış paragrafı (düşündüren son cümle + soru + Çark dönmeye devam ediyor.); abone çağrısı ortadaki bir paragrafın içinde>

## Kaynaklar
- ...

## KONTROL ET (2 dakika)
1. ...
```
- Okuma metni toplamı 10.000-12.000 karakter (10-12 dakika; Furkan 14 Aralık: "10-12 dakika olsun, anlatım akıcı ama ne çok hızlı ne çok yavaş"). Uzunluk dolgu değil derinlik olsun: daha çok insan hikâyesi, dönemeç, ayrıntı ve sahne. 20-28 paragraf. (ElevenLabs kredisi kısıtlıyken `hedef_karakter` ile geçici olarak kısaltılabilir; kredi yeterliyse bu aralık geçerli.)
- Dosya adı: `hazir/NN-kisa-konu.md` (NN = hazir/ içindeki en büyük numara + 1, Türkçe karaktersiz küçük harf, tire ile).

## Ekrana hareketli grafik düşen anlar
- Büyük para ve adetleri rakamla, birimi hemen arkasına yaz: "40 milyon dolar", "36 bin işlem", "2.904 çekim". Videoda bu anda rakam hızla sayarak ekrana gelir.
- Sahne açılışlarında tarihi ve yeri şu kalıpla ver: "19 Şubat 2013, New York." Ekrana dosya damgası gibi yazılır.
- Aynı rakamı tekrar tekrar söyleme; grafik bir kez çıkar. Her videoda 4-8 böyle an olsun, arka arkaya yığma.

## Çizimle anlatılan şemalar ve haritalar (Furkan: "ağı oklarla yavaş yavaş çizerek anlat")
Bir sistemi, para ya da mal akışını, bir rotayı anlatan paragrafa işaret koy. İşaret OKUNMAZ; o paragraf okunurken ekrana çizilir. Her öğe, adı seslendirmede geçtiği anda belirir.
- AKIŞ ŞEMASI (zincir, para yolu, kim kime iş yapıyor): `[ŞEMA: Başlık | A > B > C > D]`. Kutular tek tek belirir, aralarındaki oklar çizilir, sonunda yol boyunca bir nokta akar.
  Örnek: `[ŞEMA: Paranın yolu | Oyuncu: telefondan kupon > Kiralık hesap: öğrenci > Finans ofisi: İzmir > Ödeme şirketi: Malta > Kripto > Yurt dışı cüzdan: Dubai]`
- HARİTA (yerler arası rota, ülkeden ülkeye geçen para/mal/kişi): `[HARİTA: Başlık | Yer > Yer > Yer]`. Koyu dünya haritasında kamera yavaşça yaklaşır, her yer nabız atan bir noktayla belirir, yerler arası kavisli rota çizilir. Yer adları şehir ya da ülke olmalı (İzmir, Malta, Kıbrıs, Dubai, Napoli, Hong Kong, New York...). İki noktadan sonra kısa not yazılabilir.
  Örnek: `[HARİTA: Paranın kaçış rotası | İzmir: finans ofisi > Malta: ödeme şirketi > Kıbrıs > Dubai: patronlar]`
- PİRAMİT KULLANMA (Furkan istemedi).
- Kurallar: 2-7 öğe; öğe adı kısa (1-3 kelime). Öğe adlarını paragrafta SÖYLEDİĞİN sırayla ve aynı kelimelerle kullan. İşaret paragrafın sonuna, [duraklama]'dan önce yazılır. O paragrafta öğeleri tek tek, sakin anlat ki çizim anlatımla birlikte ilerlesin.
- Her videoda EN AZ 2 akış şeması ve (olay bir yerden başka yere uzanıyorsa) EN AZ 1-2 harita (Furkan, 3 Aralık: "oklarla çıkarılmış hareketler, haritalar, kişiler; kesinlikle kullan, millet nasıl yapıyorsa öyle yap"). Harita kamerası rotayı ayak ayak takip eder: her ayak çizilirken o iki yere yakınlaşır, ok başı rota boyunca ilerler, sonda bütün rotaya açılır.
- KONUM HARİTASI (işaret gerekmez, kendiliğinden): anlatımda bir şehir ya da ülke adı geçtiği anda harita geniş açıdan o yere uçarak yakınlaşır, ülke kırmızıya boyanır, iğne düşer, ad ve koordinat yazılır (videoda en fazla 6). Bunun çalışması için yerleri GERÇEK ve BELİRLİ adlarıyla söyle ("İzmir'de", "Gioia Tauro limanında", "Dubai'ye"); "bir Ege kentinde", "yurt dışında" gibi belirsiz ifadeler harita çıkarmaz. Türkiye adı tek başına harita çıkarmaz, şehir adı kullan.

## Büyük belgesel kanallarının görsel dili (Furkan: "sade görselleri bırak, büyük kanallardan ilham al")
Örnek alınan tarz: Johnny Harris / Vox (animasyonlu harita), Coffeezilla / MagnatesMedia (belge ve kanıt gösterimi, fosforlu kalem), suç belgeselleri (zaman çizelgesi, dosya estetiği). Her videoda bu araçlardan EN AZ 5 farklısı olsun, toplam 8-11 işaret (en az 2 ŞEMA, en az 1 HARİTA, 1 BAĞ, 1 ZAMAN, 1 BELGE, 1-2 İFADE); izleyici ekranda her 20-30 saniyede bir hareket eden bir grafik görsün. Aynı türü üst üste kullanma:
- `[ŞEMA: Başlık | A > B > C]` akış (para/mal/emir zinciri)
- `[HARİTA: Başlık | Şehir > Ülke > Şehir]` rota
- `[BELGE: Belge adı | satır | *vurgulanacak satır | satır]` iddianame, rapor, mahkeme kararı, resmi açıklama. Satırlar senin ÖZETİNDİR (kaynaktan birebir uzun alıntı yapma), en önemli 1-2 satırın başına * koy: o satır söylendiği anda fosforlu kalemle çizilir. Kaynağı belge adında söyle (ör. "İddianame, Temmuz 2026").
- `[ZAMAN: Başlık | 2019: kısa olay > 2022: kısa olay > Ekim 2026: kısa olay]` yıllara yayılan hikâyeler. Tarihleri paragrafta aynı biçimde söyle.
- Rakam sayacı ve tarih-yer damgası kendiliğinden çıkar (kalıplara uy).
Bu işaretlerin olduğu paragraflar, öğeleri tek tek ve sakin anlatsın; iki işaret arasında en az 1 işaretsiz paragraf olsun.

## Gerçek fotoğraflar (Furkan: "ücretsiz stok videolar iş görmüyor, olayla bağlantılı gerçek görsel olsun")
- Stok video (Pixabay) artık kullanılmıyor. Onun yerine olayın GERÇEK yer, bina, kurum ve nesnelerinin fotoğrafları Wikimedia Commons'tan otomatik çekiliyor (serbest lisanslı, videonun açıklamasına kaynak yazılıyor).
- Bu yüzden GÖRSELLER satırını DOLU yaz: 6-10 giriş, `Anahtar=İngilizce Commons araması` biçiminde, `;` ile ayrılmış. Anahtar, metinde geçen kelimenin ilk 6 harfiyle eşleşmeli (fotoğraf, o kelimenin geçtiği paragrafta ekrana gelir). Örnek: `Malta=Valletta Malta skyline; Dubai=Dubai Marina skyline; Çağlayan=Istanbul Caglayan courthouse; Metropolitan=Metropolitan Museum of Art facade; Uşak=Usak Archaeology Museum`.
- KİŞİLER satırı: sadece Commons'ta fotoğrafı olabilecek kamu figürleri (bakan, savcı, ünlü sanık), `Ad Soyad=Ad Soyad`. Mahkûm olmamış sıradan kişileri yazma.
- Commons'ta bulunmayanlar için sistem olaya özel görsel üretir; ayrıca bir şey yapmana gerek yok.

## Çocukların geçtiği konular
- Suça sürüklenen çocukların adını, baş harfini, okulunu, mahallesini verme; "16 yaşındaki bir çocuk" gibi anlat. Hayatını kaybeden çocukların da adını verme.
- Şiddeti ayrıntılı, gösterişli ya da heyecan verici anlatma; tetikçiliği "havalı" gösterme. Odak: sistemin çocukları nasıl avladığı (oyun, sosyal medya, para, tehdit), yetişkin yöneticilerin sorumluluğu, devletin mücadelesi ve bedel.
- Yetişkin örgüt yöneticilerinin adları kamuya açık iddianamelerde geçiyorsa "iddiaya göre" diliyle kullanılabilir.
- Görsellerde çocuk gösterme; kişiler yetişkin silüet ya da eller, mekânlar, nesneler.

## Kişiler ve bağlantı panosu (Furkan: "isimlerin fotoğrafını direkt koyma; çıkartma gibi arka plana yapıştır, sırala, bağlantılarını anlat")
- Kişi fotoğrafları artık tam ekran gösterilmez. Hikâyede 3 ya da daha fazla kişi/rol varsa bir BAĞLANTI PANOSU kur:
  `[BAĞ: Başlık | Ad: rol | Ad: rol | Ad: rol | Ad - Ad: ilişki | Ad - Ad: ilişki]`
  Örnek: `[BAĞ: Çarkın kadrosu | Lider: yurt dışında cezaevinde | Oyundaki abi: eleman bulan | Hücre evi sorumlusu: telefonu alan | Lider - Oyundaki abi: emir | Oyundaki abi - Hücre evi sorumlusu: teslim]`
- Kartlar, adı söylendiği anda panoya çıkartma gibi yapıştırılır; ikisi de göründükten sonra aralarına kırmızı ip çekilir ve ilişki yazılır. O paragrafta kişileri tek tek tanıt ve aralarındaki bağı anlat ("ve işte ipin ucu burada birleşiyor" gibi).
- Fotoğrafı yalnızca KİŞİLER satırındaki kamu figürlerine konur; diğerleri silüet olarak görünür. Çocuklar her zaman rol adıyla ("16 yaşındaki çocuk") ve silüetle.
- Her videoda en az 1 bağlantı panosu olsun (kişi sayısı yetiyorsa).


## ANLATIM: 140journos "Kedicik" belgeselinden öğrendiklerimiz (Furkan 30 Kasım: "konudan kopuyorsun, izleyiciyi içeri çek, muhabbet et")
1. TEK BİR İNSAN İPİ: Videonun başından sonuna kadar tek bir kişinin/olayın hikâyesini izle (ör. oyunda "abi" ile tanışan bir çocuk). Bilgi, rakam, yasa, yurt dışı... hepsi bu ipe bağlanarak anlatılır. Her 2-3 paragrafta bir o kişiye geri dön ("Peki bizim çocuk bu sırada ne yapıyor?"). İpe bağlanmayan bilgi videoya girmez. En fazla 1 kısa yan yol.
2. İZLEYİCİYİ OLAYIN İÇİNE KOY: Kritik anları ikinci tekil şahısla, şimdiki zamanla, adım adım kur: "Arabaya biniyorsun. Kendini çok iyi hissediyorsun. Oysa gerçek şu: bu, gün içinde 6 kez oynanan bir oyunun sadece bir parçası." Sonra "yani şöyle düşün" diye açıkla.
3. TAŞINAN BENZETME: Videoya bir ana benzetme seç ve baştan sona taşı (Kedicik'te "olta": önce yem, sonra olta boğaza iner, sonra çıkamazsın). Her yeni aşamada benzetmeyi bir adım ilerlet.
4. TEMA CÜMLESİ: Kancadan hemen sonra büyük bir fikir koy ve sonda ona dön (Kedicik: "İnsanın süper gücü bir hikâye yazıp ona inanmasıdır. Bu da öyle bir hikâye.").
5. SOR-CEVAPLA RİTMİ: "Ne bu kültür?" gibi kısa bir soru, ardından kısa cevap. Uzun açıklama yerine soru-cevap zinciri.
6. İRONİK YAN YANA KOYMA: Failin kendi sözünü ver, hemen ardından gerçeği söyle. Sözler için [İFADE: kim | "söz"] işaretini kullan (ekranda tırnaklı ifade kartı olur; söz paragrafta da aynen geçsin). Kişi adı yerine rol yaz ("etkin pişmanlıktan yararlanan sanık").
7. YAPIYI KİŞİLERLE ANLAT: Örgütü gruplarıyla ve rolleriyle tanıt (imamlar, bacılar, kardeşler gibi), [BAĞ: ...] panosuyla göster.
8. YAVAŞ VE SOMUT SAHNE: "Marka bir araba kapıya getiriliyor. Biniyor. İstanbul trafiği..." gibi kısa, somut, şimdiki zamanda sahneler; sıfat yığını yok.

## Kişiler ve isimler (Furkan, 1 Aralık 2026)
- Videoda tek bir anlatı karakteriyle kalma: dosyadaki gerçek kişileri ADIYLA anlat. Lider, yöneticiler, kod adları, kilit isimler (örnek: Casperlar lideri "Hamuş" kod adlı İsmail Atız; Daltonlar lideri "Can Dalton" lakaplı Beratcan Gökdemir; Barış Boyun). İsimsiz anlatım olmaz.
- Her kişiye ilk geçtiği yerde kısa bir kimlik ver (rolü, nerede olduğu, hakkındaki suçlama) ve [BAĞ] panosunda gerçek isimleriyle bağla.
- Hukuki dil: yargılama sürüyorsa "iddianameye göre", "iddia edilen", "hakkında kırmızı bülten bulunan" de; kesin hüküm gibi yazma. Mahkûmiyet varsa yıl ve mahkemeyle söyle.
- Çocuklar (18 yaş altı) asla adıyla ya da yüzüyle verilmez; yaş ve rol yeterli.
- Kişi görselleri: yalnızca özgür lisanslı (Wikimedia Commons vb.) gerçek fotoğraf. Haber ajansı ve polis fotoğrafları telifli olduğu için kullanılmaz; yoksa isim kartı (siluet + ad + rol) kullanılır.
- Kapanış: sözlü imza yok. Son cümle hikâyenin içinden düşündüren bir cümle ve izleyiciye soru; video siyahtan beliren MOB&COG yazısıyla biter.

## Görseller bolca (Furkan, 1 Aralık 2026: "görsel lazım bize bolca")
- GÖRSELLER satırına 15-20 gerçek yer/kurum/nesne/olay yaz (önceden 8-12): şehirler, mahalleler, cezaevleri, adliyeler,
  limanlar, sınır kapıları, uyuşturucu/silah ele geçirme operasyonları, polis araçları, mahkeme salonları, para, telefon,
  kurum binaları. Yabancı konularda İngilizce ve yerel dilde ara (ör. "Gioia Tauro port", "Polícia Federal operação").
- Sistem önce Wikimedia Commons'a, yetmezse Openverse'e bakar; yalnız ticari kullanıma ve değiştirmeye izinli lisanslar,
  atıf açıklamaya otomatik yazılır. Haber sitesi görseli kullanılmaz.
- KİŞİLER satırına videoda adı geçen tüm yetişkin kilit kişileri yaz; sistem özgür lisanslı fotoğraflarını otomatik arar.

## Gerçek görüntü öncelikli (Furkan, 1 Aralık 2026)
- Öncelik: gerçek fotoğraf ve gerçek video (Commons'taki kurum/arşiv videoları: ABD DEA, gümrük, sahil güvenlik, NARA,
  Agência Brasil vb.; Prelinger arşiv filmleri). Bunlar her ülke için aranır; GÖRSELLER sorgularını hem yerel dilde hem
  İngilizce yaz (ör. "Gioia Tauro port", "Guardia di Finanza", "Polícia Federal operação", "DEA cocaine seizure").
- Yapay zeka görseli yalnız gerçek görüntü bulunamayan yerlerde kullanılır. Harita, akış şeması, belge, zaman çizelgesi,
  bağlantı panosu gibi kendi grafiklerimiz devam eder.

## Başkasının sözü farklı seste (Furkan, 1 Aralık 2026)
- Başkalarının ağzından söylenen her söz (mesaj, ifade, tehdit, konuşma) çift tırnak içinde yazılır: "İstanbul'a gel, sana iş de bulurum."
- Sistem tırnak içini otomatik olarak kalın, tanınmayan "anonim tanık" sesine çevirir. Tırnağı yalnız başkasının sözü için kullan;
  vurgu ya da lakap için tırnak kullanma (lakapları tırnaksız yaz: Hamuş kod adlı İsmail Atız).

## Bahsedilen her şeyin görseli (Furkan, 2 Aralık 2026 — EN ÖNEMLİ KURAL)
- Videoda adı geçen HER kişi, kurum, şirket, marka, yer, bina, araç ve nesne için gerçek görsel gösterilir. Kişi ise
  kişinin fotoğrafı; şey ise o şeyin fotoğrafı (ör. bir uygulamadan bahsediliyorsa uygulamanın görseli, bir limandan
  bahsediliyorsa o liman).
- Bunun için GÖRSELLER satırına adı geçen her şeyi, metinde SÖYLENDİĞİ KELİMEYLE başlayan anahtar ile yaz:
  "Silivri=Silivri prison; Telegram=Telegram app logo; Gioia Tauro=Gioia Tauro port". KİŞİLER satırına adı geçen
  tüm yetişkinleri yaz.
- Sistem adı ilk geçtiği anda o görseli görüntünün üstüne çıkartma olarak (beyaz kenarlı, hafif eğik, altında adı)
  3-4 sn gösterir; kişilerde arka planı silinmiş fotoğraf kullanılır.

## A/B testi (Furkan, 2 Aralık 2026)
- META'ya iki seçenek daha ekle: "BAŞLIK B:" ve "BAŞLIK C:" (asıl başlıktan farklı açıdan, ör. biri kişi/isim odaklı,
  biri soru/merak odaklı), "KAPAK B:" ve "KAPAK C:" (2-4 kelime). Sistem yayından sonra 3 gün boyunca bunları 6 saatlik
  dilimlerle sırayla dener, en çok izlenme getireni kalıcı yapar.

## FURKAN, 2 ARALIK: KİŞİ FOTOĞRAFLARI, KULAKTAN DOLMA BİLGİLER, TEKRAR YOK (iki kanal için)
1. KİŞİ FOTOĞRAFLARI ZORUNLU: Hikâyede adı geçen kilit kişilerin (lider, yöneticiler, sanıklar, hükümlüler, savcı,
   bakan, polis şefi) fotoğrafı videoda ve kapakta görünmeli. Sistem özgür lisanslı fotoğrafı (Wikidata/Commons/FBI)
   kendisi arar; çoğu sanığın özgür lisanslı fotoğrafı YOKTUR. Bu yüzden araştırma sırasında, özgür fotoğrafı olmayan her
   kilit yetişkin için RESMÎ olarak yayımlanmış bir fotoğraf bul: emniyet/jandarma/polis basın açıklaması, İçişleri
   Bakanlığı ya da bakanın resmî hesabı, savcılık/mahkeme açıklaması, Europol/Interpol/ulusal "en çok arananlar" listesi,
   iade/yakalama duyurusu. Doğrudan resim adresini (.jpg/.png/.webp ile biten ya da resmi açan adres) meta bölümüne yaz:
   `FOTOLAR: Ad Soyad=https://...jpg | Kaynak kurum, tarih; Ad Soyad=https://... | Kaynak`
   Kurallar: yalnız yetişkinler; mağdurların, çocukların, sıradan özel kişilerin ve kişisel sosyal medya hesaplarından
   fotoğraf YOK; haber ajansı/fotoğrafçı imzalı (Getty, AP, Reuters, AA foto) görselleri kullanma, resmî kurum yayınını
   tercih et. Ad, KİŞİLER satırındakiyle aynı yazılsın.
2. KULAKTAN DOLMA ÖNEMLİ BİLGİLER: Resmî kayıtların yanında, konu hakkında dolaşan önemli söylentileri, iddiaları,
   tanık anlatımlarını, gazetecilerin "kulis" bilgilerini, itirafçı/eski üye anlatımlarını da araştır. Hikâyeyi
   değiştiren ya da merak uyandıran önemli olanları videoya koy, ama HER ZAMAN etiketleyerek ve kim söylediğiyle:
   "İddiaya göre...", "Kulislerde konuşulan...", "Doğrulanmamış bir söylentiye göre...", "Bir itirafçının anlattığına
   göre..." (İngilizce: "Rumor has it", "According to one unconfirmed account", "Some insiders claim"). Varsa yalanlamayı
   da söyle. Asla gerçekmiş gibi sunma; özel kişiler hakkında kaynaksız karalayıcı söylenti kullanma.
3. TEKRAR YOK: Her video bir öncekinden farklı olmalı. Yazmadan önce aynı kanaldaki son 3 senaryoyu oku; onların açılış
   kalıbını, kanca yapısını, taşınan benzetmesini, geçiş cümlelerini, abone çağrısının cümlesini, kapanış sorusunu ve
   sık kullanılan kelimelerini TEKRARLAMA. Görsel işaretlerin türünü, sırasını ve sayısını da değiştir (her videoda
   aynı "harita > şema > pano > belge > zaman" dizisi olmasın). Anlatım yapısını da çeşitlendir: bazen kronolojik, bazen
   sondan başa, bazen "3 kural", bazen bir kişinin gözünden, bazen bir nesnenin (konteyner, telefon, para) yolculuğu.

## SADECE ENES TARZI (Furkan, 3 Aralık 2026: "Sadece ENES videolarını incele, kural olarak ekle")
İncelenen 3 video (Downloads klasöründen, ffmpeg sahne tespiti + ses ölçümü + konuşma dökümü):
"RUHİ ÇENET'İN VİDEOSU ABD'Yİ KARIŞTIRDI!" (8:34, 5,1 Mn izlenme), "TÜRKİYE - AZERBAYCAN KRİZ BÜYÜYOR!" (11:26),
"TÜRKİYE ÇETELERE SAVAŞ AÇTI!" (8:38, 1,9 Mn izlenme). Bu bölüm MOB&COG için bir KURGU/PAKETLEME kuralıdır (tempo, kanca
yapısı, ekran grafiği, ses miksi, kapak ve başlık formülü); yukarıdaki kurallarla çelişirse Furkan'ın kendi kuralları
(abone çağrısı ortada, sözlü kanal kapanışı yok, sayılar rakamla) geçerli. ANLATICININ SESİ VE CÜMLE ÜSLUBU bu bölümden
gelmez: onun tek otoritesi `docs/anlatim_dna.md`'dir (bkz. aşağıdaki Modül 3, "Anlatım dili").

### 1. Kurgu temposu (ölçülen)
- Ortalama plan süresi 2,6-3,8 sn, medyan 2,5-3,1 sn. Videoda toplam 160-190 kesme. Kural: **her 2,5-3 sn'de bir görüntü değişsin**,
  hiçbir plan 6 sn'yi geçmesin. Tek fotoğraf 3 sn'den uzun kalacaksa üstünde yavaş zoom/kaydırma (Ken Burns) olsun.
- İlk 60 sn daha hızlı: 2,1-2,3 sn'de bir kesme. Gövdede tempo 3-4 sn'ye gevşeyebilir, bölüm sonlarına doğru yine sıklaşır.
- Bölüm geçişleri: siyah ekran + müzik ~1 sn tamamen kesilir (videoda 2-3 kez). Bu "nefes" anı dışında ses hiç susmaz.
- Konuşma hızı ~145 kelime/dk. 8-9 dk video = ~1.250 kelime, 11 dk = ~1.650 kelime. Senaryo uzunluğunu buna göre ayarla.

### 2. Açılış ve kanca yapısı
- **Soğuk açılış, selam yok.** İlk saniye doğrudan olayın en sert anı: ya olayın kendi görüntüsü (güvenlik kamerası, haber
  bülteni kesitleri, olayı anlatan kişinin videosu) ya da tarih damgalı bir gerçek. Örnekler:
  "14 yaşındaki tetikçi sokak ortasında silahını çıkardı." / "1991'de Azerbaycan bağımsızlığını ilan ettiğinde onu ilk tanıyan ülke Türkiye oldu."
- **Kanca formülü (0-60 sn): Arka plan → Ters dönüş → Kanıt yağmuru → 3 soru.**
  1) 15-30 sn boyunca hızlı, tarihli kısa cümlelerle "normal" tablo kurulur (1991... 2020... 2021... 2023...; her cümleye 1 görüntü).
  2) Tek cümlelik dönüş: "Ancak son bir haftada bu tablo neredeyse tamamen tersine döndü."
  3) Arka arkaya 3-4 somut kanıt cümlesi (kim, ne yaptı; her biri ayrı görüntü).
  4) Üst üste 2-3 soru: "Peki neden...? Bu gerçekten ... yüzünden mi? Son günlerde neler yaşanıyor?"
- Kanca 60-150 sn sürebilir; bittiği an kısa bir **marka geçişi** gelir (Enes'te kırmızı glitch'li logo, 1-2 sn).
  MOB&COG'da bunun yerine kısa çark/logo geçişi kullan, sonra "Başlayalım." gibi tek kelimelik giriş. Uzun tanıtım yok.
- Kancada her kanıt cümlesi bir sonraki soruya köprü olsun; izleyiciye "bugün görünmeyen tarafı konuşacağız" sözü verilsin.

### 3. Anlatım dili
Bu kanalın anlatıcı sesi, cümle kuruluşu ve geçiş dili ARTIK ENES'TEN DEĞİL, `docs/anlatim_dna.md`'den gelir — o dosya
tek otoritedir, burada Enes'e özgü cümle/geçiş kalıbı tutulmaz. Enes videolarından alınan ve geçerliliğini koruyan tek
iki yapısal nokta (cümle üslubu DEĞİL, içerik yapısı):
- Gövdede, dolaşan iddiaları tek tek değerlendiren bir bölüm olabilir (bkz. yukarıdaki "KULAKTAN DOLMA ÖNEMLİ BİLGİLER").
- Enes "Yarın görüşmek üzere, hoşça kalın" gibi sözlü bir kapanışla biter; **MOB&COG bunu almaz** (Furkan'ın kuralı: sözlü
  kapanış yok, abone çağrısı ortada, sonda MOB&COG yazısı siyahtan belirir).

### 4. Ekrandaki yazı ve grafik dili
- **Tek kelime/tek ibare altyazısı:** Ekranda tüm cümle değil, söylenen anahtar ibare çıkar ("bu tablo", "tersine döndü", "zorunlu değildi").
  Beyaz, küçük-orta boy, kalın sans-serif, ekran ortasında; görüntü o an koyulaşır/bulanıklaşır. Alıntılarda vurgulanan kelime sarı:
  "'İç işlerimize **karışmayın!**'"
- **Sayı kartı:** koyu kırmızı-siyah geçişli, bulanık zemin; üstte küçük beyaz açıklama, altında dev sarı rakam
  ("Gıda, sağlık, barınma, vergi destekleri / 100.000$"). Birden çok sayı yan yana sırayla düşer (%40+ ... %70), yanında küçük ikon (sepet, sağlık artısı).
- **Kırmızı zemin üstünde yuvarlak köşeli video/fotoğraf kartı:** kaynak videodan alınan kesit, ekranın ortasında küçük pencere olarak durur;
  zemin sabit koyu kırmızı (#3a0606 civarı) ve hareketli duman dokusu. Başkasının videosu/haber/tweet hep bu çerçevede gösterilir.
- **Bölüm kartı:** tam siyah ekran, ortada küçük italik beyaz yazı, harfler karışık başlayıp çözülerek yazılır ("decode" efekti):
  "Merkezi olmayan bir mafya", "İstatistik yalan söylemez: %236,4". 2-3 sn, müzik bu anda susar.
- **Tarih yazısı:** gerçek arşiv fotoğrafının ortasında büyük beyaz kalın yıl ("1991", "2021"), fotoğraf hafif soluk/yaşlandırılmış.
- **Kişi tanıtımı:** siyah zeminde küçük dikey fotoğraf kartı + altında beyaz ad (yan yana 2 kişi: "Ferhat Delen" | "Erdoğan Aykut").
- **Haber sitesi ekran görüntüsü:** başlığın kritik kısmı sarı işaretleyiciyle boyanır.
- Görüntü işleme: neredeyse her planda güçlü vinyet (kenarlar kararır), hafif bulanık kenar (tilt-shift), sıcak/soluk renk. Haber/kamera
  kesitlerinde RGB kayması, glitch, VHS çizgisi, eski TV bozulması. Haritalar eski kâğıt atlas görünümünde, kamera üstünde gezinir.
- Sağ üst köşede sürekli küçük beyaz filigran ("SADECE / ENES" iki satır). MOB&COG filigranı da aynı yerde, aynı küçüklükte kalsın.
- Kaynak gösterimi: başkasının görüntüsünde sol altta çok küçük gri "Kaynak: ..." yazısı.
- Görsel kaynağı: %80'den fazlası olayın GERÇEK görüntüsü (haber bültenleri, kurum videoları, kaynak belgesel kesitleri, resmî fotoğraflar).
  Stok/yapay görüntü yalnız soyut cümlelerde (para, telefon klavyesi, gece şehir drone çekimi, bıçak/alet). Bu, "gerçek görüntü öncelikli" kuralımızla aynı.

### 5. Ses ve müzik
- Müzik yatağı videonun %99'unda kesintisiz (ölçülen toplam sessizlik 8-11 dk'da sadece ~3 sn). Karanlık, gergin, ritmik
  ambient/trap altlık; ses seviyesi konuşmanın çok altında.
- Toplam ses yüksekliği -17 ile -20 LUFS arası, dinamik aralık (LRA) 5-7 LU: yani konuşma hep öne çıkık, müzik sıkıştırılmış.
  MOB&COG mix hedefi: -16/-18 LUFS, müzik konuşmanın 18-22 dB altında, konuşma yokken müzik 6 dB yükselir.
- Müzik yalnız bölüm kartlarında ~1 sn tamamen kesilir (dramatik nefes), sonra yeni bölümle geri girer.
- Kaynak videodaki asıl ses (yayıncının tepkisi, sunucunun cümlesi, kişinin kendi videosu) 3-8 sn'lik kesitler hâlinde araya girer;
  yabancı dildeyse altyazılı. Bizde başkasının sözü yine "anonim tanık" sesiyle, gerçek kayıt varsa o kayıt.
- Geçişlerde whoosh / glitch / kamera deklanşörü efekti; sert dönüş cümlelerinde kısa bas vuruşu (boom).

### 6. Kapak formülü
- **Dev kelime + büyük yüz(ler):** 1-2 kelimelik, ekranın genişliğini dolduran kalın, sıkışık, BÜYÜK HARF yazı ("ÇATLAK", "BİTİYOR", "ABD KARIŞTI!").
  Renk: kırmızı (kriz/suç) ya da beyaz + sarı (ikinci satır sarı). Yazı hafif aşınmış/kirli dokulu.
- Kişi(ler) belin üstünden kesik, büyük, keskin; yazının önünde durur ve harflerin bir kısmını kapatır. İki kişi varsa yüzler birbirine
  ya da kameraya bakar, aralarında konuyu anlatan tek nesne (bayrak, sembol).
- Zemin: konuyla ilgili sahne koyulaştırılmış ve tek tona çekilmiş (lacivert, gri-sepya ya da gece); kenarlarda kırık cam/çatlak dokusu
  gibi tek bir gerilim detayı. 3'ten fazla öğe yok.
- Kapaktaki kelime başlığın kelimesini TEKRAR ETMEZ, onu tamamlar (başlık "KRİZ BÜYÜYOR!" → kapak "ÇATLAK"; başlık "ÇETELERE SAVAŞ AÇTI!" → kapak "BİTİYOR").
- Sistemdeki `_thumb_dev` (video_pipeline.py) bu formülü uygular; KAPAK satırına 1-2 kelime yaz.

### 7. Başlık formülü
- Tamamı BÜYÜK HARF, Türkçe karakterli, sonunda tek "!", 3-6 kelime.
- Kalıp: **[Tanınan özne / ülke] + [güçlü fiil, geçmiş ya da şimdiki zaman]**: "TÜRKİYE ÇETELERE SAVAŞ AÇTI!", "RUHİ ÇENET'İN VİDEOSU ABD'Yİ KARIŞTIRDI!",
  "TÜRKİYE - AZERBAYCAN KRİZ BÜYÜYOR!". Fiiller: karıştırdı, savaş açtı, büyüyor, bitiyor, patladı, durdurulmalı.
- Özne mutlaka izleyicinin tanıdığı bir ad (ülke, ünlü, kurum); konu gündemden. Soru başlığı yerine olmuş-bitmiş gibi duran iddia.
- MOB&COG uyarlaması: "BAŞLIK B/C" denemelerinden biri her zaman bu kalıpta olsun.
