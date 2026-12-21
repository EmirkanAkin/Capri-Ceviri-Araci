# Capri — Yol Haritası

## Maskot
- **Kalan pozların kareleri:** Göz kırpma ve konuşma 30 pozun 6'sında var. Diğer 24 poz için de aynı çizimin göz
  kapalı / ağız açık hâlleri `web/mascot/`'a `<poz>_blink.webp` ve `<poz>_talk.webp` olarak konunca çalışır.

## Ekran çevirisi
- **Kıyas seti:** Ekran çevirisinin doğruluğunu ölçmek için gerçek oyun karelerinden oluşan yerel bir deneme seti.
  Kareler telifli olduğu için depoya konmaz.

## Motorlar ve modeller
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
- **XUnity sayı kalıpları:** Sayısı değişen metinler ("Gold: 1234") yalnızca sayı tutan düzenli ifade olarak
  yazılıyor ve tek değer kayıtları siliniyor; XUnity'nin bunu oyunda birebir eşleşmeden sonra uyguladığı bir oyunda
  görülmeli.
- **Bulut sağlayıcılarında paralel istek:** Aynı anda 3 istek (Groq / Cerebras 2, kendi sunucun 1); gerçek OpenAI,
  Claude ve DeepL anahtarlarıyla hız sınırına takılmadan hızlandığı ölçülmeli.
- **Karma motorda yerel LLM:** Kısa satırlar dahili yerel modelle (MiLMMT / Hy-MT2) ya da Ollama ile çevrilebiliyor;
  kurulu bir modelle hız ve menü sözcüklerinin doğruluğu ölçülmeli.
- **Addressables paketindeki metinler oyunda:** İkili katalogla (`catalog.bin`) gelen ya da çok büyük paketlerdeki metinler
  XUnity ile gösteriliyor; Naninovel'in bu yoldan yakalanması gerçek bir oyunda açılıp denenmeli. İkili katalogda CRC
  kaydını kapatmak çözülürse bu paketler de yerinde yazılabilir.
- **Unity'de dosya seçimi:** Sahne adları BuildSettings'ten okunuyor (tek paketli oyunda data.unity3d'nin içinden); gerçek bir oyunda
  adların doğru dosyaya düştüğü görülmeli.
- **Pencere yakalama:** Seçilen pencere PrintWindow ile okunuyor; çizimi boş dönen (özel tam ekran DirectX) oyunlarda
  ekrandaki yerine düşülüyor. Farklı oyunlarda denenmeli.

## Yalnızca proje sahibinin yapabileceği
- **Kod imzalama:** SmartScreen uyarısını yalnızca güvenilir bir sertifika kaldırır. SignPath Foundation (ücretsiz,
  açık kaynak) başvurusu kabul edilirse sürüm iş akışına imzalama adımı eklenir.
