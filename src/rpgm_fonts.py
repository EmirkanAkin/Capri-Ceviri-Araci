"""RPG Maker MV / MZ: oyunun fontunda olmayan harfler (ğ, ş, ı, İ…) için yedek font.

MV: Oyun metni `fonts/gamefont.css`'teki fontlarla çizilir ("GameFont"; bazı oyunlar karaktere göre başka aileler de
tanımlar) ve yedek font listesi yoktur. Capri eksik harfi olan her aileye aynı adla ikinci bir @font-face ekler; bu
yalnızca o harfleri kapsar (unicode-range) ve açık lisanslı Noto Sans'ı (OFL) kullanır. Oyunun kendi fontu her şeyde
aynen kalır, yalnızca eksik harfler yedekten gelir. Okunamayan biçimlerde (.woff / .woff2) bütün Türkçe harfler kapsanır.
Oyun metni tuvale (canvas) çizilir ve tarayıcı unicode-range'li yedeği ancak o harf ilk istendiğinde yükler: ilk çizim
boş kalır, tuval de sonradan yenilenmez. Bu yüzden `index.html`'e görünmez bir satır eklenir; yedek, oyun açılırken
her aile için yüklenmiş olur.
Eklentiler (ör. FontLoad) açılışta `Graphics.loadFont` ile aynı adlı fontu yeniden tanımlayabilir. Sonra tanımlanan
font öne geçer; bazı Japonca fontlar ı, ş, ö gibi harfleri boş çizimle tanımladığı için yedeğe hiç düşülmez. Bu yüzden
`index.html`'e eklentilerden önce çalışan küçük bir betik eklenir: her `loadFont`'tan hemen sonra o aile için yedeği
yeniden ekler ve yükler.
MZ: `System.json` → `advanced.fallbackFonts` tarayıcının yedek font listesidir; boşsa "Verdana, sans-serif" yazılır.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

from engine_common import FontChecker
from fallback_font import TURKISH, download_noto
from fileio import atomic_write_text

LogFn = Callable[[str], None]
FALLBACK_FILE = "CapriNotoSans.ttf"
MARK = "/* Capri: eksik harfler için yedek font (Noto Sans, OFL) */"
MZ_FALLBACK = "Verdana, sans-serif"
PRELOAD_MARK = "<!-- Capri: yedek fontu oyun açılırken yükler -->"
_PRELOAD_BLOCK = re.compile(r"[ \t]*" + re.escape(PRELOAD_MARK) + r".*?</div>\n?", re.S)
LOADFONT_MARK = "/* Capri: eklentinin yüklediği fonta da yedek */"
_LOADFONT_BLOCK = re.compile(r"[ \t]*<script[^>]*>" + re.escape(LOADFONT_MARK) + r".*?</script>\n?", re.S)


def _unicode_range(chars: str) -> str:
    return ", ".join(f"U+{ord(c):04X}" for c in sorted(set(chars)))


def fonts_dir(info: Any) -> Path:
    return Path(info.data_dir).parent / "fonts"


_FACE = re.compile(r"@font-face\s*\{([^}]*)\}", re.S)
_FAMILY = re.compile(r"""font-family\s*:\s*["']?([^;"']+?)["']?\s*(?:;|$)""")
_COMMENT = re.compile(r"/\*.*?\*/", re.S)


def _css_font_files(css: str) -> List[str]:
    return [m.group(1) for m in re.finditer(r"""url\(\s*["']?([^"')]+?)["']?\s*\)""", _COMMENT.sub("", css))]


def _families(css: str) -> Dict[str, List[str]]:
    """Oyunun kendi @font-face aileleri ve dosyaları (Capri'nin eklediği bölüm ve yorumdaki src'ler hariç)."""
    out: Dict[str, List[str]] = {}
    for m in _FACE.finditer(css.split(MARK)[0]):
        body = _COMMENT.sub("", m.group(1))
        family = _FAMILY.search(body)
        if family:
            out.setdefault(family.group(1).strip(), []).extend(_css_font_files(body))
    return out


def _covered(css: str) -> set:
    """Capri'nin yedek kuralı eklediği aileler."""
    return {f.group(1).strip() for f in _FAMILY.finditer(css.split(MARK, 1)[1])} if MARK in css else set()


def _index_html(info: Any) -> Path:
    return Path(info.data_dir).parent / "index.html"


