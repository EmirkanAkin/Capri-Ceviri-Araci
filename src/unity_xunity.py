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
from typing import Callable, Dict, List, Optional, Tuple

import text_discovery as td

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
    out, i = [], 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            out.append({"n": "\n", "r": "\r", "t": "\t", "=": "=", "\\": "\\"}.get(nxt, "\\" + nxt))
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("=", "\\=").replace("\r", "").replace("\n", "\\n")


def split_line(line: str) -> Optional[Tuple[str, str]]:
    """(anahtar ham hâli, değer) — çeviri satırı değilse None. Anahtar dosyada nasılsa öyle kalır."""
    if not line.strip() or line.startswith(("//", "#", "r:", "sr:")):
        return None
    m = re.search(r"(?<!\\)=", line)
    if not m:
        return None
    return line[:m.start()], unescape(line[m.end():])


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
