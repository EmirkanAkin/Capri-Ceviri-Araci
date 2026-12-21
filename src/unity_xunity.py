"""
Capri — oyunda hazır duran XUnity.AutoTranslator çeviri paketleri
==================================================================
Bazı Unity oyunlarının İngilizcesi oyun dosyalarında değil, BepInEx/XUnity ile gelen bir çeviri paketindedir (çoğu zaman
hayran çevirisi): ``BepInEx/Translation/en/Text/*.txt`` içinde ``日本語=English`` satırları. Oyun Japonca metni
gösterirken XUnity onu bu dosyadan İngilizceyle değiştirir.

Böyle bir oyunda Capri paketteki kaynak dil tarafını (İngilizce) çevirir ve aynı dosya adlarıyla hedef dilin klasörüne
``日本語=Türkçe`` olarak yazar, XUnity'nin dilini hedef dile çevirir. Japonca senaryo ayrıca "İngilizceden" çevrilmez
(pakette karşılığı olan satırlar zaten XUnity'den gelir). Yorum (``//``), yönerge (``#``) ve düzenli ifade (``r:``,
``sr:``) satırları aynen kopyalanır.

XUnity biçimi: ``anahtar=değer``; metindeki ``=`` ``\\=``, satır sonu ``\\n``, ters bölü ``\\\\`` olarak kaçışlanır.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

import text_discovery as td
from languages import lower, upper

LogFn = Callable[[str], None]
CONFIG = Path("BepInEx") / "config" / "AutoTranslatorConfig.ini"
_SKIP = {"_substitutions.txt", "_preprocessors.txt", "_postprocessors.txt", "_pretranslation.txt"}
_MIN_TEXT = 20          # pakette en az bu kadar kaynak dilde metin varsa paket sayılır


@dataclass
class Pack:
    root: Path
    lang: str                                              # paketin dili (oyunun gösterdiği, ör. en)
    files: List[Path] = field(default_factory=list)
    pairs: Dict[str, str] = field(default_factory=dict)    # oyunun metni (ör. Japonca) → paketteki karşılık

    @property
    def values(self) -> List[str]:
        return sorted({v for v in self.pairs.values() if v.strip()})


def unescape(text: str) -> str:
    """XUnity'nin çözücüsüyle aynı: \\=, \\\\, \\n, \\r, \\uXXXX çözülür; başka kaçışta ters bölü kalır."""
    out, i = [], 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            if nxt == "u" and re.fullmatch(r"[0-9A-Fa-f]{4}", text[i + 2:i + 6]):
                out.append(chr(int(text[i + 2:i + 6], 16)))
                i += 6
                continue
            out.append({"n": "\n", "r": "\r", "=": "=", "\\": "\\"}.get(nxt, "\\" + nxt))
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def escape(text: str) -> str:
    """Dosyaya yazım kaçışı. XUnity "//" görünce satırın kalanını yorum sayar, eski biçim "%3D"yi "=" okur; ikisi de
    \\u kaçışıyla korunur."""
    out = text.replace("\\", "\\\\").replace("=", "\\=").replace("\r", "\\r").replace("\n", "\\n")
    return out.replace("//", "/\\u002F").replace("%3D", "\\u00253D")


def _separator(line: str) -> int:
    """Anahtarı değerden ayıran ilk kaçışsız "=" (yoksa -1)."""
    i = 0
    while i < len(line):
        if line[i] == "\\":
            i += 2
            continue
        if line[i] == "=":
            return i
        i += 1
    return -1


def _value(line: str, at: int) -> str:
    value = line[at + 1:]
    comment = value.find("//")          # satır içi yorum
    return value[:comment] if comment >= 0 else value


def split_line(line: str) -> Optional[Tuple[str, str]]:
    """(anahtar ham hâli, değer) — çeviri satırı değilse None. Anahtar dosyada nasılsa öyle kalır."""
    if not line.strip() or line.startswith(("//", "#", "r:", "sr:")):
        return None
    at = _separator(line)
    return (line[:at], unescape(_value(line, at))) if at >= 0 else None


def read_line(line: str) -> Optional[Tuple[str, str]]:
    """Çözülmüş (anahtar, değer); düzenli ifade satırları da (r:"…") okunur, yorum ve yönergeler None."""
    if not line.strip() or line.startswith(("//", "#")):
        return None
    at = _separator(line)
    return (unescape(line[:at]), unescape(_value(line, at))) if at >= 0 else None


# ── Çalışma anında birleşen satırlar (metin + oyuncu adı gibi değişken) ─────────────────────
# Taslakta değişkenler {0}, {1}… yazılır (çeviri bunları korur). XUnity satırın tamamını görür ("Emir... yardım eder
# misin?"); düz anahtar eşleşmez, bu yüzden taslak düzenli ifadeye çevrilir: değişkenler (.+?) grubu, çeviride ${1}….
SLOT = re.compile(r"\{(\d+)\}")
_REGEX_SPECIAL = set("\\.^$|?*+()[]{}")
_REGEX_CONTROL = {"\n": "\\n", "\r": "\\r", "\t": "\\t"}


