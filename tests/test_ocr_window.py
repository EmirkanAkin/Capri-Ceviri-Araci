"""Ekran çevirisi: oyun penceresini listeden seçip yalnız onu okuma ve altyazı alanını otomatik bulma."""
import pytest
from PIL import Image, ImageDraw, ImageFont

import ocr
from ocr import OcrLine, find_subtitle_area
from test_app import make_bridge
from test_ocr import FakeWindow, ocr_ok, payloads


def contains(rect, box):
    x, y, w, h = rect
    bx, by, bw, bh = box
    return x <= bx and y <= by and x + w >= bx + bw and y + h >= by + bh


def test_left_aligned_dialogue_box_wins_over_menu_and_hud():
    lines = [OcrLine("Quest: Find the old lighthouse", 900, 40, 340, 26),          # üstte görev yazısı
             OcrLine("Mira", 160, 520, 60, 28),                                    # konuşmacı adı
             OcrLine("I never thought we'd make it this far.", 160, 560, 620, 30),
             OcrLine("Let's rest here for the night.", 160, 600, 470, 30),
             OcrLine("Back History Skip Auto Save Load", 420, 690, 440, 18)]       # hızlı menü
    rect = find_subtitle_area(lines, 1280, 720)
    assert rect and contains(rect, (160, 560, 620, 70))
    assert rect[1] > 400 and rect[1] + rect[3] < 690, "menü ve görev yazısı alana girmez"
    assert rect[0] + rect[2] >= 160 + 0.6 * 1280 - 1, "sonraki uzun satırlar için sağa pay"


def test_centered_subtitle_grows_both_ways_and_leaves_room_for_another_line():
    rect = find_subtitle_area([OcrLine("Get down, they're coming!", 520, 640, 240, 32)], 1280, 720)
    x, y, w, h = rect
    assert abs((x + w / 2) - 640) < 4 and w >= 0.7 * 1280
    assert y < 640 - 32 and h >= 4 * 32


def test_nothing_readable_in_lower_half():
    assert find_subtitle_area([OcrLine("Chapter One: The Storm", 400, 80, 480, 40)], 1280, 720) is None
    assert find_subtitle_area([OcrLine("HP 120", 20, 680, 80, 20)], 1280, 720) is None
    assert find_subtitle_area([], 1280, 720) is None


@pytest.mark.skipif(not ocr_ok, reason="Windows OCR yok")
def test_real_ocr_finds_dialogue_in_window_shot():
    img = Image.new("RGB", (1280, 720), (40, 70, 110))
    draw = ImageDraw.Draw(img)
    draw.rectangle((120, 520, 1160, 690), fill=(14, 14, 20))
    big, small = ImageFont.truetype("segoeui.ttf", 30), ImageFont.truetype("segoeui.ttf", 20)
    draw.text((900, 30), "Gold 1250", fill=(250, 220, 90), font=small)
    draw.text((150, 540), "The storm is getting worse by the hour.", fill=(240, 240, 240), font=big)
    draw.text((150, 585), "We should find shelter before dark.", fill=(240, 240, 240), font=big)
    r, g, b = img.split()
    shot = ocr.Shot(Image.merge("RGBA", (b, g, r, Image.new("L", img.size, 255))).tobytes(), 1280, 720)
    rect = find_subtitle_area(ocr.OCR.recognize(shot, "en").lines, 1280, 720)
    assert rect and contains(rect, (150, 545, 560, 80)) and rect[1] > 450


class FakeApi:
    def __init__(self):
        self.w = {1: ("Game", 50, False, (0, 0, 1280, 720)), 2: ("Capri", 99, False, (0, 0, 1200, 800)),
                  3: ("Tray", 50, False, (0, 0, 200, 40)), 4: ("Other", 51, True, (0, 0, 1280, 720))}

    def top_level(self):
        return list(self.w)

    def pid(self, h):
        return self.w[h][1]

    def minimized(self, h):
        return self.w[h][2]

    def rect(self, h):
        return self.w[h][3]

    def title(self, h):
        return self.w[h][0]


def test_window_list_skips_own_small_and_minimized_windows():
    assert ocr.list_windows(FakeApi(), own_pid=99) == [{"hwnd": 1, "title": "Game", "width": 1280, "height": 720}]
    real = ocr.list_windows()                 # gerçek Win32 çağrıları hatasız döner
    assert all(set(w) == {"hwnd", "title", "width", "height"} for w in real)
    assert ocr.capture_window(0) is None


