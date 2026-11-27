"""RPG Maker MV / MZ: fontta olmayan harfler için yedek font. Oyunun kendi fontu aynen kalır, yalnızca eksik harfler
yedekten gelir; yedekten geri dönünce her şey eski hâline döner."""
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

import rpgm_fonts
from test_app import fake_ollama  # noqa: F401
from backup_system import create_game_backup, list_game_backups, restore_game_backup

WIN_FONTS = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
HAS = WIN_FONTS / "arial.ttf"            # Türkçe harfleri olan font
LACKS = WIN_FONTS / "marlett.ttf"        # simge fontu: Türkçe harf yok
pytestmark = pytest.mark.skipif(not (HAS.is_file() and LACKS.is_file()), reason="Windows fontları yok")


def _mv(tmp_path: Path, font: Path) -> SimpleNamespace:
    www = tmp_path / "game" / "www"
    (www / "data").mkdir(parents=True)
    (www / "fonts").mkdir()
    shutil.copy(font, www / "fonts" / "gamefont.ttf")
    (www / "fonts" / "gamefont.css").write_text('@font-face {\n    font-family: GameFont;\n    src: url("gamefont.ttf");\n}\n',
                                                encoding="utf-8")
    return SimpleNamespace(engine_type="mv", data_dir=www / "data", root=tmp_path / "game")


def _fake_download(target: Path) -> None:
    shutil.copy(HAS, target)


def test_mv_font_with_turkish_letters_needs_nothing(tmp_path):
    info = _mv(tmp_path, HAS)
    st = rpgm_fonts.status(info)
    assert st["missing"] == [] and not rpgm_fonts.needs_fix(info)


def test_mv_missing_letters_get_unicode_range_fallback(tmp_path):
    info = _mv(tmp_path, LACKS)
    assert set("ğşıİ") <= set(rpgm_fonts.status(info)["missing"]) and rpgm_fonts.needs_fix(info)
    assert rpgm_fonts.apply_fix(info, log=lambda m: None, download=_fake_download)
    css = (info.data_dir.parent / "fonts" / "gamefont.css").read_text(encoding="utf-8")
    assert 'src: url("gamefont.ttf")' in css                       # oyunun fontu yerinde
    assert "font-family: GameFont;" in css and rpgm_fonts.FALLBACK_FILE in css
    assert "U+011F" in css and "U+0131" in css and "U+0041" not in css   # yalnızca Türkçe harfler
    assert rpgm_fonts.status(info)["fixed"] and not rpgm_fonts.needs_fix(info)
    assert not rpgm_fonts.apply_fix(info, log=lambda m: None, download=_fake_download)   # ikinci kez eklenmez
    assert css.count(rpgm_fonts.MARK) == 1


def test_mv_fix_is_undone_by_backup_restore(tmp_path):
    info = _mv(tmp_path, LACKS)
    files, created = rpgm_fonts.backup_paths(info)
    original = files[0].read_text(encoding="utf-8")
    create_game_backup(info.root, "rpgmaker", files, log=lambda m: None, created=created)
    rpgm_fonts.apply_fix(info, log=lambda m: None, download=_fake_download)
    assert created[0].is_file()
    restore_game_backup(list_game_backups(info.root)[0], info.root, log=lambda m: None)
    assert files[0].read_text(encoding="utf-8") == original and not created[0].exists()


def test_download_is_verified(tmp_path, monkeypatch):
    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"not a font"

    monkeypatch.setattr(rpgm_fonts.urllib.request, "urlopen", lambda *a, **k: Resp())
    with pytest.raises(RuntimeError, match="doğrulanamadı"):
        rpgm_fonts._download_noto(tmp_path / "x.ttf")
    assert not (tmp_path / "x.ttf").exists()


def test_mz_empty_fallback_list_is_filled(tmp_path):
    data = tmp_path / "game" / "data"
    data.mkdir(parents=True)
    (tmp_path / "game" / "fonts").mkdir()
    shutil.copy(LACKS, tmp_path / "game" / "fonts" / "main.ttf")
    (data / "System.json").write_text(json.dumps({"gameTitle": "X", "advanced": {"mainFontFilename": "main.ttf",
                                                                                "fallbackFonts": ""}}), encoding="utf-8")
    info = SimpleNamespace(engine_type="mz", data_dir=data, root=tmp_path / "game")
    assert rpgm_fonts.needs_fix(info)
    assert rpgm_fonts.apply_fix(info, log=lambda m: None)
    saved = json.loads((data / "System.json").read_text(encoding="utf-8"))
    assert saved["advanced"]["fallbackFonts"] == rpgm_fonts.MZ_FALLBACK and saved["gameTitle"] == "X"
    assert not rpgm_fonts.needs_fix(info)


def test_mz_default_fallback_list_is_left_alone(tmp_path):
    data = tmp_path / "game" / "data"
    data.mkdir(parents=True)
    (data / "System.json").write_text(json.dumps({"advanced": {"mainFontFilename": "x.woff",
                                                              "fallbackFonts": "Verdana, sans-serif"}}), encoding="utf-8")
    info = SimpleNamespace(engine_type="mz", data_dir=data, root=tmp_path / "game")
    assert not rpgm_fonts.needs_fix(info) and not rpgm_fonts.apply_fix(info, log=lambda m: None)


def test_target_chars_cover_language():
    assert set(rpgm_fonts.target_chars("tr")) == set("çğıİöşüÇĞÖŞÜ")
    assert "\u0307" not in rpgm_fonts.target_chars("tr")
    assert "ß" in rpgm_fonts.target_chars("de")


def test_end_to_end_translation_adds_fallback_and_restore_removes_it(tmp_path, monkeypatch, fake_ollama):
    import app_modern
    import providers
    from test_app import make_bridge, make_rpgmaker_game, run_sync
    game = make_rpgmaker_game(tmp_path / "game")
    fonts = game / "www" / "fonts"
    fonts.mkdir()
    shutil.copy(LACKS, fonts / "gamefont.ttf")
    css_before = '@font-face {\n    font-family: GameFont;\n    src: url("gamefont.ttf");\n}\n'
    (fonts / "gamefont.css").write_text(css_before, encoding="utf-8")
    monkeypatch.setattr(rpgm_fonts, "_download_noto", _fake_download)
    bridge = make_bridge(tmp_path, monkeypatch, model="ollama")
    cfg = providers.ProviderConfig(ollama_host=fake_ollama)
    monkeypatch.setattr(app_modern.prov, "load_provider_config", lambda: cfg)
    bridge._select_game(str(game))
    run_sync(bridge, "analyze")
    analysis = bridge._game["analysis"]
    assert analysis["font"]["ok"] is False and any("Noto Sans" in a["text"] for a in analysis["advice"])
    run_sync(bridge, "translate")
    assert rpgm_fonts.MARK in (fonts / "gamefont.css").read_text(encoding="utf-8")
    assert (fonts / rpgm_fonts.FALLBACK_FILE).is_file()
    bridge._restore_originals(bridge._game)
    assert (fonts / "gamefont.css").read_text(encoding="utf-8") == css_before
    assert not (fonts / rpgm_fonts.FALLBACK_FILE).exists()