def _regex_literal(text: str) -> str:
    return "".join("\\" + ch if ch in _REGEX_SPECIAL else _REGEX_CONTROL.get(ch, ch) for ch in text)


def regex_entry(template: str, translation: str, slot: str = "(.+?)") -> Optional[Tuple[str, str]]:
    """Taslak ve çevirisinden XUnity düzenli ifade satırının çözülmüş (anahtar, değer) çifti; yer tutucular
    uyuşmazsa None. Değer tırnak içindedir: XUnity değerdeki ilk ve son tırnağın arasını alır. slot: yer tutucunun
    eşleşeceği grup (sayı kalıplarında yalnızca sayı, NUMBER_SLOT)."""
    template, translation = template.strip(), translation.strip()
    slots = SLOT.findall(template)
    if not slots or len(set(slots)) != len(slots) or sorted(SLOT.findall(translation)) != sorted(slots):
        return None
    group: Dict[str, int] = {}
    pattern = []
    for i, piece in enumerate(SLOT.split(template)):      # metin, numara, metin, numara, …
        if i % 2:
            group[piece] = len(group) + 1
            pattern.append(slot)
        else:
            pattern.append(_regex_literal(piece))
    value = SLOT.sub(lambda m: "${%d}" % group[m.group(1)], translation.replace("$", "$$"))
    return 'r:"^\\s*' + "".join(pattern) + '\\s*$"', '"' + value + '"'


# ── Sayısı değişen metinler ("Gold: 1234", "Day 3") ─────────────────────────────────────────────
# Oyun sayıyı değiştirdikçe XUnity her değeri ayrı kaydeder; her biri ayrı çevrilir ve bir sonraki değer yine kaynak
# dilde görünürdü. Sayı yerine {0}, {1}… yazılan kalıp bir kez çevrilir ve XUnity'ye yalnızca sayı tutan düzenli ifade
# olarak yazılır. Harfe bitişik rakam ("2nd", "MP3") sayı sayılmaz.
_NUMBER = re.compile(r"(?<![^\W\d_])\d+(?:[.,:/]\d+)*(?![^\W\d_])")
NUMBER_SLOT = r"(\d+(?:[.,:/]\d+)*)"


def number_templates(texts: Iterable[str]) -> Dict[str, List[str]]:
    """Sayı geçen metinler kalıplarına göre: {"Gold: {0}": ["Gold: 1234", "Gold: 1250"]}. Süslü ayraç ya da satır
    sonu içeren, dörtten çok sayılı ya da sayıları çıkınca harfli sözcüğü kalmayan metin alınmaz."""
    out: Dict[str, List[str]] = {}
    for text in texts:
        if "{" in text or "}" in text or "\n" in text:
            continue
        found = _NUMBER.findall(text)
        if not found or len(found) > 4:
            continue
        slots = iter(range(len(found)))
        template = _NUMBER.sub(lambda _m: "{%d}" % next(slots), text)
        if _LONG_WORD.search(template):
            out.setdefault(template, []).append(text)
    return out


# ── Oyun kodunun harflerini değiştirdiği metinler ─────────────────────────────────────────────
# Arayüzler kısa metinleri çoğu zaman kodda büyük / küçük harfe çevirir ("Wednesday" → "WEDNESDAY", "LOG" → "log").
# XUnity yalnızca birebir eşleşir; bu hâllerin her biri ayrı satır olarak yazılır. Hedef dilin harf kuralı uygulanır
# (Türkçede i → İ, I → ı).
_WORD = re.compile(r"[^\W\d_]+")


def _title(text: str, lang: str) -> str:
    return _WORD.sub(lambda m: upper(m.group()[0], lang) + lower(m.group()[1:], lang), text)


def case_variants(key: str, value: str, target_lang: str) -> Dict[str, str]:
    """Kısa, tek satırlık arayüz metninin BÜYÜK, küçük ve Baş Harfli hâlleri ve çevirileri (metnin kendisi hariç)."""
    if ("\n" in key or len(key) > 40 or len(key.split()) > 4 or not _WORD.search(key) or SLOT.search(key)
            or not value.strip() or value == key):
        return {}
    out: Dict[str, str] = {}
    for convert in (upper, lower, _title):
        variant = convert(key, "en")
        if variant != key:
            out.setdefault(variant, convert(value, target_lang))
    return out


# ── Oyunda görülüp çevrilmeyen metinler ─────────────────────────────────────────────────────
# XUnity'nin "Passthrough" uç noktası metni olduğu gibi bırakır ve çeviri dosyasına "metin=metin" diye kaydeder. Böylece
# oyuncunun gördüğü ama dosyada karşılığı olmayan her metin (oyun dosyalarından çıkarılamayan, oyun kodunun ürettiği
# ya da harflerini değiştirdiği) birikir; Capri bir sonraki çeviride bunları da çevirir.
PASSTHROUGH = "Passthrough"
_PATH_LIKE = re.compile(r"[\w'() -]+(?:/[\w'() .-]+)+")      # geliştirici menüsündeki senaryo yolları
_LONG_WORD = re.compile(r"[^\W\d_]{2,}")                     # "1920 x 1080" gibi sayılar metin değildir
_RESOLUTION = re.compile(r"\d+\s*[x×]\s*\d+")                 # ekran çözünürlüğü listesi ("640 x 480 @ 48Hz")


