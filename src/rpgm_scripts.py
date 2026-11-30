"""RPG Maker MV / MZ: eklenti dosyalarında (js/plugins/*.js) duran sahne metinleri.

Bazı oyunlar savaş ve olay sahnelerini veri dosyalarına değil, eklenti dosyalarına JavaScript nesneleri olarak yazar:

    { type: XX_TYPE__MESSAGE, param1: XX_SUBJECT__ENEMY, param2: ['Birinci satır', 'İkinci satır'] }
    { type: XX_TYPE__CHOICE,  param1: 'Seçenek 1', param2: 'Seçenek 2' }
    { type: XX_TYPE__SHOW_ACTION_TITLE, param1: 'Hareketin adı' }

Yalnızca türü MESSAGE / CHOICE / TITLE ile biten nesnelerin paramN değerlerindeki metin dizgileri çevrilir; kodun geri
kalanına (video adları, sabitler, sayılar, işlevler) dokunulmaz. Dosya tam bir JavaScript ayrıştırıcısıyla değil, dizge
ve yorumları tanıyan hafif bir belirteçleyiciyle okunur; yazdıktan sonra aynı dosya yeniden okunur ve metin yerleri
birebir tutmazsa o dosya yazılmaz.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional

LogFn = Callable[[str], None]

# Dosya ön elemesi: içinde metin türlü bir nesne olmayan eklentiler hiç ayrıştırılmaz
_MARKER = re.compile(r"type\s*:\s*[A-Za-z_$][\w$]*_(?:MESSAGE|CHOICE|TITLE)\b")
_TEXT_TYPE = re.compile(r"_(?:MESSAGE|CHOICE|TITLE)$")
_PARAM_KEY = re.compile(r"param\d+$")
_TOKEN = re.compile(r"""//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*"|`(?:\\.|[^`\\])*`|[{}\[\]:]|[A-Za-z_$][\w$]*""",
                    re.S)
_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}
_KIND = {"MESSAGE": "dialogue", "CHOICE": "choice", "TITLE": "plugin"}


@dataclass
class Site:
    start: int
    end: int
    quote: str
    text: str
    kind: str


def js_unquote(literal: str) -> str:
    """JavaScript dizge değeri ('...' ya da "..."). Bilinmeyen kaçışlarda ters bölü düşer (JS'teki gibi)."""
    body, out, i = literal[1:-1], [], 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            if nxt == "u" and re.fullmatch(r"[0-9a-fA-F]{4}", body[i + 2:i + 6]):
                out.append(chr(int(body[i + 2:i + 6], 16)))
                i += 6
                continue
            if nxt == "x" and re.fullmatch(r"[0-9a-fA-F]{2}", body[i + 2:i + 4]):
                out.append(chr(int(body[i + 2:i + 4], 16)))
                i += 4
                continue
            if nxt != "\n":                       # satır devamı: ikisi de düşer
                out.append(_ESCAPES.get(nxt, nxt))
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def js_quote(text: str, quote: str) -> str:
    body = text.replace("\\", "\\\\").replace(quote, "\\" + quote).replace("\n", "\\n").replace("\r", "\\r")
    return quote + body + quote


