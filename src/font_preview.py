"""Capri — Font önizlemesi: hedef dilin harflerini oyunun kendi fontuyla çizer (eksik harf oyunda nasıl görünürse
öyle: kutu ya da boşluk). Yedek font verilirse ikinci satırda eksik harfler ondan alınır (çeviriden sonraki görünüm)."""
from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import List, Optional, Tuple

FONT_SUFFIXES = (".ttf", ".otf", ".ttc", ".woff")
MAX_FONT = 40 * 1024 * 1024
SAMPLES = {
    "tr": "Çığ düştü; şoför İzmir'e gidiyor. ĞÜŞİÖÇ ğüşıöç",
    "de": "Größe, Übung, Äpfel und Öl · ÄÖÜß",
    "es": "¿Qué pasó? ¡Mañana! · áéíóúñ ÁÉÍÓÚÑ",
    "fr": "Ça va être déjà là · àâçéèêëîïôûüÿ",
    "pl": "Zażółć gęślą jaźń · ĄĆĘŁŃÓŚŹŻ",
    "ru": "Съешь же ещё этих мягких булок",
}


def sample_text(target: str) -> str:
    if target in SAMPLES:
        return SAMPLES[target]
    from fallback_font import target_chars
    return ("Hello · " + target_chars(target)).strip(" ·")


def _segments(text: str, has_glyph, main, fallback) -> List[Tuple[str, object]]:
    out: List[Tuple[str, object]] = []
    for ch in text:
        font = main if (fallback is None or ch.isspace() or has_glyph(ch)) else fallback
        if out and out[-1][1] is font:
            out[-1] = (out[-1][0] + ch, font)
        else:
            out.append((ch, font))
    return out


def render(font_path: Path, text: str, fallback_path: Optional[Path] = None, size: int = 30,
           color: Tuple[int, int, int] = (242, 242, 243)) -> Optional[str]:
    """PNG (data: adresi). Font okunamazsa None."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        main = ImageFont.truetype(str(font_path), size)
        fallback = ImageFont.truetype(str(fallback_path), size) if fallback_path else None
    except (OSError, ValueError):
        return None
    has_glyph = lambda _ch: True   # noqa: E731
    if fallback is not None:
        from engine_common import FontChecker
        try:
            cmap = FontChecker._read_cmap(Path(font_path))
            has_glyph = lambda ch: ord(ch) in cmap   # noqa: E731
        except Exception:   # noqa: BLE001 — cmap okunamazsa yedeksiz çizilir
            fallback = None
    segments = _segments(text, has_glyph, main, fallback)
    width = int(sum(font.getlength(part) for part, font in segments)) + 24
    image = Image.new("RGBA", (min(max(width, 40), 2400), int(size * 1.7)), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    x = 12.0
    for part, font in segments:
        draw.text((x, size * 0.25), part, font=font, fill=color + (255,))
        x += font.getlength(part)
    buf = io.BytesIO()
    image.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
