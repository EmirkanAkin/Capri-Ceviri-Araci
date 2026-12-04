"""
Capri — Metin kutusuna sığma denetimi
====================================
Türkçe (ve çoğu dil) İngilizceden %20-30 uzun olabilir. Bazı motorlar uzun satırı kesip atar:

* **RPG Maker MV/MZ:** her "Metin göster" (401) satırı mesaj penceresinde tek satırdır; sığmayan kısım görünmez.
  Genişlik oyunun yazı tipi dosyasındaki harf genişlikleriyle ölçülür (font_measure; varsayılan M+ 1m eş aralıklıdır,
  orantılı yazı tiplerinde karakter sayısı satırı olduğundan geniş gösterir). Pencere genişliği
  System.json (MZ) ve Community_Basic eklentisinden (MV), yüz görseli olan mesajlarda yüzün kapladığı yer düşülerek
  hesaplanır.
* **Ren'Py:** satırlar kendiliğinden kaydırılır; taşma dikeydir (metin kutusuna sığmayan satır sayısı). gui.rpy'deki
  yazı boyu, diyalog genişliği ve metin kutusu yüksekliği okunur.
* **Kendiliğinden kaydırmayan motorlar (WOLF RPG):** satır sonları metnin içindedir; çeviri satırları birleştirip
  uzattığında yazı pencereden taşar. Yazarken çeviri, oyunun kendi kaynak metinlerinden ölçülen satır genişliğine göre
  kelime sınırından yeniden kaydırılır (wrap_budgets / wrap_text): yazar metni pencereye sığdırdığı için kaynak
  satırların genişliği pencerenin ölçüsüdür. Yalnızca kaynakta çok satırlı metin taşıyan yerler kaydırılır (ad, menü
  gibi tek satırlık yerlere satır sonu eklenmez).

Sonuç bir tahmindir: yalnızca çevirisi sınırı aşan ve orijinali sınırın içinde kalan satırlar işaretlenir (oyunun
zaten kaydırma eklentisi kullandığı satırlar böylece yanlış alarm vermez).
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Tuple

# ── Görünür genişlik ("yarım genişlik karakter" birimi) ──────────────────────────
_RPGM_WIDE_CODES = {"N": 8, "P": 8, "V": 4, "G": 2, "I": 3}          # ad, değişken, para birimi, simge
_RPGM_CODE = re.compile(r"\\([A-Za-z]+)(\[[^\]\r\n]*\])?|\\[{}.|!><^$\\]")
_RPGM_PLUGIN_TAG = re.compile(r"<[^<>\r\n]{1,40}>")
_RENPY_TAG = re.compile(r"\{[^{}\r\n]*\}")
_RENPY_VAR = re.compile(r"\[[^\[\]\r\n]*\]")
WRAP_TAGS = re.compile(r"<\s*(?:wordwrap|wrap)\s*>", re.IGNORECASE)


def char_units(text: str) -> int:
    """Doğu Asya tam genişlik karakterleri 2, diğerleri 1 birim."""
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text if ch not in "\r\n")


def rpgm_width(text: str, measure=None) -> int:
    """measure: satır genişliği işlevi (varsayılan char_units; oyunun yazı tipi okunduysa font_measure)."""
    def code(match: re.Match) -> str:
        name = (match.group(1) or "").upper()
        return "x" * _RPGM_WIDE_CODES.get(name, 0)
    plain = _RPGM_CODE.sub(code, text)
    plain = _RPGM_PLUGIN_TAG.sub("", plain)
    return max(((measure or char_units)(part) for part in plain.split("\n")), default=0)


# ── Yazı tipi ölçüsü (TTF / OTF / WOFF) ──────────────────────────────────────────
def _font_tables(data: bytes) -> Dict[bytes, bytes]:
    """Yazı tipi dosyasının tabloları {etiket: içerik}; WOFF (1) tabloları açılır. Desteklenmeyen biçim: {}."""
    import struct
    import zlib
    tables: Dict[bytes, bytes] = {}
    if data[:4] == b"wOFF":
        count = struct.unpack_from(">H", data, 12)[0]
        for i in range(count):
            tag, offset, comp, orig, _sum = struct.unpack_from(">4sIIII", data, 44 + 20 * i)
            raw = data[offset:offset + comp]
            tables[tag] = zlib.decompress(raw) if comp < orig else raw
    elif data[:4] in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
        count = struct.unpack_from(">H", data, 4)[0]
        for i in range(count):
            tag, _sum, offset, length = struct.unpack_from(">4sIII", data, 12 + 16 * i)
            tables[tag] = data[offset:offset + length]
    return tables


def _font_advances(data: bytes) -> Optional[Dict[int, float]]:
    """{kod noktası: ilerleme genişliği (em)} — cmap (biçim 4 / 12) ve hmtx tablolarından."""
    import struct
    t = _font_tables(data)
    if not all(k in t for k in (b"head", b"hhea", b"hmtx", b"cmap")):
        return None
    upm = struct.unpack_from(">H", t[b"head"], 18)[0] or 1000
    metrics = struct.unpack_from(">H", t[b"hhea"], 34)[0]
    hmtx = t[b"hmtx"]
    advances = [struct.unpack_from(">H", hmtx, 4 * i)[0] for i in range(min(metrics, len(hmtx) // 4))]
    if not advances:
        return None
    cmap = t[b"cmap"]
    subtables = {}
    for i in range(struct.unpack_from(">H", cmap, 2)[0]):
        platform, encoding, offset = struct.unpack_from(">HHI", cmap, 4 + 8 * i)
        subtables[(platform, encoding)] = offset
    glyphs: Dict[int, int] = {}
    for key in ((3, 10), (0, 4), (0, 6), (3, 1), (0, 3), (0, 1), (0, 0)):
        offset = subtables.get(key)
        if offset is None:
            continue
        fmt = struct.unpack_from(">H", cmap, offset)[0]
        if fmt == 12:
            groups = struct.unpack_from(">I", cmap, offset + 12)[0]
            for g in range(groups):
                start, end, first = struct.unpack_from(">III", cmap, offset + 16 + 12 * g)
                for cp in range(start, min(end, start + 0x10000) + 1):
                    glyphs[cp] = first + cp - start
        elif fmt == 4:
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
        else:
            continue
        if glyphs:
            break
    if not glyphs:
        return None
    last = advances[-1]
    return {cp: (advances[g] if g < len(advances) else last) / upm for cp, g in glyphs.items()}


def font_measure(path: Path):
    """Yazı tipinin gerçek harf genişlikleriyle satır genişliği işlevi (yarım genişlik karakter birimi: 1 birim =
    yazı boyunun yarısı, yani eş aralıklı yazı tipinde char_units ile aynı). Yazı tipinde olmayan harf (tarayıcı yedek
    yazı tipiyle çizer) eş aralıklı sayılır. Okunamazsa None."""
    try:
        advances = _font_advances(Path(path).read_bytes())
    except Exception:         # okunamayan, bozuk ya da desteklenmeyen dosya: kestirime dönülür
        return None
    if not advances:
        return None

    def measure(text: str) -> int:
        total = 0.0
        for ch in text:
            if ch in "\r\n":
                continue
            em = advances.get(ord(ch))
            total += 2 * em if em is not None else (2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1)
        return math.ceil(total - 1e-6)
    return measure


_CSS_FONT_URL = re.compile(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)")


def rpgm_font_file(data_dir: Path, engine_type: str) -> Optional[Path]:
    """Mesaj penceresinin yazı tipi dosyası: MV fonts/gamefont.css, MZ System.json (advanced.mainFontFilename)."""
    fonts = Path(data_dir).parent / "fonts"
    name = ""
    if engine_type == "mz":
        system = _read_json(Path(data_dir) / "System.json") or {}
        advanced = system.get("advanced") if isinstance(system.get("advanced"), dict) else {}
        name = str(advanced.get("mainFontFilename") or "mplus-1m-regular.woff")
    else:
        try:
            match = _CSS_FONT_URL.search((fonts / "gamefont.css").read_text(encoding="utf-8-sig", errors="replace"))
        except OSError:
            match = None
        name = match.group(1) if match else ""
    path = fonts / name if name else None
    return path if path and path.is_file() else None


def rpgm_measure(data_dir: Path, engine_type: str):
    """RPG Maker MV/MZ: oyunun yazı tipiyle ölçen genişlik işlevi; yazı tipi okunamazsa char_units."""
    path = rpgm_font_file(data_dir, engine_type)
    return (font_measure(path) if path else None) or char_units


def renpy_width(text: str) -> int:
    plain = _RENPY_TAG.sub("", text)
    plain = _RENPY_VAR.sub("xxxxxx", plain)
    return char_units(plain.replace("\\n", "\n"))


_WOLF_ICON = re.compile(r"\\i\[\d+\]")
_WOLF_CODE = re.compile(r"\\[A-Za-z]+\[[^\]\r\n]{0,40}\]|\\[A-Za-z]+\d*|\\[-<>.^|!\\]|^@\d+|<[A-Z]{1,3}>", re.MULTILINE)


def wolf_width(text: str) -> int:
    """WOLF: simge (\\i[n]) tam genişlik bir karakter kadar, diğer kodlar görünmez."""
    return char_units(_WOLF_CODE.sub("", _WOLF_ICON.sub("\u3000", text)))


WIDTH_FUNCS = {"rpgmaker": rpgm_width, "renpy": renpy_width, "wolf": wolf_width}


# ── Satır kaydırma (kendiliğinden kaydırmayan motorlar) ────────────────────────────
def _quantile(values, q: float) -> int:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * q))]


def wrap_budgets(items, width, min_sources: int = 8) -> Dict[Any, Tuple[int, int, int]]:
    """{grup: (satır genişliği, satır sayısı, en geniş satır)} — kaynak metinlerden. items: (grup, kaynak metin).
    Satır genişliği kaynakların çoğunun sığdığı ölçüdür; en geniş satır (%98) oyunun gösterdiği geniş satırlardır ve
    yalnızca satır sayısı pencereyi aşacaksa kullanılır. Kaynaklarının en az %10'u çok satırlı olan gruplar
    kaydırılır; az örnekli gruplar ortak ölçüyü kullanır."""
    groups: Dict[Any, set] = {}
    for key, text in items:
        if isinstance(text, str) and text.strip():
            groups.setdefault(key, set()).add(text)

    def measure(texts):
        lines = [[ln for ln in t.replace("\r\n", "\n").split("\n")] for t in texts]
        widest = [max(width(ln) for ln in ls) for ls in lines]
        budget = max(_quantile(widest, 0.9), 12)
        return budget, max(_quantile([len(ls) for ls in lines], 0.95), 1), max(_quantile(widest, 0.98), budget)

    multi = {k: v for k, v in groups.items() if sum("\n" in t for t in v) >= max(1, 0.1 * len(v))}
    pooled = [t for v in multi.values() for t in v]
    common = measure(pooled) if len(pooled) >= min_sources else None
    out: Dict[Any, Tuple[int, int, int]] = {}
    for key, texts in multi.items():
        if len(texts) >= min_sources:
            out[key] = measure(texts)
        elif common:
            out[key] = common
    return out


def _break_line(line: str, budget: int, width) -> list:
    """Bir satırı kelime sınırlarından bölünmüş satırlara ayırır (baştaki girinti devam satırlarında korunur)."""
    stripped = line.lstrip(" \u3000\t")
    indent = line[:len(line) - len(stripped)]
    words = [w for w in stripped.split(" ") if w != ""]
    out, current = [], ""
    for word in words:
        if not current:
            current = indent + word
        elif width(f"{current} {word}") <= budget:
            current = f"{current} {word}"
        else:
            out.append(current)
            current = indent + word
    if current:
        out.append(current)
    return out or [line]


def _wrap_lines(lines: list, budget: int, width, max_lines: int) -> list:
    kept = [part for ln in lines for part in (_break_line(ln, budget, width) if width(ln) > budget else [ln])]
    if max_lines and len(kept) > max_lines and len(lines) > 1:
        flowed = _break_line(" ".join(ln.strip(" ") for ln in lines if ln.strip()), budget, width)
        if len(flowed) < len(kept):
            kept = flowed
    return kept


def wrap_text(text: str, budget: int, width, max_lines: int = 0, widest: int = 0) -> str:
    """Satır genişliği bütçesini aşan satırları kelime sınırından böler; mevcut satır sonları korunur. Satır sayısı
    pencereyi aşıyorsa metin baştan akıtılır (daha az satır tutuyorsa o seçilir); yine aşıyorsa genişlik, oyunun
    gösterdiği en geniş satıra (widest) kadar artırılır."""
    if not text or budget <= 0:
        return text
    sep = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(sep)
    if all(width(ln) <= budget for ln in lines) and (not max_lines or len(lines) <= max_lines):
        return text
    kept = _wrap_lines(lines, budget, width, max_lines)
    if max_lines and len(kept) > max_lines:
        for wider in range(budget + 1, widest + 1):
            fitted = _wrap_lines(lines, wider, width, max_lines)
            if len(fitted) <= max_lines:
                kept = fitted
                break
    return sep.join(kept)


# ── RPG Maker MV/MZ ─────────────────────────────────────────────────────────
def _read_json(path: Path) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def _mv_screen_width(data_dir: Path) -> int:
    """MV: ekran genişliği Community_Basic eklentisinde (yoksa 816)."""
    path = Path(data_dir).parent / "js" / "plugins.js"
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return 816
    for line in text.split("\n"):
        body = line.strip().rstrip(",")
        if '"Community_Basic"' not in body or not body.startswith("{"):
            continue
        try:
            plugin = json.loads(body)
        except ValueError:
            continue
        if plugin.get("status") is not False:
            try:
                return max(320, int(str(plugin.get("parameters", {}).get("screenWidth", "816")).strip()))
            except ValueError:
                return 816
    return 816


# Oyuna özel küçük eklentiler mesaj penceresini sabit değer döndüren işlevlerle değiştirir
# (Window_Message.prototype.standardFontSize = function () { return 20; }).
_WINDOW_OVERRIDE = re.compile(r"Window_Message\.prototype\.(windowWidth|standardFontSize|numVisibleRows|standardPadding)"
                              r"\s*=\s*function\s*\(\s*\)\s*\{\s*return\s+(\d+)\s*;?\s*\}")
_MZ_FONT_OVERRIDE = re.compile(r"Game_System\.prototype\.mainFontSize\s*=\s*function\s*\(\s*\)\s*\{\s*return\s+(\d+)")


def window_overrides(data_dir: Path) -> Dict[str, int]:
    """Etkin eklentilerin mesaj penceresi için sabit döndürdüğü ölçüler; eklentiler yükleme sırasıyla okunur, sonraki
    öncekini ezer. Anahtarlar: windowWidth, standardFontSize, numVisibleRows, standardPadding."""
    js = Path(data_dir).parent / "js"
    try:
        listing = (js / "plugins.js").read_text(encoding="utf-8-sig")
    except OSError:
        return {}
    found: Dict[str, int] = {}
    for line in listing.split("\n"):
        body = line.strip().rstrip(",")
        if not body.startswith("{"):
            continue
        try:
            plugin = json.loads(body)
        except ValueError:
            continue
        if plugin.get("status") is False or not isinstance(plugin.get("name"), str):
            continue
        try:
            source = (js / "plugins" / f"{plugin['name']}.js").read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        found.update((key, int(value)) for key, value in _WINDOW_OVERRIDE.findall(source))
        found.update(("standardFontSize", int(value)) for value in _MZ_FONT_OVERRIDE.findall(source))
    return found


def rpgm_message_units(data_dir: Path, engine_type: str) -> Dict[str, int]:
    """Mesaj penceresine bir satırda sığan yarım genişlik karakter sayısı: {"plain": yüzsüz, "face": yüzlü}."""
    system = _read_json(Path(data_dir) / "System.json") or {}
    custom = window_overrides(data_dir)
    if engine_type == "mz":
        advanced = system.get("advanced") if isinstance(system.get("advanced"), dict) else {}
        box = custom.get("windowWidth") or int(advanced.get("uiAreaWidth") or advanced.get("screenWidth") or 808)
        font = custom.get("standardFontSize") or int(advanced.get("fontSize") or 26)
        inner = box - 2 * custom.get("standardPadding", 12)       # windowPadding
        plain, face = inner - 4, inner - (144 + 20)
    else:
        box = custom.get("windowWidth") or _mv_screen_width(data_dir)
        font = custom.get("standardFontSize") or 28
        inner = box - 2 * custom.get("standardPadding", 18)       # standardPadding
        plain, face = inner, inner - 168
    half = max(6.0, font / 2)
    return {"plain": max(10, int(plain // half)), "face": max(8, int(face // half))}


def rpgm_message_rows(data_dir: Path) -> int:
    """Mesaj penceresinin satır sayısı: varsayılan 4; eklenti (numVisibleRows ya da "Message Rows") değiştirdiyse o."""
    rows = window_overrides(data_dir).get("numVisibleRows")
    if rows and 1 <= rows <= 12:
        return rows
    path = Path(data_dir).parent / "js" / "plugins.js"
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return 4
    for line in text.split("\n"):
        body = line.strip().rstrip(",")
        if not body.startswith("{") or '"status":false' in body.replace(" ", ""):
            continue
        m = re.search(r'"(?:Message ?Rows|messageRows|MessageRows)"\s*:\s*"\s*(\d+)\s*"', body)
        if m and 1 <= int(m.group(1)) <= 12:
            return int(m.group(1))
    return 4


SELF_WRAP_MARGIN = 1.25     # kaynak satırı ölçülen sınırı bundan çok aşıyorsa oyun metni kendisi kaydırıyordur


def _pages(count: int, rows: int) -> int:
    return -(-count // rows) if rows else 1


def layout_message(sources: list, target: str, limit: int, rows: int, width=None) -> list:
    """Bütün olarak çevrilen bir mesajın satırları, sayfalara bölünmüş: [[satır, …], …]. Mesaj penceresi kendiliğinden
    kaydırmaz: çevirinin satır sonları korunur, pencereyi aşan satır kelime sınırından bölünür; satırlar pencereye
    sığmazsa yeni sayfa açılır (rows=0: kayan yazı, sayfa yok). Kaynağın en geniş satırı ölçülen sınırı biraz aşıyorsa
    o genişlik sığıyordur (yazar denemiştir) ve mesajın sınırı odur; çok aşıyorsa oyun belki kendisi kaydırıyordur ve
    satırlar ancak sayfa sayısı artmıyorsa bölünür. <WordWrap> kullanılıyorsa genişliğe dokunulmaz.
    width: satır genişliği işlevi (varsayılan rpgm_width; oyunun yazı tipiyle ölçmek için rpgm_measure ile)."""
    width = width or rpgm_width
    lines = target.replace("\r\n", "\n").split("\n")
    rows = max(rows, len(sources)) if rows else 0          # kaynak daha çok satır gösteriyorsa pencere ona göredir
    widest = max((width(s) for s in sources), default=0)
    if 0 < limit < widest <= limit * SELF_WRAP_MARGIN:
        limit = widest
    tagged = limit <= 0 or any(WRAP_TAGS.search(s) for s in sources)
    if not tagged and any(width(ln) > limit for ln in lines):
        kept = [part for ln in lines for part in (_break_line(ln, limit, width) if width(ln) > limit else [ln])]
        if rows and len(lines) > 1:                        # baştan akıtmak daha az sayfa tutuyorsa o seçilir
            flowed = _break_line(" ".join(ln.strip() for ln in lines if ln.strip()), limit, width)
            if _pages(len(flowed), rows) < _pages(len(kept), rows):
                kept = flowed
        # Kaynak pencereyi çok aşıyorsa oyun belki kendisi kaydırıyordur: bölmek o zaman da zararsızdır, yeter ki
        # sayfa sayısı artmasın (kayan yazıda bölünmez)
        if widest <= limit or (rows and _pages(len(kept), rows) <= _pages(len(lines), rows)):
            lines = kept
    if not rows:
        return [lines]
    return [lines[i:i + rows] for i in range(0, len(lines), rows)]


def fit_lines(sources: list, target: str, count: int, width=None) -> list:
    """Satır sayısı değiştirilemeyen mesajlar (RPG Maker XP / VX / VX Ace veri dosyaları): çeviri tam count satıra
    yerleştirilir. Fazla satırlar kelime sınırından dengeli biçimde yeniden dağıtılır, eksikler boş satırdır."""
    width = width or rpgm_width
    lines = target.replace("\r\n", "\n").split("\n")
    if len(lines) > count:
        words = " ".join(ln.strip() for ln in lines if ln.strip())
        budget = max([width(s) for s in sources] + [math.ceil(width(words) / max(1, count))])
        lines = _break_line(words, budget, width)
        while len(lines) > count:
            budget += 2
            lines = _break_line(words, budget, width)
    return lines + [""] * (count - len(lines))


def split_even(text: str, count: int, width=None) -> list:
    """Tek satırlık metni en çok count satıra, satırlar olabildiğince eşit genişlikte olacak biçimde böler (kelime
    sınırından). Satırlara bölünmüş bir cümle birlikte çevrildiğinde kaynakla aynı satır düzenine döner."""
    width = width or rpgm_width
    words = " ".join(text.split())
    if count <= 1 or not words:
        return [words]
    budget = max(1, math.ceil(width(words) / count))
    lines = _break_line(words, budget, width)
    while len(lines) > count:
        budget += 1
        lines = _break_line(words, budget, width)
    return lines


def rpgm_line_units(data_dir: Path, engine_type: str, lines: Iterable[Tuple[str, bool]], width=None) -> Dict[str, int]:
    """Bir satıra sığan birim: motor ayarlarından hesaplanan ile oyunun kendi satırlarının %98'lik genişliğinin
    küçüğü. Mesaj penceresini daraltan eklentiler ve farklı yazı tipleri hesaba katılamaz; ama yazar kaynak satırları
    pencereye sığdırdığı için kaynak satırların genişliği gerçek pencerenin güvenli bir alt sınırıdır.
    lines: (kaynak 401 satırı, yüz görseli var mı). Pencere ölçüleri eklenti kodundan okunduysa (window_overrides)
    hesaplanan değer kesindir. width: satır genişliği işlevi (varsayılan rpgm_width)."""
    units = rpgm_message_units(data_dir, engine_type)
    custom = window_overrides(data_dir)
    if custom.get("windowWidth") or custom.get("standardFontSize"):
        return units
    widths: Dict[bool, list] = {False: [], True: []}
    for text, face in lines:
        if text.strip() and not WRAP_TAGS.search(text):
            widths[bool(face)].append((width or rpgm_width)(text))
    out = dict(units)
    for face, key in ((False, "plain"), (True, "face")):
        if len(widths[face]) >= 30:
            out[key] = max(8, min(units[key], _quantile(widths[face], 0.98)))
    if len(widths[True]) < 30 and len(widths[False]) >= 30:
        out["face"] = max(8, min(out["face"], out["plain"] - (units["plain"] - units["face"])))
    return out


def rpgm_limits(texts: Iterable[Any], data_dir: Path, engine_type: str) -> Dict[str, int]:
    """{kaynak metin: en çok birim}. Yalnızca yazarken yeniden düzenlenmeyen konuşma satırları; aynı metin birden çok yerde geçiyorsa en dar
    olanı. Konuşmacı adıyla başlayan satırların gövdesi ayrı çevrildiği için gövde de ayrıca sınır alır."""
    if engine_type not in ("mv", "mz"):
        return {}
    from engine_rpgmaker import split_speaker
    texts = list(texts)
    units = rpgm_line_units(data_dir, engine_type, ((t.original, getattr(t, "face", False)) for t in texts
                                                    if getattr(t, "context", "") == "dialogue"))
    limits: Dict[str, int] = {}

    def put(key: str, value: int) -> None:
        if key.strip() and value > 0:
            limits[key] = min(value, limits.get(key, value))

    for item in texts:
        if getattr(item, "context", "") != "dialogue" or getattr(item, "laid_out", False) \
                or WRAP_TAGS.search(item.original):
            continue
        limit = units["face"] if getattr(item, "face", False) else units["plain"]
        put(item.original, limit)
        name, body = split_speaker(item.original)
        if name is not None and body.strip():
            put(body, limit - max(0, rpgm_width(item.original) - rpgm_width(body)))
    return limits


# ── Ren'Py ──────────────────────────────────────────────────────────────────
_GUI_DEFINE = re.compile(r"^\s*define\s+gui\.(text_size|dialogue_width|textbox_height|dialogue_ypos)\s*=\s*"
                         r"(?:gui\.scale\()?\s*(\d+)", re.MULTILINE)
_SAY = re.compile(r"""^\s*#\s*(?:[A-Za-z_]\w*\s+)*(?:"|')""")


