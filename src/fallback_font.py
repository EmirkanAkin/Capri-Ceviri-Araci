"""Capri — eksik harfler için yedek font (Noto Sans, SIL Open Font License 1.1).

Oyunun fontunda hedef dilin harfleri (ğ, ş, ı, İ…) yoksa motorlar bu fontu yalnızca o harfler için yedek olarak ekler:
RPG Maker MV (rpgm_fonts) oyunun fonts klasörüne, Godot 3 (engine_godot) çeviri yaması paketine. Font sabit bir
sürümden indirilir, boyutu ve SHA-256'sı doğrulanır.
"""
from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

NOTO_COMMIT = "28b15b4b43b7bed62b5cf6e6b0b5ff5846270535"
NOTO_URL = (f"https://raw.githubusercontent.com/notofonts/notofonts.github.io/{NOTO_COMMIT}"
            "/fonts/NotoSans/hinted/ttf/NotoSans-Regular.ttf")
NOTO_SIZE = 621_572
NOTO_SHA256 = "478c558ea716033cd60c03438f628dfa75694dcf6b5f6d505a2f05fd2b4f3823"
TURKISH = "ğĞşŞıİçÇöÖüÜ"
# Noto Sans Latin ve Kiril alfabelerini kapsar; Arapça ve Doğu Asya dilleri için başka font gerekir
SUPPORTED_TARGETS = ("tr", "de", "es", "fr", "it", "pt", "pt-BR", "pl", "nl", "ru", "uk")


def target_chars(target_lang: str) -> str:
    """Hedef dilin ASCII dışı harfleri (büyük ve küçük)."""
    from languages import LANGUAGE_CHARS
    out = set()
    for c in LANGUAGE_CHARS.get(target_lang, ""):
        for variant in (c, c.upper(), c.lower()):      # "İ".lower() iki karakterdir (i + birleşik nokta): alınmaz
            if len(variant) == 1 and variant not in "Ii":
                out.add(variant)
    if target_lang == "tr":
        out |= {"İ", "ı"}
    return "".join(sorted(out))


def _verified(data: bytes) -> bool:
    return len(data) == NOTO_SIZE and hashlib.sha256(data).hexdigest() == NOTO_SHA256


def download_noto(target: Path) -> None:
    """Fontu indirip doğrular ve target'a yazar; doğrulanamazsa hiçbir şey yazmaz."""
    req = urllib.request.Request(NOTO_URL, headers={"User-Agent": "Capri"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
    if not _verified(data):
        raise RuntimeError("Yedek font doğrulanamadı (eksik ya da bozuk indi); kurulmadı.")
    Path(target).write_bytes(data)


def noto_bytes(cache_dir: Path) -> bytes:
    """Fontun içeriği; cache_dir'de doğrulanmış bir kopya varsa indirmeden oradan."""
    path = Path(cache_dir) / "NotoSans-Regular.ttf"
    if path.is_file():
        data = path.read_bytes()
        if _verified(data):
            return data
    path.parent.mkdir(parents=True, exist_ok=True)
    download_noto(path)
    return path.read_bytes()
