"""
Capri — Ekran Çevirisi (OCR)
================================
Windows'un yerleşik OCR motoru (Windows.Media.Ocr) ile ekrandan metin okur.
Ek model gerektirmez; küçük bir alanı ~5-15 ms'de tanır.

- `capture()` / `capture_monitor()` : mss ile hızlı ekran görüntüsü (BGRA)
- `recognize()`                    : BGRA görüntüden satır/paragraf çıkarır
- `RegionWatcher`                  : sabitlenmiş alanı izler, değişince yeniden okur
- `list_windows()` / `capture_window()`: oyun penceresini listeden seçip yalnız onu okur (üstündeki pencereler karışmaz)
- `find_subtitle_area()`           : pencerede altyazının/diyalog kutusunun yerini bulur
- `HotkeyManager`                  : sistem geneli kısayollar (RegisterHotKey)
- `prepare_overlay_window()`       : pencereyi ekran yakalamadan gizler, köşeleri yuvarlar
"""
from __future__ import annotations

import asyncio
import ctypes
import ctypes.wintypes as wt
import io
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

_local = threading.local()


# ═══════════════════════════════════════════════════════════════════════════════
# Ekran yakalama
# ═══════════════════════════════════════════════════════════════════════════════

def _sct():
    """mss örneği iş parçacığına özeldir (mss thread-safe değildir)."""
    sct = getattr(_local, "sct", None)
    if sct is None:
        import mss
        sct = _local.sct = (getattr(mss, "MSS", None) or mss.mss)()
    return sct


@dataclass
class Shot:
    bgra: bytes
    width: int
    height: int
    left: int = 0
    top: int = 0

    def crop(self, x0: int, y0: int, x1: int, y1: int) -> "Shot":
        from PIL import Image
        img = Image.frombuffer("RGBA", (self.width, self.height), self.bgra, "raw", "RGBA", 0, 1)
        part = img.crop((x0, y0, x1, y1))
        return Shot(part.tobytes(), part.width, part.height, self.left + x0, self.top + y0)

    def to_jpeg(self, quality: int = 80, max_width: int = 0) -> bytes:
        from PIL import Image
        img = Image.frombuffer("RGBA", (self.width, self.height), self.bgra, "raw", "BGRA", 0, 1).convert("RGB")
        if max_width and img.width > max_width:
            img = img.resize((max_width, int(img.height * max_width / img.width)), Image.BILINEAR)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality)
        return buf.getvalue()

    def signature(self) -> bytes:
        """Değişiklik algılama için küçük gri tonlamalı parmak izi."""
        from PIL import Image
        img = Image.frombuffer("RGBA", (self.width, self.height), self.bgra, "raw", "BGRA", 0, 1)
        width = 160
        return img.convert("L").resize((width, max(12, int(width * self.height / max(1, self.width)))), Image.BOX).tobytes()


def monitor_rect(index: int = 1) -> Dict[str, int]:
    monitors = _sct().monitors
    return dict(monitors[index if index < len(monitors) else 1])


def capture(left: int, top: int, width: int, height: int) -> Shot:
    raw = _sct().grab({"left": left, "top": top, "width": max(1, width), "height": max(1, height)})
    return Shot(bytes(raw.bgra), raw.width, raw.height, left, top)


def window_pixels(buf, width: int, height: int, left: int, top: int,
                  area: Optional[Tuple[int, int, int, int]] = None) -> Optional[Shot]:
    """
    PrintWindow çiziminden (yukarıdan aşağı BGRA) istenen ekran alanını kopyasız keser; boş (siyah) çizimde None.
    Canlı izlemede her karede tüm pencere değil yalnız alan kopyalanır (2560×1440 pencerede ~14 MB yerine birkaç yüz KB).
    """
    import numpy as np
    full = np.frombuffer(buf, np.uint8, width * height * 4).reshape(height, width, 4)
    if full[::16, ::16, :3].max() <= 12:
        return None
    x, y, w, h = area or (left, top, width, height)
    x0, y0 = min(max(0, x - left), width), min(max(0, y - top), height)
    x1, y1 = min(width, x - left + w), min(height, y - top + h)
    if x1 <= x0 or y1 <= y0:
        return None
    part = full[y0:y1, x0:x1].copy()
    part[..., 3] = 255                                        # PrintWindow alfayı 0 bırakabilir; OCR saydam sanmasın
    return Shot(part.tobytes(), x1 - x0, y1 - y0, left + x0, top + y0)


