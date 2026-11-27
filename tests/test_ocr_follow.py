"""Canlı ekran çevirisi: sabit alan, altındaki oyun penceresi taşınınca onunla birlikte kayar."""
import threading
import time

import ocr


class FakeWindows:
    def __init__(self):
        self.windows = {7: {"rect": [100, 100, 900, 700], "pid": 999, "min": False, "alive": True}}

    def window_at(self, x, y):
        for hwnd, w in self.windows.items():
            l, t, r, b = w["rect"]
            if l <= x < r and t <= y < b:
                return hwnd
        return None

    def pid(self, hwnd):
        return self.windows[hwnd]["pid"]

    def alive(self, hwnd):
        return self.windows.get(hwnd, {}).get("alive", False)

    def minimized(self, hwnd):
        return self.windows[hwnd]["min"]

    def rect(self, hwnd):
        return tuple(self.windows[hwnd]["rect"])

    def move(self, hwnd, dx, dy):
        r = self.windows[hwnd]["rect"]
        self.windows[hwnd]["rect"] = [r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy]


def test_anchor_follows_window_and_handles_minimize_and_close():
    api = FakeWindows()
    rect = (300, 500, 400, 120)
    anchor = ocr.WindowAnchor(rect, api=api, own_pid=1)
    assert anchor.current(rect) == ("ok", rect)
    api.move(7, 250, -40)
    assert anchor.current(rect) == ("ok", (550, 460, 400, 120))
    api.windows[7]["min"] = True
    assert anchor.current(rect)[0] == "minimized"
    api.windows[7]["alive"] = False
    assert anchor.current(rect) == ("gone", rect)
    assert anchor.current(rect) == ("free", rect)          # kapanan pencere bırakılır


def test_anchor_ignores_own_windows_and_empty_desktop():
    api = FakeWindows()
    assert ocr.WindowAnchor((300, 500, 400, 120), api=api, own_pid=999).current((300, 500, 400, 120))[0] == "free"
    assert ocr.WindowAnchor((2000, 2000, 50, 50), api=api, own_pid=1).current((2000, 2000, 50, 50))[0] == "free"


def test_watcher_moves_capture_area_and_reports(monkeypatch):
    api = FakeWindows()
    rect = (300, 500, 400, 120)
    anchor = ocr.WindowAnchor(rect, api=api, own_pid=1)
    captured, states = [], []
    moved_once = threading.Event()

    class Shot:
        def signature(self):
            return b"\x00" * 16

    def fake_capture(left, top, width, height):
        captured.append((left, top, width, height))
        if len(captured) == 2:
            api.move(7, 30, 10)
        return Shot()

    monkeypatch.setattr(ocr, "capture", fake_capture)
    watcher = ocr.RegionWatcher(rect, "en", lambda t, ms: None,
                                lambda s: (states.append(s), s.startswith("moved") and moved_once.set()),
                                interval=0.15, anchor=anchor)
    watcher.start()
    assert moved_once.wait(3)
    time.sleep(0.3)
    watcher.stop()
    assert captured[0] == rect and (330, 510, 400, 120) in captured
    assert "moved:330,510,400,120" in states


def test_real_win32_bindings_answer_queries():
    api = ocr.Win32Windows()                                # yalnızca okuma: pencere taşımaz, odak almaz
    hwnd = api.window_at(5, 5)
    if hwnd:
        l, t, r, b = api.rect(hwnd)
        assert r >= l and b >= t and api.alive(hwnd) and api.pid(hwnd) > 0
