"""RPG Maker MV / MZ: fontta olmayan harfler için yedek font. Oyunun kendi fontu aynen kalır, yalnızca eksik harfler
yedekten gelir; yedekten geri dönünce her şey eski hâline döner."""
import json
import os
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

import fallback_font
import rpgm_fonts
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
    (www / "index.html").write_text('<!DOCTYPE html>\n<html>\n    <head><link rel="stylesheet" href="fonts/gamefont.css"></head>\n'
                                    '    <body style="background-color: black">\n'
                                    '        <script type="text/javascript" src="js/main.js"></script>\n    </body>\n</html>\n',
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


def test_mv_every_font_family_gets_its_own_fallback(tmp_path):
    """Karaktere göre ayrı font kullanan oyunlar: yalnız GameFont'a eklenirse diğer ailelerde ı, ğ, ş boş görünüyordu.
    .woff2 okunamaz (eskiden bütün harfleri eksik sanıyordu): o ailede bütün Türkçe harfler yedekten gelir."""
    info = _mv(tmp_path, LACKS)
    fonts = info.data_dir.parent / "fonts"
    shutil.copy(HAS, fonts / "en.ttf")
    shutil.copy(LACKS, fonts / "hero.ttf")
    (fonts / "speaker.woff2").write_bytes(b"wOF2" + bytes(60))
    css_path = fonts / "gamefont.css"
    css_path.write_text(css_path.read_text(encoding="utf-8") + (
        "@font-face {\n  font-family: SpeakerFont;\n  /*src: url('old.ttf');*/\n  src: url('speaker.woff2') format('woff2');\n}\n"
        "@font-face { font-family: 'HeroFont'; src: url(hero.ttf); }\n"
        "@font-face {\n  font-family: EnFont;\n  src: url('en.ttf');\n}\n"), encoding="utf-8")
    # Eski sürümün yalnız GameFont'a eklediği bölüm: yeniden uygulanınca güncellenmeli
    css_path.write_text(css_path.read_text(encoding="utf-8") + f"\n{rpgm_fonts.MARK}\n@font-face {{\n    font-family: GameFont;\n"
                        f'    src: url("{rpgm_fonts.FALLBACK_FILE}");\n    unicode-range: U+0131;\n}}\n', encoding="utf-8")
    assert rpgm_fonts.needs_fix(info), "eski bölüm diğer aileleri kapsamıyor"
    assert rpgm_fonts.apply_fix(info, log=lambda m: None, download=_fake_download)
    css = css_path.read_text(encoding="utf-8")
    capri = css.split(rpgm_fonts.MARK)[1]
    assert css.count(rpgm_fonts.MARK) == 1 and "src: url('speaker.woff2')" in css
    assert {"GameFont", "SpeakerFont", "HeroFont"} <= set(re.findall(r"font-family: (\w+);", capri))
    assert "EnFont" not in capri, "Türkçe harfleri olan fonta dokunulmaz"
    speaker = capri.split("font-family: SpeakerFont;")[1].split("}")[0]
    assert "U+00E7" in speaker and "U+0131" in speaker                 # okunamayan font: bütün Türkçe harfler
    assert rpgm_fonts.status(info)["fixed"] and not rpgm_fonts.apply_fix(info, log=lambda m: None, download=_fake_download)


def test_mv_fix_is_undone_by_backup_restore(tmp_path):
    info = _mv(tmp_path, LACKS)
    files, created = rpgm_fonts.backup_paths(info)
    original = files[0].read_text(encoding="utf-8")
    create_game_backup(info.root, "rpgmaker", files, log=lambda m: None, created=created)
    page = files[1].read_text(encoding="utf-8")
    rpgm_fonts.apply_fix(info, log=lambda m: None, download=_fake_download)
    assert created[0].is_file() and rpgm_fonts.PRELOAD_MARK in files[1].read_text(encoding="utf-8")
    restore_game_backup(list_game_backups(info.root)[0], info.root, log=lambda m: None)
    assert files[0].read_text(encoding="utf-8") == original and not created[0].exists()
    assert files[1].read_text(encoding="utf-8") == page


def test_mv_fallback_is_loaded_when_the_game_starts(tmp_path):
    """Metin tuvale çizilir: unicode-range'li yedek ancak harf ilk istendiğinde yüklenirse ilk çizim boş kalıyordu.
    index.html'deki görünmez satır her aile için yedeği oyun açılırken yükler (betiklerden önce, bir kez)."""
    info = _mv(tmp_path, LACKS)
    index = info.data_dir.parent / "index.html"
    css_path = info.data_dir.parent / "fonts" / "gamefont.css"
    css_path.write_text(css_path.read_text(encoding="utf-8") + "@font-face { font-family: HeroFont; src: url(gamefont.ttf); }\n",
                        encoding="utf-8")
    assert rpgm_fonts.apply_fix(info, log=lambda m: None, download=_fake_download)
    html = index.read_text(encoding="utf-8")
    assert html.count(rpgm_fonts.PRELOAD_MARK) == 1
    assert html.index(rpgm_fonts.PRELOAD_MARK) < html.index("<script")
    assert "font-family:'GameFont'" in html and "font-family:'HeroFont'" in html and "ı" in html
    # Eklentinin Graphics.loadFont ile yeniden tanımladığı fonta da yedek: sarmalayıcı oyun betiklerinden önce, bir kez
    assert html.count(rpgm_fonts.LOADFONT_MARK) == 1
    assert html.index(rpgm_fonts.LOADFONT_MARK) < html.index('src="js/main.js"')
    assert "Graphics.loadFont = function" in html and rpgm_fonts.FALLBACK_FILE in html and "U+0131" in html
    # Ön yüklemesi ya da sarmalayıcısı eksik oyun (önceki sürümler): yeniden uygulanınca tamamlanır, kopya oluşmaz
    for mark, end in ((rpgm_fonts.PRELOAD_MARK, "</div>"), (rpgm_fonts.LOADFONT_MARK, "</script>")):
        html = index.read_text(encoding="utf-8")
        start = html.rindex("\n", 0, html.index(mark)) + 1
        index.write_text(html[:start] + html[html.index(end, start) + len(end) + 1:], encoding="utf-8")
        assert rpgm_fonts.needs_fix(info) and rpgm_fonts.apply_fix(info, log=lambda m: None, download=_fake_download)
        html = index.read_text(encoding="utf-8")
        assert html.count(rpgm_fonts.PRELOAD_MARK) == 1 and html.count(rpgm_fonts.LOADFONT_MARK) == 1
    assert not rpgm_fonts.apply_fix(info, log=lambda m: None, download=_fake_download)


def test_download_is_verified(tmp_path, monkeypatch):
    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"not a font"

    monkeypatch.setattr(fallback_font.urllib.request, "urlopen", lambda *a, **k: Resp())
    with pytest.raises(RuntimeError, match="doğrulanamadı"):
        fallback_font.download_noto(tmp_path / "x.ttf")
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
    assert set(fallback_font.target_chars("tr")) == set("çğıİöşüÇĞÖŞÜ")
    assert "\u0307" not in fallback_font.target_chars("tr")
    assert "ß" in fallback_font.target_chars("de")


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
    monkeypatch.setattr(rpgm_fonts, "download_noto", _fake_download)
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
