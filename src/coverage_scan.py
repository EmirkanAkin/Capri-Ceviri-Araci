"""
Capri — motordan bağımsız kapsam taraması ("gözden kaçan metin")
================================================================
Her motorun okuyucusu oyunun belirli yerlerini bilir; metni başka bir yerde tutan oyunlarda bir kısmı hiç görülmez ve
çeviri sessizce eksik kalır. Bu modül oyunun klasörünü motordan bağımsız tarar, kaynak dilde okunacak cümleleri toplar
ve Capri'nin çeviriye aldığı metinlerle karşılaştırır. Kalanlar "gözden kaçan metin" olarak dosya dosya bildirilir.

Taranan yerler:
- Metin dosyaları (.json, .js, .rpy, .ks, .csv, .txt, .xml, .tscn, .gd, .po …): JSON'da dizgi değerleri, betiklerde
  tırnaklı dizgiler, senaryo / tablo dosyalarında satırlar.
- Sıkıştırılmamış ikili veri (.assets, .pck, .asar, .locres, .dat, .rvdata2 …): içindeki okunabilir metin parçaları
  (ASCII / UTF-16; kaynak CJK ise UTF-8).
Motorun kendi dosyaları (Ren'Py `renpy/`, Unity `Managed/`, BepInEx, NW.js yerelleri…), kayıtlar ve Capri'nin
yedekleri taranmaz. Çok büyük dosyalar ve toplam boyut sınırlıdır; sıkıştırılmış arşivler (rpa sıkıştırılmış, xp3 zlib,
Unity paketleri) okunamadığı için sayılmaz — bu tarama "en az bu kadar kaçtı" der, "hiç kaçmadı" diyemez.
"""
from __future__ import annotations

import json
import mmap
import re
from pathlib import Path
from typing import Callable, Iterable, Iterator, List, Optional, Pattern, Set, Tuple

import text_discovery as td

SKIP_DIRS = {"_capri_backups", "monobleedingedge", "managed", "bepinex", "save", "saves", ".git", "node_modules",
             "locales", "swiftshader", "renpy", "lib", "python-packages", "cache", "engine", "crashreportclient",
             "tl", "libs", "il2cpp_data", "tyrano", "__pycache__", "redist", "_commonredist", "directx"}
TEXT_EXT = {".json", ".js", ".rpy", ".ks", ".tjs", ".txt", ".csv", ".tsv", ".xml", ".yml", ".yaml", ".tscn", ".tres",
            ".gd", ".lua", ".po"}
BINARY_EXT = {".assets", ".pck", ".asar", ".locres", ".dat", ".mps", ".rvdata2", ".rvdata", ".rxdata", ".bytes",
              ".uasset", ".scn", ".res"}
LINE_EXT = {".ks", ".txt", ".csv", ".tsv", ".po"}
CODE_EXT = {".js", ".gd", ".lua", ".rpy", ".tjs", ".tscn", ".tres"}
# Motorun / tarayıcının dosyaları ve belgeler (oyun metni değil)
SKIP_FILES = re.compile(r"^(icudtl\.dat|natives_blob\.bin|snapshot_blob\.bin|v8_context_snapshot\.bin|resources\.pak"
                        r"|(?:rmmz|rpg)_\w+\.js|main\.js)$"
                        r"|read ?me|patch ?notes?|change ?log|licen[cs]e|credits|eula|notice|manual", re.I)
MAX_TEXT = 64 << 20            # tek metin dosyası
MAX_BINARY = 768 << 20         # tek ikili dosya
MAX_TOTAL = 3 << 30            # bütün tarama
_QUOTED = re.compile(r'"((?:[^"\\\n]|\\.){2,})"|\'((?:[^\'\\\n]|\\.){2,})\'')
_DQUOTED = re.compile(r'"((?:[^"\\\n]|\\.){2,})"')     # tek satır: çok satırlı eşleşme yorumları yutmasın
_ESC = {"n": "\n", "t": "\t", "r": "\r"}
_TRAILING = re.compile(r"([.!?…)\"'])\s?[^\s.!?…]$")
_ASCII = re.compile(rb"[\x20-\x7e\t]{12,}")
_UTF16 = re.compile(rb"(?:[\x20-\x7e]\x00){12,}")
_UTF8_CJK = re.compile(rb"(?:[\xe3-\xe9][\x80-\xbf]{2}|[\x20-\x7e]){6,}")
# Karşılaştırmada yok sayılan oyun kodları: \c[3] \n {b} [r] <color=…> %s
_TAGS = re.compile(r"(?<![\w@#])(?:[@#]-?\d+)+|\\[A-Za-z]+\[[^\]\r\n]*\]|\\[A-Za-z]+|\\[.!|^<>{}]|\{[^{}\r\n]*\}|\[[^\[\]\r\n]*\]|<[^<>\r\n]*>|%\w")


def _norm(text: str) -> str:
    text = _TAGS.sub(" ", text.replace("\\n", "\n"))
    return re.sub(r"\s+", " ", text).strip(" \t\"'“”‘’「」『』.,!?…:;-—").lower()


