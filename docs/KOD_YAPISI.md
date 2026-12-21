# Kod yapısı

Capri iki parçadan oluşur: Python tarafı (`src/`) oyun dosyalarını okuyup yazar ve çeviriyi yapar, web arayüzü (`web/`)
pywebview penceresinde çalışır. Arayüz Python'a yalnızca `src/app_modern.py` içindeki `CapriBridge` köprüsünden ulaşır.

```
Capri.pyw            uygulamayı başlatır (src/app_modern.py)
build_exe.py         PyInstaller ile dist/Capri-win64.zip üretir
src/                 uygulama kodu (aşağıda)
web/                 arayüz: index.html, app.js, app.css, i18n.js, OCR pencereleri, mascot/ görselleri
data/                sözlükler (glossary*.json, terms.json) ve hazır arayüz dilleri (ui_lang/)
assets/              simge ve bildirim sesleri
tests/               pytest testleri; tests/data küçük örnek oyun dosyaları
docs/                yol haritası, optimizasyon denetimi, README görselleri (media/)
```

Kullanıcı verisi (`portable_cache/`), indirilen modeller (`model*/`, `models_llm/`), çalışma ortamları (`runtime/`,
`tools/`) ve derleme çıktıları (`dist/`, `build/`) depoya girmez (bkz. `.gitignore`).

## src/

**Uygulama**

| Modül | Görevi |
|---|---|
| `app_modern.py` | Pencere, arayüz köprüsü (`CapriBridge`), proje akışı, çeviri kuyruğu |
| `paths.py` | Uygulama klasörleri (taşınabilir önbellek, kaynaklar) |
| `library.py` | Proje kütüphanesi ve oyun kapakları |
| `game_scanner.py` | Bilgisayardaki oyunları bulma (Steam, Epic, özel klasörler); oyun açık mı (running_under) |
| `backup_system.py` | Yazmadan önce yedek alma ve geri yükleme; yarım kalan yedeği, yarıda kesilen yazmayı ve oyun güncellemesini tanıma |
| `fileio.py` | Güvenli (atomik) dosya yazma ve diske işlenmiş kopyalama |
| `progress.py` | Süre tahmini |
| `updater.py` | Güncelleme denetimi ve uygulama |
| `user_errors.py` | Hataları kullanıcının anlayacağı dile çevirme |
| `secrets_store.py` | API anahtarları için Windows Kimlik Bilgisi Yöneticisi |
| `single_instance.py` | Aynı kurulumun ikinci penceresini engelleme |
| `taskbar.py` | Görev çubuğu simgesinde ilerleme |
| `patch_safety.py` | Başkasından gelen `.capripatch` dosyalarının denetimi |
| `i18n.py`, `i18n_en.py`, `languages.py` | Arayüz dili ve desteklenen hedef diller; dile göre büyük / küçük harf (Türkçede i ↔ İ); oyunun dil seçim listesindeki adlar (language_names: modele gitmez, kaynak dilin adı hedef dilin adı olur) |

**Çeviri**