def capture_window(hwnd: int, area: Optional[Tuple[int, int, int, int]] = None) -> Optional[Shot]:
    """
    Pencerenin kendi görüntüsü (PrintWindow, PW_RENDERFULLCONTENT): üstünü başka pencere örtse de yalnız o pencere
    okunur. `area` (ekran koordinatı) verilirse yalnız o kısım döner. Çizim boş gelirse (bazı DirectX tam ekranları)
    ekrandaki yeri yakalanır; pencere küçültülmüş ya da kapanmışsa None.
    """
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    if not u.IsWindow(hwnd) or u.IsIconic(hwnd):
        return None
    r = wt.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    width, height = r.right - r.left, r.bottom - r.top
    if width < 8 or height < 8:
        return None
    screen = u.GetDC(0)
    mem = g.CreateCompatibleDC(screen)
    bmp = g.CreateCompatibleBitmap(screen, width, height)
    old = g.SelectObject(mem, bmp)
    try:
        ok = u.PrintWindow(hwnd, mem, 2)
        info = (ctypes.c_uint32 * 10)(40, width, (-height) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(width * height * 4)
        lines = g.GetDIBits(mem, bmp, 0, height, buf, info, 0) if ok else 0
    finally:
        g.SelectObject(mem, old)
        g.DeleteObject(bmp)
        g.DeleteDC(mem)
        u.ReleaseDC(0, screen)
    shot = window_pixels(buf, width, height, r.left, r.top, area) if lines == height else None
    return shot or capture(*(area or (r.left, r.top, width, height)))


def signature_diff(a: Optional[bytes], b: Optional[bytes]) -> float:
    """Belirgin biçimde (>24 gri ton) değişen piksellerin yüzdesi; küçük yazı değişimlerini de yakalar."""
    if not a or not b or len(a) != len(b):
        return 100.0
    changed = sum(1 for x, y in zip(a, b) if abs(x - y) > 24)
    return changed * 100.0 / len(a)


# ═══════════════════════════════════════════════════════════════════════════════
# OCR
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class OcrLine:
    text: str
    x: float
    y: float
    w: float
    h: float


@dataclass
class OcrResult:
    lines: List[OcrLine] = field(default_factory=list)
    ms: float = 0.0
    language: str = ""

    @property
    def text(self) -> str:
        return "\n".join(self.paragraphs())

    def paragraphs(self) -> List[str]:
        """Dikey boşluğa göre satırları paragraflara birleştirir (diyalog kutuları tek paragraf olur)."""
        if not self.lines:
            return []
        lines = sorted(self.lines, key=lambda l: (round(l.y / max(4.0, l.h * 0.6)), l.x))
        paras: List[List[OcrLine]] = [[lines[0]]]
        for prev, cur in zip(lines, lines[1:]):
            gap = cur.y - (prev.y + prev.h)
            same_size = abs(cur.h - prev.h) < max(prev.h, cur.h) * 0.2
            # Konuşmacı adı gibi kısa etiketler ("Elena", "Captain Rex") diyalogdan ayrı tutulur
            label = len(prev.text.split()) <= 3 and not prev.text.rstrip().endswith((".", ",", "!", "?", "…", ":", ";", "-"))
            if gap > max(prev.h, cur.h) * 0.9 or not same_size or (label and len(paras[-1]) == 1):
                paras.append([cur])
            else:
                paras[-1].append(cur)
        out = []
        for group in paras:
            text = " ".join(l.text.strip() for l in group).replace(" - ", "-").strip()
            if text:
                out.append(text)
        return out


class OcrEngineWrapper:
    def __init__(self):
        self._engines: Dict[str, object] = {}
        self._lock = threading.Lock()

    @staticmethod
    def available() -> Tuple[bool, str]:
        try:
            from winrt.windows.media.ocr import OcrEngine
            langs = [l.language_tag for l in OcrEngine.available_recognizer_languages]
            if not langs:
                return False, "Windows'ta OCR dil paketi yüklü değil (Ayarlar > Dil > dil ekle)."
            return True, ", ".join(langs)
        except Exception as exc:  # winrt paketi yok
            return False, f"Windows OCR kullanılamıyor: {exc}"

    def languages(self) -> List[str]:
        from winrt.windows.media.ocr import OcrEngine
        return [l.language_tag for l in OcrEngine.available_recognizer_languages]

    def _engine(self, source_lang: str):
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine
        key = source_lang or "auto"
        with self._lock:
            engine = self._engines.get(key)
            if engine is None:
                match = next((t for t in self.languages() if source_lang and t.lower().startswith(source_lang.lower())), None)
                engine = OcrEngine.try_create_from_language(Language(match)) if match else None
                engine = engine or OcrEngine.try_create_from_user_profile_languages()
                self._engines[key] = engine
            return engine

    def recognize(self, shot: Shot, source_lang: str = "en") -> OcrResult:
        from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.storage.streams import DataWriter
        started = time.perf_counter()
        scale = 1.0
        bgra, width, height = shot.bgra, shot.width, shot.height
        # Küçük yazılar büyütülünce çok daha iyi tanınır
        if height < 120 or width < 240:
            from PIL import Image
            scale = 2.0 if height >= 40 else 3.0
            img = Image.frombuffer("RGBA", (width, height), bgra, "raw", "RGBA", 0, 1)
            img = img.resize((int(width * scale), int(height * scale)), Image.BICUBIC)
            bgra, width, height = img.tobytes(), img.width, img.height
        engine = self._engine(source_lang)

        def read(data: bytes) -> List[OcrLine]:
            async def run():
                writer = DataWriter()
                writer.write_bytes(data)
                bitmap = SoftwareBitmap.create_copy_from_buffer(
                    writer.detach_buffer(), BitmapPixelFormat.BGRA8, width, height, BitmapAlphaMode.PREMULTIPLIED)
                return await engine.recognize_async(bitmap)

            found = []
            for line in asyncio.run(run()).lines:
                words = list(line.words)
                if not words:
                    continue
                xs = [w.bounding_rect.x for w in words]
                ys = [w.bounding_rect.y for w in words]
                x2 = max(w.bounding_rect.x + w.bounding_rect.width for w in words)
                y2 = max(w.bounding_rect.y + w.bounding_rect.height for w in words)
                found.append(OcrLine(line.text, min(xs) / scale, min(ys) / scale, (x2 - min(xs)) / scale, (y2 - min(ys)) / scale))
            return found

        lines = read(bgra)
        if _weak_reading(lines):
            # Gündüz sahnesi, konturlu/sarı altyazı: yazıyı ayıklayıp beyaz zemine siyah olarak yeniden oku, en iyisini seç
            for variant in subtitle_variants(bgra, width, height):
                candidate = read(variant)
                if _reading_quality(candidate) > _reading_quality(lines):
                    lines = candidate
        lines = _drop_cut_lines(lines, shot.height)
        return OcrResult(lines, (time.perf_counter() - started) * 1000, engine.recognizer_language.language_tag)


def _reading_quality(lines: List[OcrLine]) -> int:
    """Okumanın ne kadar "metin gibi" olduğu: iki+ harfli kelimelerin harf sayısı; anlamsız simgeler cezalı."""
    text = " ".join(line.text for line in lines)
    words = re.findall(r"[^\W\d_]{2,}", text)
    junk = len(re.findall(r"[^\w\s'.,!?\-:;\"…()]", text))
    return sum(len(w) for w in words) - 3 * junk


def _weak_reading(lines: List[OcrLine]) -> bool:
    """Hiç okunamadı ya da okunan metnin bir kısmı simge/gürültü: alternatif görüntüler denenir."""
    text = "".join(line.text for line in lines).replace(" ", "")
    return not text or _reading_quality(lines) < 0.85 * len(text)


def subtitle_variants(bgra: bytes, width: int, height: int) -> List[bytes]:
    """
    Oyun altyazıları için iki ek görüntü (beyaz zemin üzerine siyah yazı):
      1) koyu konturun hemen içindeki açık renkli pikseller (gün ışığında konturlu beyaz/sarı altyazı),
      2) parlak ve az doygun (beyaz) ya da sarı pikseller (konturu olmayan ince yazı).
    Yapay altyazı karelerinde gökyüzü üzerindeki konturlu yazıda okuma %73'ten %98'e çıktı.
    """
    import numpy as np
    from PIL import Image, ImageFilter
    px = np.frombuffer(bgra, np.uint8).reshape(height, width, 4).astype(np.int16)
    b, g, r = px[..., 0], px[..., 1], px[..., 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    sat = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
    near_dark = np.asarray(Image.fromarray(((luma < 80) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(7))) > 0
    masks = [(luma > 170) & near_dark,
             ((luma > 225) & (sat < 40)) | ((r > 200) & (g > 170) & (b < 140))]
    out = []
    for mask in masks:
        if not mask.any():
            continue
        gray = np.where(mask, 0, 255).astype(np.uint8)
        out.append(np.dstack([gray, gray, gray, np.full_like(gray, 255)]).tobytes())
    return out


def _drop_cut_lines(lines: List[OcrLine], height: float) -> List[OcrLine]:
    """
    Seçim kenarında yarısı kesilmiş satırları ve harf oranı çok düşük gürültüyü atar
    (ör. alanın altında arka plandaki başka bir yazının üst yarısı).
    """
    if not lines:
        return lines
    heights = sorted(l.h for l in lines)
    median = heights[len(heights) // 2]
    kept = []
    for line in lines:
        letters = sum(ch.isalpha() for ch in line.text)
        if letters < 2 or letters / max(1, len(line.text.replace(" ", ""))) < 0.5:
            continue
        touches_edge = line.y <= 2 or line.y + line.h >= height - 2
        if touches_edge and len(lines) > 1 and line.h < median * 0.75:
            continue
        kept.append(line)
    return kept


def _sentence_like(text: str) -> bool:
    """Menü düğmesi değil, okunacak bir cümle mi: en az üç kelime ya da noktalama ile biten uzunca bir yazı."""
    words = re.findall(r"[^\W\d_]{2,}", text)
    ends = text.rstrip()[-1:] in ".!?…\"'"
    if not ends and len(words) >= 3 and all(w[0].isupper() for w in words):
        return False                     # "Back History Skip Auto Save": hızlı menü
    return len(words) >= 3 or (len(words) >= 2 and ends)


def find_subtitle_area(lines: List[OcrLine], width: int, height: int) -> Optional[Tuple[int, int, int, int]]:
    """
    Tüm pencerenin OCR satırlarından altyazı / diyalog kutusunu seçer: alt yarıda, cümle gibi okunan, dikeyde
    birbirine yakın satır öbeklerinden en çok yazı taşıyan (aşağıda olan öne geçer). Sonraki satırlar daha uzun ya da
    bir satır fazla olabileceği için alan pay bırakılarak genişletilir. (x, y, genişlik, yükseklik) ya da None.
    """
    picked = sorted((l for l in lines if l.y + l.h / 2 > height * 0.45 and _sentence_like(l.text)), key=lambda l: l.y)
    groups: List[List[OcrLine]] = []
    for line in picked:
        if groups:
            last = groups[-1]
            gx0, gx1 = min(l.x for l in last), max(l.x + l.w for l in last)
            bottom = max(l.y + l.h for l in last)
            if line.y - bottom < 1.6 * max(line.h, last[-1].h) and line.x < gx1 and line.x + line.w > gx0:
                last.append(line)
                continue
        groups.append([line])
    if not groups:
        return None
    best = max(groups, key=lambda g: sum(len(l.text) for l in g) * (0.5 + (g[-1].y + g[-1].h) / height))
    x0, x1 = min(l.x for l in best), max(l.x + l.w for l in best)
    y0, y1 = min(l.y for l in best), max(l.y + l.h for l in best)
    lh = sorted(l.h for l in best)[len(best) // 2]
    if abs((x0 + x1) / 2 - width / 2) < width * 0.08:        # ortalanmış altyazı: iki yana genişler
        half = max((x1 - x0) / 2 + 2 * lh, width * 0.36)
        x0, x1 = width / 2 - half, width / 2 + half
    else:                                                    # sola dayalı diyalog kutusu: sağa doğru uzar
        x0, x1 = x0 - 1.5 * lh, max(x1 + 2 * lh, x0 + width * 0.6)
    y0, y1 = y0 - 1.5 * lh, y1 + 1.5 * lh
    if y1 - y0 < 4 * lh:
        y1 = y0 + 4 * lh
    x0, y0, x1, y1 = max(0, int(x0)), max(0, int(y0)), min(width, int(x1)), min(height, int(y1))
    return x0, y0, x1 - x0, y1 - y0


DEFAULT_AREA = (0.1, 0.72, 0.8, 0.22)      # altyazı bulunamazsa önerilen yer: pencerenin alt orta kısmı
MIN_AREA = 0.02                            # alan pencerenin en az bu kadarı kadar geniş ve yüksek


def clean_area(area: object) -> Optional[Tuple[float, float, float, float]]:
    """Pencereye oranla verilen alanı (x, y, genişlik, yükseklik) pencerenin içine sığdırır; sayı değilse None."""
    try:
        x, y, w, h = (float(v) for v in area)                 # type: ignore[union-attr]
    except (TypeError, ValueError):
        return None
    if not all(v == v and abs(v) < 10 for v in (x, y, w, h)) or w <= 0 or h <= 0:
        return None
    w, h = min(1.0, max(MIN_AREA, w)), min(1.0, max(MIN_AREA, h))
    return min(max(0.0, x), 1 - w), min(max(0.0, y), 1 - h), w, h


def area_pixels(area: Tuple[float, float, float, float], width: int, height: int) -> Tuple[int, int, int, int]:
    x, y, w, h = area
    return round(x * width), round(y * height), max(8, round(w * width)), max(8, round(h * height))


OCR = OcrEngineWrapper()


# ═══════════════════════════════════════════════════════════════════════════════
# Sabitlenmiş alan izleyici
# ═══════════════════════════════════════════════════════════════════════════════

CHANGE_THRESHOLD = 0.02  # değişen piksel yüzdesi (OCR ucuz: ~5 ms; aynı metin yeniden çevrilmez)
MAX_UNSTABLE_FRAMES = 3   # hareketli arka planda en fazla bu kadar kare beklenir


class Win32Windows:
    """WindowAnchor'ın kullandığı pencere sorguları (testlerde sahtesiyle değiştirilir)."""
    SKIP_CLASSES = ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd")

    def __init__(self) -> None:
        self.u = ctypes.windll.user32

    def window_at(self, x: int, y: int) -> Optional[int]:
        hwnd = self.u.WindowFromPoint(wt.POINT(int(x), int(y)))
        root = self.u.GetAncestor(hwnd, 2) if hwnd else 0          # GA_ROOT: üst düzey pencere
        if not root or root in (self.u.GetShellWindow(), self.u.GetDesktopWindow()):
            return None
        name = ctypes.create_unicode_buffer(64)
        self.u.GetClassNameW(root, name, 64)
        return None if name.value in self.SKIP_CLASSES else int(root)

    def pid(self, hwnd: int) -> int:
        out = wt.DWORD()
        self.u.GetWindowThreadProcessId(hwnd, ctypes.byref(out))
        return int(out.value)

    def alive(self, hwnd: int) -> bool:
        return bool(self.u.IsWindow(hwnd))

    def minimized(self, hwnd: int) -> bool:
        return bool(self.u.IsIconic(hwnd))

    def rect(self, hwnd: int) -> Tuple[int, int, int, int]:
        r = wt.RECT()
        self.u.GetWindowRect(hwnd, ctypes.byref(r))
        return r.left, r.top, r.right, r.bottom

    def title(self, hwnd: int) -> str:
        buf = ctypes.create_unicode_buffer(256)
        self.u.GetWindowTextW(hwnd, buf, 256)
        return buf.value

    def top_level(self) -> List[int]:
        """Görünen, başlıklı, araç penceresi ya da gizlenmiş (cloaked) olmayan üst düzey pencereler, öndekinden başlayarak."""
        out: List[int] = []
        dwm = ctypes.windll.dwmapi
        proc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

        def each(hwnd, _):
            cloaked = wt.DWORD()
            dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)          # DWMWA_CLOAKED
            if (self.u.IsWindowVisible(hwnd) and not cloaked.value and self.u.GetWindowTextLengthW(hwnd)
                    and not self.u.GetWindowLongW(hwnd, -20) & 0x80):                 # WS_EX_TOOLWINDOW
                out.append(int(hwnd))
            return True
        self.u.EnumWindows(proc(each), 0)
        return out


def list_windows(api: Optional[object] = None, own_pid: Optional[int] = None) -> List[Dict[str, object]]:
    """Okunabilecek pencereler (Capri'ninkiler, küçük ve küçültülmüş olanlar hariç): {hwnd, title, width, height}."""
    import os
    api = api or Win32Windows()
    own = own_pid if own_pid is not None else os.getpid()
    out = []
    for hwnd in api.top_level():
        if api.pid(hwnd) == own or api.minimized(hwnd):
            continue
        left, top, right, bottom = api.rect(hwnd)
        if right - left >= 320 and bottom - top >= 200:
            out.append({"hwnd": hwnd, "title": api.title(hwnd), "width": right - left, "height": bottom - top})
    return out


class WindowAnchor:
    """Sabitlenen alanın altındaki oyun penceresi. Pencere taşınınca alan da aynı miktarda kayar; küçültülmüşken
    izleme bekler; pencere kapanınca alan son yerinde kalır. Capri'nin kendi pencereleri ve masaüstü sayılmaz."""

    def __init__(self, rect: Tuple[int, int, int, int], api: Optional[object] = None, own_pid: Optional[int] = None,
                 hwnd: Optional[int] = None):
        import os
        self.api = api or Win32Windows()
        left, top, width, height = rect
        self.size = (width, height)
        self.hwnd: Optional[int] = None
        hwnd = hwnd or self.api.window_at(left + width // 2, top + height // 2)
        if hwnd and self.api.pid(hwnd) != (own_pid if own_pid is not None else os.getpid()):
            wl, wt_, _r, _b = self.api.rect(hwnd)
            self.hwnd, self.offset = hwnd, (left - wl, top - wt_)

    def current(self, rect: Tuple[int, int, int, int]) -> Tuple[str, Tuple[int, int, int, int]]:
        """("ok" | "minimized" | "gone" | "free", alanın şimdiki yeri)."""
        if self.hwnd is None:
            return "free", rect
        if not self.api.alive(self.hwnd):
            self.hwnd = None
            return "gone", rect
        if self.api.minimized(self.hwnd):
            return "minimized", rect
        wl, wt_, _r, _b = self.api.rect(self.hwnd)
        return "ok", (wl + self.offset[0], wt_ + self.offset[1], *self.size)


class RegionWatcher:
    """
    Ekranın bir bölgesini düzenli aralıkla yakalar; görüntü değişip sabitlenince
    OCR yapar ve metin değiştiyse `on_text(text, ocr_ms)` çağırır.
    """

    def __init__(self, rect: Tuple[int, int, int, int], source_lang: str,
                 on_text: Callable[[str, float], None], on_state: Callable[[str], None] = lambda s: None,
                 interval: float = 0.35, follow_window: bool = True, anchor: Optional[WindowAnchor] = None,
                 hwnd: Optional[int] = None):
        self.rect = rect
        self.hwnd = hwnd                  # verilirse alan bu pencerenin kendi görüntüsünden kırpılır
        self.source_lang = source_lang
        self.on_text = on_text
        self.on_state = on_state
        self.interval = max(0.15, interval)
        self.paused = False
        self.anchor = anchor or (WindowAnchor(rect, hwnd=hwnd) if follow_window or hwnd else None)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="ocr-watch")

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    @property
    def running(self) -> bool:
        return self._thread.is_alive() and not self._stop.is_set()

    def _grab(self, left: int, top: int, width: int, height: int) -> Shot:
        shot = capture_window(self.hwnd, (left, top, width, height)) if self.hwnd else None
        return shot or capture(left, top, width, height)

    def _loop(self) -> None:
        last_sig: Optional[bytes] = None
        pending_sig: Optional[bytes] = None
        last_text = ""
        unstable = 0
        left, top, width, height = self.rect
        while not self._stop.is_set():
            if self.paused:
                time.sleep(0.2)
                continue
            try:
                if self.anchor is not None:          # oyun penceresi taşındıysa alan da onunla kayar
                    state, moved = self.anchor.current(self.rect)
                    if state == "minimized":
                        self._stop.wait(0.5)
                        continue
                    if moved != self.rect:
                        self.rect = moved
                        left, top, width, height = moved
                        last_sig, pending_sig, unstable = None, None, 0
                        self.on_state("moved:%d,%d,%d,%d" % moved)
                shot = self._grab(left, top, width, height)
                sig = shot.signature()
                changed = signature_diff(sig, last_sig) > CHANGE_THRESHOLD
                if changed:
                    # Metin yazılırken (daktilo efekti) ekran sabitlenene kadar bekle; hareketli
                    # arka planda (video, animasyon) sabitlenmezse birkaç kare sonra yine de oku.
                    stable = pending_sig is not None and signature_diff(sig, pending_sig) <= CHANGE_THRESHOLD
                    unstable = unstable + 1 if pending_sig is not None else 0
                    if stable or unstable >= MAX_UNSTABLE_FRAMES:
                        result = OCR.recognize(shot, self.source_lang)
                        text = result.text.strip()
                        last_sig, pending_sig, unstable = sig, None, 0
                        if text and text != last_text:
                            last_text = text
                            self.on_text(text, result.ms)
                        elif not text:
                            self.on_state("empty")
                    else:
                        pending_sig = sig
            except Exception as exc:
                self.on_state(f"error:{exc}")
                time.sleep(1.0)
            self._stop.wait(self.interval)


# ═══════════════════════════════════════════════════════════════════════════════
# Sistem geneli kısayollar
# ═══════════════════════════════════════════════════════════════════════════════

MODIFIERS = {"alt": 0x1, "ctrl": 0x2, "control": 0x2, "shift": 0x4, "win": 0x8}
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_APP_RELOAD = 0x8001
_user32 = ctypes.windll.user32 if hasattr(ctypes, "windll") else None


def parse_hotkey(text: str) -> Optional[Tuple[int, int]]:
    """'Ctrl+Shift+T' → (modifiers, virtual-key)."""
    if not text:
        return None
    mods, vk = 0, None
    for part in [p.strip().lower() for p in text.split("+") if p.strip()]:
        if part in MODIFIERS:
            mods |= MODIFIERS[part]
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        elif part.startswith("f") and part[1:].isdigit() and 1 <= int(part[1:]) <= 24:
            vk = 0x6F + int(part[1:])
        elif part in ("space", "boşluk"):
            vk = 0x20
        elif part in ("`", "tilde"):
            vk = 0xC0
    if vk is None or not mods and not (0x70 <= vk <= 0x87):
        return None
    return mods, vk


class HotkeyManager:
    """RegisterHotKey tabanlı kısayollar; kendi mesaj döngüsü iş parçacığında çalışır."""

    def __init__(self, on_error: Callable[[str, str], None] = lambda name, key: None):
        self._bindings: Dict[str, Tuple[str, Callable[[], None]]] = {}
        self._on_error = on_error
        self._thread_id = 0
        self._ready = threading.Event()
        self._lock = threading.Lock()
        self.registered: Dict[str, bool] = {}

    def set(self, bindings: Dict[str, Tuple[str, Callable[[], None]]]) -> None:
        with self._lock:
            self._bindings = dict(bindings)
        if not self._thread_id:
            threading.Thread(target=self._loop, daemon=True, name="hotkeys").start()
            self._ready.wait(2)
        else:
            _user32.PostThreadMessageW(self._thread_id, WM_APP_RELOAD, 0, 0)

    def _register_all(self, ids: Dict[int, Callable[[], None]]) -> None:
        for hk_id in list(ids):
            _user32.UnregisterHotKey(None, hk_id)
        ids.clear()
        self.registered = {}
        with self._lock:
            bindings = dict(self._bindings)
        for index, (name, (combo, callback)) in enumerate(bindings.items(), start=1):
            parsed = parse_hotkey(combo)
            ok = bool(parsed) and bool(_user32.RegisterHotKey(None, index, parsed[0] | MOD_NOREPEAT, parsed[1]))
            self.registered[name] = ok
            if ok:
                ids[index] = callback
            elif combo:
                self._on_error(name, combo)

    def _loop(self) -> None:
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        ids: Dict[int, Callable[[], None]] = {}
        msg = wt.MSG()
        _user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # mesaj kuyruğunu oluştur
        self._register_all(ids)
        self._ready.set()
        while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY and msg.wParam in ids:
                threading.Thread(target=ids[msg.wParam], daemon=True).start()
            elif msg.message == WM_APP_RELOAD:
                self._register_all(ids)


# ═══════════════════════════════════════════════════════════════════════════════
# Pencere yardımcıları
# ═══════════════════════════════════════════════════════════════════════════════

WDA_EXCLUDEFROMCAPTURE = 0x11
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2


def find_window(title: str) -> int:
    return int(_user32.FindWindowW(None, title) or 0) if _user32 else 0


def set_window_icon(title: str, ico_path) -> bool:
    """Pencerenin başlık/görev çubuğu simgesini .ico dosyasından ayarlar (kaynak koddan çalışırken python simgesi yerine)."""
    hwnd = find_window(title)
    if not hwnd or not Path(ico_path).exists():
        return False
    load = _user32.LoadImageW
    load.restype = wt.HANDLE
    load.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int, ctypes.c_int, wt.UINT]
    send = _user32.SendMessageW
    send.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    for which, size in ((1, 256), (0, 32)):  # ICON_BIG, ICON_SMALL
        icon = load(None, str(ico_path), 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
        if icon:
            send(wt.HWND(hwnd), 0x0080, which, icon)  # WM_SETICON
    return True


def own_window(title: str = "Capri") -> int:
    """Bu sürece ait ana pencere (aynı adlı başka Capri penceresi karışmaz)."""
    import os
    found: List[int] = []

    def callback(hwnd, _):
        pid = wt.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            text = ctypes.create_unicode_buffer(64)
            _user32.GetWindowTextW(hwnd, text, 64)
            if text.value == title and _user32.IsWindowVisible(hwnd):
                found.append(hwnd)
        return True

    _user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(callback), 0)
    return found[0] if found else 0


def play_sound(path) -> bool:
    """Capri'nin kendi bildirim sesini arka planda çalar; dosya yoksa sessiz kalır (Windows'un varsayılan sesine düşmez)."""
    if not Path(path).is_file():
        return False
    try:
        import winsound
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return True
    except (ImportError, RuntimeError):
        return False


def attention(title: str = "Capri") -> bool:
    """Capri arka plandaysa görev çubuğu düğmesini yanıp söndürür."""
    hwnd = own_window(title)
    if not hwnd or _user32.GetForegroundWindow() == hwnd:
        return False

    class FLASHWINFO(ctypes.Structure):
        _fields_ = [("cbSize", wt.UINT), ("hwnd", wt.HWND), ("dwFlags", wt.DWORD), ("uCount", wt.UINT), ("dwTimeout", wt.DWORD)]

    info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 0x3 | 0xC, 0, 0)   # FLASHW_ALL | FLASHW_TIMERNOFG
    _user32.FlashWindowEx(ctypes.byref(info))
    return True


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
                ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128),
                ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD), ("szInfo", wt.WCHAR * 256),
                ("uVersion", wt.UINT), ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wt.HICON)]