def find_sites(source: str) -> List[Site]:
    """Metin türlü nesnelerin paramN dizgeleri, kaynaktaki konumlarıyla (dizi içindekiler dahil)."""
    sites: List[Site] = []
    stack: List[Optional[dict]] = []          # nesne çerçevesi (dict) ya da dizi (None)
    last_ident: Optional[str] = None

    def frame() -> Optional[dict]:
        for item in reversed(stack):
            if item is not None:
                return item
        return None

    for m in _TOKEN.finditer(source):
        tok = m.group(0)
        head = tok[0]
        if tok.startswith(("//", "/*")):
            continue
        if head in "'\"":
            obj = frame()
            if obj is not None and obj["key"] and _PARAM_KEY.match(obj["key"]):
                obj["strings"].append((m.start(), m.end(), head))
            obj = stack[-1] if stack else None
            if obj is not None:
                obj["value"] = False
            last_ident = None
        elif head == "`":
            last_ident = None
        elif tok == "{":
            stack.append({"key": None, "type": None, "value": False, "strings": []})
            last_ident = None
        elif tok == "[":
            stack.append(None)
        elif tok == "]":
            if stack and stack[-1] is None:
                stack.pop()
        elif tok == "}":
            while stack and stack[-1] is None:      # kapanmamış dizi kalmasın
                stack.pop()
            obj = stack.pop() if stack else None
            if obj and obj["type"] and obj["strings"]:
                kind = _KIND[_TEXT_TYPE.search(obj["type"]).group(0)[1:]]
                for start, end, quote in obj["strings"]:
                    text = js_unquote(source[start:end])
                    if re.search(r"[^\W\d_]", text):
                        sites.append(Site(start, end, quote, text, kind))
            last_ident = None
        elif tok == ":":
            obj = stack[-1] if stack else None
            if obj is not None and last_ident:
                obj["key"], obj["value"] = last_ident, True
            last_ident = None
        else:                                         # tanımlayıcı
            obj = stack[-1] if stack else None
            if obj is not None and obj["value"] and obj["key"] == "type" and _TEXT_TYPE.search(tok):
                obj["type"] = tok
            if obj is not None:
                obj["value"] = False
            last_ident = tok
    sites.sort(key=lambda s: s.start)
    return sites


def scripts_dir(data_dir: Path) -> Path:
    """MV: www/data → www/js/plugins, MZ: data → js/plugins"""
    return Path(data_dir).parent / "js" / "plugins"


def _read(path: Path) -> Optional[str]:
    try:
        return path.read_bytes().decode("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None


def script_files(data_dir: Path) -> List[Path]:
    """Sahne metni taşıyan eklenti dosyaları (yedeklenecek ve yazılacak olanlar)."""
    folder = scripts_dir(data_dir)
    if not folder.is_dir():
        return []
    out = []
    for path in sorted(folder.glob("*.js")):
        source = _read(path)
        if source and _MARKER.search(source):
            out.append(path)
    return out


def extract_script_texts(data_dir: Path, log: LogFn = print) -> list:
    from engine_rpgmaker import ExtractedText
    found = []
    files = script_files(data_dir)
    for path in files:
        source = _read(path) or ""
        for index, site in enumerate(find_sites(source)):
            found.append(ExtractedText(path, f"{path.name}#{index}", site.text, site.kind))
    if found:
        log(f"Eklenti dosyaları: {len(files)} dosyada {len(found)} sahne metni")
    return found


def write_script_translations(data_dir: Path, translations: Dict[str, str], log: LogFn = print) -> int:
    changed = 0
    for path in script_files(data_dir):
        raw = path.read_bytes()
        source = raw.decode("utf-8-sig")
        sites = find_sites(source)
        parts, last, count = [], 0, 0
        for site in sites:
            new = translations.get(site.text)
            if new and new != site.text:
                parts += [source[last:site.start], js_quote(new, site.quote)]
                last = site.end
                count += 1
        if not count:
            continue
        result = "".join(parts) + source[last:]
        # Güvenlik: yazılacak dosya aynı yapıda okunmalı (aynı sayıda metin yeri, çevrilenler yerinde)
        check = find_sites(result)
        if len(check) != len(sites):
            log(f"⚠ {path.name}: çeviri sonrası dosya yapısı tutmadı, bu dosya yazılmadı.")
            continue
        bom = "\ufeff" if raw.startswith(b"\xef\xbb\xbf") else ""
        path.write_text(bom + result, encoding="utf-8", newline="")
        changed += count
    if changed:
        log(f"Eklenti dosyaları: {changed} sahne metni yazıldı")
    return changed
