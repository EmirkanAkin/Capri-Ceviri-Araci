"""Font önizlemesi: oyunun fontuyla örnek satır; yalnızca açık oyunun klasöründeki fontlar; yedek fontlu ikinci satır."""
import base64
import shutil
from pathlib import Path

import pytest

import app_modern
import font_preview as fp
from test_app import make_bridge, make_rpgmaker_game

WIN = Path(r"C:\Windows\Fonts")
pytestmark = pytest.mark.skipif(not (WIN / "arial.ttf").is_file(), reason="Windows fontları yok")


def _png(data_url):
    assert data_url.startswith("data:image/png;base64,")
    return base64.b64decode(data_url.split(",", 1)[1])


def test_render_with_and_without_fallback():
    plain = fp.render(WIN / "marlett.ttf", fp.sample_text("tr"))
    mixed = fp.render(WIN / "marlett.ttf", fp.sample_text("tr"), WIN / "arial.ttf")
    assert _png(plain)[:4] == b"\x89PNG" and _png(mixed) != _png(plain), "yedekli satır eksik harfleri çizer"
    assert fp.render(Path("yok.ttf"), "x") is None
    assert "ğ" in fp.sample_text("tr") and fp.sample_text("xx")


def test_bridge_preview_only_for_fonts_inside_the_game(tmp_path, monkeypatch):
    game = make_rpgmaker_game(tmp_path / "game")
    bridge = make_bridge(tmp_path, monkeypatch)
    bridge._select_game(str(game))
    inside = game / "fonts" / "game.ttf"
    inside.parent.mkdir(exist_ok=True)
    shutil.copy(WIN / "marlett.ttf", inside)
    out = bridge.font_preview(str(inside))
    assert out["name"] == "game.ttf" and out["image"].startswith("data:image/png")
    assert bridge.font_preview(str(inside)) is out, "aynı font ikinci kez çizilmez"
    assert bridge.font_preview(str(WIN / "arial.ttf")) is None, "oyun klasörü dışı reddedilir"
    assert bridge.font_preview(str(game / "data" / "System.json")) is None
    monkeypatch.setattr(app_modern, "DATA_DIR", tmp_path / "pc")
    (tmp_path / "pc" / "fonts").mkdir(parents=True)
    shutil.copy(WIN / "arial.ttf", tmp_path / "pc" / "fonts" / "NotoSans-Regular.ttf")
    bridge._font_prev = None
    assert bridge.font_preview(str(inside))["fallback"].startswith("data:image/png")
