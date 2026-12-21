<div align="center">

<img src="assets/capri.png" width="96" alt="Capri logosu">

# Capri

**Oyunları yapay zekâyla Türkçeye (ve 16 dile daha) çeviren masaüstü uygulaması.**

![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?logo=windows&logoColor=white)
[![Son sürüm](https://img.shields.io/github/v/release/EmirkanAkin/Capri-Ceviri-Araci?label=son%20s%C3%BCr%C3%BCm&color=dfe86b)](https://github.com/EmirkanAkin/Capri-Ceviri-Araci/releases/latest)
[![Testler](https://github.com/EmirkanAkin/Capri-Ceviri-Araci/actions/workflows/test.yml/badge.svg)](https://github.com/EmirkanAkin/Capri-Ceviri-Araci/actions/workflows/test.yml)

<img src="docs/media/studio.png" width="860" alt="Capri Stüdyo sayfası">

</div>

## Neler yapar?
- **Tek tıkla çeviri:** Oyununu sürükle; motor tanınır, dosyalar yedeklenir, çeviri oyuna yazılır.
- **Oyun bozulmaz:** `{i}`, `[mc]`, `\C[3]`, `<color>` gibi kodlar korunur; fontta olmayan harfler için yedek font
  eklenir; her değişiklik tek tıkla geri alınır.
- **Bulut ya da internetsiz:** Gemini, OpenAI, Claude, DeepL ve 11 bulut motoru daha; ya da bilgisayarında çalışan
  yerel modeller.
- **Önce dene:** Büyük oyunlarda ilk 300 satırı (ya da yalnızca seçtiğin dosyaları) çevirip oyunda bak,
  beğenirsen kaldığı yerden devam et. Karma motorda kısa menü satırları yerel modelle çevrilir, ücret düşer.
- **Düzelt ve paylaş:** Editör sorunlu ve tutarsız satırları (sözlükteki adı kaybedenler dahil) işaretler, toplu
  bul-değiştir yapar, başka modellerle karşılaştırır; kaydedilen değişiklikler adım adım geri alınır. Çevirini yama olarak, Capri'si olmayan arkadaşın için de tek zip olarak paylaşırsın; çeviri belleği
  TMX olarak dışa aktarılır.
- **Ekran çevirisi:** Dosyası çevrilemeyen oyunlarda ekrandaki yazıyı okur. Oyun penceresini seçersen yalnız o
  okunur, altyazının yeri kendiliğinden bulunur, önizlemede düzeltilebilir ve oyun yeniden açılınca hatırlanır.
- **Sade arayüz ve maskot:** Her şey tek bir sol menüde; koyu / açık tema, yazı boyutu ve klavyeyle tam kullanım.
  Maskot Capri ilk açılışta ve her sayfada yol gösterir.

## İndir
1. **[Capri-win64.zip](https://github.com/EmirkanAkin/Capri-Ceviri-Araci/releases/latest/download/Capri-win64.zip)**
   dosyasını indir, istediğin klasöre aç ve **`Capri.exe`**'yi çalıştır. Kurulum gerekmez.
2. **Çeviri motorları**'na bir API anahtarı gir (Gemini'nin ücretsiz anahtarı yeter) ya da **Yerel modeller**'den
   internetsiz bir model indir.
3. Oyununu Stüdyo'ya sürükle ve **Çeviriyi başlat**'a bas.

Güncellemeler uygulamanın içinden gelir. Capri henüz kod imzalı değil; SmartScreen uyarısında
**Ek bilgi → Yine de çalıştır** de.

## Desteklenen oyunlar
| Motor | Ne çevrilir |
| --- | --- |
| **Ren'Py** | `.rpy`, `.rpyc`, `.rpa`; Türkçe font yaması, derleme denetimi |
| **Unity** | Metin dosyaları, Unity Localization, I2, Utage, Naninovel; gerekirse BepInEx ile anlık çeviri |
| **Unreal Engine 4/5** | `.locres` (`.pak` ve IoStore içinde de) |
| **RPG Maker MV / MZ / XP / VX / VX Ace** | Diyaloglar, seçenekler, veritabanı, eklenti metinleri, şifreli arşivler |
| **Godot 3 / 4** | Çeviri tabloları, sahne ve betik metinleri |
| **TyranoScript · KiriKiri · WOLF RPG** | Senaryolar, seçenekler, veritabanı, şifreli arşivler |
| **Diğer** | JSON dil dosyaları, `.srt / .vtt / .ass` altyazılar |

## Görünüm
| Editör | Çeviri motorları |
| --- | --- |
| <img src="docs/media/editor.png" alt="Editör"> | <img src="docs/media/providers.png" alt="Çeviri motorları"> |
| **Ekran çevirisi** | **Maskot Capri ile tur** |
| <img src="docs/media/ocr.png" alt="Ekran çevirisi"> | <img src="docs/media/tour.png" alt="Maskot Capri ile tanıtım turu"> |

## Maskot Capri
<p>
<img src="web/mascot/selam.webp" width="120" alt="Capri selam veriyor">
<img src="web/mascot/bak.webp" width="120" alt="Capri bir yeri gösteriyor">
<img src="web/mascot/kalem.webp" width="120" alt="Capri kalemle düzeltiyor">
<img src="web/mascot/basardik.webp" width="120" alt="Capri seviniyor">
</p>

İlk açılışta, ilk oyunu ekleyince ve her sayfada Capri kısa bir turla neyin nerede olduğunu gösterir. Anlatılana
uyan 30 pozu var; tıklayınca pozu değişir. Turları başlıkların yanındaki **?** ile ya da Rehber'den yeniden
açabilirsin.

## Güvenlik ve gizlilik
- Oyun dosyaları değişmeden önce yedeklenir; Yedekler'den tek tıkla orijinale dönülür.
- Metinler yalnızca seçtiğin motora gider; yerel modellerde bilgisayarından çıkmaz. Capri kullanım verisi toplamaz
  ([gizlilik](PRIVACY.md)).
- Ek araçlar (BepInEx, yerel model ortamı, yedek font…) yalnızca gerektiğinde, onayınla ve resmî kaynaklarından iner.

## Geliştirme
```bash
git clone https://github.com/EmirkanAkin/Capri-Ceviri-Araci.git
cd Capri-Ceviri-Araci
pip install -r requirements.txt     # Python 3.11
pythonw Capri.pyw                   # kaynak koddan çalıştır
python -m pytest -m "not slow"      # testler
python build_exe.py --zip           # dist/Capri-win64.zip
```
Kodun haritası: [docs/KOD_YAPISI.md](docs/KOD_YAPISI.md) · Yol haritası: [docs/YOL_HARITASI.md](docs/YOL_HARITASI.md)

## Lisans
[MIT](LICENSE) · [Üçüncü taraf bildirimleri](THIRD_PARTY_NOTICES.md) · [Değişiklikler](CHANGELOG.md) ·
Yazar: [EmirkanAkin](https://github.com/EmirkanAkin)
