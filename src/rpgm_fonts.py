"""RPG Maker MV / MZ: oyunun fontunda olmayan harfler (ğ, ş, ı, İ…) için yedek font.

MV: Oyun metni `fonts/gamefont.css`'teki "GameFont" ile çizilir ve yedek font listesi yoktur. Capri aynı ada ikinci bir
@font-face ekler; bu yalnızca Türkçe harfleri kapsar (unicode-range) ve açık lisanslı Noto Sans'ı (OFL) kullanır.
Oyunun kendi fontu her şeyde aynen kalır, yalnızca eksik harfler yedekten gelir.
MZ: `System.json` → `advanced.fallbackFonts` tarayıcının yedek font listesidir; boşsa "Verdana, sans-serif" yazılır.
"""
from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

from engine_common import FontChecker

LogFn = Callable[[str], None]
TURKISH = "ğĞşŞıİçÇöÖüÜ"
NOTO_COMMIT = "28b15b4b43b7bed62b5cf6e6b0b5ff5846270535"
NOTO_URL = (f"https://raw.githubusercontent.com/notofonts/notofonts.github.io/{NOTO_COMMIT}"
            "/fonts/NotoSans/hinted/ttf/NotoSans-Regular.ttf")
NOTO_SIZE = 621_572
NOTO_SHA256 = "478c558ea716033cd60c03438f628dfa75694dcf6b5f6d505a2f05fd2b4f3823"
FALLBACK_FILE = "CapriNotoSans.ttf"
MARK = "/* Capri: eksik harfler için yedek font (Noto Sans, OFL) */"
MZ_FALLBACK = "Verdana, sans-serif"
# Noto Sans Latin ve Kiril alfabelerini kapsar; Arapça ve Doğu Asya dilleri için başka font gerekir
SUPPORTED_TARGETS = ("tr", "de", "es", "fr", "it", "pt", "pt-BR", "pl", "nl", "ru", "uk")


def target_chars(target_lang: str) -> str:
    from languages import LANGUAGE_CHARS
    out = set()
    for c in LANGUAGE_CHARS.get(target_lang, ""):
        for variant in (c, c.upper(), c.lower()):      # "İ".lower() iki karakterdir (i + birleşik nokta): alınmaz
            if len(variant) == 1 and variant not in "Ii":
                out.add(variant)
    if target_lang == "tr":
        out |= {"İ", "ı"}
    return "".join(sorted(out))


def _unicode_range(chars: str) -> str:
    return ", ".join(f"U+{ord(c):04X}" for c in sorted(set(chars)))


def fonts_dir(info: Any) -> Path:
    return Path(info.data_dir).parent / "fonts"


def _css_font_files(css: str) -> List[str]:
    return [m.group(1) for m in re.finditer(r"""url\(\s*["']?([^"')]+?)["']?\s*\)""", css)]


def _missing_in(paths: List[Path], chars: str) -> Tuple[List[str], bool]:
    """(eksik harfler, okunamadı mı). Birden fazla font varsa hepsinde eksik olanlar."""
    missing = None
    for path in paths:
        if not path.is_file():
            continue
        result = FontChecker.check_turkish_support(path, chars)
        if result["error"]:
            return [], True                     # .woff gibi okunamayan biçim: karar verilmez
        current = set(result["missing_chars"])
        missing = current if missing is None else missing & current
    return sorted(missing or []), missing is None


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
        out["fixed"] = MARK in css
        files = [f for f in _css_font_files(css) if f != FALLBACK_FILE]
        out["font"] = files[0] if files else ""
        out["missing"], out["unknown"] = _missing_in([fonts_dir(info) / f for f in files], chars)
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
        return [fonts_dir(info) / "gamefont.css"], [fonts_dir(info) / FALLBACK_FILE]
    return [Path(info.data_dir) / "System.json"], []


def _download_noto(target: Path) -> None:
    req = urllib.request.Request(NOTO_URL, headers={"User-Agent": "Capri"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
    if len(data) != NOTO_SIZE or hashlib.sha256(data).hexdigest() != NOTO_SHA256:
        raise RuntimeError("Yedek font doğrulanamadı (eksik ya da bozuk indi); kurulmadı.")
    target.write_bytes(data)


def apply_fix(info: Any, log: LogFn = print, download: Callable[[Path], None] | None = None,
              chars: str = TURKISH) -> bool:
    """Eksik harfler için yedek fontu ekler (yalnızca chars'ı kapsar). Değişiklik yaptıysa True."""
    if info.engine_type == "mv":
        css_path = fonts_dir(info) / "gamefont.css"
        css = css_path.read_text(encoding="utf-8", errors="replace")
        if MARK in css:
            return False
        font = fonts_dir(info) / FALLBACK_FILE
        if not font.is_file():
            (download or _download_noto)(font)
        css = css.rstrip() + (f"\n\n{MARK}\n@font-face {{\n    font-family: GameFont;\n    src: url(\"{FALLBACK_FILE}\");\n"
                              f"    unicode-range: {_unicode_range(chars)};\n}}\n")
        css_path.write_text(css, encoding="utf-8")
        log(f"Oyunun fontunda olmayan harfler için yedek font eklendi (Noto Sans → fonts/{FALLBACK_FILE}).")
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
        system.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) if compact
                          else json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        log(f"Oyunun yedek font listesi boştu; eksik harfler için \"{MZ_FALLBACK}\" yazıldı.")
        return True
    return False
