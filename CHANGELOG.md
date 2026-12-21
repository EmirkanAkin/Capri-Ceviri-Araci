# Capri — Değişim Günlüğü

## [1.1.2] - 2026-12-21
### Yedekler
- **Oyun güncellendikten sonra yeniden çeviri çalışıyor.** Dosyaları yerinde değişen motorlarda mağaza güncellemesinin
  ardından "Çeviriyi yeniden uygula" her seferinde "Orijinal yedek yok" diye duruyordu; güncelleme henüz fark
  edilmediyse eski sürümün dosyaları yenisinin üzerine yazılıyordu. Artık yeni sürüm kaynak oluyor ve yedekleniyor;
  güncellemenin dokunmadığı dosyalar önce orijinaline dönüyor. Editördeki "Uygula" ve "Orijinale dön" de
  güncellenmiş oyuna eski dosyaları geri getirmiyor.
- **Elektrik kesintisine dayanıklı.** Yedek diske işlenmeden oyun dosyaları değiştirilmiyor; yarım kalan yedek
  listede görünmüyor. Çeviri oyuna yazılırken bilgisayar kapanırsa "Kaldığı yerden devam et" yarım dosyaları tanıyıp
  önce orijinalleri geri yüklüyor (eskiden yarım dosyalar "orijinal" diye yedekleniyordu). RPG Maker ve Unity
  dosyaları tek adımda yerine konuyor, yarım dosya kalmıyor.
- **"Orijinale dön" denemeden sonra da gerçekten orijinale dönüyor.** Unity'de deneme çevirisinin ardından devam edilince
  yarı çevrilmiş dosyalar "orijinal" diye yeniden yedeklenebiliyor, geri yükleme bazı satırları Türkçe bırakıyordu.
- **Oyun açıkken "Orijinale dön" yarıda kalmıyor.** Dosyalardan biri kullanımdaysa hiçbirine dokunulmuyor ve oyunun
  kapatılması isteniyor. Oyun açıkken çeviri başlatılırsa da baştan uyarılıyor (dosyaları yerinde değişen motorlarda).
- **Disk yeri önce denetleniyor.** Yedek sığmayacaksa kopyalama hiç başlamıyor.
- **İlk yedek hep en eski kalıyor.** Sonradan dosya eklenen yedek listede yeni görünmüyor; aynı saniyede alınan iki yedek
  birbirinin üzerine yazılmıyor. Unity'de baştan çevirirken ilk kez değişecek dosyalar da orijinal yedeğe ekleniyor.

### Çeviri kalitesi
- **Denemeden sonra devam ederken satırlar iki kez çevrilmiyor.** Dosyaları yerinde değişen motorlarda (TyranoScript,
  KiriKiri, WOLF, RPG Maker, Godot, Unity) "İlk 300 satırı dene"den sonra "Kaldığı yerden devam et" denince oyuna
  yazılmış deneme çevirileri yeniden kaynak sayılıyor ve bir kez daha çevriliyordu ("TR(TR(…))", önbelleğe Türkçe
  kaynaklar). Artık devam etmeden önce orijinal dosyalar sessizce geri yükleniyor. Oyun bu arada güncellendiyse eski
  yedek yeni dosyaların üzerine yazılmıyor; yeni dosyalar yedeklenip çevriliyor. Yedek alma kapalıysa oyunda duran
  çeviriler tanınıp yeniden gönderilmiyor.
