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
Cast.graphics['Demo-Idle'] = { isMovie: true, hasBored: false }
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
    (plugins / "Disabled.js").write_text(SCENE, encoding="utf-8")          # etkin değil: oyun yüklemez, okunmaz
    (game / "www" / "js" / "plugins.js").write_text(
        'var $plugins =\n[\n{"name":"SceneDemo","status":true,"description":"","parameters":{}},\n'
        '{"name":"Other","status":true,"description":"","parameters":{}},\n'
        '{"name":"Disabled","status":false,"description":"","parameters":{}}\n];\n', encoding="utf-8")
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
    assert "Draining Kiss" in {t.original for t in texts} and "Welcome to our village, traveler.\nThe king is waiting for you." in {t.original for t in texts}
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


CHARACTER = r"""Cast.graphics['Ghost'] = { hasBored: true, sbdPicture: 'Ghost' }
Cast.enemies.Ghost = {
  name: 'Ghost',
  termSecondPerson: function (targetId) {
    if (targetId === 'Hero of the story') { return 'you' }
    return 'you'
  },
  longDescription: [
    'The roaming soul of one who could not pass to the next life.',
    'She haunts the old school at night.',
  ],
  encountMessages: {
    encount: [['Welcome back to me...', 'Do you want me to take care of you again?']],
    accept: ['Good boy.'],
  },
  stanceDescription: {
    [STANCE__PROVOKE]: ['_ENEMY_ is teasing _HERO_ at a provocative angle,', 'trying to stir up his resistance.'],
  },
}
"""


def test_character_definitions_are_found_by_key_channels(tmp_path):
    """Sahne nesnesi olmayan tanımlar: açıklamalar, karşılaşma cümleleri, hesaplanan anahtarlı ([SABİT]) diziler
    çevrilir; dosya adıyla aynı değer ('Ghost'), dizin erişimi (graphics['Ghost']), karşılaştırma ve işlev
    gövdesindeki dizgiler çevrilmez."""
    game = _game(tmp_path)
    (game / "www" / "img" / "pictures").mkdir(parents=True)
    (game / "www" / "img" / "pictures" / "Ghost.png").write_bytes(b"x")
    plugins_js = game / "www" / "js" / "plugins.js"
    plugins_js.write_text(plugins_js.read_text(encoding="utf-8").replace(
        '\n];', ',\n{"name":"C_Ghost","status":true,"description":"","parameters":{}}\n];'), encoding="utf-8")
    path = game / "www" / "js" / "plugins" / "C_Ghost.js"
    path.write_text(CHARACTER, encoding="utf-8")
    data = game / "www" / "data"
    found = {t.original for t in rs.extract_script_texts(data, log=lambda m: None) if t.file_path == path}
    assert {"The roaming soul of one who could not pass to the next life.", "Good boy.", "Welcome back to me...",
            "_ENEMY_ is teasing _HERO_ at a provocative angle,", "trying to stir up his resistance."} <= found
    assert not {"Ghost", "you", "Hero of the story"} & found
    tr = {t: "TR " + t for t in found}
    assert rs.write_script_translations(data, tr, log=lambda m: None) >= len(found)
    out = path.read_text(encoding="utf-8")
    assert "graphics['Ghost']" in out and "sbdPicture: 'Ghost'" in out and "=== 'Hero of the story'" in out
    assert "'TR Good boy.'" in out and "[STANCE__PROVOKE]: ['TR _ENEMY_" in out
    node = shutil.which("node")
    if node:
        assert subprocess.run([node, "--check", str(path)], capture_output=True).returncode == 0


def test_script_lines_in_events_translate_only_shown_text(tmp_path):
    """Olay betiklerinde (355/655, 122) gösterilen metin çevrilir; karşılaştırma ve kısa anahtarlar kalır."""
    game = make_rpgmaker_game(tmp_path / "game")
    data = game / "www" / "data"
    events = [None, {"pages": [{"list": [
        {"code": 122, "parameters": [5, 5, 0, 4, '"So, what next?"']},
        {"code": 355, "parameters": ["if ($gameVariables.value(5) === 'So, what next?') { this.setName('last'); }"]},
        {"code": 655, "parameters": ["  'And her true form is that of an imp.',"]},
        {"code": 0, "parameters": []},
    ]}]}]
    (data / "Map002.json").write_text(json.dumps({"events": events}), encoding="utf-8")
    found = {t.original for t in extract_texts_mv_mz(data, log=lambda m: None)}
    assert {"So, what next?", "And her true form is that of an imp."} <= found and "last" not in found
    write_translations_mv_mz(data, {"So, what next?": "Peki, şimdi ne?",
                                    "And her true form is that of an imp.": "Asıl hâli bir şeytancık."},
                             log=lambda m: None)
    cmds = json.loads((data / "Map002.json").read_text(encoding="utf-8"))["events"][1]["pages"][0]["list"]
    assert cmds[0]["parameters"][4] == '"Peki, şimdi ne?"'
    assert "=== 'So, what next?'" in cmds[1]["parameters"][0], "karşılaştırma değişmez"
    assert cmds[2]["parameters"][0] == "  'Asıl hâli bir şeytancık.',"


def test_coverage_counts_only_what_players_see(tmp_path):
    import rpgm_coverage
    game = _game(tmp_path)
    data = game / "www" / "data"
    before, _ = rpgm_coverage.coverage(data, "en")
    texts = extract_texts_mv_mz(data, log=lambda m: None)
    write_translations_mv_mz(data, {t.original: "Çevrildi" for t in texts}, log=lambda m: None)
    after, left = rpgm_coverage.coverage(data, "en")
    assert before >= 3 and after == 0, [(x.where, x.samples) for x in left]