def _preload_block(need: Dict[str, str]) -> str:
    spans = "".join(f'<span style="font-family:\'{family}\'">{letters}</span>' for family, letters in need.items())
    return (f'        {PRELOAD_MARK}<div aria-hidden="true" style="position:absolute;left:-9999px;top:0;opacity:0;'
            f'pointer-events:none">{spans}</div>\n')


def _loadfont_block(chars: str) -> str:
    """Graphics.loadFont'u sarar: eklenti bir fontu (yeniden) tanımlayınca yedek, aynı aile için ondan sonra eklenir."""
    sample = "".join(sorted(set(chars)))
    return ("        <script type=\"text/javascript\">" + LOADFONT_MARK + " (function () {\n"
            "            if (typeof Graphics === \"undefined\" || !Graphics.loadFont) return;\n"
            "            var load = Graphics.loadFont;\n"
            "            Graphics.loadFont = function (name) {\n"
            "                load.apply(this, arguments);\n"
            "                var style = document.createElement(\"style\");\n"
            "                document.head.appendChild(style);\n"
            f"                style.sheet.insertRule('@font-face {{ font-family: \"' + name + '\"; src: url(\"fonts/{FALLBACK_FILE}\"); "
            f"unicode-range: {_unicode_range(chars)}; }}', 0);\n"
            f"                if (document.fonts) document.fonts.load('20px \"' + name + '\"', \"{sample}\");\n"
            "            };\n"
            "        })();</script>\n")


def _preloaded(info: Any, need: Dict[str, str]) -> bool:
    """index.html yoksa (ör. başka bir başlatıcı) ön yükleme aranmaz; varsa her aile için satır ve loadFont sarmalayıcısı olmalı."""
    index = _index_html(info)
    if not index.is_file():
        return True
    html = index.read_text(encoding="utf-8", errors="replace")
    return (PRELOAD_MARK in html and LOADFONT_MARK in html
            and all(f"font-family:'{family}'" in html for family in need))


def _write_preload(info: Any, need: Dict[str, str], chars: str) -> None:
    index = _index_html(info)
    if not index.is_file():
        return
    html = _LOADFONT_BLOCK.sub("", _PRELOAD_BLOCK.sub("", index.read_text(encoding="utf-8", errors="replace")))
    body = re.search(r"<body[^>]*>\n?", html, re.I)
    if body:                                   # oyunun betiklerinden önce: yükleme oyun açılırken başlar
        html = html[:body.end()] + _preload_block(need) + html[body.end():]
    # rpg_core.js'ten (Graphics) sonra, eklentilerden önce
    before = re.search(r"[ \t]*<script[^>]*src=[\"'][^\"']*(?:plugins|main)\.js[\"'][^>]*>", html, re.I)
    if before:
        html = html[:before.start()] + _loadfont_block(chars) + html[before.start():]
    atomic_write_text(index, html)


def _missing_in(paths: List[Path], chars: str) -> Tuple[List[str], bool]:
    """(eksik harfler, okunamadı mı). Birden fazla dosya aynı aileye aitse hepsinde eksik olanlar.
    .woff / .woff2 sıkıştırılmış olduğu için harf tablosu okunamaz: karar verilmez (eskiden hepsi eksik sanılıyordu)."""
    missing = None
    for path in paths:
        if not path.is_file():
            continue
        with open(path, "rb") as handle:
            if handle.read(4) in (b"wOFF", b"wOF2"):
                return [], True
        result = FontChecker.check_turkish_support(path, chars)
        if result["error"]:
            return [], True
        current = set(result["missing_chars"])
        missing = current if missing is None else missing & current
    return sorted(missing or []), missing is None


def _mv_needs(info: Any, css: str, chars: str) -> Tuple[Dict[str, str], List[str], bool]:
    """({aile: yedekten gelecek harfler}, okunan fontlarda eksik harfler, hiçbir font okunamadı mı)."""
    need: Dict[str, str] = {}
    seen: set = set()
    readable = False
    for family, files in _families(css).items():
        missing, unknown = _missing_in([fonts_dir(info) / f for f in files if f != FALLBACK_FILE], chars)
        if unknown:
            need[family] = chars
        elif missing:
            readable = True
            need[family] = "".join(missing)
            seen.update(missing)
        else:
            readable = True
    return need, sorted(seen), not readable