| Modül | Görevi |
|---|---|
| `engine_common.py` | Ortak motor: OPUS-MT / NLLB (CTranslate2 veya PyTorch), önbellek, etiket koruma, nidalar, yazı tipi harf denetimi (FontChecker) |
| `font_tables.py` | Yazı tipi dosyası okuyucu (TTF / OTF / WOFF): tablolar, karakter → glif (cmap), harf genişlikleri (hmtx); harf denetimi ve satır ölçüsü bunu kullanır |
| `providers.py` | Çeviri sağlayıcıları (yerel modeller, Ollama, Gemini, OpenAI) ve model indirme; bulut çevirisi (translate_with_cloud: paralel istekler, cloud_parallel) |
| `cloud_providers.py` | Ek bulut sağlayıcıları |
| `local_llm.py` | Dahili yerel model sunucusu (llama-server + GGUF); satır satır çeviren modellerde satırlara bölünmüş cümleyi birlikte çevirme |
| `gpu_runtime.py` | OPUS-MT / NLLB çalışma ortamının (CTranslate2, cuBLAS, PyTorch) kurulumu |
| `text_fit.py` | Metin kutusuna sığma: genişlik ölçüsü (RPG Maker MV/MZ'de oyunun yazı tipi dosyasından harf genişlikleri), RPG Maker mesajlarının pencereye göre satır / sayfa düzeni (eklentilerin pencere ayarları dahil), sabit satırlı mesajlara dağıtma; kendiliğinden kaydırmayan motorlarda (WOLF) kaynaktan ölçülen genişlik / satır sayısına kaydırma |
| `translation_check.py` | Çıktı denetimi: başka alfabe karışan ya da kaynak dilde kalan satırlar başka modelle yeniden çevrilir; bozulmuş sözcük (ek uyumu, harfi değişmiş ad, oyun sözlüğünde tek seferlik eş) içeren satırlar yeniden istenir; ek uyumu bozukluğu kurala göre onarılır (repair_suffixes); model başına hata oranı (sık bozan model sona); çevrilemeyen satırların sondaki küçük partili yeniden denemesi (RETRY_BATCH), nedenleri (`Failed` kümesi, failure_summary) |
| `coverage_scan.py` | Motordan bağımsız "gözden kaçan metin" taraması: oyunun dosyalarında olup çeviriye alınmayan kaynak dil cümleleri (analizde ve çeviri sonunda) |
| `text_discovery.py` | Çevrilecek metni bulma: cümle puanı, kanal kararı, oyunun okuduğu metin dosyaları, iki dilli dizgiler, kapsam denetimi (motordan bağımsız) |
| `translation_plan.py` | Çeviri planı: deneme sınırı, dosya seçimi (`exclude`), karma motor ve bağlam; bütün çeviri yolları modele göndermeden önce uygular |
| `editor_tools.py` | Editör araçları: bul ve değiştir (etiketlere dokunmaz), tutarlılık grupları, TMX alışverişi (sözlük terimi grupları `app_modern.TermRules.groups`) |
| `standalone_patch.py` | Capri'siz yama: değişen/eklenen dosyalar + uygulama ve geri alma betikleri (zip) |
| `font_preview.py` | Font önizlemesi: hedef dilin örnek satırı oyunun fontuyla (ve yedek fontla) |
| `fallback_font.py` | Eksik harfler için yedek font (Noto Sans): sabit sürümden doğrulamalı indirme |
| `ocr.py` | Ekran çevirisi (OCR), pencere takibi, pencere seçip yalnız onu yakalama, altyazı alanını bulma ve pencereye oranla saklama (clean_area, area_pixels) |
| `subtitles.py` | Altyazı dosyaları (.srt, .vtt, .ass) |

**Oyun motorları** — her motorun `engine_*.py` dosyası analiz, çıkarma ve yazmayı yürütür; yanındaki modüller dosya
biçimlerini okur.

| Motor | Modüller |
|---|---|
| Ren'Py | `engine_renpy.py` |
| RPG Maker | `engine_rpgmaker.py`, `rgss_archive.py`, `rgss_marshal.py` (XP / VX / VX Ace), `rgss_scripts.py` (XP / VX / VX Ace Ruby betiklerindeki metinler), `rpgm_fonts.py` (MV / MZ yedek font), `rpgm_scripts.py` (eklenti dosyalarındaki ve olay betiklerindeki metinler), `rpgm_slots.py` (MV / MZ veri dosyalarındaki metin yerleri; mesajlar tek birim), `rpgm_plugin_meta.py` (eklenti parametre / komut türleri), `rpgm_coverage.py` (kapsam denetimi) |
| Unity | `engine_unity.py` (oyun kodunun çalışırken ürettiği gün / ay adları dahil), `unity_typed.py` (tip bilgisiyle bileşen metinleri; Addressables paketleri dahil), `unity_i2.py`, `unity_localization.py`, `unity_naninovel.py` (senaryolar, arayüz belgeleri, değişkenli satır taslakları), `unity_utage.py`, `unity_bepinex.py` (XUnity çeviri dosyası ve ayarı; Passthrough uç noktası), `bepinex_installer.py`, `unity_xunity.py` (XUnity dosya biçimi, düzenli ifade satırları, büyük/küçük harf biçimleri, oyunda görülüp çevrilmemiş metinler, sayısı değişen metinlerin kalıpları, oyunda hazır çeviri paketi) |
| Unreal | `engine_unreal.py`, `unreal_pak.py` |
| Godot | `engine_godot.py`, `godot_formats.py`, `godot_script.py` |
| TyranoScript / KiriKiri | `engine_kag.py`, `kag_script.py` |
| WOLF RPG Editor | `engine_wolf.py`, `wolf_archive.py`, `wolf_formats.py` |
| Genel JSON | `engine_json.py` |
| Ortak arşivler | `archives.py` (zip, package.nw, app.asar, xp3) |

## tests/

`tests/test_<modül>.py` dosyaları tek bir modülü sınar (`test_engine_renpy.py`, `test_wolf_archive.py` gibi). Birden
çok modülü uçtan uca sınayan özellik testleri konusuna göre toplanır: `test_features.py` (bulut çevirisi, editör,
yama paylaşımı), `test_ux.py` (hata yolları, süre tahmini, analiz), `test_quality_tools.py` (düzeltme belleği, sığma
denetimi, kuyruk), `test_resume.py` (denemeden sonra devam etme ve orijinale dönme, dosyaya yazan her motorda),
`test_roadmap.py` ve `test_roadmap2.py` (yol haritasından gelen özellikler). Arayüz testleri
(`test_ui_headless.py`) pencereyi gizli açar; ekranı, fareyi ya da klavyeyi kullanmaz.