def test_window_pixels_cuts_only_the_watched_area():
    import numpy as np
    px = np.zeros((300, 400, 4), np.uint8)
    px[200:260, 50:250, :3] = 200                             # izlenen alan (ekranda 150,250'de)
    part = ocr.window_pixels(px.tobytes(), 400, 300, 100, 50, (150, 250, 200, 60))
    assert (part.left, part.top, part.width, part.height) == (150, 250, 200, 60)
    assert set(part.bgra[3::4]) == {255} and set(part.bgra[0::4]) == {200}
    edge = ocr.window_pixels(px.tobytes(), 400, 300, 100, 50, (450, 320, 200, 60))   # pencere kenarından taşan alan
    assert (edge.left, edge.top, edge.width, edge.height) == (450, 320, 50, 30)
    assert ocr.window_pixels(bytes(400 * 300 * 4), 400, 300, 0, 0) is None           # boş çizim: ekrana düşülür


def test_watcher_reads_only_the_chosen_window(monkeypatch):
    seen = []
    monkeypatch.setattr(ocr, "capture_window", lambda hwnd, area: seen.append((hwnd, area)) or "pencere")
    monkeypatch.setattr(ocr, "capture", lambda *a: "ekran")
    w = ocr.RegionWatcher((150, 250, 200, 60), "en", lambda t, ms: None, follow_window=False,
                          anchor=type("A", (), {"current": lambda s, r: ("ok", r)})(), hwnd=7)
    assert w._grab(150, 250, 200, 60) == "pencere" and seen == [(7, (150, 250, 200, 60))]
    w.hwnd = None
    assert w._grab(150, 250, 200, 60) == "ekran"


@pytest.mark.skipif(not ocr_ok, reason="Windows OCR yok")
def test_bridge_finds_area_and_pins_it_to_the_window(tmp_path, monkeypatch):
    bridge = make_bridge(tmp_path, monkeypatch, model="gemini")
    windows = {k: FakeWindow() for k in ("select", "popup", "pin")}
    bridge.set_ocr_windows(windows, (1920, 1080), 1.0)
    assert bridge.ocr_area_preview(0)["ok"] is False                      # pencere seçilmedi
    img = Image.new("RGB", (1280, 720), (20, 20, 26))
    ImageDraw.Draw(img).text((200, 600), "Where did everyone go?", fill=(240, 240, 240),
                             font=ImageFont.truetype("segoeui.ttf", 32))
    r, g, b = img.split()
    shot = ocr.Shot(Image.merge("RGBA", (b, g, r, Image.new("L", img.size, 255))).tobytes(), 1280, 720, 300, 100)
    monkeypatch.setattr(ocr, "capture_window", lambda hwnd, area=None: shot if hwnd == 42 else None)
    made = {}

    class Watcher:
        def __init__(self, rect, *a, hwnd=None, **k):
            made.update(rect=rect, hwnd=hwnd)
            self.running, self.paused = True, False

        def start(self):
            pass

        def stop(self):
            pass

    monkeypatch.setattr(ocr, "RegionWatcher", Watcher)
    monkeypatch.setattr(bridge, "_ocr_target", lambda rect: bridge._ocr_hwnd)
    monkeypatch.setattr(ocr.Win32Windows, "title", lambda self, h: {42: "Demo Quest", 43: "Other Demo"}.get(h, ""))
    monkeypatch.setattr(ocr.Win32Windows, "alive", lambda self, h: h == 42)
    monkeypatch.setattr(ocr.Win32Windows, "minimized", lambda self, h: False)
    monkeypatch.setattr(ocr.Win32Windows, "rect", lambda self, h: (500, 50, 500 + 640, 50 + 360))
    assert bridge.ocr_area_preview(41)["ok"] is False                     # okunamayan pencere
    out = bridge.ocr_area_preview(42)
    assert out["ok"] and out["origin"] == "found" and "everyone" in out["text"], out["text"]
    assert out["image"].startswith("data:image/jpeg") and not made, "önizleme izlemeyi başlatmaz"
    x, y, w, h = out["area"]
    assert x <= 200 / 1280 and y <= 600 / 720 and x + w >= 500 / 1280 and y + h >= 640 / 720 and y > 0.42, out["area"]
    assert bridge.ocr_area_text([0, 0, 0.4, 0.3]) == "" and bridge.ocr_area_text(["x"]) == ""
    assert bridge.ocr_area_watch([0.1, 0.75, 0.5, 0.25]) is True
    assert made == {"rect": (564, 320, 320, 90), "hwnd": 42}, "pencere taşınıp küçüldüyse alan onunla ölçeklenir"
    assert windows["pin"].visible and payloads(windows["pin"], "OCRPIN.update")[0]["state"] == "live"
    assert bridge.ocr_area_watch([0.1, 0.75, 0.5, 0.25]) is False, "önizleme kapandıktan sonra izleme başlamaz"

    again = bridge.ocr_area_preview(42)                                   # aynı pencerede ayarlanan alan hatırlanır
    assert again["origin"] == "saved" and again["area"] == [0.1, 0.75, 0.5, 0.25]
    assert bridge.ocr_area_preview(42, True)["origin"] == "found", "'Yeniden bul' kayıtlı alana bakmaz"
    assert bridge.ocr_area_watch(None) is False and bridge._ocr_preview is None, "vazgeçilince görüntü bırakılır"
    blank = ocr.Shot(bytes(1280 * 720 * 4), 1280, 720)
    monkeypatch.setattr(ocr, "capture_window", lambda hwnd, area=None: blank)
    other = bridge.ocr_area_preview(43)                                   # başka oyun: eski alan geçerli değil
    assert other["ok"] and other["origin"] == "none" and tuple(other["area"]) == ocr.DEFAULT_AREA


