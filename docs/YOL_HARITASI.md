# Capri — Yol Haritası

## Sıradaki
- **Dosya ya da bölüm seçerek çevirme:** Deneme çevirisi şimdilik ilk 300 satırı çeviriyor. Analizde dosya / bölüm
  listesi gösterilip yalnızca seçilenler çevrilebilir.
- **Sözlükle tutarlılık:** "Tutarsız" sekmesi bugün aynı cümlenin farklı çevirilerini topluyor. Sözlükteki terime
  uymayan ve korunması gereken karakter adının çevrildiği satırlar da aynı sekmeye gelecek.
- **Editörde geri al geçmişi:** Bul ve değiştir, tek tıkla birleştirme ve TMX içe aktarma gibi toplu işlemler
  kaydedildikten sonra da adım adım geri alınabilsin.
- **Kısa satır motorunu seçme:** Karma motor kısa satırlar için OPUS'u (Türkçe/İngilizce) ya da NLLB'yi kendisi
  seçiyor. Yüklü bir yerel LLM de seçilebilsin.

## Maskot
- **Kalan pozların kareleri:** Göz kırpma ve konuşma 30 pozun 6'sında var. Diğer 24 poz için de aynı çizimin göz
  kapalı / ağız açık hâlleri `web/mascot/`'a `<poz>_blink.webp` ve `<poz>_talk.webp` olarak konunca çalışır.

## Ekran çevirisi
- **Kıyas seti:** Ekran çevirisinin doğruluğunu ölçmek için gerçek oyun karelerinden oluşan yerel bir deneme seti.
  Kareler telifli olduğu için depoya konmaz.
- **Seçili pencereyi hatırlama:** Oyun penceresi seçimi oturum boyunca geçerli. Oyun yeniden açılınca pencere başlığına
  göre kendiliğinden seçilebilir.
- **Altyazı alanı önizlemesi:** "Altyazıyı bul" bulduğu alanı hemen izlemeye alıyor. Önce pencere görüntüsü üzerinde
  gösterip kenarlarını sürükleyerek düzeltmeye izin verebilir.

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
- **Addressables paketindeki metinler oyunda:** İkili katalogla (`catalog.bin`) gelen ya da çok büyük paketlerdeki metinler
  XUnity ile gösteriliyor; Naninovel'in bu yoldan yakalanması gerçek bir oyunda açılıp denenmeli. İkili katalogda CRC
  kaydını kapatmak çözülürse bu paketler de yerinde yazılabilir.
- **Pencere yakalama:** Seçilen pencere PrintWindow ile okunuyor; çizimi boş dönen (özel tam ekran DirectX) oyunlarda
  ekrandaki yerine düşülüyor. Farklı oyunlarda denenmeli.

## Yalnızca proje sahibinin yapabileceği
- **Kod imzalama:** SmartScreen uyarısını yalnızca güvenilir bir sertifika kaldırır. SignPath Foundation (ücretsiz,
  açık kaynak) başvurusu kabul edilirse sürüm iş akışına imzalama adımı eklenir.