def renpy_box(game_dir: Path) -> Dict[str, int]:
    """gui.rpy'den metin kutusu ölçüleri (bulunamayanlar 1920x1080 varsayılan arayüzün değerleri)."""
    values = {"text_size": 33, "dialogue_width": 1116, "textbox_height": 278, "dialogue_ypos": 50}
    path = Path(game_dir) / "gui.rpy"
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        text = ""
    if text:
        found = {k: int(v) for k, v in _GUI_DEFINE.findall(text)}
        if "gui.init(1280" in text.replace(" ", "") and not found:
            values = {"text_size": 22, "dialogue_width": 744, "textbox_height": 185, "dialogue_ypos": 33}
        values.update(found)
    return values


def renpy_dialogue_units(game_dir: Path) -> int:
    box = renpy_box(game_dir)
    size = max(8, box["text_size"])
    per_line = box["dialogue_width"] / (size * 0.5)
    lines = max(2, math.floor((box["textbox_height"] - box["dialogue_ypos"]) / (size * 1.25)))
    return int(per_line * lines)


def renpy_limits(game_dir: Path, tl_dir: Path) -> Dict[str, int]:
    """Çeviri dosyalarındaki diyalog satırlarının (old/new arayüz metinleri değil) sınırı."""
    from engine_renpy import source_from_line
    limit = renpy_dialogue_units(game_dir)
    limits: Dict[str, int] = {}
    for path in sorted(Path(tl_dir).rglob("*.rpy")) if Path(tl_dir).is_dir() else []:
        try:
            lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        except OSError:
            continue
        in_strings = False
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("translate ") and stripped.endswith(":"):
                in_strings = stripped.split()[-1].rstrip(":") == "strings"
                continue
            if in_strings or not _SAY.match(line):
                continue
            source = source_from_line(line)
            if source and source.strip():
                limits[source] = limit
    return limits


