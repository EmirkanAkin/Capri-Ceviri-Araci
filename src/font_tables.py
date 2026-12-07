"""
Capri — yazı tipi dosyası okuyucu (TTF / OTF / WOFF 1)
=====================================================
Tablolar, karakter → glif eşlemesi (cmap biçim 4 / 12) ve harf genişlikleri (hmtx). Yazı tipi denetimi
(engine_common.FontChecker: hangi harfler var) ve satır ölçüsü (text_fit: harfler ne kadar geniş) aynı okuyucuyu
kullanır. Desteklenmeyen ya da bozuk dosyada boş sonuç döner; çağıran kendi yedeğine geçer.
"""
from __future__ import annotations

import struct
import zlib
from typing import Dict, Optional

# Tercih sırası: Windows tam Unicode, Unicode tam / BMP, Windows BMP, eski Unicode
_SUBTABLES = ((3, 10), (0, 4), (0, 6), (3, 1), (0, 3), (0, 1), (0, 0))


def tables(data: bytes) -> Dict[bytes, bytes]:
    """{etiket: içerik}; WOFF (1) tabloları açılır. Desteklenmeyen biçim: {}."""
    out: Dict[bytes, bytes] = {}
    if data[:4] == b"wOFF":
        count = struct.unpack_from(">H", data, 12)[0]
        for i in range(count):
            tag, offset, comp, orig, _sum = struct.unpack_from(">4sIIII", data, 44 + 20 * i)
            raw = data[offset:offset + comp]
            out[tag] = zlib.decompress(raw) if comp < orig else raw
    elif data[:4] in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
        count = struct.unpack_from(">H", data, 4)[0]
        for i in range(count):
            tag, _sum, offset, length = struct.unpack_from(">4sIII", data, 12 + 16 * i)
            out[tag] = data[offset:offset + length]
    return out


def _format12(cmap: bytes, offset: int, glyphs: Dict[int, int]) -> None:
    for g in range(struct.unpack_from(">I", cmap, offset + 12)[0]):
        start, end, first = struct.unpack_from(">III", cmap, offset + 16 + 12 * g)
        for cp in range(start, min(end, start + 0x10000) + 1):
            glyphs[cp] = first + cp - start


def _format4(cmap: bytes, offset: int, glyphs: Dict[int, int]) -> None:
    segs = struct.unpack_from(">H", cmap, offset + 6)[0] // 2
    ends = offset + 14
    starts, deltas, ranges = ends + 2 * segs + 2, ends + 4 * segs + 2, ends + 6 * segs + 2
    for s in range(segs):
        end, start = struct.unpack_from(">H", cmap, ends + 2 * s)[0], struct.unpack_from(">H", cmap, starts + 2 * s)[0]
        delta, rng = struct.unpack_from(">h", cmap, deltas + 2 * s)[0], struct.unpack_from(">H", cmap, ranges + 2 * s)[0]
        for cp in range(start, min(end, 0xFFFE) + 1):
            if rng:
                at = ranges + 2 * s + rng + 2 * (cp - start)
                gid = struct.unpack_from(">H", cmap, at)[0] if at + 2 <= len(cmap) else 0
                gid = (gid + delta) & 0xFFFF if gid else 0
            else:
                gid = (cp + delta) & 0xFFFF
            if gid:
                glyphs.setdefault(cp, gid)


def glyph_map(data: bytes, font: Optional[Dict[bytes, bytes]] = None) -> Dict[int, int]:
    """{kod noktası: glif numarası} — yazı tipinde çizilebilen harfler. Okunamazsa {}."""
    cmap = (font if font is not None else tables(data)).get(b"cmap")
    if not cmap:
        return {}
    subtables = {}
    for i in range(struct.unpack_from(">H", cmap, 2)[0]):
        platform, encoding, offset = struct.unpack_from(">HHI", cmap, 4 + 8 * i)
        subtables[(platform, encoding)] = offset
    glyphs: Dict[int, int] = {}
    for key in _SUBTABLES:
        offset = subtables.get(key)
        if offset is None:
            continue
        fmt = struct.unpack_from(">H", cmap, offset)[0]
        if fmt == 12:
            _format12(cmap, offset, glyphs)
        elif fmt == 4:
            _format4(cmap, offset, glyphs)
        if glyphs:
            break
    return glyphs


def advances(data: bytes) -> Optional[Dict[int, float]]:
    """{kod noktası: ilerleme genişliği (em)} — cmap ve hmtx tablolarından. Okunamazsa None."""
    font = tables(data)
    if not all(k in font for k in (b"head", b"hhea", b"hmtx", b"cmap")):
        return None
    upm = struct.unpack_from(">H", font[b"head"], 18)[0] or 1000
    metrics = struct.unpack_from(">H", font[b"hhea"], 34)[0]
    hmtx = font[b"hmtx"]
    widths = [struct.unpack_from(">H", hmtx, 4 * i)[0] for i in range(min(metrics, len(hmtx) // 4))]
    glyphs = glyph_map(data, font) if widths else {}
    if not glyphs:
        return None
    last = widths[-1]
    return {cp: (widths[g] if g < len(widths) else last) / upm for cp, g in glyphs.items()}