- **Dil seçim listeleri her motorda doğru adlandırılıyor.** Oyunda tek başına duran en az iki farklı dilin adı varsa
  ("English", "日本語" ya da Naninovel'deki gibi "English", "Japanese") bu bir dil listesidir ve adlar modele
  gönderilmez. Çeviri kaynak dilin yerine yazıldığından o dilin seçeneği artık çeviriyi açar ve adı hedef dilin kendi
  adı olur ("English" → "Türkçe"; Japonca oyunda "日本語" → "Türkçe"). Daha önce bu adlar "İngilizce" diye
  çevriliyordu. Diğer dillerin kendi adları ("日本語", "Español") olduğu gibi kalır. Oyun Türkçeyi zaten sunuyorsa
  ("Türkçe" ya da "Turkish") kaynak dilin adına dokunulmaz; menüde iki "Türkçe" seçeneği olmaz. Tek bir "English" (ör. ders adı) normal çevrilir. Unity (XUnity dahil) de
  artık bu kuralı kullanıyor; çeviri belleğindeki eski "İngilizce" karşılığı da düzeltiliyor. Türkçeyi ayrı bir dil
  olarak ekleyen Ren'Py'de "English" seçeneği İngilizce kalır. XUnity çeviri dosyasında artık çevrilmeyen bir metnin
  eski çevirisi siliniyor.
- **Ek uyumu bozuklukları kurala göre düzeltiliyor.** "utaniyorum" → "utanıyorum", "söyliyordum" → "söylüyordum",
  "boşalacak misin" → "boşalacak mısın": "-iyor"un ve soru ekinin ünlüsü Türkçe ünlü uyumuna göre onarılıyor; hem yeni
  çeviriler hem önbellekteki eski çeviriler (yeniden çevirmeye ve API'ye gerek kalmadan). Uzatılmış ünlemlere,
  şapkalı ünlülü ("mahkûm") ve okunuşu belirsiz büyük harfli yabancı sözcüklere ("Slime mı") dokunulmuyor.
- **Çıktı denetimi.** Çevrilen her satır denetleniyor: kaynakta olmayan başka bir alfabe (Latin harfine benzeyen Kiril
  harfleri dahil Kiril, Arapça, Korece…) ya da kaynak dilde kalmış bir cümle varsa satır başka bir modelle yeniden
  çevriliyor; ikinci yanıt da bozuksa kabul edilmiyor. Model başına hata oranı tutuluyor, sık bozan model sona iniyor.
- **Gemini modelleri kaliteye göre sıralanıyor.** Ölçümde uydurma / bozuk kelime üreten modeller (en yeni lite ve
  `-latest` takma adı) sona alındı; yedeğe geçilen model artık listenin başına taşınmıyor. Seçilen model bunlardansa
  önce kaliteli model kullanılıyor ve günlükte "Otomatik" öneriliyor. Artık sunulmayan 2.5-flash-lite varsayılanlardan
  çıktı.
- **Talimat yenilendi.** Türkçe yazım kuralları, uydurma kelime yasağı, özel adlara kesme işareti, konuşma dilinde
  standart yazım ("oluyo", "bi'" değil "oluyor", "bir"), çok satırlı mesajı bütün olarak çevirme, konuşmacı
  etiketlerinde rol adlarını çevirme.
- **Bozulmuş sözcük denetimi.** Modelin harflerini karıştırdığı sözcükler yakalanıyor: Türkçe ek uyumu bozuk
  biçimler ("yutiyor", "görünuyor", "kötü mi", "güçlü miyim"), cümle içindeki bir adın bir iki harfi değişmiş eşi
  ("Marianne" → "Merianne") ve oyunda sık geçen bir sözcüğün tek seferlik ünlüsü bozulmuş eşi ("araba" → "ereba"). Bu
  satırlar başka modelle yeniden isteniyor; daha az bozuk olan çeviri alınıyor. Önbellekte ek uyumu bozuk duran eski
  çeviriler de yenileniyor. Gemini ve bulut sağlayıcılarda çalışıyor.
- **Etiketi bozulan satır da yeniden isteniyor.** Toplu yanıtta boş dönen ya da etiketi / yer tutucusu bozulan satır
  doğrudan çevrilmedi sayılmıyor, başka modelle bir kez daha çevriliyor (Gemini ve bulut sağlayıcılar).
- **Çevrilemeyen satırlar sonda bir kez daha deneniyor.** Bir partide geçici bağlantı / sunucu hatası ya da partiyi
  bozan tek bir satır yüzünden düşen satırlar, çeviri bitince 8'lik küçük partilerle yeniden isteniyor (Gemini ve bulut
  sağlayıcılar; birden fazla API anahtarında paralel). İçerik filtresine tek başına takılan satır yeniden istenmiyor
  (kota boşa gitmesin). Bağlantı kesintisinde parti artık yarıya, çeyreğe bölünüp tekrar tekrar denenmiyor (40
  satırlık bir parti 79 isteğe çıkıp dakikalarca bekletiyordu); satırlar sondaki turda isteniyor. Yine de
  çevrilemeyen satırların nedeni günlükte sayılarıyla yazıyor: içerik filtresi, geçersiz yanıt, etiket bozuk, dil /
  alfabe denetimi, bağlantı / sunucu hatası. Satırların çoğu içerik filtresine takıldıysa sonuç bildirimi yeniden
  denemeyi değil, editörde elle çevirmeyi ya da başka bir sağlayıcıyı öneriyor. Bildirim kaynak dil İngilizce değilse
  de "İngilizce kaldı" diyordu; artık "kaynak dilde kaldı" diyor.
- **Bulut sağlayıcılarında paralel çeviri.** OpenAI, Claude, DeepL, DeepSeek, Mistral, Google / Microsoft Translator
  ve diğer bulut sağlayıcılarında partiler artık aynı anda 3 istekle gidiyor (önce tek tek gidiyordu; büyük bir oyun
  saatler sürebiliyordu). Ücretsiz kotası dar olan Groq ve Cerebras'ta 2, kendi sunucunda (LM Studio, vLLM) 1 istek.
  Denetim, yeniden sorma ve kayıt sırayla yapılıyor; Durdur'a basınca sıradaki partiler gönderilmiyor.
  Süre tahmini de bu paralelliği hesaba katıyor.
- **RPG Maker'da kaynak dil algılanıyor** (ayar "Otomatik" ise); önceden İngilizce varsayılıyordu.
- **Önbellekteki bozuk çeviriler yenileniyor:** denetimden geçmeyen eski çeviriler yeniden çevriliyor. Sözlük ve nida
  sonuçları da önbelleğe yazılıyor (süre tahmini çeviriden sonra "kalan 1" göstermiyor).
- **Yerel modeller:** satır satır çeviren modellerde (MiLMMT, HY-MT) satırlara bölünmüş cümle birlikte çevrilip aynı
  satır düzenine bölünüyor; etiket, köşeli başlık ve noktalı satırlar ayrı kalıyor.

### Ren'Py
- **Dosya seçerek çeviri.** "Dosya seç" oyunun betik dosyalarını (açık ve RPA içindeki) boyutlarıyla listeliyor;
  yalnızca seçilenlerin satırları çevriliyor (ör. önce ilk bölüm). Seçilmeyen dosyaların satırları "bekliyor"
  işaretiyle kalıyor ve proje "Kaldığı yerden devam et" durumuna geçiyor; devam edince yalnızca kalanlar gönderiliyor.
  Seçilen bir dosyada da geçen satırlar ve oyunun ortak menü metinleri her zaman çevriliyor.
  Ücretli sağlayıcıda maliyet sorusu, gösterilen tutarın oyunun tamamı için olduğunu söylüyor.
- **İngilizce kalan satırlar artık bir sonraki çeviride yeniden deneniyor.** Çevrilemeyen satır oyunun çeviri
  dosyasına kaynağıyla ama işaretsiz yazılıyordu; dosyada dolu göründüğü için sonraki çevirilerde hiç denenmiyor ve
  kalıcı olarak İngilizce kalıyordu (günlük "yeniden denenecek" dese de). Artık "bekliyor" işaretiyle yazılıyor ve bir
  sonraki çeviride gönderiliyor. Eski sürümlerin bu şekilde bıraktığı satırlar da (kaynağıyla birebir aynı, en az üç
  sözcüklü ve çeviri belleğinde olmayan) bulunup çevriliyor. Model bir satırı bilerek aynen bıraktıysa satır bellekte
  olduğu için yeniden sorulmuyor. Önbellekte kaynak dilde kalmış eski çeviriler de yenileniyor. Editörde düzeltilen
  satırın işareti kalkıyor.

### Unity
- **Oyun kodunun ürettiği gün / ay adları çevriliyor.** "Monday", "Sat", "January" gibi adlar hiçbir oyun dosyasında
  yazmaz; oyun kodu çalışırken .NET'ten üretir, metin bulma onları göremiyordu ve İngilizce kalıyordu. Oyunun kendi
  kodu bu tarih işlevlerini kullanıyorsa karşılıkları (Windows'un yerel ayar verisinden, her hedef dilde doğru) XUnity
  çeviri dosyasına ekleniyor.
- **Oyun kodunun büyük / küçük harfe çevirdiği metinler çevriliyor.** Arayüzler kısa metinleri çoğu zaman kodda
  büyük ya da küçük harfe çevirir ("Wednesday" → "WEDNESDAY", "LOG" → "log", "Q. LOAD" → "Q. Load"). XUnity yalnızca
  birebir eşleştiği için bunlar İngilizce kalıyordu. Kısa, tek satırlık metinlerin BÜYÜK, küçük ve Baş Harfli
  hâlleri de hedef dilin harf kuralıyla (Türkçede i → İ) yazılıyor. Oyunda doğrulandı.
- **Oyunda görülen ama çevrilmemiş metinler toplanıyor.** XUnity artık "Passthrough" uç noktasıyla kuruluyor:
  çevirisi olmayan bir metin ekranda olduğu gibi kalıyor ama çeviri dosyasına kaydediliyor (internete bağlanmaz).
  Oyun dosyalarından çıkarılamayan ya da oyun kodunun ürettiği metinler ("Summary", "Ultra", "Version: 1.0") böylece
  birikiyor ve Capri bir sonraki çeviride bunları da çeviriyor. Geliştirici menüsündeki senaryo yolları, ekran
  çözünürlükleri, "Lorem ipsum" yer tutucuları ve hedef dilde olan metinler alınmıyor. Analiz ekranı böyle birikmiş
  metin varsa sayısını gösteriyor (oyunu her açışında yeniden sayıyor; aynen bırakılmış çeviriler sayılmıyor) ve
  yanında bir Çevir düğmesi çıkıyor.
- **Sayısı değişen metinler tek kalıpla çevriliyor.** Oyun sayıyı değiştirdikçe ("Gold: 1234", "Gold: 1250", "Day 3")
  XUnity her değeri ayrı kaydediyordu; her biri ayrı çevriliyor, oyunda bir sonraki değer yine İngilizce görünüyordu.
  Artık sayı yerine yer tutucu konan kalıp ("Gold: {0}" → "Altın: {0}") bir kez çevriliyor ve XUnity'ye yalnızca sayı
  tutan bir düzenli ifade olarak yazılıyor; her sayıda çalışıyor. Harfe bitişik rakamlar ("2nd", "MP3") ve yalnızca
  sayıdan oluşan metinler kalıba alınmıyor.

### RPG Maker
- **Harita seçerek çeviri.** "Dosya seç" veri dosyalarını harita adları ve satır sayılarıyla listeliyor; yalnızca
  seçilen haritaların (ya da veritabanı dosyalarının) satırları çevriliyor, kalanı oyunda özgün kalıyor ve
  "Kaldığı yerden devam et" ile çevriliyor.
- **Satırlar oyunun kendi yazı tipiyle ölçülüyor (MV/MZ).** Pencere genişliği eskiden her harfi yazı boyunun
  yarısı sayarak kestiriliyordu; orantılı yazı tipli oyunlarda kaynak satırlar pencereyi aşıyormuş gibi görünüyor,
  Capri de oyunun kendisi kaydırdığını sanıp uzayan çeviriyi bölmüyordu (çeviri pencereden taşıyordu). Artık oyunun
  yazı tipi dosyası (TTF / OTF / WOFF; MV gamefont.css, MZ System.json) okunuyor ve her harfin gerçek genişliği
  kullanılıyor; dosya okunamazsa eski kestirime dönülüyor.
- **Mesajlar tek birim.** MV / MZ'de bir mesajın satırları (101 + 401, kayan yazı 105 + 405), XP / VX / VX Ace'te mesaj
  satırları birlikte çevriliyor; satırlara bölünmüş cümleler parça parça çevrilmiyor. Yazarken çeviri MV / MZ'de pencere
  genişliğine göre satırlara ve gerekirse yeni sayfalara bölünüyor; satır sayısı değişemeyen XP / VX / VX Ace'te satırlara
  dengeli dağıtılıyor. Eski satır satır önbellek kullanılmaya devam ediyor; diyaloglar bir kez bütün mesaj olarak
  yeniden çevrileceği için o çeviride daha çok kota harcanır.
- **Konuşmacı adları tutarlı.** Mesaj başındaki `\name[…]`, satır başı `\name[…]` ve "Ad:" etiket satırı ayrı
  çevriliyor; aynı ad her yerde aynı.
- **Pencere ölçüsü eklentilerden okunuyor.** Mesaj penceresinin genişliğini, yazı boyutunu ya da satır sayısını
  değiştiren etkin eklentiler okunuyor. Denenen oyunda pencereden taşan satırı olan mesaj 1.152'den 221'e indi; kalanlar
  orijinalde de aynı genişlikte ya da çevrilmemiş satırlar. Kaynağı pencereyi aşan mesaj, sayfa sayısı artmıyorsa yine
  bölünüyor.
- **MV eklenti komutlarında metin.** Metin taşıyan eklenti komutu artık oyunun bütün komutlarına bakılarak bulunuyor
  (komut adı + metnin başladığı argüman bir kanal; değerlerin en az yarısı cümle olmalı). Sahne / poz komutları, çağrı
  sözdizimi ve eklenti kodunda karşılaştırılan alt komutlar çevrilmiyor. "・" ile tek argümana birleştirilmiş metinler
  bölünmeyen boşlukla yazılıyor; eklenti metni kesmeden okuyor.
- **Oyunu bozan çeviriler önlendi.** Eklentinin `@type` ile bildirdiği seçenek / sayı / dosya / kimlik değerleri ve
  eklenti kodunda karşılaştırılan değerler hiçbir zaman çevrilmiyor. Veri dosyalarında yalnızca okunan yerlere
  yazılıyor; eski sürümlerin olay adı, eklenti seçeneği gibi yerlere yazdığı çeviriler özgününe döndürülüyor.

### WOLF RPG
- **Satır kaydırma.** WOLF metni kendisi kaydırmadığı için çeviri, aynı yerdeki kaynak metinlerin satır genişliğine
  göre kelime sınırından kaydırılıyor; yedeği olmayan, önceden çevrilmiş oyunlarda da (çeviri belleğinden).
  WOLF 2.x (Shift-JIS) dosyaları ı / ş / ğ harflerini taşıyamadığı için bunlar en yakın harfle yazılıyor.
- **Önceden çevrilmiş oyunda dize değişkenleri de kaydırılıyor.** Kaynak dilde olmadığı için seçimden düşen, oyunda
  yerinde duran çeviriler (ör. dize değişkenine yazılıp mesajla gösterilen diyaloglar) çeviri belleğinden tanınıp
  kaydırılıyor ve yazılıyor; eski bir sürümün kaydırdığı metinler de boşluk farkına rağmen tanınıyor. Denenen oyunda
  pencereden taşan 1.779 metin 0'a indi.
- **Satır sayısı da sınırlanıyor.** Kaydırılan metin pencerenin satır sayısını aşacaksa genişlik, oyunun gösterdiği
  geniş satırlara (%98) kadar artırılıyor; yine sığmayan metinler editörde "Kutuya sığmayabilir" olarak işaretleniyor ve
  "İncelenmelileri düzelt" ile kısaltılabiliyor. Kısaltma önerileri satır sonu farkı yüzünden reddedilmiyor.

### Arayüz
- **Dosya seçerek çeviri bütün dosya tabanlı motorlarda.** Ren'Py ve RPG Maker'ın yanında WOLF RPG, Godot, TyranoScript
  ve KiriKiri'de de "Dosya seç" ile yalnızca seçilen senaryo / veri dosyaları çevriliyor; kalanı "Kaldığı yerden
  devam et" ile.
- **Unity'de de dosya seçerek çeviri.** Liste sahneleri adlarıyla (ör. level3 — Bölüm 1), metin varlıklarını ve
  StreamingAssets dosyalarını tek tek satır sayılarıyla gösteriyor. Oyunun bütün verisi tek pakette (data.unity3d)
  olsa da sahneler ayrı ayrı seçiliyor. Büyük oyunda dosyalar okunurken düğme bunu gösteriyor.
- **Kısa satır motoru seçilebiliyor.** Karma motor açıkken Gelişmiş ayarlar'da kısa satırları çevirecek yerel motor
  seçiliyor: kendiliğinden (OPUS-MT, yoksa NLLB), OPUS-MT, NLLB, dahili yerel model (kuruluysa hızlı tek satır modeli
  MiLMMT / Hy-MT2) ya da Ollama. Seçilen motor hazır değilse kısa satırlar da bulutla çevriliyor ve günlüğe yazılıyor.
- **Editörde geri al geçmişi.** Kaydedilen değişiklikler (elle düzenleme, bul ve değiştir, "Hepsini bununla eşle", TMX /
  tablo / yama içe aktarma, "İncelenmelileri düzelt") son 20 adıma kadar "Geri al" ile tek tek geri alınabiliyor. O adımdan
  sonra yeniden değişen satırlara (ör. yeni çeviri) dokunulmuyor; düzeltmeyle inceleme listesinden düşen satırlar geri
  geliyor.
- **Tutarsız sekmesinde sözlük terimleri.** Sözlükteki bir ad ya da terim kaynakta geçip çeviride yoksa o satırlar
  terim başına gruplanıp "Tutarsız" sekmesinin başında listeleniyor ("Sözlük: Elena → Elena · 2 satırda çeviride yok").
  "Sözlükle düzelt" yalnızca o gruptaki satırları sohbet modeline düzelttiriyor. Sözlük değişince liste yenileniyor.
- **Oyun açıkken çevrildiyse uyarı.** Oyunlar çeviriyi açılırken yüklediği için açık oyunda yeni çeviri görünmez;
  çeviri bittiğinde oyun hâlâ çalışıyorsa Capri oyunu kapatıp yeniden açmanı söylüyor.
- **Sürükle-bırakla oyun ekleme anında.** Bırakılan dosyanın yolu pywebview'in DOM olay dinleyicisiyle alınıyordu; bu
  dinleyici sürükleme boyunca her olayı sayfanın bütün öğe ağacıyla birlikte JSON'a çevirip gönderdiği için oyun ancak
  45-50 saniye sonra açılıyordu. Artık yalnızca bırakılan dosyalar WebView2'nin dosya kanalıyla gönderiliyor.
- **Tanıtım turu:** hedef öğe sonradan büyüdüğünde ya da sayfa geçişi bittiğinde vurgu çerçevesi öğeyi izliyor.

### Ekran çevirisi
- **Altyazı alanı izlemeden önce görülüp düzeltiliyor.** "Altyazıyı bul" artık oyun penceresinin görüntüsünü açıyor;
  bulunan alan sürüklenerek, köşelerinden çekilerek ya da ok tuşlarıyla ayarlanıyor ve orada okunan yazı hemen
  görünüyor. Altyazı bulunamazsa hata vermek yerine kutu elle yerleştiriliyor. Alan o pencere için hatırlanıyor: oyun
  yeniden açıldığında ya da çözünürlüğü değiştiğinde aynı yer öneriliyor.
- **Seçilen oyun penceresi hatırlanıyor.** Pencerenin başlığı ayarlara yazılıyor; oyun kapanıp yeniden açılınca
  (Capri yeniden başlatılsa da) aynı başlıklı pencere kendiliğinden seçiliyor. Başlıkta yalnızca sayılar (FPS, sürüm)
  değiştiyse de bulunuyor; birden çok aday varsa hiçbiri seçilmiyor.

### İç yapı
- **Tek yazı tipi okuyucu.** Yazı tipi harf denetimi ve satır ölçüsü aynı okuyucuyu (`font_tables`) kullanıyor. Harf
  denetimi daha önce WOFF dosyalarını çözemiyor ve bütün harfleri eksik sayıyordu (RPG Maker MZ'nin varsayılan yazı
  tipi WOFF); artık doğru okunuyor.
- Dil adı tanıma ve dile göre büyük / küçük harf dönüşümü `languages.py`'de toplandı.
- Bozulmuş sözcük denetimi 7 kat hızlandı: her satırda oyunun bütün sözlüğü taranmıyor, sık geçen sözcükler ünsüz
  iskeletine göre dizinleniyor (sonuçlar aynı; büyük bir oyunda çeviri başına ~15 sn kazanç).
- Gemini'nin tek anahtarlı ve paralel çeviri döngüsü tek bir yerde (ilk tur ve yeniden deneme turu ortak kullanıyor);
  hiçbir yerden çağrılmayan eski yardımcılar (Ollama servis denetimi, Ruby nesne sınıfları, MV komut ayrıştırıcısının
  eski biçimi) kaldırıldı.

### Metin bulma
- **Unity Addressables paketleri.** Sahneleri ve senaryoları `StreamingAssets/aa` paketlerinde tutan oyunlarda bu
  paketler de taranıyor; betik türleri yanındaki monoscripts paketinden çözülüyor. Denenen Naninovel oyununda paketteki
  6.637 senaryo satırı ilk kez çeviriye girdi. JSON kataloglu paketler yerinde yazılıyor (katalogdaki CRC denetimi
  kapatılıyor); ikili katalog ya da çok büyük paket varsa bu metinler oyunda XUnity ile gösteriliyor (izin sorulur).
- **Naninovel: değişkenli satırlar oyunda da Türkçe.** Yeni Naninovel sürümleri bir satırı parçalardan kurar
  (`{oyuncu adı}... yardım eder misin?`). Paketi yerinde yazılamayan oyunlarda bu satırlar ekranda tam hâliyle
  göründüğü için XUnity'deki parça anahtarlarıyla eşleşmiyor ve İngilizce kalıyordu (denenen oyunda 784 satır). Artık
  satırın taslağı ({0}, {1}…) çevriliyor ve XUnity'ye düzenli ifade olarak yazılıyor; değişken ne olursa olsun eşleşiyor.
- **Naninovel arayüz belgeleri.** İngilizce kaynak dilse menü, eşya, olay ve profil metinleri ("managed text")
  yerelleştirme başlığı taşımıyor ve hiç alınmıyordu (denenen oyunda 892 metin). Başka dillerin belgelerinin adıyla
  andığı kaynak belge artık çevriliyor. `'Ad'` biçimindeki belge başlıkları da tanınıyor; Naninovel belgelerinin
  yorum satırları artık düz metin diye çevrilmiyor.
- **XUnity dosyası XUnity'nin kendi kurallarıyla yazılıyor.** `=`, `//` ya da `%3D` içeren satırlar bozulmuyor; yeniden
  çevrilen satırın yeni çevirisi eskisinin yerine geçiyor (önceden ilk çeviri kalıcıydı).
- **Unity yer tutucuları:** `{MCName}`, `{player.name}`, `{0:0.0}` gibi adlı / biçimli yer tutucular da korunuyor.
- **Unity bileşenlerinde kimlik alanları çevrilmiyor.** Adı kimlik, yol, ses, animasyon ya da geliştirici notu
  bildiren alanlar (eventKey, Path, lineHash, animations, reason…) okunur metin gibi görünse de alınmıyor; önceden kaynak
  yolları çevrilebiliyordu.
- **Süslü metin:** ". . . . ." ya da "-----" ile süslenmiş satırlar metin sayılıyor; `sfx/…` gibi kaynak yolları
  sayılmıyor.
- **Gözden kaçan metin, her motorda.** Analizde ve çeviri bitince oyunun dosyaları motordan bağımsız taranıyor
  (metin dosyaları, betikler, sıkıştırılmamış ikili veri); oyunda olup Capri'nin çeviriye almadığı kaynak dil
  cümleleri dosya dosya bildiriliyor. Motorun kendi dosyaları, kayıtlar, editör yedekleri, benioku / yama notları ve
  rastgele ikili gürültü sayılmıyor; Japonca / Çince kaynakta boşluk ve yakut etiketleri farkı yok sayılıyor.
  RPG Maker MV / MZ ve WOLF kendi (daha keskin) denetimlerini kullanmaya devam ediyor.
- **Ren'Py (yalnız .rpyc ile gelen oyunlar): ekran metinleri.** Derlenmiş betiklerden şablon çıkarılırken yardım
  ekranları ve `label _(…)` gibi bazı `_()` metinleri atlanıyordu. Artık .rpyc içindeki `_()` metinleri okunup
  şablonda olmayanlar ayrı bir strings dosyasına ekleniyor (zaten olanlar tekrar yazılmıyor). Ren'Py'nin örnek
  oyununda gözden kaçan ekran metni 18'den 0'a indi.
- **Kanal sistemi bütün motorlarda.** 1.1.1'de MV / MZ ve WOLF'a gelen "kanal" kararı (bir yer çoğunlukla okunacak metin
  taşıyorsa çevrilir; anahtar, dosya adı, karşılaştırılan değer ve kod çevrilmez) artık her motorda:
  - **Unity:** Oyunun kendi bileşenlerindeki metin alanları (sınıf + alan yolu bir kanal), dil sütunlu CSV tabloları ve
    Naninovel 1.20+ senaryolarının metin haritası okunuyor. `{MCName}` gibi yer tutucular kod sanılmıyor; okuyucu artık
    başka metin bulunsa da kuruluyor. Denenen Naninovel oyununda çıkarılan satır 4'ten 9.802'ye çıktı.
  - **TyranoScript / KiriKiri:** Bilinen etiketlerin dışındaki etiket parametreleri (eklenti düğmeleri, açılır mesajlar)
    etiket + parametre kanalıyla değerlendiriliyor; dosya, hedef, koşul, renk gibi teknik parametreler hiç aday olmuyor.
  - **Godot:** Sahnelerdeki oyuna özel dize özellikleri (`dialogue = "…"`) özellik adı kanalıyla tabloya ekleniyor.
  - **RPG Maker XP / VX / VX Ace:** Olay betik satırlarındaki (355/655, VX Ace'te 122) ve Scripts dosyasındaki Ruby
    dizgileri çevriliyor (bölüm başına kanal: Vocab gibi metin bölümlerinde etiketler de). `#{…}` araya eklemeleri
    korunuyor; çeviri aynı araya eklemeleri taşımıyorsa yazılmıyor.
  - **Ren'Py:** `_()` ile işaretlenmemiş ekran metinleri (`text "…"`, `textbutton "…"`, `renpy.notify("…")`) de strings
    dosyasına ekleniyor; kaynaklı oyunlarda da. Ren'Py bu tabloyu yalnızca ekrana çizilen metne uyguladığı için oyun
    mantığı etkilenmiyor.
  - **WOLF:** "Değişkene metin" komutları hedef değişken başına ayrı kanal.
  - **Unreal:** .locres girdilerinde Latin dışı kaynak diller (Japonca, Çince…) de alınıyor.
- **Cümle puanı daha isabetli.** İspanyolca / Portekizce / Fransızca / Almanca / İtalyanca / Rusça satırlar İngilizce
  sanılmıyor; "like this..." gibi cümleler kod sayılmıyor.

## [1.1.1] - 2026-12-01
### Metin bulma motoru
- **Bilinen yerlerin dışı da okunuyor.** Capri her motorda yalnız bilinen komutları (mesaj, seçenek…) okuyordu; metni
  başka yoldan geçiren oyunların büyük kısmı İngilizce kalıyordu. Artık her dizgi bulunduğu yerle ("kanal": ör. "ortak
  olay #45'in metin argümanı", "encountMessages.accept") birlikte toplanıyor ve kanal, değerlerinin çoğu okunacak metinse
  çevriliyor. Karar tek tek dizgiye değil kanala verildiği için tutarlı; oyun mantığında karşılaştırılan değerler, nesne
  anahtarları, dosya adları ve kod hiçbir yerde çevrilmiyor. Kanalı reddedilse de açık bir tam cümle tek başına çevriliyor.
- **WOLF RPG:** Ortak olaylara argüman olarak verilen metinler, dize değişkenindeki cümleler ve oyunun çalışırken okuduğu
  (verisinde yolu geçen) metin dosyaları çevriliyor. İki dilli dizgilerde (`日本語…[ENG]English`) yalnız kaynak dil bölümü
  çevriliyor, diğer dil aynen kalıyor. Denenen oyunda kalan İngilizce cümle 4.599'dan 28'e indi.
- **RPG Maker MV / MZ:** Eklenti dosyalarındaki karakter tanımları ve açıklamalar (hesaplanan anahtarlı diziler dahil) ve
  olay betiklerindeki (355/655, 122) gösterilen metinler de çevriliyor. Denenen oyunda kalan İngilizce cümle 22.678'den
  3'e indi.
- **Unity: oyunda hazır çeviri paketi.** Bazı oyunların İngilizcesi oyun dosyalarında değil, BepInEx/XUnity ile gelen
  bir çeviri paketinde (`BepInEx/Translation/en/Text`, çoğu zaman hayran çevirisi). Capri Japonca senaryoyu
  "İngilizceden" çevirmeye çalışıyor, Japonca satırlar olduğu gibi kalıyordu. Artık paketin İngilizcesi çevrilip aynı
  dosya adlarıyla `Translation/tr/Text`'e yazılıyor, XUnity Türkçeye geçiriliyor ve fontta Türkçe harf yoksa XUnity'nin
  yedek fontu açılıyor. Ayar dosyası yedekleniyor, yeni dosyalar Yedekler'den geri alınabiliyor.
- **Kapsam denetimi:** Çeviri yazıldıktan sonra oyunda kaynak dilde kalan cümleler sayılıyor; çoksa nerede kaldıkları
  bildiriliyor (ayrıntılar teknik günlükte). Analizde de bilinen komutların dışından gelen metinler ayrıca gösteriliyor.

### Ayarlar
- **Yetişkin (NSFW) sözlüğü varsayılan olarak açık.** Eski kurulumlarda güncellemeyle bir kez açılıyor; sonra
  kapatan için kapalı kalıyor.

### Maskot
- **Göz kırpıyor ve konuşuyor:** Selam, bak, nasıl, çevirelim, dikkat ve başardık pozlarında Capri ara ara göz
  kırpıyor, söz balonu açılınca ağzı açılıp kapanıyor. Bu altı pozun çizimi yenilendi; kareler aynı çizimden
  üretildiği için geçişte figür kaymıyor.

### Oyun motorları
- **RPG Maker MV / MZ: eklenti dosyalarındaki sahneler.** Bazı oyunlar savaş ve olay sahnelerini veri dosyalarına
  değil `js/plugins` altındaki eklenti dosyalarına yazıyor; bunlar hiç çevrilmiyordu (bir oyunda 81 dosyada 24 bin
  satır). Artık konuşma, seçenek ve hareket başlıkları çevriliyor; kodun geri kalanına dokunulmuyor, yazılan dosya
  yeniden okunup denetleniyor. `_HERO_`, `_ENEMY_` gibi yer tutucular ve `\wm` gibi kısa kodlar korunuyor.
- **Daha önce çevrilmiş oyun:** Capri'nin kütüphanesi bilmese de (ör. yeni bir kurulum) oyun dosyaları Capri'nin
  orijinal yedeğinden farklıysa "Çevir" önce orijinalleri geri koyuyor; Türkçe metin bir daha çevrilmiyor. Yeni
  sürümün değiştirdiği, eski yedekte olmayan dosyalar da orijinal yedeğe ekleniyor; Yedekler'den dönüş tam oluyor.

### Düzeltmeler
- **RPG Maker MV: yedek font ilk çizimde de görünüyor.** Oyun metni tuvale çizildiği için tarayıcı yedek fontu ancak
  harf ilk istendiğinde yüklüyordu; ilk çizimde ı, ğ, ş boş kalıyor, tuval de sonradan yenilenmiyordu. Artık
  `index.html`'e eklenen görünmez bir satır yedeği oyun açılırken yüklüyor (Yedekler'den geri alınabilir).
- **RPG Maker MV: eklentinin yeniden yüklediği fontlarda da yedek.** FontLoad gibi eklentiler açılışta aynı adlı fontu
  yeniden tanımlayınca yedek eziliyordu; bazı Japonca fontlar ı, ş, ö, ç'yi boş çizimle tanımladığı için bu harfler
  oyunda boş kalıyordu. `index.html`'e eklenen küçük bir betik, eklenti bir font yüklediği anda yedeği de o fontun
  arkasına ekleyip yüklüyor.
- **Gemini: reddedilen anahtar çeviriyi kilitlemiyor.** Google bir anahtarın projesinde ücretsiz katmanı kapatınca
  (HTTP 403 PERMISSION_DENIED) o anahtarın istekleri her model ve her turda yeniden deneniyor, parti satır satır
  bölünüyordu: 40 satır yaklaşık 8,5 dakikada çevrilmeden geçiyor, çeviri donmuş görünüyordu. Artık reddedilen anahtar
  ilk hatada bırakılıyor, günlüğe bir kez yazılıyor ve iş diğer anahtarlarla sürüyor; hiçbiri çalışmıyorsa çeviri
  "API anahtarı kabul edilmedi" uyarısıyla hemen duruyor.
- **RPG Maker MV: yedek font her yazı tipine.** Karaktere göre ayrı font kullanan oyunlarda yedek font yalnız
  "GameFont"a ekleniyordu; diğer fontlarla yazılan konuşmalarda ı, ğ, ş boş ya da yanlış görünüyordu. Artık eksik
  harfi olan her font ailesine ekleniyor (önceki sürümle yamalanmış oyunlarda da bir sonraki çeviride güncelleniyor).
  .woff / .woff2 fontlar okunamadığı için eskiden bütün harfleri eksik sayılıyordu; artık bunlarda bütün Türkçe
  harfler yedekten geliyor.
- **Durdur hemen durduruyor:** Gemini çevirisinde "Durdur" artık yanıt bekleyen partinin bitmesini beklemiyor;
  çevrilenler kaydedilip çeviri bir saniye içinde duruyor.
- **Paralel Gemini çevirisi ortak kuyrukla:** Partiler işçilere baştan bölünmüyor; işini bitiren işçi yavaş kalanın
  payını alıyor.
- **Sessiz beklemeler günlükte:** Hız sınırı, zaman aşımı ve kullanılamayan model artık teknik günlüğe (her model için
  bir kez) yazılıyor.

## [1.1.0] - 2026-11-30
### Yeni arayüz
- **Sade düzen:** Üst çubuk kalktı; her şey gruplanmış tek bir sol menüde (Çeviri, Araçlar, Motorlar). Dil,
  güncelleme ve bildirimler başlık çubuğunda; seçili motor ve durumu menünün altında tek satır.
- **Stüdyo:** Boşken "Oyununu buraya sürükle" alanı; oyun seçiliyken kapak, başlık ve düğmeler tek kartta. Dil ve
  motor tek satırda, diğer seçenekler "Gelişmiş ayarlar"da. Analiz özeti ve "Çeviriden önce bil" uyarıları.
- **Sayfalar:** Kütüphane durum sekmeleri (Çevrilen, Devam eden, Çevrilmeyen), yatay kartlar ve tek satırlık tarama
  bildirimiyle; Çeviri motorları solda liste, sağda ayrıntı; Editör'de proje seçici, Tümü / İncelenmeli / Düzenlenen
  sekmeleri, kart hâlinde model karşılaştırma ve başlıkta "Oyuna uygula"; Yedekler oyun başlığı altında; Metin ve
  dosya iki sekme (dosyada sürükle-bırak alanı); Ekran çevirisi iki eylem kartı ve tek ayar listesi; Sözlük'te
  "Terim ekle" tablonun altında; Yerel modeller önerilen kart ve sekmeli tablo; Rehber numaralı adımlar ve kısayollar.
- **Maskot ve turlar** yeni yerleşime göre; açılıştaki demo animasyonu ve proje slaytları kaldırıldı.

### Oyun motorları
- **RPG Maker MV eklenti komutları:** Metni bilinen komutlardaki yazılar (GabText baloncukları, D_TEXT ile resme
  yazılan metinler) artık çevriliyor; yazı boyutu ve dosya adları aynen kalıyor, komutu bozacak çeviri yazılmıyor.
  Diğer eklenti komutlarına dokunulmuyor.
- **Godot 3: eksik harfler için yedek font.** Oyunun fontunda ğ, ş, ı gibi harfler yoksa çeviri yamasına açık
  lisanslı Noto Sans ekleniyor ve yalnızca eksik harflerde kullanılıyor; oyunun kendi fontu aynen kalıyor. Godot 4
  bunu zaten kendisi yapıyor.

### Çeviri
- **Deneme çevirisi:** Büyük oyunlarda (600+ satır) "Önce 300 satır dene" düğmesi: ilk 300 satır çevrilip oyuna
  yazılıyor, kalanı kaynak dilde kalıyor. Oyunda bakıp beğenirsen "Kaldığı yerden devam et" ile sürüyor; çevrilenler
  yeniden ödenmiyor. Ücret onayı denemede sorulmuyor.
- **Karma motor (Gelişmiş ayarlar):** Bulut motoru seçiliyken kısa arayüz satırları (menü, düğme, eşya adı) yüklü
  yerel modelle (OPUS ya da NLLB), diyaloglar seçili yapay zekâyla çevriliyor. Süre ve ücret düşüyor.
- **Bağlam her motorda:** Yapay zekâya önceki satırlar (kim konuşuyor, ne oldu) artık Unity, Unreal, RPG Maker,
  Godot ve diğer motorlarda da gönderiliyor; zamirler ve hitaplar daha tutarlı.

### Editör
- **Tutarsız sekmesi:** Aynı kaynak cümlenin farklı çevrildiği satırlar gruplanıyor; birini seçince hepsi aynı
  karşılığa getiriliyor.
- **Bul ve değiştir:** Bütün çevirilerde toplu değiştirme (büyük/küçük harf ve tam kelime seçenekli). Önce kaç satırın
  değişeceği önizleniyor; `{i}`, `[mc]` gibi oyun etiketlerine dokunulmuyor.
- **TMX:** Çeviri belleği standart TMX olarak dışa / içe aktarılıyor; etiketleri bozan satırlar içe alınmıyor.
- **Capri'siz yama:** Çeviri tek bir zip olarak dışa aktarılıyor. Capri'si olmayan arkadaşın `Yamayi_uygula.cmd`'ye
  çift tıklıyor; değişen dosyaların orijinali yedekleniyor, `Geri_al.cmd` oyunu eski hâline döndürüyor.
- **Font önizlemesi:** Analizde hedef dilin örnek satırı oyunun kendi fontuyla çiziliyor; fontta olmayan harfler
  yedek fontla gösteriliyor.

### Ekran çevirisi
- **Oyun penceresini seçme:** Pencere listeden seçilince alan yalnız o pencerenin görüntüsünden okunuyor; üstüne
  bildirim ya da başka pencere gelse de çeviri karışmıyor.
- **Altyazıyı bul:** Seçilen pencerede diyalog kutusu / altyazı kendiliğinden bulunup canlı izlemeye alınıyor; görev
  yazıları, hızlı menü ve göstergeler alana girmiyor.

### Görünüm ve erişilebilirlik
- **Açık tema ve yazı boyutu:** Başlık çubuğundaki güneş simgesinden koyu / açık / sistem teması ve dört yazı boyutu.
  Bütün sayfalarda iki temada da metin kontrastı ve büyük yazıda tur kartı ile maskotun pencerede kalması testle
  denetleniyor.
- **Klavyeyle tam kullanım:** Kütüphane kartları ve maskot Tab ile odaklanıp Enter ile açılıyor; görünür odak halkası;
  tur açılınca odak "İleri"de, Esc turu kapatıyor. Tıklanabilen her öğenin odaklanabilir ve adlı olduğu testle
  denetleniyor.

## [1.0.10] - 2026-11-29
### Çeviri kalitesi
- **Ünlemler artık modele gitmiyor:** Yalnızca ünlem ya da ses yansımasından oluşan satırlar ("Oh...", "Uh?", "Hmm",
  "*Smnch*") bağlamsız çevrilince model anlam yüklüyordu ve önbellek tek hatayı her yere çoğaltıyordu (bir oyunda
  "Oh..." 57 yerde "Eyvallah" olmuştu). Türkçede sabit bir tabloyla yazılıyor (Hmm → Hımm, Huh? → Ha?, Uh? → Hı?,
  Erm → Eee, Oh → Ah), diğer dillerde aynen kalıyor; önbellekteki eski yanlış çeviri de düzeltiliyor. Bu satırlar
  ücretli motorlarda para da harcamıyor.

### Oyun fontları
- **Unity: Türkçe harfleri ekle.** Oyunun TextMeshPro fontunda ğ, ş, ı yoksa analizde bir düğme çıkıyor: BepInEx +
  XUnity onayla kuruluyor ve eksik harfler Windows'un Arial fontundan (Japonca, Çince, Korece için o dillerin
  fontlarından) çiziliyor; harfler artık en yakın harfe (ğ→g) çevrilmiyor. BepInEx ile çevrilen oyunlarda yedek font
  baştan tanımlı.
- **RPG Maker MV / MZ:** Fontta olmayan harfler için oyunun kendi fontu değiştirilmeden yalnızca o harfleri kapsayan
  açık lisanslı bir yedek font (Noto Sans) ekleniyor; MZ'de yedek font listesi boşsa dolduruluyor. Analizde fontun
  durumu görünüyor, değişiklik Yedekler'den geri alınabiliyor.

### Yerel modeller
- **OPUS-MT ve NLLB ekran kartında:** NVIDIA kartı olanlara Yerel Modeller'de "Ekran kartını kullan" önerisi çıkıyor;
  onayla NVIDIA cuBLAS (PyPI, ≈550 MB, SHA-256 doğrulamalı) kuruluyor. RTX 5070'te OPUS: tek cümle 0,21 → 0,10 sn,
  60 cümle toplu 4,1 → 0,7 sn.

### Kolaylık
- **Editörde karşılaştırma:** Her satırda "Başka modellerle karşılaştır": seçili motor ve hazır diğer motorlar (en çok
  3) aynı satırı paralel çevirir, beğenilen "Kullan" ile satıra işlenir.
- **Canlı ekran çevirisi pencereyi izler:** Sabit alan, altındaki oyun penceresi taşınınca onunla birlikte kayar;
  pencere küçültülmüşken bekler.

### Düzeltmeler ve performans
- **Ren'Py + OPUS-MT / NLLB:** Yalnızca yeni (CTranslate2) model kuruluysa Ren'Py oyunlarında yerel çeviri PyTorch
  arıyor ve başlamıyordu; artık diğer motorlarla aynı model yolunu kullanıyor.
- **Unreal:** Çeviri oyun klasörüne gereksiz bir `UE4SS-settings.ini` bırakıyordu ve bu dosya yedeğe girmiyordu;
  artık yazılmıyor.
- **Çeviri belleğinde benzer satır arama ≈3 kat hızlı:** 23 bin kayıtlık bellekte satır başına 51 → 17 ms; bulunan
  sonuç eskisiyle aynı.

## [1.0.9] - 2026-11-23
### Yeni motorlar
- **Godot 3 / 4:** Dışa aktarılmış oyunların çeviri tabloları (CSV'den üretilen OptimizedTranslation / PHashTranslation,
  düz Translation, .po) ve sahnelerdeki arayüz yazıları (Label, Button… `text`) çevriliyor. Oyunun paketine dokunulmuyor:
  Capri `capri_tr.pck` yaması, onu yükleyen küçük bir betik (`capri_tr.gd`) ve `override.cfg` ekliyor; oyunun kendi
  override.cfg'si varsa yalnızca bir satır ekleniyor. Ayrı .pck ve exe'ye gömülü paket okunuyor; şifreli paketler
  anlaşılır biçimde bildiriliyor. Gerçek Godot 4.7.2 ve 3.6.3 ile (headless) Türkçe ve İngilizce sistem dilinde doğrulandı.
- **TyranoScript:** `.ks` senaryoları (konuşmalar, `#isim` satırları, `glink` seçenekleri, `chara_new` adları);
  `[iscript]` / `[html]` blokları ve yorumlar atlanıyor, ruby okunuşları çeviriden önce çıkarılıyor. Oyun klasör, NW.js
  paketi (`package.nw` ya da exe'nin sonuna eklenmiş zip) veya Electron paketi (`resources/app.asar`, bütünlük özetleri
  güncellenerek) olabilir. asar yazımı resmi `@electron/asar` aracıyla doğrulandı.
- **KiriKiri 2 / Z:** `data.xp3` (2.30+ başlığı, zlib'li dizin ve bölümler) ya da açık `data/` klasöründeki `.ks`
  senaryoları; `【isim】` satırları ve `seladd` seçenekleri. Çeviri oyunun arşivine dokunmadan ayrı bir `patch.xp3`
  yamasına yazılıyor, resmi yamalar korunuyor; Shift-JIS'e sığmayan harfler için dosya UTF-16 olarak yazılıyor.
  Şifreli arşivler okunamıyor, anlaşılır not gösteriliyor.
- **WOLF RPG Editor 2 / 3:** Haritalardaki ve ortak olaylardaki konuşmalar, seçenekler ve metin resimleri ile
  veritabanlarındaki (DataBase, CDataBase) eşya, beceri, karakter adları, açıklamalar ve savaş mesajları çevriliyor
  (3.x'in LZ4 sıkıştırması dahil). Veritabanında yalnızca "dosya" türünde olmayan metin alanları değişiyor; dosya
  yolları, kayıt adları, oyundaki bir dosyanın adıyla aynı değerler ve sistem veritabanı korunuyor. Dosya motorun
  okuduğu sırayla gezilip yalnızca dizeler değiştiriliyor, yazılan dosya yeniden çözümleniyor.
- **Şifreli WOLF arşivleri (Data.wolf, Data/*.wolf):** WOLF 2.01, 2.10, 2.20, 2.225, 3.00, 3.14, 3.31, 3.50 ve ChaCha20
  şifreli arşivler açılıyor (DXArchive sürüm 1–8, LZ + Huffman, 3.31+ adres karıştırma, AES-CTR ve 768 baytlık XOR).
  Analizde yalnızca metin dosyaları geçici bir klasöre açılıyor, oyuna dokunulmuyor; çeviri başlarken onayınla arşiv
  oyun klasörüne açılıp orijinali yedekleniyor, "Arşivi geri koy" her şeyi bayt bayt geri alıyor. WOLF Pro (oyuna
  özel anahtar) arşivleri anlaşılır biçimde bildiriliyor. 17 ücretsiz oyunun arşivinde (11.000+ dosya) doğrulandı.
- Japonca / Korece / Çince kaynak metin otomatik algılanıyor.
- **Unity Localization paketi:** Dize tabloları dosyadan çevriliyor. Unity 6 veri dosyası tablolarında
  (`StreamingAssets/LocalizationTables/*_en.json`) Capri `…_tr.json` ekliyor: oyunun dosyalarına dokunulmadan Türkçe
  oyunun dil listesine giriyor, Türkçe Windows'ta kendiliğinden seçiliyor. Addressables paketlerinde (StringTable)
  kaynak dil metinleri yerinde çevriliyor ve değişen paketin katalogdaki CRC denetimi aynı uzunlukta kapatılıyor;
  bileşen birebir okunamazsa ya da CRC güvenle kapatılamazsa dosyalara dokunulmuyor.
- **Godot betiklerine gömülü metinler:** GDScript'te `label.text = "…"` gibi yazılan metinler (düz .gd, Godot 3
  derlenmiş .gdc, Godot 4.3+ sıkıştırılmış ikili belirteçler) okunuyor ve çeviri tablosuna ekleniyor. Betiklerin
  kendisi değişmiyor; yollar, giriş eylemleri, tanımlayıcılar ve anahtar dizeleri ayıklanıyor.
- Capri'nin oyuna eklediği dosyalar (yama arşivleri, override.cfg) yedekte not ediliyor; "Orijinale dön" bunları siliyor.

### Yerel model kitaplığı
- **12 yerel model, üç ağırlık grubu:** Hafif (zayıf bilgisayarlar, ekran kartsız da çalışır): Gemma 4 E2B, MiLMMT-46 4B,
  Hy-MT2 1.8B, TranslateGemma 4B. Orta (6-8 GB ekran kartı): Hy-MT2 7B, Gemma 4 E4B. Ağır (10 GB+): Gemma 4 26B-A4B,
  MiLMMT-46 12B, Gemma 4 12B, Hy-MT2 30B-A3B, TranslateGemma 12B ve 27B. Her model ne işe yaradığını anlatan bir
  açıklama, kalite çubukları, ekran kartıyla ve kartsız hızla gösteriliyor.
- **Kaliteye göre sıralama:** Her grup Capri'nin kendi testine göre iyiden kötüye sıralı: WMT24++ (İngilizce → 14 dil,
  Türkçe 60 cümle, diğerleri 16'şar) chrF++ ve Capri'nin etiket maskesiyle 24 oyun satırında etiket koruma. Türkçe iki
  kat sayılıyor. Öneri, ekran kartına tamamen sığan en iyi model (RTX 5070 12 GB: MiLMMT-46 12B).
- Testte TranslateGemma 4B metne olmayan şeyler ekledi ve sayıları değiştirdi; artık önerilmiyor. Hy-MT2 çok satırlı
  metinde satırları birleştirebildiği, MiLMMT'nin istemi satır sonunda bittiği için ikisi de satır satır çeviriyor.
- **Sade sayfa:** Yerel Modeller sayfası bilgisayarına önerilen modeli ve her grubun en iyisini gösteriyor; bütün
  modeller ve ayrıntıları "Tüm modelleri göster" ile açılıyor.
- Gemma 4 modelleri sohbet modeli olduğu için yerel **kalite editörü** olarak da çalışıyor (JSON yanıt kipiyle).
- 1,25 bitlik Hy-MT2 1.8B özel bir sayı biçimi istediği için standart llama.cpp ile açılmıyor; kitaplığa alınmadı.
- **OPUS-MT ve NLLB artık PyTorch'suz:** İki klasik model CTranslate2 ile işlemcide çalışıyor. ≈2,9 GB'lık PyTorch
  yerine ≈40 MB'lık bir ortam kuruluyor; NLLB 2,5 GB yerine 0,6 GB (int8). OPUS-MT işlemcide eski ekran kartı
  hızından bile hızlı (cümle başına 0,22 sn) ve Türkçe puanı biraz yükseldi (51,8 → 52,4). NLLB int8'de dil başına
  ortalama ~2 puan kaybediyor (Türkçe 40,0 → 37,8). Dosyalar sabit bir sürümden indirilip SHA-256 ile doğrulanıyor.
  Daha önce PyTorch ile kurulmuş modeller aynen çalışmaya devam ediyor.

### Çeviri kalitesi
- **Düzeltme belleği:** Çeviri Editörü'nde elle düzelttiğin cümleler, aynı cümle başka bir oyunda (ör. serinin
  devamında) geçince makine çevirisi yerine kullanılıyor.
- **Karakter adları:** İlk çeviriden önce oyunun karakter adları (Ren'Py `Character`, RPG Maker aktörleri, Tyrano /
  KiriKiri isimleri) bir kez taranıp oyuna özel sözlüğe "aynen kalsın" diye ekleniyor. "Mom", "Guard" gibi çevrilmesi
  gereken adlar alınmıyor; Latin alfabeli olmayan hedef dillerde yapılmıyor. Ayarlardan kapatılabilir.
- **Konuşan karakter:** Gemini, OpenAI ve Claude'a her partide hangi satırı kimin söylediği bildiriliyor (dilbilgisel
  cinsiyet, hitap, üslup için); liste ve yanıt biçimi değişmiyor.
- **Metin kutusuna sığma:** RPG Maker MV/MZ'de mesaj penceresi genişliği (System.json, Community_Basic, yüz görseli),
  Ren'Py'de gui.rpy ölçüleriyle çevirisi kutudan taşabilecek satırlar işaretleniyor. Yalnızca orijinali sığıp çevirisi
  sığmayanlar işaretlenir; kaydırma eklentisi kullanan satırlar atlanır.
- **İncelenmelileri düzelt:** Editördeki turuncu satırlar (çevrilmemiş, etiketi bozuk, terimi kayıp, kutuya
  sığmayan) sorunlarının açıklamasıyla bir sohbet modeline düzelttiriliyor; kısaltılması istenip kısalmayan ya da
  etiketi bozan öneriler alınmıyor. Editör her satırın neden işaretlendiğini gösteriyor.

### Yeni çeviri motorları
- **OpenAI uyumlu bulut sağlayıcıları:** DeepSeek, Mistral AI, xAI Grok, Groq, OpenRouter, Cerebras, Alibaba Qwen
  (uluslararası DashScope) ve Cohere. Model alanı boş bırakılırsa önerilen model ya da sağlayıcının listesinden hızlı bir
  sohbet modeli seçilir; "Bağlantıyı test et" sağlayıcının model listesini öneri olarak getirir. JSON kipini
  desteklemeyen modellerde kipsiz yeniden denenir. Hepsi oyun çevirisi, metin çevirici, ekran çevirisi, kalite
  editörü ve konuşan karakter bilgisiyle çalışıyor.
- **OpenAI uyumlu (özel) sunucu:** LM Studio, vLLM, Together, Fireworks gibi herhangi bir `…/v1` adresi; yerel
  sunucularda anahtar gerekmez.
- **Google Cloud Translation ve Microsoft Translator:** makine çevirisi API'leri; oyun etiketleri `notranslate`
  bölümleriyle korunuyor, satır sonları kalıyor.
- Yeni anahtarlar da Windows Kimlik Bilgisi Yöneticisi'nde saklanıyor; kaydedilmemiş bir anahtarla yapılan bağlantı
  testi ayarlara karışmıyor.

### Performans ve güvenilirlik
- Terim denetimi büyük oyunlarda ~80 kat hızlandı (50 bin satır, 200 terim: 8,6 sn → 0,1 sn); sonuç aynı.
- Toplu çeviri kuyruğu kilitlendi: çalışırken sıradan çıkarılan oyun çevrilmiyor, eklenen oyun çevriliyor. Gözetimsiz
  çalışmada onay soruları en çok 1 dakika bekliyor ve soru oyunun notuna yazılıyor.
- NW.js paketleri (package.nw / exe içi zip) yeniden yazılırken değişmeyen dosyalar yeniden sıkıştırılmıyor, arşiv
  belleğe alınmıyor (80 MB paket: 0,07 sn, 2 MB bellek); okumada CRC denetleniyor.
- Oyun taraması, dosyaları değişmemiş oyunların satır sayısını yeniden hesaplamıyor; Godot algılaması hafifledi.
- Godot paketi okunurken tek tutamak kullanılıyor; analizde çıkarılan metinler yazmada yeniden okunmuyor. WOLF dosyaları
  bir kez çözümleniyor.
- Çeviri Editörü'nde arama, büyük oyunlarda her tuşta dosya okumuyor.
- Bütün kalıcı yazımlar tek bir güvenli yazma yardımcısından geçiyor (fsync, yarıda kalırsa asıl dosya korunur).

### Kolaylık
- **Toplu çeviri:** Kütüphaneden oyunlar sıraya eklenip teker teker çevriliyor; bir oyundaki hata sırayı durdurmuyor,
  "Durdur" bütün sırayı durduruyor (kalanlar sırada bekler).
- **Güncellemeden sonra tek tık:** Oyun güncellenince analizde "Çeviriyi yeniden uygula" düğmesi çıkıyor.
- **Pahalı çeviri onayı:** OpenAI / Claude / DeepL ile yaklaşık 3 $'ın üstündeki çeviriler başlamadan onay istiyor.
- **Ekran çevirisini sesli okuma:** Windows'un yerel sesleriyle (çevrimiçi sesler metni dışarı göndereceği için
  kullanılmaz); sabit çeviride her yeni satır okunuyor.
- **Altyazı çevirisi:** Dosya Çevirici `.srt`, `.vtt`, `.ass/.ssa` dosyalarını sıra numaraları, zaman kodları, stil
  satırları ve biçim etiketleri korunarak çeviriyor; çıktı "ad.tr.srt" olarak yanına yazılıyor.
- **Tanıtım turları ve maskot Capri:** İlk açılışta kısa bir tanıtım turu, ilk oyun eklenince çeviri adımları ve her
  sayfanın kendi kısa turu (başlığın yanındaki "?" ile yeniden açılır). Turları maskot Capri anlatıyor: her adımda
  anlatılana uyan bir poz (30 poz: selam, oyun kutusu, büyüteç, kalkan, ekran kartı, dürbün…), her tıklamada farklı
  bir giriş efekti ve başının üstünde kısa bir söz balonu; maskota tıklayınca pozu değişir. Tur açıkken arkadaki
  menüler kilitli; pencere başlık çubuğundan taşınabiliyor, tekerlek sayfayı kaydırıyor.

## [1.0.8] - 2026-11-22
### Yeni
- **Ren'Py derleme denetimi:** Çeviri yazıldıktan sonra oyun, kendi Ren'Py'siyle `compile` komutuyla derleniyor.
  Sözdizimi hatası veren bir çeviri satırı oyuncudan önce yakalanıp yorumdaki orijinaline döndürülüyor ve yeniden
  derleniyor (en çok 3 tur). Hata oyunun kendi betiğindeyse yalnızca günlüğe yazılıyor. Ren'Py hata dosyasını
  editörde açmak isterse boş bir editör tanımı verildiği için hiçbir pencere açılmıyor. Stüdyo → Seçenekler'den
  kapatılabilir. Orijinaline döndürülen satırlar Çeviri Editörü'nde turuncu (incelenmeli) görünür. Gerçek bir
  Ren'Py 7 oyununun kopyasında denendi (~19 sn).
- **Oyun içi hata kurtarma (Ren'Py):** Çeviriden sonra oyun bir çeviri satırı yüzünden çökerse (ör. bozulmuş
  `[değişken]` → NameError) Ren'Py'nin `traceback.txt` kaydı okunuyor; oyun Capri'de yeniden açıldığında uyarı ve
  "Hatalı satırları düzelt" düğmesi çıkıyor. Düzeltme o satırları orijinaline döndürüp editörde incelenmeye düşürüyor;
  oyunun hata kayıtlarına dokunulmuyor ve düzeltilmiş kayıt bir daha uyarı üretmiyor.
- **Unity: oyundaki kutucuklar:** Çevrilmiş bir Unity oyunu oynandıktan sonra oyunun `Player.log` kaydı okunuyor;
  TextMeshPro'nun "fontta bulunamadı" dediği ve bizim çevirimizde geçen harfler (ğ, ş…) uyarı olarak gösteriliyor ve
  bir sonraki yazımda en yakın harfle yazılıyor. Oyunun kendi yazılarındaki harfler (ör. dil listesindeki Arapça)
  dikkate alınmıyor — gerçek bir oyunun kaydında görülen yanlış alarm böylece önlendi.
- **RPG Maker MV/MZ eklenti metinleri:** `js/plugins.js` içindeki menü, görev penceresi, yardım yazısı gibi eklenti
  parametreleri ve MZ eklenti komutlarının (357) metin argümanları çevriliyor. Yalnızca adı metin bildiren ve değeri
  metne benzeyen parametreler alınıyor; dosya adları, anahtarlar, sayılar ve JavaScript koduna dokunulmuyor. İç içe
  (struct/list) parametreler de aynı kurallarla açılıp geri paketleniyor, değişmeyen eklenti satırları bayt bayt aynı
  kalıyor. `plugins.js` yedeğe dahil.
- **Tablo (CSV) dışa/içe aktarma:** Çeviri Editörü'nden çeviriler Excel / Google E-Tablolar'da düzeltilip geri
  alınabiliyor. Ayraç (; , sekme) ve Excel'in ANSI kaydı tanınıyor; yalnızca bu oyunda olan satırlar alınıyor ve her
  satır yama güvenlik kuralından geçiyor.
- **Oyun güncellemesi algılama:** Çeviriden sonra oyun dosyaları değişirse (ör. Steam güncellemesi) Capri uyarıyor
  ve çeviriyi yeniden uygulamayı öneriyor. Güncellemeden önce alınmış yedekler artık "orijinal" sayılmıyor; eski
  sürüm dosyaları yeni oyunun üzerine geri yüklenmiyor. Capri açılışta kütüphanedeki bütün çevrilmiş oyunları
  denetleyip güncellenenleri tek bildirimle haber veriyor.
- **Terim denetimi:** Oyuna özel sözlükteki bir ad ya da terim kaynakta geçip çeviride hiç geçmiyorsa satır
  incelenmeli listesine düşüyor (Türkçe ekler sorun değil: "Elena'ya").
- **Tanı paketi:** Teknik günlük → "Tanı paketi" hata bildirimi için tek bir zip kaydediyor (günlüğün son 2 MB'ı,
  ayarlar, sürüm/sistem bilgisi, açık projenin analiz özeti). Gizli alanlar ve Windows kullanıcı klasörü çıkarılıyor;
  API anahtarları zaten ayarlarda değil.
- Ren'Py derleme denetimi Çeviri Editörü'nden "Oyuna uygula" sonrasında da çalışıyor.
- Çeviri Editörü'nde **Ctrl+S** değişiklikleri kaydediyor.
- **Ekran çevirisi geçmişi:** Son 50 ekran çevirisi Ekran Çevirisi sayfasında listeleniyor (yalnızca bu oturum).
- **Arayüz regresyon testi:** Arayüz headless Edge'de gerçek köprü yanıtlarıyla açılıp bütün sayfalar geziliyor; JS
  hatası ve İngilizce arayüzde çevrilmemiş metin kalırsa test başarısız oluyor.
### Düzeltmeler
- **Yedekler:** Geri yüklemeden önce yedek manifestle doğrulanıyor; eksik ya da bozuk dosya varsa oyuna hiç
  dokunulmuyor. Yedek alınırken kopya kaynağıyla karşılaştırılıyor (disk dolunca yarım yedekle devam edilmiyor).
  Dosyalar önce yanına kopyalanıp tek adımda yerine konuyor; yarıda kalan yedek klasörü silinip listede görünmüyor.
- **Unreal:** Yeni IoStore sürümlerinde (gerçek bir UE5 oyununda retoc "invalid EIoStoreTocVersion") ham hata yerine
  anlaşılır bir not gösteriliyor; okunamayan tek bir paket diğerlerinin taranmasını durdurmuyor.
- **Güncelleme:** İndirilen sürüm paketi kurulmadan önce boyutu, GitHub'ın verdiği SHA-256 özeti ve zip bütünlüğü
  denetleniyor; yarım ya da bozuk indirme kurulmuyor, anlaşılır bir hata gösteriliyor (gerçek v1.0.7 paketiyle denendi).
- **Ayarlar ve proje listesi:** Diske yazma `fsync` ile zorlanıyor; bozulan proje listesi ilk kayıtta ezilmek yerine
  `projects.bozuk-*.json` olarak kenara alınıyor; beklenmedik biçimli ayar dosyası açılışı bozmuyor.
- **İndirme doğrulaması:** GitHub'dan indirilen araçlar (repak, retoc, BepInEx, XUnity.AutoTranslator) API'nin
  verdiği boyut ve SHA-256 özetiyle; yerel model ortamı (PyTorch ve bağımlılıkları) PyPI'nin ve download.pytorch.org'un
  yayımladığı SHA-256 ile doğrulanıyor. Uymayan dosya silinip kurulmuyor; önceki denemeden kalan dosya da yeniden
  denetleniyor. Noto yazı tipleri GitHub'ın git blob özetiyle doğrulanıyor. Gerçek indirmelerle denendi.

## [1.0.7] - 2026-11-18
### Yeni
- **Sade sağlayıcılar:** Sağlayıcılar sayfası "Bulut" ve "Bilgisayarında" olarak ikiye ayrıldı. Capri'nin içinde
  çalışan bütün yerel motorlar (TranslateGemma, OPUS-MT, NLLB) tek "Yerel model" kartında; hangisinin kullanılacağı
  kartın içinden seçiliyor. Ollama ayrı bir program gerektirdiği için ayrı kartta kaldı.
- **Kısa açıklamalar:** Arayüzdeki ~80 uzun açıklama ve onay penceresi kısaltıldı (8 hazır dilde de). Ana sayfadaki
  motor etiketlerine "Ekran (OCR)" eklendi.
- **README:** Kısaltıldı; GIF'ler ve ekran görüntüleri temiz bir kurulumdan yeniden alındı (sarımsı lekeler giderildi).
- **Naninovel oyunları:** Naninovel motoruyla yapılmış Unity görsel romanları artık dosyadan çevriliyor. Derlenmiş
  senaryolar (`Naninovel.Script`) Unity'nin yönetilen referans kayıt defterinde (`[SerializeReference]`) duruyor;
  UnityPy bunun yalnızca tek kayıtlı biçimini okuyabildiği için Capri iki biçimi de (sürüm 1: Unity 2019.3–2021.1,
  sürüm 2: 2021.2+) kendisi okuyup yazıyor. Kaynak, oyunun İngilizce yerelleştirmesi (yoksa İngilizce yazılmış
  senaryonun kendisi); yalnızca diyalog (`PrintText`) ve seçenek (`AddChoice`) metinleri çevriliyor, konuşmacı
  kimliği, etiketler, atlama hedefleri değişmiyor. Menü metinleri ("managed text" belgeleri) de çevriliyor; dil
  listesinde English'in adı Türkçe oluyor. Her senaryo okunup yeniden yazıldığında bayt bayt aynı çıkmazsa ona
  dokunulmuyor; kayıttan sonra dosya yeniden okunup doğrulanıyor. Örnek bir oyunda: 117 senaryo, 14.333 satır + 272
  menü metni; 53.476 nesneden yalnızca 119'u değişti, oyun açılışta hatasız yükleniyor.
### Düzeltmeler
- **Ren'Py:** Diyaloğu bir yardımcıya argüman olarak veren oyunlarda (`call show_line(..., text="…")`) arayüz
  metni taraması 6.000 metinde kesiliyordu; alfabetik sırada sonra gelen karakterlerin sahneleri İngilizce kalıyordu
  (bir oyunda 17.273 diyalogun 11.772'si). Sınır kaldırıldı (aşılırsa günlüğe uyarı düşer). `look="smile"` gibi
  görünüm kodları artık çeviriye gönderilmiyor; "A-Alright.", "Aaah..." gibi kısa ünlemler dosya adı sanılmıyor.
- **Unity:** Naninovel oyunlarında sahnedeki UI kalıp yazıları ("Lorem ipsum", "Choice text") metin sayılıp "66 satır"
  gibi yanıltıcı bir sonuç veriyordu; artık alınmıyor. TextMeshPro'da eksik harf denetimi dinamik atlasları ve yedek
  font zincirini de hesaba katıyor (gereksiz ğ→g, ş→s dönüşümü yapılmıyor).
- **Unity:** Tek parça `.assets` dosyalarına bileşen metni yazılırken nesneler eşleşmiyor, hiçbir şey yazılmıyordu.
- **Unity / Naninovel:** Capri oyun klasörü dışından çalıştırıldığında senaryoların tip bilgisi
  (`globalgamemanagers.assets`) bulunamıyor, yalnızca menü metinleri yazılıp çeviri "tamamlandı" görünüyordu. Bağlı
  dosyalar artık oyunun klasöründe aranıyor; bir senaryo bile yazılamazsa oyun dosyasına dokunulmuyor ve hata gösteriliyor.
- Yerel model kartının durumu, Yerel Modeller sayfası açılmadan da doğru görünüyor.

## [1.0.6] - 2026-11-16
### Yeni
- **Unity bileşen metinleri, BepInEx'siz:** Metnini tablo yerine bileşenlerinde tutan Unity oyunları (PlayMaker
  durum makineleri, sahnedeki UI Text / TextMeshPro, `<Language en="…" jp="…"/>` gibi çok dilli XML tabloları; tümü
  tek paket `data.unity3d` içinde de olabilir) artık doğrudan dosyadan çevriliyor. Alanlar, oyunun kendi DLL'lerinden
  üretilen tip bilgisiyle okunur (Mono: Managed/*.dll, IL2CPP: GameAssembly + metadata). Her bileşen tam okunmalı ve
  geri yazılınca bayt bayt aynı çıkmalı; tutmayanlara dokunulmaz. PlayMaker'da yalnızca oyunun dil dalında (English
  durumu ve ondan zincirlenen durumlar) dile göre değer alan metin çevrilir: her dilde aynı kalan oda/poz/kayıt
  anahtarları, sahne ve değişken adları korunur. Sayılı dil seçicileri (dil değişkeni 0/1/2…) adlı seçicilerden
  öğrenilir. Kişi adı tabloları çevrilmez; dil menüsündeki "English" yazısı "Türkçe" olur. TextMeshPro'da eksik harf,
  fontun yedekleri, TMP Ayarları'ndaki genel yedekler ve varsayılan font zinciriyle birlikte değerlendirilir.
  Kayıttan sonra paket yeniden okunup her değişiklik doğrulanır; tutmazsa oyun dosyası değiştirilmez. Paket LZ4 ile
  kaydedilir (boyut aynı kalır). Örnek bir oyunda: 380 PlayMaker, 379 arayüz, 102 tablo metni; 46.502 nesneden
  yalnızca metin taşıyan 426'sı değişti, oyun açılışta hatasız yükleniyor.
- **Unity bileşen okuyucusu isteğe bağlı:** Tip bilgisi üreticisi (TypeTreeGeneratorAPI 0.0.10, 7,5 MB) yerel DLL'inde
  GPL-3.0 lisanslı AssetRipper kodu içerdiği için Capri paketine konmuyor; gereken oyunda bir kez izin istenip
  PyPI'dan sabit sürüm ve SHA-256 doğrulamasıyla `tools/typetree` klasörüne indiriliyor. "Hayır" denirse BepInEx yolu
  aynen kalır.
- **Yerel model (dahili), Ollama'sız:** TranslateGemma 4B/12B ve MiLMMT-46 4B, Capri'nin içinde llama.cpp
  (llama-server, Vulkan) ile çalışıyor. Yerel Modeller sayfasından tek tıkla indirilir; 37 MB'lık çalışma ortamı ilk
  indirmede kurulur. Sürümler sabit, her dosya SHA-256 ile doğrulanır, zararlı arşiv yolları reddedilir. Sunucu
  yalnızca 127.0.0.1'i dinler; ilk çeviride açılır, 5 dakika kullanılmazsa ya da Capri kapanınca (çökse bile) kapanır.
  `--fit` ile model ekran kartına sığdırılır, sığmayan kısım işlemciye düşer. Her modelde "Hafif" / "Yüksek sistem
  gerektirir" etiketi, gereken ekran kartı belleği ve RAM, ölçülen hız yazıyor; kart yetersizse uyarı çıkıyor.
  Ölçüm (RTX 5070): TranslateGemma 4B ~10 satır/sn, 12B ~4 satır/sn (Ollama'da 1,4: Ollama paketi 12 GB kartta
  işlemciye taşıyor), MiLMMT tek satır ~0,1 sn. Ekran çevirisinde MiLMMT kuruluysa o kullanılır. Vulkan, CUDA ile
  neredeyse aynı hızda olduğu için (8,5 / 9,4 satır/sn) 630 MB'lık CUDA paketi sunulmuyor. Uygulama güncellemesi
  indirilen modelleri silmez.
- **Yerel çeviri modelleri (Ollama):** TranslateGemma (4B/12B) ve MiLMMT-46 4B, model kartlarındaki resmi istem
  biçimleriyle çalışıyor. TranslateGemma ardışık satırları tek blokta (bağlamıyla) çevirir; satır sayısı tutmazsa
  satır satır yeniden dener. Sağlayıcılar → Ollama'da ekran kartına göre önerilen model işaretlenir ve Capri içinden
  ilerleme çubuğuyla indirilir. Varsayılan Ollama modeli artık `translategemma:4b`; Qwen önerileri kaldırıldı.
  Yalnızca çeviri yapan modeller kalite editörü olarak kullanılmaz (düzeltmeleri Gemini yazar).
- **Ekran çevirisi:** Okuma zayıfsa altyazı yazısı arka plandan ayıklanıp (koyu konturun içi / parlak ya da sarı
  pikseller) yeniden okunur. Yapay altyazı karelerinde: gökyüzü + konturlu yazı %73 → %97, gökyüzü + sarı yazı
  %48 → %96, karmaşık sahne + ince yazı %51 → %79. Koyu sahnelerde değişiklik yok; ek süre en fazla ~40 ms.
- **Hazır arayüz sözlükleri:** İspanyolca, Almanca, Fransızca, Rusça, Portekizce (Brezilya), İtalyanca ve Lehçe
  pakete eklendi; bulut anahtarı olmayan kullanıcılar da kullanabilir. Yeni sürümle eklenen metinler gerekirse
  anahtarla tamamlanır. Çeviri yer tutucuyu başka yere taşısa da simgeli düğmeler doğru çevrilir.
- Yerel modellerin lisansları (NLLB-200: CC-BY-NC 4.0) Yerel Modeller sayfasında ve üçüncü taraf bildirimlerinde.
- **Yama güvenliği:** İçe aktarılan yamanın her satırı motorun etiket kuralıyla kaynağa göre denetleniyor. Kaynakta
  olmayan etiket, kod ya da bağlantı (Ren'Py `{a=…}` / `[…]`, RPG Maker eklentilerinin çalıştırdığı `\js<…>`), fazladan
  satır sonu, kontrol karakteri ve anlamsız uzunluktaki satırlar alınmıyor; kaç satırın alınmadığı bildiriliyor. Arşiv
  boyutu ve satır sayısı sınırlı (sıkıştırma bombasına karşı).
### Kaldırılanlar
- **Topluluk yamaları** (uygulama içinden GitHub'da yama arama ve indirme, "Toplulukla paylaş"): yabancıların dosyalarını
  indirip oyun dosyalarına yazmak güvenlik riski taşıyordu. Yamalar artık yalnızca elle, bilinen birinden alınan dosyayla
  içe aktarılıyor.
### Düzeltmeler
- **Ollama çok yavaştı:** (1) Windows'ta `localhost` önce IPv6 (`::1`) deneniyor, Ollama orada dinlemediği için her
  istek ~2 sn bekliyordu; artık `127.0.0.1` kullanılıyor (kayıtlı adresler de düzeltiliyor). (2) Her istekte farklı
  bağlam boyutu (`num_ctx`) gidiyor, Ollama da modeli her seferinde yeniden yüklüyordu; boyut artık kademeli.
  RTX 5070'te ölçüm: TranslateGemma 4B 2,4 → 11,6 satır/sn, MiLMMT 4B 0,47 → 8,9 satır/sn (tek satır ~0,1 sn).
- Yerel modeller etiketlerin içine boşluk koyabiliyordu ("{i} Gerçekten…"); kaynakta bitişik olan boşluk siliniyor.
- TranslateGemma 12B yalnızca 16 GB ve üstü kartlara öneriliyor: Ollama paketi 12 GB kartta işlemciye taşıyor.
- Japonca/Çince kaynaklı oyunlarda yalnızca Latin harfi "harf" sayılıyordu: Ren'Py çeviri şablonları, arayüz metni
  taraması, kalite editörü, yerel modeller ve RPG Maker XP/VX/VX Ace okuyucusu bu satırları atlıyordu.
- **RPG Maker MV/MZ:** `CommonEvents.json` (ortak olaylar: telefon, gün sonu, menüden çağrılan konuşmalar),
  `Troops.json` (savaş konuşmaları) ve kayan metin (405) hiç okunmuyordu; bir oyunda konuşmaların üçte biri
  İngilizce kalıyordu. Artık hepsi çevriliyor.
- **RPG Maker:** `System.json` menü ve savaş terimleri çıkarılıyor ama oyuna yazılmıyordu; artık yazılıyor
  (ilk harf büyük). Eklentilerin okuduğu "not" alanları çevrilmiyor.
- **RPG Maker:** Bulut motorları Ren'Py'nin etiket kuralını kullanıyordu; "[Axe] …" gibi açıklamalar ve
  `\name[…]` içeren satırlar "etiket bozuldu" sayılıp İngilizce bırakılıyordu. RPG Maker artık kendi kodlarıyla
  (`\C[n]`, `\V[n]`, `\pop<1>`, `%1`, seçenek koşulları `if(...)`) denetleniyor.
- **RPG Maker:** Satır başındaki konuşmacı adı (`\name[...]`) satırdan ayrı çevriliyor; aynı ad her satırda aynı
  kalıyor ve Çeviri Editörü'nde ayrı düzenlenebiliyor.
- Yalnızca Çince/Japonca karakterden oluşan satırlar "harf yok" sayılıp atlanıyordu; artık çevriliyor. Önbellekte
  çevrilmeden kalmış bu tür satırlar yeniden deneniyor.
- RPG Maker: Ses efekti nesnelerindeki dosya adlarına (`"name": "Attack"`) asla dokunulmuyor.

## [1.0.5] - 2026-11-14
### Yeni
- **Utage desteği (Unity):** Japon görsel roman motoru Utage'nin senaryo kitapları IL2CPP oyunlarda da (tip bilgisi
  olmadan) okunup yazılıyor; yalnızca değişen metin hücrelerinin baytları değişir. Çeviri oyunun İngilizce sütununa
  yazılır, oyunda English seçilince görünür. BepInEx gerekmez.
- **I2 Localization desteği (Unity):** Yaygın yerelleştirme eklentisinin `I2Languages` kaynağındaki metin terimleri
  çevriliyor; resim/ses terimlerine (ör. logo) dokunulmuyor.
- **Çok dilli tablolar:** `Key / Japanese / English` gibi başlıklı TextAsset tablolarının İngilizce sütunu çevriliyor;
  `sharedassets` dosyaları da taranıyor.
- **TextMeshPro font kontrolü:** Oyunun TMP fontlarında olmayan harfler (ör. ğ ş ı İ) oyuna yazılırken en yakın harfle
  değiştiriliyor (ğ→g, ş→s, ı→i), böylece kutu olarak görünmüyorlar. Analiz bunu açıkça gösteriyor.
- **Arayüz dili:** Üst çubuktaki dil seçiciyle 17 dil. Türkçe ve İngilizce hazır gelir; diğer diller ilk seçildiğinde
  bulut motoruyla bir kez çevrilip saklanır. Seçilen dil çeviri hedefi de olur. İlk açılışta Windows'un dili kullanılır.
- **Topluluk yamaları:** Kütüphane ve Editör'deki "Topluluk yamaları" ile GitHub'da paylaşılmış yamaları ara, indir
  ve açık oyuna uygula (yalnızca GitHub konu eklerinden indirilir). Paylaşırken GitHub'ın kabul ettiği `.zip` kopyası
  da hazırlanır.
- **Ortak çeviri belleği:** Kısa arayüz metinleri ("Save", "Load Game") bir oyunda çevrilince diğer oyunlarda
  API'ye gitmeden kullanılır; dile göre ayrı tutulur, oyunun kendi çevirisini ezmez.
- **Windows bildirimi:** Capri arka plandayken çeviri bitince ya da hata olunca bildirim (ayarlardan kapatılabilir).
- **Tek pencere:** Aynı Capri ikinci kez açılınca açık pencere öne gelir.
- **Tarama tahmini:** Bulunan Unity ve Unreal (açık .locres) oyunlarında da satır sayısı gösteriliyor.
- **Görev çubuğu ilerlemesi:** Çeviri sürerken Capri'nin görev çubuğu simgesi ilerlemeyi gösteriyor; hazırlık
  adımlarında kayan çubuk, durdurulunca sarı, hata olunca kırmızı (kısa süre sonra kaybolur).
### Değişiklikler
- Çeviri ayarları tek bir "Seçenekler" kartında toplandı; dar pencerede kartlar üst üste binmiyor.
- Kod temizliği: hiçbir yerden çağrılmayan eski yardımcılar (eski yedek/geri yükleme ve QA fonksiyonları, kullanılmayan
  RPG Maker/Unreal yardımcıları) ve kullanılmayan importlar kaldırıldı; davranış değişmedi.
### Düzeltmeler
- Unity: yazma sırasında UnityPy dosyayı açık tuttuğu için Windows'ta "Erişim engellendi" hatası oluşabiliyordu.
- Arayüz dili: analiz notları, uyarılar, onay pencereleri, hata ve sağlayıcı mesajları, simgeli düğmeler ("Projeyi aç"),
  "…" ile biten durum etiketleri ve ekran çevirisi pencereleri Türkçe kalıyordu. Tarih, yüzde ve binlik ayırıcı da
  seçilen dile göre yazılıyor. Bir test, Python'dan ekrana giden her mesajın İngilizce karşılığı olduğunu denetliyor.
- Eski sürümden kalan analiz sonuçları yok sayılıyor: 1.0.4'te "metin bulunamadı" denen Utage oyunları yeniden analiz edilir.

## [1.0.4] - 2026-11-08
### Yeni
- Çeviri bitince Windows'un uyarı sesi yerine Capri'ye özel kısa, ince bir çan sesi; hata olursa daha kısık, alçalan bir ses.
  Çeviri ayarlarındaki "Bitince ses çal" ile kapatılabilir.

### Düzeltmeler
- **Ren'Py "translate komutu başarısız: 1":** şablon üretilirken betik arşivleri geçici olarak gizleniyordu; aynı arşivde
  resim/ses/Live2D modeli olan oyunlarda (ör. DLC arşivleri) bunlar da kayboluyor, oyunun açılış kodu çöküyordu.
  Artık gizlenen arşivin yerine yalnızca betik dışı dosyaları içeren geçici bir arşiv konuyor; işlem sonunda orijinal
  arşiv aynen geri geliyor.
- **Ren'Py font yaması orijinal motordaki gibi:** 1.0.3'te Türkçe harfi eksik tek bir font bile olsa oyunun bütün
  arayüz fontları DejaVu'ya zorlanıyordu. Artık yalnızca eksik font, `tl/<dil>/` içinde aynı adla değiştiriliyor
  (Ren'Py onu sadece o dil seçiliyken kullanır); zorlama yalnızca Çince/Japonca/Korece'de, gerektiğinde yapılıyor.
- **Ren'Py oyunu çeviriden sonra hâlâ İngilizce açılıyordu:** Türkçe yalnızca ilk açılışta bir kez seçiliyordu; kendi
  dil seçim ekranı olan oyunlarda (ör. English/中文/Русский) oyuncunun seçimi bunu kalıcı olarak
  eziyordu. Artık oyun, ayarlardaki Capri düğmesiyle başka dil seçilmedikçe her açılışta çeviri dilinde başlıyor.
  "English" düğmesi de oyunun hazır İngilizcesi varsa ona geçiyor (eskiden orijinal dile, ör. Rusçaya dönüyordu).
- **Gemini uzun oyunlarda çok yavaşlıyordu (18 bin satır 2 sa 22 dk):** hız sınırına takılınca anahtarın erişebildiği
  21 modelin hepsine (yavaş "pro" ve "düşünen" modeller dahil) kayıyordu; içerik filtresine takılan tek bir satır da
  40'lık partiyi 21 model × 4 tur denetip dakikalarca bekletiyordu. Artık orijinal motordaki gibi yalnızca hızlı
  (lite) modeller kullanılıyor (ayarlardan seçilen model başta kalır); engellenen satır tek istekle ayrıştırılıyor.
  Zaman aşımı 60 sn.
- **Ollama Latin harfi olmayan satırları atlıyordu:** Rusça/Japonca gibi kaynak satırlar çevrilmeden kalıyordu.
- **Ren'Py analizi bazı oyunlarda metinleri çok eksik sayıyordu:** yalnızca Latin harfli satırlar sayılıyordu, bu yüzden
  Rusça/Japonca/Çince yazılmış oyunlarda diyalogların neredeyse hepsi atlanıyordu (ör. 17.500 yerine 1.357). Artık her
  alfabe sayılıyor, ses/resim dosya yolları ayıklanıyor.
- **Paketli İngilizce kaynak kullanılmıyordu:** oyunun İngilizce çevirisi `scripts.rpa` içinde (`tl/english`) duruyorsa
  görülmüyor, çeviri oyunun orijinal dilinden yapılıyordu. Artık bu dosyalar geçici bir klasöre çıkarılıp kaynak olarak
  kullanılıyor (oyun klasörüne yazılmaz); analiz de bu İngilizce metinleri sayıyor.

## [1.0.3] - 2026-11-08
### Düzeltmeler
- **Gemini çok yavaştı ve yarıda takılıyordu:** 15 sn zaman aşımı uzun partileri kesiyor, biten iş çöpe gidip başka modelle
  baştan deneniyordu. Zaman aşımı 120 sn, parti 40 satır, anahtar başına 2 eşzamanlı istek, 2.5 Flash'ta "düşünme" kapalı.
  Ölçüm: 300 satır 8 sn (saniyede ~37 satır, önce ~7). Günlük kota dolunca sonsuz deneme yerine açık bir hata.
- **İlerleme:** çubuk yalnızca ileri gider ve partiler arasında gerçek hıza göre ilerler; ilk sonuç gelmeden tahmin geri sayılır,
  aşılırsa bunu söyler; sağlayıcı hız sınırı gibi durumlar çubuğun altında yazar.
- **Unity'de yazma adımı exe'de çöküyordu** (`UnityPy.resources` pakete girmemişti).
- **Güncelleme:** artık bat dosyası ve konsol penceresi yok; yeni sürümün kendi exe'si dosyaları değiştirir, bir dosya
  değiştirilemezse her şeyi geri alır, Capri yeniden açılınca sonucu bildirir.
- GPU paneli "Algılanıyor…"da kalıyordu.
- Eksik paket hatası "Yerel model ortamı eksik" olarak gösteriliyordu.
### Yeni
- Oyunu Capri'den açan **Oyna** düğmesi.
- Sözlük **içe / dışa aktarma** (JSON, CSV).
- Yama dışa aktarılınca **Toplulukla paylaş**: GitHub'da hazır bir konu açılır.
- OpenAI, Claude ve DeepL için **tahmini maliyet**.
- Çeviri biter ya da hata verirse, Capri arka plandaysa görev çubuğu yanıp söner.
- **Kalite editörü** Ren'Py dışındaki motorlarda ve Türkçe dışındaki dillerde de çalışıyor.
- Ren'Py'de Çince, Japonca, Korece için oyunun fontu yetmezse açık kaynak **Noto Sans** (onayla) indirilir.
- Tarama önerilerinde Ren'Py ve RPG Maker oyunları için yaklaşık satır sayısı.
- Yeni Durdur düğmesi.

## [1.0.2] - 2026-11-07
### Düzeltmeler
- Güncelleme penceresi: notlar kısa ve düzgün liste olarak görünüyor, düğmeler hizalı.
- Aynı anda iki Capri açıkken ikincisi birincinin (belki eski sürümün) arayüzüyle açılıyordu; artık her biri kendi arayüzünü kullanır.
- GitHub'ın derlediği pakette eksik kalan `numpy` eklendi (şifreli RPG Maker arşivleri hızlı açılır).

## [1.0.1] - 2026-11-07
### Düzeltmeler
- **Çeviri başlamıyordu:** Türkçe Windows'ta exe sürümünde `→`, `✔` gibi karakterler içeren her günlük satırı işi düşürüyordu
  (`'charmap' codec can't encode`). Günlük yazmak artık hiçbir koşulda işi durduramaz.
- Hata yolunun kendisi de düşebildiği için proje "Çeviri sürüyor" durumunda takılı kalıyordu; artık her hata açıkça bildirilir,
  uygulama çeviri sırasında kapansa bile proje takılı kalmaz.
- Açılışta her proje "son işlem az önce" görünüyordu: kapak görseli yüklemek işlem sayılıyordu.
- Güncellemeden sonra yeni kod eski arayüz dosyalarıyla açılabiliyordu (WebView2 önbelleği); arayüz değişince önbellek temizlenir.
- **Unity StreamingAssets metinleri çevriliyor ama oyuna yazılmıyordu;** artık yazılıyor ve yedekleniyor.
- BepInEx reddedilince oyuna hiçbir şey yazılmadığı hâlde "Çeviri tamamlandı" deniyordu. İzin artık çeviriden önce isteniyor (boşuna API
  harcanmaz) ve yazılan satır yoksa bu açıkça söyleniyor.
- Ollama çevirileri hedef dil ne olursa olsun Türkçe talimat kullanıyordu; artık hedef dile göre.
- Çevrilmiş oyunda çeviri tekrar başlatılınca Türkçe metin yeniden çevrilebiliyordu; "Baştan çevir" önce orijinalleri geri yükler.
- Süre tahmini her oyunda ~5 sn çıkıyordu. Artık metin miktarı, önbellek, motor ve anahtar sayısına göre hesaplanır;
  gerçek çevirilerden öğrenir.
- Gevşek Steam eşleşmesi başka oyunun adını ve kapağını getirebiliyordu.
- Unity analizi oyun klasörüne geçici font dosyası yazıyordu; artık yazmıyor.
### Arayüz
- Çeviri durumları netleşti: düğme "Çeviri devam ediyor %31" olur, bitince kilitlenip "Çeviri tamamlandı"ya döner;
  durdurulunca "Kaldığı yerden devam et", hata olunca "Tekrar dene".
- İlerleme paneli: Yedek · Hazırlık · Çeviri · Yazma adımları, yüzde, satır sayısı, hız, canlı kalan ve geçen süre.
- Hatalar anlaşılır dilde: ne oldu, ne yapmalı, gerekiyorsa ilgili sayfaya düğme; teknik ayrıntı katlanır bölümde.
- Analiz paneli: çevrilecek satır, kelime, hazır çeviri, tahmini süre ve font uyumu; teknik notlar katlanır bölümde.
- Teknik günlük `portable_cache/capri.log` dosyasına da yazılır.
### Yeni
- **Otomatik oyun bulma:** Kütüphane; Steam, Epic, GOG, sürücülerdeki Games/Oyunlar klasörleri ve eklediğin klasörleri tarar (yalnızca okur).
  Bulunanlar öneri olarak listelenir, tek tıkla eklenir. Açılışta otomatik çalışır, kapatılabilir.
- **Ren'Py çok dilli hedef:** Türkçe dışındaki 16 dile de çeviri (`tl/<Dil>`); fontlar hedef dilin karakterlerine göre denetlenir.
- **Unreal IoStore:** metinler .pak içinde yoksa `.utoc` kapsayıcıları açık kaynak `retoc` ile okunur (araç onay alınarak indirilir).
- Güncelleme penceresinde "Bu sürümde" notları.
- GitHub Actions: test ve etiketle otomatik sürüm; sertifika tanımlanırsa exe imzalama.
### Performans
- Unity oyun açma: 14 sn → 5 ms (`resources.assets` algılamada 3 kez ayrıştırılıyordu; artık analizde 1 kez).
- Analiz arka planda çalışır ve uygulamayı kilitlemez; değişmeyen oyunun sonucu diskten anında gelir.
- Kapak görselleri her olayda base64 olarak taşınmıyor (proje başına ~280 KB → ~0,5 KB).
- Çeviri önbelleği yazımı yaklaşık 10 kat hızlı; editör araması her tuşta dosya okumuyor ve tüm satırları doğrulamıyor.
- Açılışta PyTorch yüklenmiyor; yalnızca yerel motor seçiliyse hazırlanır.
- Arayüz değişmeyen içeriği yeniden çizmiyor; olay kanalı boştayken uyuyor ve tepki süresi 100 ms'den 40 ms'ye indi.

## [1.0.0] - 2026-11-03
İlk herkese açık sürüm.

### Oyun çevirisi
- **Ren'Py:** `.rpy`, `.rpyc`, `.rpa`; diyalog sırasıyla bağlamlı çeviri, kalite düzeltme turu, Türkçe font yaması.
- **Unity:** `resources.assets` TextAsset ve StreamingAssets; BepInEx + XUnity.AutoTranslator otomatik kurulumu
  (Mono → BepInEx 5, IL2CPP → BepInEx 6) ve tek tıkla kaldırma.
- **Unreal Engine 4/5:** açık `.locres` dosyaları ve `.pak` içindekiler. Paketler açık kaynak `repak` aracıyla açılır
  (araç onay alınarak indirilir); çeviri `Paks/~mods` altına yama paketi olarak eklenir. Şifreli paketler için AES anahtarı.
- **RPG Maker MV / MZ** (JSON) ve **XP / VX / VX Ace** (Ruby Marshal; değişmeyen her bayt korunur). Şifreli arşivler
  (`Game.rgss3a`, `.rgss2a`, `.rgssad`) uygulamanın içinde açılır, yedeklenir ve tek tıkla geri konur.
- **JSON Çevirici:** motor bağımsız dil dosyaları.
- Etiket ve değişken koruması, bozulan satırlar için inceleme listesi, durdur / kaldığı yerden devam.
- Çeviri Editörü (düzelt, API harcamadan oyuna uygula) ve `.capripatch` yama paylaşımı.
- Oyuna özel bağlam: karakter tarama, terimler, hitap (sen/siz), oyun notları.
- Her değişiklikten önce otomatik yedek; Yedekler sayfasından geri yükleme.

### Çeviri motorları
- Google Gemini (tüm uygun modeller hız sırasıyla, çoklu anahtarla paralel), OpenAI, Claude, DeepL, Ollama.
- Çevrimdışı OPUS-MT ve NLLB-200 (GPU); NLLB fp16'ya küçültülebilir (2,3 → 1,2 GB).
- Yerel model ortamı (PyTorch), ekran kartının sürücüsüne uygun sürümle uygulama içinden kurulur.
- GPU hızlandırma: CUDA ön hazırlığı, TF32, VRAM temizliği, modelin VRAM'e ön yüklenmesi.

### Ekran çevirisi (OCR)
- `Ctrl+Shift+T` ile alan seç ve çevir; `Ctrl+Shift+Y` ile alanı sabitle, canlı çevrilsin.
- Windows'un yerleşik OCR motoru, çoklu monitör ve DPI desteği; çeviri pencereleri ekran yakalamaya görünmez.

### Uygulama
- Kurulumsuz, taşınabilir Windows sürümü (`Capri.exe`).
- Uygulama içi güncelleme: yeni sürüm ve notları gösterilir, tek tıkla indirilip kurulur.
- API anahtarları Windows Kimlik Bilgisi Yöneticisi'nde şifreli saklanır.
- Metin Çevirici, sürükle-bırak ile oyun ekleme, Steam kapak görselleri, bildirim merkezi.
