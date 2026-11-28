# Capri — Yol Haritası

## Sıradaki
- **Unity yedek fontu gerçek bir oyunda:** "Türkçe harfleri ekle" (BepInEx + XUnity, FallbackFontTextMeshPro=Arial)
  testlerde doğrulandı; Türkçe harfi eksik bir Unity oyununda oyun içinde görülmeli. XUnity'nin sistem fontundan
  TMP fontu üretmesi TextMeshPro'nun çalışırken font oluşturma API'sine dayanır; çok eski TextMeshPro sürümlerinde
  hazır font paketi gerekir.
- **BepInEx'siz Unity:** BepInEx istemeyenler için eksik harfleri oyunun TextMeshPro atlasına doğrudan eklemek
  (oyunun kendi gliflerinden ya da açık lisanslı bir fonttan SDF üretip). Biçim Unity sürümüne göre değiştiği için
  gerçek oyunlarla denenerek yapılmalı.

## Gerçek oyunlarda denenmesi gerekenler
- **Godot:** yama gerçek Godot 4.7.2 ve 3.6.3 motorlarında (headless, Türkçe ve İngilizce sistem dilinde) doğrulandı;
  satışta olan bir oyunda henüz denenmedi. Exe'ye gömülü paketler ve oyunun kendi override.cfg'si testlerde var.
- **TyranoScript:** senaryo çözümleyici resmi örnek oyunla, asar yazımı resmi `@electron/asar` aracıyla doğrulandı.
  NW.js exe'si içindeki paketin yeniden yazılması gerçek bir oyunda denenmeli.
- **KiriKiri:** yama arşivinin (patch.xp3) asıl arşivin üstüne bindirilmesi gerçek bir oyunda denenmeli; şifreli
  arşivler okunamıyor (anlaşılır not gösteriliyor).
- **WOLF RPG:** WOLF RPG Editor 2.281 ve 3.737 örnek oyunlarının bütün harita ve ortak olay dosyaları çözümlendi ve
  yazıldı; şifreli arşivler 17 ücretsiz oyunda açıldı. Veritabanı çevirisi ve arşivin açılıp geri konması oyun içinde
  elle kontrol edilmeli; WOLF Pro (oyuna özel anahtar) arşivleri açılamıyor.
- **Unity Localization (dosyadan) ve Godot betik metinleri:** testlerde üretilen tablolar ve betiklerle doğrulandı;
  satışta olan bir oyunda henüz denenmedi.
- **Unreal `.pak` / IoStore (`repak`, `retoc`):** araçların indirilip kurulması ve şifreli paket algılama gerçek bir UE5
  oyununda doğrulandı (salt okunur). Şifresiz bir oyunda `.locres` çıkarma ve `~mods` yama paketinin oyunda yüklenmesi
  henüz denenmedi. Çok yeni IoStore sürümlerini retoc okuyamıyor (anlaşılır not gösteriliyor).
- **RPG Maker şifreli arşivleri:** biçim açık kaynak bir çözücüyle doğrulandı, gerçek bir arşivle denenmedi.
- **Utage / I2 Localization:** bir oyunda okuma/yazma ve açılış denendi; diyalogun ekranda görünüşü elle kontrol edilmeli.
- **Naninovel ve PlayMaker:** birer oyunda yazma ve açılış (batchmode) denendi; oyun içi görünüm elle kontrol edilmeli.
- **Sürükle-bırak:** Windows'un gerçek sürükleme döngüsü otomatik test edilemiyor.
- **OPUS-MT / NLLB ortamı (CTranslate2):** exe içinde gerçek kurulum (PyPI'dan ctranslate2 + sentencepiece, 23 MB) ve
  OPUS çevirisi doğrulandı. Ekran kartında çalışması için cuBLAS 12 gerekir (yoksa işlemcide int8 çalışır); ekran
  kartı yolu cuBLAS'ı olan bir bilgisayarda denenmeli.

## Yalnızca proje sahibinin yapabileceği
- **Kod imzalama:** SmartScreen uyarısını yalnızca güvenilir bir sertifika kaldırır. SignPath Foundation (ücretsiz, açık
  kaynak) başvurusu kabul edilirse iş akışı `signpath/github-action-submit-signing-request` adımına geçirilmeli.

## Fikirler
- **RPG Maker MV eklenti komutları (356):** metni bilinen komutlar (GabText, D_TEXT) çevriliyor. Başka bir eklentinin
  komutu bir oyunda görülürse `engine_rpgmaker.MV_TEXT_COMMANDS` tablosuna eklenir (komutun metin kısmı biliniyorsa).
- **Ekran çevirisi kıyas seti:** resmi fragmanlardan alınmış gerçek karelerle genişletmek. Kareler telifli olduğu için
  depoya konamaz; yalnızca yerelde ölçüm için kullanılabilir.
- **Maskot kareleri:** göz kırpma ve konuşma kodu hazır; `selam`, `bak`, `nasil`, `cevirelim`, `dikkat`, `basardik`
  pozlarının `_blink` ve `_talk` çizimleri `web/mascot/`'a konunca çalışır.
- **Godot 3 yedek fontu gerçek motorda:** yama, oyunun fontunda olmayan harfler için Noto Sans'ı her DynamicFont'a yedek
  olarak bağlıyor (testlerde doğrulandı). Gerçek Godot 3.6 motorunda, Türkçe harfi olmayan bir fontla oyun içinde
  görülmeli.
- **Hy-MT2 1.8B (1,25 / 2 bit):** Tencent'in küçük sürümleri llama.cpp'de henüz birleşmemiş, yalnızca ARM işlemcilere
  yönelik çekirdeklere (STQ, PR #22836 ve #19357) dayanıyor; Windows'ta ve ekran kartında açılmıyor. Birleşip x86 /
  Vulkan desteği gelince kitaplığa eklenecek (en küçük iyi model olur).
