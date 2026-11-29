# Capri — Yol Haritası

## Sıradaki
- **Tutarlılık denetimi (Editör):** Aynı kaynak cümlenin farklı çevrildiği, sözlükteki terime uymayan ya da korunması
  gereken karakter adının çevrildiği satırlar yeni bir "Tutarsız" sekmesinde toplanır; tek tıkla hepsi aynı karşılığa
  getirilir.
- **Bul ve değiştir (Editör):** Bütün çevirilerde toplu değiştirme (ör. bir karakterin hitabını "siz"den "sen"e
  çevirmek). Değişiklikler önce önizlenir, oyun etiketlerine dokunulmaz.
- **Kapsam seçimi:** Büyük oyunlarda önce yalnızca seçilen dosyaları ya da bölümü çevirmek ("ilk bölümü dene,
  beğenirsen devam et"). Ücretli motorlarda maliyeti ve bekleme süresini düşürür.
- **Karma motor:** Kısa arayüz satırları (menü, düğme, eşya adı) hızlı yerel modelle, diyaloglar seçili yapay zekâyla
  çevrilir. Kaliteyi düşürmeden süreyi ve ücreti azaltır.
- **Capri'siz yama:** `.capripatch` dosyasını Capri kurulu olmayan bir arkadaşın da uygulayabilmesi için küçük, tek
  dosyalık bir uygulayıcı. Uygulamadan önce yedek alır, geri alınabilir.
- **Font önizlemesi:** Analizde Türkçe harflerin oyunun kendi fontuyla nasıl görüneceğini gösteren örnek satır; eksik
  harf varsa yedek fontla nasıl görüneceği yanında.

## Arayüz
- **Açık tema ve yazı boyutu:** Koyu temaya ek olarak açık tema; küçük ekranlar ve görme kolaylığı için yazı boyutu.
- **Klavyeyle tam kullanım:** Bütün sayfalarda Tab sırası, görünür odak halkası ve ekran okuyucu etiketlerinin
  otomatik testle denetlenmesi.
- **Maskot kareleri:** Göz kırpma ve konuşma kodu hazır. `selam`, `bak`, `nasil`, `cevirelim`, `dikkat`, `basardik`
  pozlarının `_blink` ve `_talk` çizimleri `web/mascot/`'a konunca çalışır.

## Ekran çevirisi
- **Altyazı alanını otomatik bulma:** "Alanı sabitle"de ekranın değişen metin bloğu algılanıp alan önerilir; elle
  çizmek gerekmez.
- **Pencere seçerek yakalama:** Oyun penceresi listeden seçilir, yalnızca o pencere okunur. Başka bir pencere öne
  gelince çeviri karışmaz.
- **Kıyas seti:** Ekran çevirisinin doğruluğunu ölçmek için gerçek oyun karelerinden oluşan yerel bir deneme seti.
  Kareler telifli olduğu için depoya konmaz.

## Motorlar ve modeller
- **Bağlamlı çeviri her motorda:** Ren'Py'de yapay zekâya gönderilen önceki ve sonraki satırlar (kim konuşuyor, ne
  oldu) Unity, RPG Maker ve Godot'ta da gönderilir; zamirler ve hitaplar daha tutarlı olur.
- **Çeviri belleğini paylaşma (TMX):** Ortak çeviri belleği ve oyun sözlükleri standart TMX biçiminde dışa / içe
  aktarılır; başka çeviri araçlarıyla birlikte kullanılabilir.
- **Hy-MT2 1.8B (1,25 / 2 bit):** Bu küçük sürümler llama.cpp'de henüz birleşmemiş, yalnızca ARM işlemcilere yönelik
  çekirdeklere (PR #22836 ve #19357) dayanıyor. x86 / Vulkan desteği gelince kitaplığa eklenecek.

## Gerçek oyunda denenmesi gerekenler
Kod hazır ve testlerden geçiyor; satışta olan bir oyunda açıp bakmak gerekiyor.
- **Eksik harf için yedek font:** Unity (BepInEx + XUnity, Arial), RPG Maker MV / MZ (Noto Sans) ve Godot 3 (Noto Sans).
  Godot 3 yaması gerçek motorda henüz çalıştırılmadı.
- **BepInEx'siz Unity:** Eksik harfleri oyunun TextMeshPro atlasına doğrudan eklemek; biçim Unity sürümüne göre
  değiştiği için birkaç gerçek oyunla denenerek yapılmalı.
- **Motorlar:** Godot, TyranoScript (NW.js içindeki paket), KiriKiri (`patch.xp3`), WOLF RPG (veritabanı ve arşivi geri
  koyma), Unreal (şifresiz oyunda `~mods` yaması), RPG Maker şifreli arşivleri, Utage / I2 / Naninovel / PlayMaker
  (oyun içi görünüm).
- **RPG Maker MV eklenti komutları:** GabText ve D_TEXT dışında metin taşıyan bir eklenti komutu görülürse
  `engine_rpgmaker.MV_TEXT_COMMANDS` tablosuna eklenir.

## Yalnızca proje sahibinin yapabileceği
- **Kod imzalama:** SmartScreen uyarısını yalnızca güvenilir bir sertifika kaldırır. SignPath Foundation (ücretsiz,
  açık kaynak) başvurusu kabul edilirse sürüm iş akışına imzalama adımı eklenir.
