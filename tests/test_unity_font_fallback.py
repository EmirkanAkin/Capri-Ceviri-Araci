"""Unity: oyunun TextMeshPro fontunda olmayan Türkçe harfler. BepInEx + XUnity'de yedek font (Windows'un Arial'i)
tanımlanınca harfler aynen yazılır; tanımlı değilse en yakın harfle (ğ→g) yazılır."""
from pathlib import Path
from types import SimpleNamespace

import app_modern
import bepinex_installer
import engine_unity
import unity_bepinex
from test_app import make_bridge, run_sync  # noqa: F401


def _fake_bepinex(root: Path) -> None:
    (root / "BepInEx" / "config").mkdir(parents=True)
    (root / "winhttp.dll").write_bytes(b"x")


def test_new_config_has_fallback_font_per_language(tmp_path):
    for lang, font in (("tr", "Arial"), ("de", "Arial"), ("ja", "Yu Gothic"), ("zh-CN", "Microsoft YaHei"), ("ko", "Malgun Gothic")):
        cfg = unity_bepinex.generate_bepinex_autotranslator_config(tmp_path / lang, target_lang=lang, log=lambda m: None)
        assert f"FallbackFontTextMeshPro={font}\n" in cfg.read_text(encoding="utf-8")


def test_set_font_fallback_updates_existing_config_only_that_key(tmp_path):
    _fake_bepinex(tmp_path)
    cfg = tmp_path / unity_bepinex.CONFIG_RELPATH
    cfg.write_text("[General]\nLanguage=tr\n\n[Behaviour]\nMaxCharactersPerTranslation=1000\nFallbackFontTextMeshPro=\n"
                   "OverrideFont=\n", encoding="utf-8")
    assert not unity_bepinex.font_fallback_configured(tmp_path)          # eski Capri ayarı: anahtar boş
    unity_bepinex.set_font_fallback(tmp_path, "tr", log=lambda m: None)
    text = cfg.read_text(encoding="utf-8")
    assert "FallbackFontTextMeshPro=Arial" in text and text.count("FallbackFontTextMeshPro") == 1
    assert "MaxCharactersPerTranslation=1000" in text and "Language=tr" in text
    assert unity_bepinex.font_fallback_configured(tmp_path)
    cfg.write_text("[General]\nLanguage=tr\n", encoding="utf-8")         # bölüm yoksa eklenir
    unity_bepinex.set_font_fallback(tmp_path, "tr", log=lambda m: None)
    assert "[Behaviour]\nFallbackFontTextMeshPro=Arial" in cfg.read_text(encoding="utf-8")


def test_fallback_needs_bepinex_installed(tmp_path):
    unity_bepinex.generate_bepinex_autotranslator_config(tmp_path, log=lambda m: None)
    assert not unity_bepinex.font_fallback_configured(tmp_path)          # ayar var ama BepInEx yok


def test_font_policy_keeps_turkish_letters_when_fallback_font_set(tmp_path):
    glyphs = {ord(c) for c in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ .,!?"}
    info = SimpleNamespace(root=str(tmp_path), tmp_glyphs=glyphs, runtime_missing=set())
    tr = {"Good morning": "Günaydın, şeker!"}
    assert engine_unity.apply_font_policy(info, tr, log=lambda m: None)["Good morning"] == "Gunaydin, seker!"
    _fake_bepinex(tmp_path)
    unity_bepinex.set_font_fallback(tmp_path, "tr", log=lambda m: None)
    assert engine_unity.apply_font_policy(info, tr, log=lambda m: None)["Good morning"] == "Günaydın, şeker!"


def test_install_font_fallback_asks_and_installs_bepinex(tmp_path, monkeypatch):
    game = tmp_path / "Game"
    game.mkdir()
    bridge = make_bridge(tmp_path, monkeypatch)
    bridge._game = {"root": str(game), "type": "unity", "name": "Oyun"}
    asked = []
    monkeypatch.setattr(bridge, "_ask", lambda title, text, **k: asked.append(text) or True)
    monkeypatch.setattr(bepinex_installer, "install", lambda root, **k: _fake_bepinex(Path(root)) or {"versions": {}})
    run_sync(bridge, "install_font_fallback")
    assert asked and "Arial" in asked[0]
    assert unity_bepinex.font_fallback_configured(game)
    asked.clear()
    run_sync(bridge, "install_font_fallback")                            # kuruluysa yalnızca ayar, soru yok
    assert not asked and unity_bepinex.font_fallback_configured(game)


def test_install_font_fallback_respects_no(tmp_path, monkeypatch):
    game = tmp_path / "Game"
    game.mkdir()
    bridge = make_bridge(tmp_path, monkeypatch)
    bridge._game = {"root": str(game), "type": "unity", "name": "Oyun"}
    monkeypatch.setattr(bridge, "_ask", lambda *a, **k: False)
    monkeypatch.setattr(bepinex_installer, "install", lambda *a, **k: (_ for _ in ()).throw(AssertionError("kurulmamalı")))
    run_sync(bridge, "install_font_fallback")
    assert not (game / "BepInEx").exists()


def test_font_advice_offers_button_until_configured(tmp_path, monkeypatch):
    bridge = make_bridge(tmp_path, monkeypatch)
    info = SimpleNamespace(root=str(tmp_path), tmp_glyphs={65}, missing_font_chars=["ğ", "ş", "ı"])
    advice = bridge._font_advice(info)
    assert advice[0]["action"] == "font-fallback" and "ğ ş ı" in advice[0]["text"]
    _fake_bepinex(tmp_path)
    unity_bepinex.set_font_fallback(tmp_path, "tr", log=lambda m: None)
    advice = bridge._font_advice(info)
    assert "action" not in advice[0] and "Arial" in advice[0]["text"]
    assert app_modern  # modül yüklü
