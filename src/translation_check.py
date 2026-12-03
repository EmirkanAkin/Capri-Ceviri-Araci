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
from typing import Dict, List, Optional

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


__all__ = ["problem", "acceptable_retry", "record", "unreliable", "rank", "SOURCE_LANGUAGE"]