def units(text: str) -> Set[str]:
    """Bir dizginin karşılaştırma birimleri: bütün hâli ve satırları (normalleştirilmiş); boşluksuz hâlleri de
    (Japonca / Çincede boşluk anlamsızdır; yakut etiketleri metni bölebilir)."""
    out = {_norm(text)}
    for line in re.split(r"\r?\n|\\n|\|", text):     # satırlar; "|" ile bölünmüş parçalar (Naninovel belgeleri)
        out.add(_norm(line))
    out |= {u.replace(" ", "") for u in out}
    out.discard("")
    return out


def _skip(rel: Path) -> bool:
    return any(part.lower() in SKIP_DIRS or part.lower().startswith("autobackup") for part in rel.parts[:-1])


_REAL_WORD = re.compile(r"^[\"'(“‘]*[A-Za-z][a-z]*(?:['’][a-z]+)?[.,!?…:;)\"'”’]*$")


def _wordy(text: str) -> bool:
    """İkili dosyadan çıkan parça gerçek bir cümle mi (rastgele baytlar değil): en az üç kelime, parçaların çoğu
    düz kelime."""
    tokens = text.split()
    words = [t for t in tokens if _REAL_WORD.match(t)]
    sentence = bool(re.search(r"[.!?…]['\"”’)]*$", text.strip())) or len(words) >= 5    # nesne adı değil cümle
    return sentence and len(words) >= 3 and len(words) >= 0.7 * len(tokens)


def _json_strings(node) -> Iterator[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _json_strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from _json_strings(value)


def _text_strings(path: Path, data: bytes) -> Iterator[str]:
    text, _enc = td.read_text_file(data)
    ext = path.suffix.lower()
    if ext == ".json":
        try:
            yield from _json_strings(json.loads(text))
            return
        except ValueError:
            pass
    if ext in CODE_EXT:                     # betik: iki tırnak türü, kaçışlar çözülür
        quoted = [re.sub(r"\\(.)", lambda m: _ESC.get(m.group(1), m.group(1)), a or b)
                  for a, b in _QUOTED.findall(text)]
    else:                                   # düz metin: kesme işareti tırnak değildir
        quoted = _DQUOTED.findall(text)
    yield from quoted
    if ext == ".ks":                        # KAG / Tyrano: betik blokları oyun metni değil
        text = re.sub(r"\[iscript\].*?\[endscript\]|^@iscript.*?^@endscript", " ", text, flags=re.S | re.M)
    if ext in LINE_EXT or not quoted:
        for line in text.splitlines():
            line = line.strip()
            if line and not line.startswith(("//", ";", "#", "*", "@", "/*")):
                yield re.sub(r"\[[^\]]*\]", " ", line)      # KAG / Tyrano: satır içi etiketler


def _binary_strings(path: Path, lang: str) -> Iterator[str]:
    with open(path, "rb") as handle:
        try:
            view = mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ)
        except ValueError:          # boş dosya
            return
        with view:
            if lang in td.CJK_LANGS:
                for m in _UTF8_CJK.finditer(view):
                    yield m.group(0).decode("utf-8", errors="ignore")
            else:
                for m in _ASCII.finditer(view):
                    # Ardışık alanlarda bir sonraki alanın uzunluk baytı cümleye yapışır: "… to me. +" → "… to me."
                    yield _TRAILING.sub(r"\1", m.group(0).decode("ascii"))
                for m in _UTF16.finditer(view):
                    yield m.group(0).decode("utf-16-le")


def iter_strings(root: Path, lang: str = "en", skip: Callable[[Path], bool] = lambda rel: False
                 ) -> Iterator[Tuple[str, str]]:
    """(oyun köküne göre yol, dizgi) — oyunun taranabilir bütün dosyalarından."""
    root = Path(root)
    budget = MAX_TOTAL
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        ext = path.suffix.lower()
        if (_skip(rel) or skip(rel) or (ext not in TEXT_EXT and ext not in BINARY_EXT)
                or SKIP_FILES.search(path.name)):
            continue
        size = path.stat().st_size
        if size > (MAX_TEXT if ext in TEXT_EXT else MAX_BINARY) or size > budget:
            continue
        budget -= size
        try:
            if ext in TEXT_EXT:
                for value in _text_strings(path, path.read_bytes()):
                    yield rel.as_posix(), value
            else:
                for value in _binary_strings(path, lang):
                    if lang in td.CJK_LANGS or _wordy(value):
                        yield rel.as_posix(), value
        except OSError:
            continue


def gaps(root: Path, extracted: Iterable[str], lang: Optional[str] = None,
         protect: Optional[Pattern[str]] = None, skip: Callable[[Path], bool] = lambda rel: False):
    """(Capri'nin çeviriye almadığı kaynak dilde benzersiz cümle sayısı, [Leftover]).
    Bir cümle, çeviriye alınan bir metnin kendisi ya da satırlarından biriyse "alınmış" sayılır."""
    lang = lang or td.DEFAULT_LANG
    known: Set[str] = set()
    for text in extracted:
        known |= units(text)
    # İkili dosyadan gelen parça, çeviriye alınan bir metnin parçası olabilir (’ gibi işaretlerde bölünür)
    joined = "\n".join(sorted(known))
    missed: List[Tuple[str, str]] = []
    for where, value in iter_strings(root, lang, skip):
        if len(value) > 2000:
            continue
        found = units(value)
        if found & known or any(len(u) >= 6 and u in joined for u in found):
            continue
        if td.sentence_score(value, lang, protect) >= td.TEXT:
            missed.append((where, value.strip()))
    return td.coverage(missed, lang, protect)