# ── Denetim ─────────────────────────────────────────────────────────────────
def overflowing(cache: Dict[str, str], limits: Dict[str, int], engine: str) -> Dict[str, int]:
    """{kaynak: sınır} — çevirisi sınırı aşan ve orijinali sınıra sığan satırlar."""
    width = WIDTH_FUNCS.get(engine)
    if not width or not limits:
        return {}
    found: Dict[str, int] = {}
    for source, limit in limits.items():
        target = cache.get(source)
        if not target or target == source:
            continue
        if width(target) > limit and width(source) <= limit:
            found[source] = limit
    return found


def too_long(source: str, target: str, limit: Optional[int], engine: str) -> bool:
    width = WIDTH_FUNCS.get(engine)
    return bool(width and limit and target and width(target) > limit and width(source) <= limit)


def describe(limit: int, engine: str) -> str:
    """Kalite editörüne giden açıklama (İngilizce: model talimatı İngilizce/Türkçe karışık olsa da anlaşılır)."""
    if engine == "rpgmaker":
        return f"too long for the message window: keep it to at most {limit} characters on one line"
    return f"too long for the text box: keep it to at most {limit} characters"


def save_limits(path: Path, limits: Dict[str, int]) -> None:
    from fileio import atomic_write_text
    atomic_write_text(path, json.dumps(limits, ensure_ascii=False))


def load_limits(path: Path) -> Dict[str, int]:
    data = _read_json(path)
    return {str(k): int(v) for k, v in data.items() if isinstance(v, int)} if isinstance(data, dict) else {}


__all__ = ["char_units", "rpgm_width", "renpy_width", "rpgm_message_units", "rpgm_limits", "renpy_box",
           "renpy_dialogue_units", "renpy_limits", "overflowing", "too_long", "describe",
           "save_limits", "load_limits", "WRAP_TAGS", "rpgm_message_rows", "layout_message", "fit_lines", "split_even", "rpgm_line_units", "wolf_width", "wrap_budgets", "wrap_text", "WIDTH_FUNCS",
           "font_measure", "rpgm_font_file", "rpgm_measure"]