def balloon(title: str, text: str, icon_file=None, seconds: float = 10.0, window_title: str = "Capri") -> bool:
    """
    Capri arka plandaysa Windows bildirimi gösterir (bildirim alanı balonu; Windows 10/11'de normal bildirim olarak
    görünür, uygulama kaydı gerekmez). Simge birkaç saniye sonra kaldırılır. Capri öndeyse hiçbir şey yapmaz.
    """
    hwnd = own_window(window_title)
    if not hwnd or _user32.GetForegroundWindow() == hwnd:
        return False
    shell32 = ctypes.windll.shell32
    icon = 0
    if icon_file and Path(icon_file).is_file():
        _user32.LoadImageW.restype = wt.HANDLE
        icon = _user32.LoadImageW(None, str(icon_file), 1, 0, 0, 0x10 | 0x40)   # IMAGE_ICON, LOADFROMFILE|DEFAULTSIZE
    data = NOTIFYICONDATAW()
    data.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
    data.hWnd = hwnd
    data.uID = 0xCA91
    data.uFlags = 0x2 | 0x4 | 0x10                 # NIF_ICON | NIF_TIP | NIF_INFO
    data.hIcon = icon
    data.szTip = "Capri"
    data.szInfoTitle = title[:63]
    data.szInfo = text[:255]
    data.dwInfoFlags = (0x4 | 0x20) if icon else 0x1  # NIIF_USER | NIIF_LARGE_ICON, simge yoksa NIIF_INFO
    data.hBalloonIcon = icon
    if not shell32.Shell_NotifyIconW(0, ctypes.byref(data)):          # NIM_ADD
        return False

    def remove():
        time.sleep(seconds)
        shell32.Shell_NotifyIconW(2, ctypes.byref(data))              # NIM_DELETE
        if icon:
            _user32.DestroyIcon(icon)

    threading.Thread(target=remove, daemon=True).start()
    return True


def prepare_overlay_window(title: str, exclude_from_capture: bool = True, rounded: bool = True) -> bool:
    """Kendi OCR pencerelerimiz ekran yakalamada görünmez → kendi yazımızı okumayız."""
    hwnd = find_window(title)
    if not hwnd:
        return False
    if exclude_from_capture:
        _user32.SetWindowDisplayAffinity(wt.HWND(hwnd), WDA_EXCLUDEFROMCAPTURE)
    if rounded:
        pref = ctypes.c_int(DWMWCP_ROUND)
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(wt.HWND(hwnd), DWMWA_WINDOW_CORNER_PREFERENCE,
                                                       ctypes.byref(pref), ctypes.sizeof(pref))
        except Exception:
            pass
    return True


def cursor_pos() -> Tuple[int, int]:
    pt = wt.POINT()
    _user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y