def test_area_is_kept_inside_the_window():
    assert ocr.clean_area([0.9, -0.2, 0.5, 0.001]) == (0.5, 0.0, 0.5, ocr.MIN_AREA)
    for bad in (None, [], [1, 2, 3], "abcd", [0, 0, 0, 1], [float("nan"), 0, 1, 1], [0, 0, float("inf"), 1]):
        assert ocr.clean_area(bad) is None
    assert ocr.area_pixels((0.25, 0.5, 0.5, 0.25), 1920, 1080) == (480, 540, 960, 270)


def test_remembered_window_is_found_again_by_title():
    from app_modern import match_window
    wins = [{"hwnd": 10, "title": "Notes"}, {"hwnd": 11, "title": "Demo Quest v1.2 - FPS 60"},
            {"hwnd": 12, "title": "Demo Quest v1.3"}]
    assert match_window(wins, "Demo Quest v1.3") == 12, "birebir aynı başlık önce"
    assert match_window(wins, "Demo Quest v1.2 - FPS 144") == 11, "yalnızca sayıları farklı tek pencere"
    assert match_window(wins + [{"hwnd": 13, "title": "Demo Quest v1.2 - FPS 30"}], "Demo Quest v1.2 - FPS 144") is None
    assert match_window(wins, "") is None and match_window([{"hwnd": 1, "title": "123"}], "456") is None


def test_bridge_reselects_the_game_window_after_it_reopens(tmp_path, monkeypatch):
    import app_modern
    bridge = make_bridge(tmp_path, monkeypatch, model="gemini")
    alive = {7}
    windows = [{"hwnd": 7, "title": "Demo Quest", "width": 1280, "height": 720}]
    monkeypatch.setattr(ocr, "list_windows", lambda *a, **k: list(windows))
    monkeypatch.setattr(ocr.Win32Windows, "__init__", lambda self: None)
    monkeypatch.setattr(ocr.Win32Windows, "title", lambda self, h: {w["hwnd"]: w["title"] for w in windows}.get(h, ""))
    monkeypatch.setattr(ocr.Win32Windows, "alive", lambda self, h: h in alive)
    monkeypatch.setattr(ocr.Win32Windows, "rect", lambda self, h: (0, 0, 1280, 720))
    bridge.ocr_set_window(7)
    assert app_modern.load_settings()["ocr_window_title"] == "Demo Quest", "ayarlara yazılır"
    windows[:] = [{"hwnd": 9, "title": "Demo Quest", "width": 1280, "height": 720}]    # oyun kapanıp açıldı
    alive.clear()
    alive.add(9)
    assert bridge.ocr_windows()["selected"] == 9
    bridge._ocr_hwnd = 7                                         # sayfa açılmadan izleme başlarsa da bulunur
    assert bridge._ocr_target((100, 600, 400, 80)) == 9
    bridge.ocr_set_window(0)
    assert bridge.ocr_windows()["selected"] == 0 and bridge._settings["ocr_window_title"] == "", "seçim kaldırılabilir"