def status(info: Any, chars: str = TURKISH) -> Dict[str, Any]:
    """{"engine", "font", "missing": [harfler], "fixed": bool, "unknown": bool}. Yalnızca MV / MZ."""
    engine = getattr(info, "engine_type", "")
    out: Dict[str, Any] = {"engine": engine, "font": "", "missing": [], "fixed": False, "unknown": False}
    if engine == "mv":
        css_path = fonts_dir(info) / "gamefont.css"
        if not css_path.is_file():
            out["unknown"] = True
            return out
        css = css_path.read_text(encoding="utf-8", errors="replace")
        files = [f for f in _css_font_files(css.split(MARK)[0]) if f != FALLBACK_FILE]
        out["font"] = files[0] if files else ""
        need, out["missing"], out["unknown"] = _mv_needs(info, css, chars)
        if out["unknown"] and need:
            out["missing"] = sorted(set(chars))           # okunamayan fontlarda Türkçe harfler yedekten gelir
        out["fixed"] = bool(need) and set(need) <= _covered(css) and _preloaded(info, need)
    elif engine == "mz":
        system = Path(info.data_dir) / "System.json"
        try:
            advanced = json.loads(system.read_text(encoding="utf-8")).get("advanced") or {}
        except (OSError, ValueError):
            out["unknown"] = True
            return out
        out["font"] = advanced.get("mainFontFilename") or ""
        if str(advanced.get("fallbackFonts") or "").strip():
            out["fixed"] = True                 # tarayıcı eksik harfleri yedek listeden çizer
        if out["font"]:
            out["missing"], out["unknown"] = _missing_in([fonts_dir(info) / out["font"]], chars)
    else:
        out["unknown"] = True
    return out


def needs_fix(info: Any, chars: str = TURKISH) -> bool:
    st = status(info, chars)
    return bool(st["missing"]) and not st["fixed"]


def backup_paths(info: Any) -> Tuple[List[Path], List[Path]]:
    """(yedeklenecek dosyalar, Capri'nin yeni ekleyeceği dosyalar): Yedekler'den geri dönünce oyun aynen eski hâline döner."""
    if info.engine_type == "mv":
        return [fonts_dir(info) / "gamefont.css", _index_html(info)], [fonts_dir(info) / FALLBACK_FILE]
    return [Path(info.data_dir) / "System.json"], []


def apply_fix(info: Any, log: LogFn = print, download: Callable[[Path], None] | None = None,
              chars: str = TURKISH) -> bool:
    """Eksik harfler için yedek fontu ekler (yalnızca chars'ı kapsar). Değişiklik yaptıysa True."""
    if info.engine_type == "mv":
        css_path = fonts_dir(info) / "gamefont.css"
        css = css_path.read_text(encoding="utf-8", errors="replace")
        need, _missing, _unknown = _mv_needs(info, css, chars)
        covered, preloaded = set(need) <= _covered(css), _preloaded(info, need)
        if not need or (covered and preloaded):
            return False
        font = fonts_dir(info) / FALLBACK_FILE
        if not font.is_file():
            (download or download_noto)(font)
        if not covered:
            # Capri bölümü her seferinde baştan yazılır: eski sürümün yalnız GameFont'a eklediği kural da güncellenir
            rules = "".join(f"@font-face {{\n    font-family: {family};\n    src: url(\"{FALLBACK_FILE}\");\n"
                            f"    unicode-range: {_unicode_range(letters)};\n}}\n" for family, letters in need.items())
            atomic_write_text(css_path, css.split(MARK)[0].rstrip() + f"\n\n{MARK}\n{rules}")
        if not preloaded:
            _write_preload(info, need, chars)
        log(f"Oyunun fontlarında olmayan harfler için yedek font eklendi (Noto Sans → fonts/{FALLBACK_FILE}; "
            f"{', '.join(need)}; oyun açılırken yüklenir).")
        return True
    if info.engine_type == "mz":
        system = Path(info.data_dir) / "System.json"
        raw = system.read_text(encoding="utf-8")
        data = json.loads(raw)
        advanced = data.setdefault("advanced", {})
        if str(advanced.get("fallbackFonts") or "").strip():
            return False
        advanced["fallbackFonts"] = MZ_FALLBACK
        compact = "\n" not in raw.strip()
        atomic_write_text(system, json.dumps(data, ensure_ascii=False, separators=(",", ":")) if compact
                          else json.dumps(data, ensure_ascii=False, indent=2))
        log(f"Oyunun yedek font listesi boştu; eksik harfler için \"{MZ_FALLBACK}\" yazıldı.")
        return True
    return False