def seen_untranslated(root: Path, target_lang: str) -> List[str]:
    """XUnity'nin oyunda görüp çeviremediği metinler (dosyada "metin=metin"). Hedef dilde olanlar (harfleri hedef
    dile özgü), başka bir girdinin çevirisi olanlar, senaryo yolları ve "Lorem ipsum" yer tutucuları alınmaz."""
    path = Path(root) / "BepInEx" / "Translation" / target_lang / "Text" / "_AutoGeneratedTranslations.txt"
    try:
        lines = path.read_text(encoding="utf-8-sig", errors="ignore").splitlines()
    except OSError:
        return []
    pairs = [pair for pair in map(read_line, lines) if pair and pair[0]]
    translated = {value for key, value in pairs if value != key}
    from languages import LANGUAGE_CHARS
    own = set(LANGUAGE_CHARS.get(target_lang, "")) - set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")
    out = []
    for key, value in pairs:
        text = key.strip()
        if (value != key or not _LONG_WORD.search(text) or key.startswith(("r:", "sr:")) or key in translated
                or own.intersection(key) or _PATH_LIKE.fullmatch(text) or _RESOLUTION.search(text)
                or text.lower().startswith("lorem ipsum")):
            continue
        out.append(key)
    return out


def _files(folder: Path) -> List[Path]:
    return sorted(p for p in folder.glob("*.txt") if p.is_file() and p.name.lower() not in _SKIP)


def find_pack(root: Path, source_lang: str, target_lang: str) -> Optional[Pack]:
    """Kaynak dildeki (oyunun gösterdiği) XUnity çeviri paketi; yoksa ya da hedef dille aynıysa None."""
    root = Path(root)
    if not source_lang or source_lang == target_lang:
        return None
    folder = root / "BepInEx" / "Translation" / source_lang / "Text"
    if not folder.is_dir():
        return None
    pack = Pack(root, source_lang, _files(folder))
    for path in pack.files:
        text, _enc = td.read_text_file(path.read_bytes())
        for line in text.splitlines():
            pair = split_line(line)
            if pair:
                pack.pairs[unescape(pair[0]).strip()] = pair[1]
    texts = sum(1 for v in set(pack.pairs.values()) if td.sentence_score(v, source_lang) >= td.LABEL)
    return pack if texts >= _MIN_TEXT else None


def outputs(pack: Pack, target_lang: str) -> Tuple[List[Path], List[Path]]:
    """(yedeklenecek: ayar dosyası ve varsa hedef dildeki dosyalar, Capri'nin yeni yazacağı dosyalar)."""
    out_dir = pack.root / "BepInEx" / "Translation" / target_lang / "Text"
    targets = [out_dir / p.name for p in pack.files]
    backup = [pack.root / CONFIG] + [p for p in targets if p.exists()]
    return [p for p in backup if p.is_file()], [p for p in targets if not p.exists()]


def set_language(root: Path, lang: str) -> bool:
    """XUnity'nin gösterdiği dili değiştirir ([General] Language=); ayar dosyası yoksa False."""
    path = Path(root) / CONFIG
    if not path.is_file():
        return False
    text, enc = td.read_text_file(path.read_bytes())
    new, count = re.subn(r"(?m)^(\s*Language\s*=).*$", lambda m: m.group(1) + lang, text, count=1)
    if not count:
        new = re.sub(r"(?m)^\[General\]\s*$", f"[General]\nLanguage={lang}", text, count=1)
    if new != text:
        path.write_bytes(new.encode("utf-8-sig" if enc == "utf-8-sig" else "utf-8"))
    return True


def write_pack(pack: Pack, translations: Dict[str, str], target_lang: str, log: LogFn = print) -> int:
    """Paketin her dosyasını hedef dilin klasörüne çevirileriyle yazar ve XUnity'yi hedef dile geçirir."""
    out_dir = pack.root / "BepInEx" / "Translation" / target_lang / "Text"
    out_dir.mkdir(parents=True, exist_ok=True)
    written = 0
    for path in pack.files:
        text, _enc = td.read_text_file(path.read_bytes())
        lines = []
        for line in text.splitlines():
            pair = split_line(line)
            new = translations.get(pair[1]) if pair else None
            if pair and new and new != pair[1]:
                lines.append(f"{pair[0]}={escape(new)}")
                written += 1
            else:
                lines.append(line)
        (out_dir / path.name).write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    if set_language(pack.root, target_lang):
        log(f"XUnity dili {target_lang} yapıldı; çeviri paketi: {len(pack.files)} dosya, {written} satır")
    return written
