"""RPG Maker MV / MZ: eklenti dosyalarındaki sahne metinleri (savaş/olay sahneleri JavaScript nesneleri olarak).
Yalnız MESSAGE / CHOICE / TITLE türlerinin metinleri çevrilir, kod bozulmaz; yedekten geri dönüş tamdır; oyun daha önce
çevrilmişse (kütüphane bilmese de) Türkçe metin yeniden çevrilmez."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import app_modern
import providers
import rpgm_scripts as rs
from backup_system import list_game_backups, restore_game_backup
from engine_rpgmaker import PROTECTED_RPGM, extract_texts_mv_mz, write_translations_mv_mz
from test_app import make_bridge, make_rpgmaker_game, run_sync
from test_features import fake_cloud

FIXTURES = (fake_cloud,)                # sahte bulut sunucusu (OpenAI biçimi)

SCENE = r"""// Sahne: 'tırnaklı' yorum { type: CE_TYPE__MESSAGE, param2: ['yorumdaki metin'] }
/* blok yorum: "çevrilmez" */
SQCharacters.graphics['Demo-Idle'] = { isMovie: true, hasBored: false }
const DEMO_EVENTS = [
  { type: CE_TYPE__CHANGE_MOVIE, param1: '-FastStroke' },
  {
    type: CE_TYPE__MESSAGE,
    param1: CE_SUBJECT__ENEMY,
    param2: ['Don\'t fight it.♡', "_HERO_'s will \\c[4]fades\\c[0]...\\."],
  },
  { type: CE_TYPE__WAIT, param1: 60 },
  { type: CE_TYPE__CHOICE, param1: 'Run away', param2: "Stay \"here\"" },
  { type: CE_TYPE__SHOW_ACTION_TITLE, param1: 'Draining Kiss' },
  { type: CE_TYPE__FUNCTION, param1: function () { return 'not text' } },
  { label: `template ${'x'}`, type: CE_TYPE__LABEL, param1: 'Label name' },
]
"""


def _game(tmp_path: Path) -> Path:
    game = make_rpgmaker_game(tmp_path / "game")
    plugins = game / "www" / "js" / "plugins"
    plugins.mkdir(parents=True)
    (plugins / "SceneDemo.js").write_text(SCENE, encoding="utf-8")
    (plugins / "Other.js").write_text("var x = 'not a scene';\n", encoding="utf-8")
    return game


def test_only_text_types_are_found_and_decoded():
    texts = [(s.kind, s.text) for s in rs.find_sites(SCENE)]
    assert texts == [("dialogue", "Don't fight it.♡"), ("dialogue", "_HERO_'s will \\c[4]fades\\c[0]...\\."),
                     ("choice", "Run away"), ("choice", 'Stay "here"'), ("plugin", "Draining Kiss")]


def test_written_file_stays_valid_javascript(tmp_path):
    game = _game(tmp_path)
    data = game / "www" / "data"
    assert [p.name for p in rs.script_files(data)] == ["SceneDemo.js"], "sahne metni olmayan eklenti okunmaz"
    tr = {"Don't fight it.♡": "Direnme ona.♡", "_HERO_'s will \\c[4]fades\\c[0]...\\.": "_HERO_'ın iradesi \\c[4]söner\\c[0]...\\.",
          "Run away": "Kaç'", 'Stay "here"': 'Burada "kal"', "Draining Kiss": "Emen Öpücük"}
    assert rs.write_script_translations(data, tr, log=lambda m: None) == 5
    out = (data.parent / "js" / "plugins" / "SceneDemo.js").read_text(encoding="utf-8")
    assert [s.text for s in rs.find_sites(out)] == list(tr.values())
    assert "'-FastStroke'" in out and "'yorumdaki metin'" in out and "function () { return 'not text' }" in out
    node = shutil.which("node")
    if node:
        result = subprocess.run([node, "--check", str(data.parent / "js" / "plugins" / "SceneDemo.js")],
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stderr


def test_placeholders_and_short_codes_are_protected():
    found = PROTECTED_RPGM.findall("_HERO_'s will \\c[4]fades\\c[0]!\\. \\wm _ENEMY_ MY_VAR")
    assert found == ["_HERO_", "\\c[4]", "\\c[0]", "\\.", "\\wm", "_ENEMY_"]


def test_engine_extracts_and_writes_scene_texts(tmp_path):
    game = _game(tmp_path)
    data = game / "www" / "data"
    texts = extract_texts_mv_mz(data, log=lambda m: None)
    assert "Draining Kiss" in {t.original for t in texts} and "Welcome to our village, traveler." in {t.original for t in texts}
    write_translations_mv_mz(data, {"Draining Kiss": "Emen Öpücük"}, log=lambda m: None)
    assert "'Emen Öpücük'" in (data.parent / "js" / "plugins" / "SceneDemo.js").read_text(encoding="utf-8")


@pytest.mark.usefixtures("fake_cloud")
def test_translate_backs_up_scene_files_and_restore_brings_them_back(tmp_path, monkeypatch):
    game = _game(tmp_path)
    scene = game / "www" / "js" / "plugins" / "SceneDemo.js"
    bridge = make_bridge(tmp_path, monkeypatch, model="openai")
    monkeypatch.setattr(app_modern.prov, "load_provider_config", lambda: providers.ProviderConfig(openai_key="k"))
    bridge._select_game(str(game))
    run_sync(bridge, "translate")
    assert "'TR Draining Kiss'" in scene.read_text(encoding="utf-8")
    backup = list_game_backups(game)[-1]
    assert (backup.path / "www/js/plugins/SceneDemo.js").read_text(encoding="utf-8") == SCENE
    restore_game_backup(backup, game, log=lambda m: None)
    assert scene.read_text(encoding="utf-8") == SCENE


@pytest.mark.usefixtures("fake_cloud")
def test_already_translated_game_is_restored_first_even_on_a_new_install(tmp_path, monkeypatch):
    """Yeni kurulumun kütüphanesi oyunu tanımasa da dosyalar Capri yedeğinden farklıysa önce orijinaller geri konur;
    Türkçe metin bir daha çevrilmez. Eski sürümün yedeğinde olmayan sahne dosyası da o orijinal yedeğe eklenir."""
    game = _game(tmp_path)
    scene = game / "www" / "js" / "plugins" / "SceneDemo.js"
    monkeypatch.setattr(app_modern.prov, "load_provider_config", lambda: providers.ProviderConfig(openai_key="k"))
    # Eski sürüm: yalnız veri dosyalarını yedekleyip çevirmiş (sahne dosyasını tanımıyordu)
    (tmp_path / "old").mkdir()
    (tmp_path / "new").mkdir()
    old = make_bridge(tmp_path / "old", monkeypatch, model="openai")
    with monkeypatch.context() as patch:
        patch.setattr(app_modern.CapriBridge, "_rpgm_backup_files",
                      lambda self, info: (sorted(info.data_dir.glob("*.json")), []))
        patch.setattr(rs, "extract_script_texts", lambda *a, **k: [])
        patch.setattr(rs, "write_script_translations", lambda *a, **k: 0)
        old._select_game(str(game))
        run_sync(old, "translate")
    assert scene.read_text(encoding="utf-8") == SCENE, "eski sürüm sahne dosyasına dokunmuyordu"
    assert json.loads((game / "www/data/Map001.json").read_text(encoding="utf-8"))["events"][1]["pages"][0]["list"][1][
        "parameters"][0] == "TR Welcome to our village, traveler."
    # Yeni kurulum: kütüphane boş
    new = make_bridge(tmp_path / "new", monkeypatch, model="openai")
    asked = []
    monkeypatch.setattr(new, "_ask", lambda title, text, **k: asked.append(title) or True)
    new._select_game(str(game))
    run_sync(new, "translate")
    assert asked == ["Baştan çevir"]
    assert not [d for e, d in new._ui.events if e == "log" and "taranamadı" in str(d)]
    line = json.loads((game / "www/data/Map001.json").read_text(encoding="utf-8"))["events"][1]["pages"][0]["list"][1]
    assert line["parameters"][0] == "TR Welcome to our village, traveler.", "Türkçe satır bir daha çevrilmemeli"
    assert "'TR Draining Kiss'" in scene.read_text(encoding="utf-8")
    original = list_game_backups(game)[-1]
    assert (original.path / "www/js/plugins/SceneDemo.js").read_text(encoding="utf-8") == SCENE
    restore_game_backup(original, game, log=lambda m: None)
    assert scene.read_text(encoding="utf-8") == SCENE


def test_unchanged_game_with_backup_is_not_treated_as_translated(tmp_path, monkeypatch):
    """Çeviri yazılmadan durdurulduysa (yedek var, dosyalar aynı) baştan çevir sorusu çıkmaz."""
    from backup_system import create_game_backup
    game = _game(tmp_path)
    create_game_backup(game, "rpgmaker", sorted((game / "www/data").glob("*.json")), log=lambda m: None)
    bridge = make_bridge(tmp_path, monkeypatch)
    bridge._select_game(str(game))
    assert not bridge._capri_changed(bridge._game)
    (game / "www/data/Map001.json").write_text("{}", encoding="utf-8")
    assert bridge._capri_changed(bridge._game)


@pytest.mark.parametrize("literal,value", [
    (r"'a\'b'", "a'b"), (r'"a\"b"', 'a"b'), (r"'\\c[4]'", "\\c[4]"), (r"'♡'", "♡"), (r"'\x41'", "A"),
    (r"'\q'", "q"), (r"'line\nnext'", "line\nnext"),
])
def test_js_string_round_trip(literal, value):
    assert rs.js_unquote(literal) == value
    assert rs.js_unquote(rs.js_quote(value, literal[0])) == value
