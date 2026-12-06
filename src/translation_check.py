"""
Capri — Yapay zekâ çeviri çıktısı denetimi
==========================================
Bütün yapay zekâ yolları (Gemini, OpenAI uyumlu sohbet modelleri, Claude) bir satırın çevirisini önbelleğe yazmadan önce
burada denetler. Modeller ara sıra satırı başka dile çevirir (İngilizceden Japoncaya, Japoncadan İngilizceye), cümleye
yabancı alfabe karıştırır ("görünけど") ya da satırı kaynak dilde bırakır. Böyle bir satır başka bir modelle yeniden
çevrilir; her modelin sorunlu satır oranı da tutulur ve sık bozan model sıranın sonuna alınır.

Denetim yalnızca kesin işaretlere bakar (yabancı alfabe, kaynak dilin işlev sözcükleri); özel adlar, ses yansımaları
ve kısa satırlar işaretlenmez.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

# Hedef dilin kendi alfabesi sayılmayan yazı sistemleri
_SCRIPTS = {
    "cjk": re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uff66-\uff9f]"),
    "cyrillic": re.compile(r"[\u0400-\u04ff]"),
    "greek": re.compile(r"[\u0370-\u03ff]"),
    "arabic": re.compile(r"[\u0600-\u06ff]"),
    "hebrew": re.compile(r"[\u0590-\u05ff]"),
    "thai": re.compile(r"[\u0e00-\u0e7f]"),
    "devanagari": re.compile(r"[\u0900-\u097f]"),
}
_NATIVE = {"ja": {"cjk"}, "zh-CN": {"cjk"}, "zh-TW": {"cjk"}, "ko": {"cjk"}, "ru": {"cyrillic"}, "uk": {"cyrillic"},
           "bg": {"cyrillic"}, "sr": {"cyrillic"}, "el": {"greek"}, "ar": {"arabic"}, "fa": {"arabic"},
           "he": {"hebrew"}, "th": {"thai"}, "hi": {"devanagari"}}
# İngilizcenin işlev sözcükleri: bir cümlede birkaç tanesi birden geçiyorsa satır İngilizcedir. Türkçede de sözcük olan
# "her", "can", "not" sayılmaz.
_ENGLISH = frozenset("""
the and you your this that what with have are was were but from she they them his could would should about because
been here there how into know like only really still then when where why will want don't i'm it's you're can't
""".split())
_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")
_CODE = re.compile(r"\\[A-Za-z]+\[[^\]]*\]|\\[A-Za-z]+<[^>]*>|<[^<>]*>|\{[^{}]*\}|\[[^\[\]]*\]|%\w+")


def _english_words(text: str) -> tuple:
    words = [w.lower() for w in _WORD.findall(_CODE.sub(" ", text.replace("\u2019", "'")))]
    return words, [w for w in words if w in _ENGLISH]


def problem(source: str, target: str, target_lang: str = "tr") -> str:
    """Çevirinin kesin bir sorunu varsa kısa açıklaması, yoksa boş metin."""
    if not target or target_lang.startswith("en"):
        return ""
    allowed = _NATIVE.get(target_lang, set())
    seen = set(source)
    for name, rx in _SCRIPTS.items():
        if name not in allowed and any(ch not in seen for ch in rx.findall(target)):
            return "yabancı alfabe karışmış"
    words, english = _english_words(target)
    if len(words) >= 4 and len(english) >= 2 and len(english) / len(words) >= 0.2:
        _src_words, src_english = _english_words(source)
        if target == source or len(english) * 2 >= len(src_english):
            return SOURCE_LANGUAGE
    return ""


SOURCE_LANGUAGE = "kaynak dilde kalmış"


# ── Bozulmuş sözcükler ("Araba" → "Ereba") ──────────────────────────────────────
# Modeller ara sıra bir sözcüğü bir iki harf değiştirip var olmayan bir sözcüğe çevirir. Sözlük olmadan da iki kesin
# işaret var: (1) kaynakta olduğu gibi kalması gereken bir ad hedefte bir iki harfi değişmiş hâlde duruyor; (2) oyunun
# çevirilerinde sık geçen bir sözcüğün tek seferlik, bir iki harfi farklı bir eşi çıkıyor. İşaretlenen satır bir kez
# daha çevrilir; yeni çeviri bu sözcüğü taşımıyorsa o alınır, yoksa ilk çeviri kalır (satır hiçbir zaman kaynakta
# bırakılmaz).
_LETTERS = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
_SENTENCE_END = set(".!?…:;\"“”«»—–-([*#~>")

# Dillerin kendi dillerindeki adları → dil kodu: dil seçim listesinde her dil kendi adıyla yazılır ("Español", "日本語")
LANGUAGE_NAMES = {
    "English": "en", "日本語": "ja", "简体中文": "zh-CN", "繁體中文": "zh-TW", "中文": "zh", "한국어": "ko",
    "Español": "es", "Français": "fr", "Deutsch": "de", "Italiano": "it", "Português": "pt",
    "Português (Brasil)": "pt-BR", "Русский": "ru", "Polski": "pl", "Türkçe": "tr", "Українська": "uk",
    "Tiếng Việt": "vi", "ไทย": "th", "Bahasa Indonesia": "id", "Nederlands": "nl", "Čeština": "cs", "Magyar": "hu",
    "Svenska": "sv", "Suomi": "fi", "Dansk": "da", "Norsk": "no", "العربية": "ar", "Ελληνικά": "el", "Română": "ro",
    "Български": "bg", "Filipino": "fil", "Bahasa Melayu": "ms"}
# Aynı dillerin İngilizce adları: birçok motorun dil menüsü bunları kullanır (Naninovel: "English", "Japanese")
_ENGLISH_NAMES = {
    "japanese": "ja", "chinese": "zh", "simplified chinese": "zh-CN", "traditional chinese": "zh-TW",
    "korean": "ko", "spanish": "es", "french": "fr", "german": "de", "italian": "it", "portuguese": "pt",
    "brazilian portuguese": "pt-BR", "russian": "ru", "polish": "pl", "turkish": "tr", "ukrainian": "uk",
    "vietnamese": "vi", "thai": "th", "indonesian": "id", "dutch": "nl", "czech": "cs", "hungarian": "hu",
    "swedish": "sv", "finnish": "fi", "danish": "da", "norwegian": "no", "arabic": "ar", "greek": "el",
    "romanian": "ro", "bulgarian": "bg", "malay": "ms"}
_NATIVE_NAMES = {name.casefold(): code for name, code in LANGUAGE_NAMES.items()}
_NAME_OF = {code: name for name, code in LANGUAGE_NAMES.items()}


def _base(code: str) -> str:
    return (code or "").split("-")[0].split("_")[0].lower()


def language_code(text: str) -> Optional[str]:
    """Tek başına bir dil adıysa ("English", "日本語", "JAPANESE") dil kodu, değilse None."""
    key = text.strip().casefold() if isinstance(text, str) else ""
    return _NATIVE_NAMES.get(key) or _ENGLISH_NAMES.get(key)


def language_names(texts, source_lang: str, target_lang: str) -> Dict[str, str]:
    """Dil seçim listesindeki adların sabit karşılıkları; bunlar modele gönderilmez.
    Oyunda tek başına duran en az iki farklı dilin adı varsa bu bir dil listesidir; tek bir "English" (ör. ders adı)
    liste sayılmaz ve normal çevrilir. Capri kaynak dilin metninin yerine hedef dili yazdığı için listede kaynak dilin
    seçeneği artık çeviriyi açar: adı hedef dilin kendi adı olur ("English" → "Türkçe", "ENGLISH" → "TÜRKÇE").
    Liste hedef dili kendi adıyla zaten içeriyorsa kaynak dilin adı değişmez. Diğer dillerin kendi adları ("日本語", "Español")
    olduğu gibi kalır; İngilizce adları ("Japanese") arayüzün geri kalanı gibi normal çevrilir.
    Yeni bir dil ekleyen motorlar (Ren'Py) bu işlevi kullanmaz: orada kaynak dilin seçeneği kaynak dili açar."""
    found = {t: code for t in texts if isinstance(t, str) for code in [language_code(t)] if code}
    codes = {_base(code) for code in found.values()}
    if len(codes) < 2:
        return {}
    try:
        from languages import SUPPORTED_LANGUAGES
        target_name = SUPPORTED_LANGUAGES[target_lang].name_native
    except KeyError:
        target_name = _NAME_OF.get(target_lang) or _NAME_OF.get(_base(target_lang))
    source = _base(source_lang)
    source = "en" if source in ("", "auto") else source
    # Oyun hedef dili kendi adıyla ("Türkçe") zaten sunuyor mu? İngilizce adı ("Turkish") sayılmaz: Naninovel gibi
    # motorların her dili İngilizce adıyla listeleyen etiket tablosunda da geçer
    has_target = any(_base(code) == _base(target_lang) and t.strip().casefold() in _NATIVE_NAMES
                     for t, code in found.items())
    result: Dict[str, str] = {}
    for text, code in found.items():
        name = text.strip()
        if _base(code) == source and target_name and not has_target:
            if name.isupper():
                new = target_name.upper()
            elif name.islower():
                new = target_name.lower()
            else:
                new = target_name
            result[text] = text[:len(text) - len(text.lstrip())] + new + text[len(text.rstrip()):]
        elif name.casefold() in _NATIVE_NAMES:
            result[text] = text
    return result


# Harf çevirisi (transliterasyon) farkı bozulma değildir: Doctor → Doktor, Philip → Filip
_PHONETIC = (("ph", "f"), ("th", "t"), ("ck", "k"), ("qu", "kv"), ("c", "k"), ("q", "k"), ("w", "v"), ("x", "ks"),
             ("y", "i"), ("j", "c"), ("ı", "i"), ("ğ", "g"), ("ş", "s"), ("ç", "c"), ("ö", "o"), ("ü", "u"),
             ("é", "e"), ("è", "e"))


def _lower(word: str) -> str:
    return word.replace("I", "ı").replace("İ", "i").lower()


def _phonetic(word: str) -> str:
    word = _lower(word)
    for a, b in _PHONETIC:
        word = word.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", word)


def _stem(word: str) -> str:
    return re.split(r"['’]", word, 1)[0]


def _distance(a: str, b: str, limit: int) -> int:
    """Levenshtein uzaklığı; limit aşılınca limit + 1."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0], best = row[0], i, i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
            best = min(best, row[j])
        if best > limit:
            return limit + 1
    return row[-1]


def _words(text: str) -> List[Tuple[str, bool]]:
    """(sözcük, cümle başında mı). Noktalamayla bitmeyen başlık biçimli satırlarda ("Makyaj Seti", "Skip Mode") her
    sözcük baş sayılır; büyük harfle bağıran sözcükler ("YAPAMAM") hiç alınmaz."""
    plain = _CODE.sub(" ", text)
    found = [(m.group(0), plain[:m.start()].rstrip()) for m in _LETTERS.finditer(plain)]
    title = (len(found) >= 2 and not plain.rstrip().endswith((".", "!", "?", "…"))
             and sum(w[:1].isupper() for w, _b in found) * 5 >= len(found) * 3)
    return [(w, title or not before or before[-1] in _SENTENCE_END) for w, before in found
            if not (len(w) > 1 and w.isupper())]


def _close(a: str, b: str) -> bool:
    """a, b'nin bozulmuş eşi olabilir mi: bir iki harf farklı, biri öbürünün eki değil, harf çevirisi farkı değil."""
    la, lb = _lower(a), _lower(b)
    if la == lb or la.startswith(lb) or lb.startswith(la) or _phonetic(a) == _phonetic(b):
        return False
    shortest = min(len(la), len(lb))
    if shortest < 4:
        return False
    limit = 1 if shortest < 6 else 2
    return 0 < _distance(la, lb, limit) <= limit


def _interjection(word: str) -> bool:
    """Ünlem / uzatma ("Ohhh", "Heeeey", "Mmhpp"): modeller bunları serbestçe yazar, bozulma sayılmaz."""
    low = _lower(word)
    return bool(re.search(r"(.)\1\1", low)) or len(re.sub(r"(.)\1+", r"\1", low)) <= 3 or not re.search(r"[aeıioöuü]", low)


_FRONT, _BACK = set("eiöü"), set("aıou")
# Ünlü uyumuna uymayan ekler ("-yor", "-ken", "-ki", "-leyin"): uyum ekten önceki kısma bakılarak ölçülür ("-iyor"un
# bağlantı ünlüsü kökle uyumludur: "yutuyor" doğru, "yutiyor" bozuk)
_FIXED_SUFFIX = re.compile(r"(?:yor\w*|ken|ki|leyin|daki|deki|taki|teki)$")


def _harmonic(word: str) -> bool:
    """Büyük ünlü uyumu: ünlülerin hepsi ince ya da hepsi kalın."""
    vowels = [ch for ch in _FIXED_SUFFIX.sub("", _lower(word)) if ch in _FRONT or ch in _BACK]
    return not vowels or all(v in _FRONT for v in vowels) or all(v in _BACK for v in vowels)


def changed_names(source: str, target: str, vocabulary: Optional["Vocabulary"] = None) -> List[str]:
    """Kaynakta cümle içinde büyük harfle yazılmış (ad) ve çeviride aynen kalması beklenen sözcüğün hedefte bir iki
    harfi değişmiş eşleri ("Marianne" → "Merianne"). Oyunun başka satırlarında da aynı biçimde geçen karşılıklar
    (Ukraine → Ukrayna) bilinçli çeviridir, sayılmaz. Cümle başındaki büyük harfli sözcükler ad olmayabilir
    ("Skip Mode" → "Atlama Modu"), bu yüzden sayılmaz."""
    names = {_stem(w) for w, start in _words(source)
             if w[:1].isupper() and not start and len(_stem(w)) >= 4 and not _interjection(w)}
    if not names:
        return []
    low_target, low_source = _lower(target), _lower(source)
    names = {n for n in names if _lower(n) not in low_target}
    out = []
    for word, _start in _words(target):
        stem = _stem(word)
        if not stem[:1].isupper() or _lower(stem) in low_source or _interjection(stem):
            continue
        if vocabulary is not None and vocabulary.capitals.get(stem, 0) > 1:
            continue
        if any(_close(stem, name) for name in names):
            out.append(word)
    return out


def _suffix_only(a: str, b: str) -> bool:
    """İki biçim yalnızca son üç harfte mi ayrılıyor (aynı sözcüğün çekimleri: Annemin / Annenin)."""
    shared = 0
    for x, y in zip(_lower(a), _lower(b)):
        if x != y:
            break
        shared += 1
    return shared >= min(len(a), len(b)) - 3


class Vocabulary:
    """Oyunun çevirilerinde geçen sözcüklerin sıklığı (bozulmuş eşi bulmak için)."""

    NAME_MIN = 3        # ad: en az bu kadar geçen bir adın tek seferlik eşi şüphelidir
    WORD_MIN = 12       # sözcük: en az bu kadar geçen sözcüğün tek seferlik eşi şüphelidir

    def __init__(self, texts: Iterable[str] = (), target_lang: str = "tr"):
        self._lock = threading.Lock()
        self.harmony = target_lang.startswith("tr")     # ünlü uyumu yalnızca Türkçede bir işarettir
        self.names: Dict[str, int] = {}                 # cümle içindeki büyük harfli sözcükler (adlar)
        self.capitals: Dict[str, int] = {}              # bütün büyük harfli sözcükler
        self.words: Dict[str, int] = {}                 # küçük harfli sözcükler
        self.roots: Dict[str, int] = {}                 # uyuma uymayan sözcüklerin ilk dört harfi (ödünç kökler)
        for text in texts:
            self.add(text)

    def add(self, text: str) -> None:
        if not text:
            return
        with self._lock:
            for word, start in _words(text):
                stem = _stem(word)
                if stem[:1].isupper():
                    self.capitals[stem] = self.capitals.get(stem, 0) + 1
                    if not start:
                        self.names[stem] = self.names.get(stem, 0) + 1
                elif len(word) >= 3:
                    self.words[word] = self.words.get(word, 0) + 1
                    if self.harmony and len(word) >= 5 and not _harmonic(word):
                        self.roots[word[:4]] = self.roots.get(word[:4], 0) + 1

    def odd_words(self, source: str, target: str) -> List[str]:
        """Hedefte, sık geçen bir sözcüğün tek seferlik bozulmuş eşi gibi duran sözcükler: adlarda bir iki harf
        farkı; Türkçe sözcüklerde ise sık geçen eşi ünlü uyumuna uyarken bu tek seferlik biçimin uymaması ve
        aralarında yalnızca ünlü farkı olması ("araba" ↔ "ereba"). Kaynakta da geçen sözcükler (adlar, terimler),
        küçük harfle de yaygın olan sözcükler ("Bana") ve oyunda başka biçimleriyle geçen ödünç kökler (kafe, bira)
        sayılmaz."""
        low_source = _lower(source)
        out = []
        with self._lock:
            names, words, roots = dict(self.names), dict(self.words), dict(self.roots)
        for word, start in _words(target):
            stem = _stem(word)
            if _lower(stem) in low_source or _interjection(stem):
                continue
            if stem[:1].isupper():
                if start or names.get(stem, 0) > 1 or words.get(_lower(stem), 0) > 1:
                    continue
                if any(count >= self.NAME_MIN and _close(stem, other) and not _suffix_only(stem, other)
                       for other, count in names.items()):
                    out.append(word)
            elif (self.harmony and len(word) >= 5 and words.get(word, 0) <= 1 and not _harmonic(word)
                  and roots.get(word[:4], 0) <= 1):
                if any(count >= self.WORD_MIN and _harmonic(other) and _substituted(word, other)
                       for other, count in words.items()):
                    out.append(word)
        return out


_VOWELS = _FRONT | _BACK


def _substituted(word: str, other: str) -> bool:
    """Aynı uzunlukta, yalnızca bir iki ünlüsü değişmiş sözcük: "ereba" ↔ "araba", "yutiyor" ↔ "yutuyor",
    "aldim" ↔ "aldım". Ünsüz farkı (tarif / zarif, geldim / geldin) ayrı sözcüktür, sayılmaz."""
    if len(word) != len(other) or word == other:
        return False
    diff = [(a, b) for a, b in zip(word, other) if a != b]
    return len(diff) <= 2 and all(a in _VOWELS and b in _VOWELS for a, b in diff)


# Türkçe ek uyumu (dört yollu): kökün son ünlüsü a/ı → ı, e/i → i, o/u → u, ö/ü → ü. Sözlüksüz, kesin işaretler:
#  * "-yor" ekinin bağlantı ünlüsü: yut-u-yor, gel-i-yor; "yutiyor", "titruyor", "uyutmıyorsun" bozuktur.
#  * soru eki ayrı yazılır ve önceki sözcüğe uyar: "kötü mü", "ediyor mu"; "kötü mi", "ediyor mi" bozuktur.
#    Ödünç sözcüklerin istisnaları (saat mi, kabul mü, normal mi) ve adlar (Tracy mi) sayılmaz.
_FOUR = {"a": "ı", "ı": "ı", "e": "i", "i": "i", "o": "u", "u": "u", "ö": "ü", "ü": "ü"}
_YOR = re.compile(r"^(?P<stem>.*?)(?P<link>[ıiuü])yor\w*$")
_QUESTION = re.compile(r"([^\W\d_]{3,})[ \t]+(m([ıiuü])(?:y[ıiuü]m|s[ıiuü]n|y[ıiuü]z|s[ıiuü]n[ıiuü]z|yd[ıiuü]|ym[ıiuü]ş)?)"
                       r"(?=[\s?!.,…]|$)")


def _last_vowel(text: str) -> Optional[str]:
    vowels = [ch for ch in text if ch in _VOWELS]
    return vowels[-1] if vowels else None


def suffix_errors(text: str) -> List[str]:
    """Türkçe ek uyumu bozuk sözcükler ("yutiyor", "kötü mi")."""
    out = []
    for word, _start in _words(text):
        match = _YOR.match(_lower(word))
        if match:
            before = _last_vowel(match.group("stem"))
            if before and _FOUR[before] != match.group("link"):
                out.append(word)
    for match in _QUESTION.finditer(text):
        previous, particle, vowel = match.group(1), match.group(2), match.group(3)
        low = _lower(previous)
        before_text = text[:match.start()].rstrip()
        initial = not before_text or before_text[-1] in _SENTENCE_END
        if ((previous[:1].isupper() and not initial) or previous.isupper() or not _harmonic(low)
                or low.endswith(("l", "at", "et"))):
            continue
        before = _last_vowel(low)
        inner = {ch for ch in particle[1:] if ch in _VOWELS}
        if (before and _FOUR[before] != vowel) or len(inner) > 1:
            out.append(f"{previous} {particle}")
    return out


_UPPER = {"ı": "I", "i": "İ", "u": "U", "ü": "Ü"}
_CIRCUMFLEX = re.compile(r"[âîûÂÎÛ]")      # "mahkûm", "hâlâ": şapkalı ünlünün uyumu belirsiz, onarılmaz


def _same_case(old: str, new: str) -> str:
    return _UPPER[new] if old.isupper() else new


def repair_suffixes(text: str) -> str:
    """suffix_errors'ın bulduğu ek uyumu bozukluklarını kurala göre düzeltir: "-iyor"un bağlantı ünlüsü kökün son
    ünlüsüne uyar ("utaniyorum" → "utanıyorum", "söyliyordum" → "söylüyordum"), soru eki önceki sözcüğün son ünlüsüne
    ("boşalacak misin" → "boşalacak mısın"). Kural kesindir; birden çok yerden bozulmuş sözcüğe, uzatılmış ünleme
    ("Isstiyoruuum"), şapkalı ünlülü sözcüğe ve okunuşu belirsiz büyük harfli sözcükten ("Slime mı") sonraki soru
    ekine dokunulmaz."""
    if not text:
        return text
    chars = list(text)
    for found in _LETTERS.finditer(text):
        word, start = found.group(0), found.start()
        low = _lower(word)
        match = _YOR.match(low)
        if (not match or "yo" in match.group("stem") or len(low) != len(word) or _interjection(word)
                or _CIRCUMFLEX.search(low)):
            continue
        before = _last_vowel(match.group("stem"))
        if before and _FOUR[before] != match.group("link"):
            at = start + len(match.group("stem"))
            chars[at] = _same_case(chars[at], _FOUR[before])
    text = "".join(chars)
    for found in suffix_errors(text):
        previous, _sep, particle = found.rpartition(" ")
        if not previous or not particle:
            continue
        before = _last_vowel(_lower(previous))
        if not before or _CIRCUMFLEX.search(previous) or _interjection(previous) or previous[:1].isupper():
            continue
        right = "".join(_same_case(ch, _FOUR[before]) if _lower(ch) in "ıiuü" else ch for ch in particle)
        text = re.sub(rf"(?<![^\W\d_]){re.escape(previous)}([ \t]+){re.escape(particle)}(?![^\W\d_])",
                      lambda m: f"{previous}{m.group(1)}{right}", text, count=1)
    return text


def garbled(source: str, target: str, vocabulary: Optional[Vocabulary] = None, target_lang: str = "tr") -> List[str]:
    """Çevirideki bozulmuş görünen sözcükler (boşsa sorun yok)."""
    if not target:
        return []
    found = changed_names(source, target, vocabulary)
    if target_lang.startswith("tr"):
        found += [w for w in suffix_errors(target) if w not in found]
    if vocabulary is not None:
        found += [w for w in vocabulary.odd_words(source, target) if w not in found]
    return found


def better_retry(source: str, first: str, second: str, vocabulary: Optional[Vocabulary] = None,
                 target_lang: str = "tr") -> str:
    """Bozulmuş sözcük için yeniden istenen çeviriden hangisi alınır: ikinci çeviri daha az bozulmuşsa o."""
    if not second or problem(source, second, target_lang):
        return first
    worse = len(garbled(source, first, vocabulary, target_lang))
    return second if len(garbled(source, second, vocabulary, target_lang)) < worse else first


def acceptable_retry(source: str, target: str, target_lang: str = "tr") -> bool:
    """İkinci modelin çevirisi alınır mı? Yabancı alfabe hiçbir zaman; İngilizce kaynakta iki model de İngilizce
    bıraktıysa (şarkı adı, iki dilli metin) alınır, İngilizce olmayan kaynağın İngilizceye çevrilmesi alınmaz."""
    why = problem(source, target, target_lang)
    return not why or (why == SOURCE_LANGUAGE and len(_english_words(source)[1]) >= 2)


# ── Model sağlığı: hangi model ne sıklıkla sorunlu çeviri döndürüyor ─────────────
MIN_LINES = 60          # bu kadar satır görmeden model hakkında karar verilmez
BAD_RATE = 0.03         # sorunlu satır oranı bunu aşan model sıranın sonuna alınır
_lock = threading.Lock()
_health: Dict[str, List[float]] = {}     # model → [satır, sorunlu, son güncelleme]
_path: Optional[Path] = None


def _file() -> Path:
    global _path
    if _path is None:
        from paths import APP_DIR
        _path = APP_DIR / "portable_cache" / "model_quality.json"
        try:
            _health.update({k: list(v) for k, v in json.loads(_path.read_text(encoding="utf-8")).items()})
        except (OSError, ValueError, AttributeError):
            pass
    return _path


def record(model: str, lines: int, bad: int) -> None:
    """Bir modelin döndürdüğü satır ve sorunlu satır sayısını ekler (kalıcı)."""
    if not model or lines <= 0:
        return
    with _lock:
        path = _file()
        entry = _health.setdefault(model, [0, 0, 0])
        entry[0] += lines
        entry[1] += bad
        entry[2] = time.time()
        if entry[0] > 4000:                  # eski ölçümler yavaşça unutulur (model sürümü güncellenebilir)
            entry[0], entry[1] = entry[0] / 2, entry[1] / 2
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(_health), encoding="utf-8")
        except OSError:
            pass


def unreliable(model: str) -> bool:
    with _lock:
        _file()
        lines, bad = (_health.get(model) or [0, 0])[:2]
    return lines >= MIN_LINES and bad / lines > BAD_RATE


def rank(models: List[str]) -> List[str]:
    """Sık sorunlu çeviri döndüren modeller sona alınır (sıra başka türlü korunur)."""
    return sorted(models, key=unreliable)


__all__ = ["problem", "acceptable_retry", "garbled", "changed_names", "better_retry", "Vocabulary", "record", "unreliable",
           "rank", "SOURCE_LANGUAGE"]
