"""RPG Maker MV / MZ: okuma ve yazma aynı metin yerlerini kullanır; eklenti parametre türleri (select / combo / struct /
@command) okunur; eski sürümlerin metin olmayan yerlere yazdığı çeviriler geri alınır."""
import json
from pathlib import Path

import rpgm_plugin_meta as pm
from engine_rpgmaker import extract_texts_mv_mz, write_translations_mv_mz

PLUGIN = """/*:
 * @param triggerButton
 * @text Button name
 * @type combo[]
 * @option 右クリック
 * @option shift
 *
 * @param mode
 * @type select
 * @option Fade in
 * @value fade
 * @option None
 * @value none
 *
 * @param helpText
 * @type multiline_string
 *
 * @param windowLabel
 * @type string
 *
 * @param entries
 * @type struct<Entry>[]
 *
 * @command ShowNote
 * @arg kind
 * @type select
 * @option Warning
 * @arg body
 * @type multiline_string
 */
/*~struct~Entry:
 * @param title
 * @type string
 * @param icon
 * @type icon
 */
(function () {
  const p = PluginManager.parameters('Hide');
  const kind = 'Open the gate';
  if (p.windowLabel === 'Status mode') { return; }
  switch (p.triggerButton) { case '右クリック': break; }
})();
"""


def _game(tmp_path: Path, params: dict) -> Path:
    root = tmp_path / "game"
    (root / "js" / "plugins").mkdir(parents=True)
    (root / "data").mkdir()
    (root / "js" / "plugins" / "Hide.js").write_text(PLUGIN, encoding="utf-8")
    entry = {"name": "Hide", "status": True, "description": "", "parameters": params}
    (root / "js" / "plugins.js").write_text("var $plugins =\n[\n" + json.dumps(entry, ensure_ascii=False) + "\n];\n",
                                            encoding="utf-8")
    cmd = lambda code, params, indent=0: {"code": code, "indent": indent, "parameters": params}  # noqa: E731
    events = [None, {"id": 1, "name": "Emma", "note": "", "pages": [{"list": [
        cmd(101, ["", 0, 0, 2, "Emma"]), cmd(401, ["Good morning, master."]),
        cmd(357, ["Hide", "ShowNote", "", {"kind": "Warning", "body": "The bridge is closed tonight."}]),
        cmd(320, [1, "Hero"]), cmd(0, [])]}]}]
    (root / "data" / "Map001.json").write_text(json.dumps({"displayName": "Old Mansion", "events": events}),
                                               encoding="utf-8")
    (root / "data" / "MapInfos.json").write_text(json.dumps([None, {"id": 1, "name": "Mansion"}]), encoding="utf-8")
    (root / "data" / "Npc.json").write_text(json.dumps([None, {"id": 1, "name": "Emma"}]), encoding="utf-8")
    (root / "data" / "Actors.json").write_text(json.dumps([None, {"id": 1, "name": "Hero", "note": "<x>"}]),
                                               encoding="utf-8")
    return root / "data"


PARAMS = {"triggerButton": '["右クリック","shift"]', "mode": "fade", "helpText": "Press the button to hide the window.",
          "windowLabel": "Status mode",
          "entries": json.dumps([json.dumps({"title": "Main quest", "icon": "12"})])}


def test_plugin_header_types_are_parsed():
    meta = pm.parse(PLUGIN)
    assert meta.params["triggerButton"].type == "combo[]" and "右クリック" in meta.params["triggerButton"].options
    assert meta.params["mode"].options == {"Fade in", "fade", "None", "none"}
    assert meta.params["entries"].element().struct == "Entry"
    assert meta.structs["Entry"]["icon"].base == "icon"
    assert meta.commands["ShowNote"]["kind"].base == "select"


def test_only_text_locations_are_read(tmp_path):
    data = _game(tmp_path, PARAMS)
    found = {t.original for t in extract_texts_mv_mz(data, log=lambda m: None)}
    assert {"Good morning, master.", "Old Mansion", "Emma", "Hero", "The bridge is closed tonight.",
            "Press the button to hide the window.", "Main quest"} <= found
    assert not found & {"右クリック", "shift", "fade", "Warning", "Status mode", "Mansion", "12"}, \
        "seçenek, kodda karşılaştırılan değer, editör adı ve simge kimliği metin değildir"


def test_write_touches_only_read_locations(tmp_path):
    data = _game(tmp_path, PARAMS)
    tr = {"Emma": "Emma'cık", "Good morning, master.": "Günaydın efendim.", "Mansion": "Konak",
          "Old Mansion": "Eski Konak", "Warning": "Uyarı", "The bridge is closed tonight.": "Köprü bu gece kapalı.",
          "右クリック": "Sağ Tık", "Status mode": "Durum modu", "Main quest": "Ana görev"}
    write_translations_mv_mz(data, tr, log=lambda m: None)
    game = json.loads((data / "Map001.json").read_text(encoding="utf-8"))
    assert game["events"][1]["name"] == "Emma", "olay adı eklentilerin anahtarıdır"
    page = game["events"][1]["pages"][0]["list"]
    assert page[0]["parameters"][4] == "Emma'cık" and page[1]["parameters"][0] == "Günaydın efendim."
    assert page[2]["parameters"][3] == {"kind": "Warning", "body": "Köprü bu gece kapalı."}
    assert game["displayName"] == "Eski Konak"
    assert json.loads((data / "MapInfos.json").read_text(encoding="utf-8"))[1]["name"] == "Mansion"
    assert json.loads((data / "Npc.json").read_text(encoding="utf-8"))[1]["name"] == "Emma"
    plugins = (data.parent / "js" / "plugins.js").read_text(encoding="utf-8")
    assert "右クリック" in plugins and "Sağ Tık" not in plugins and "Durum modu" not in plugins
    assert "Ana görev" in plugins


def test_earlier_wrong_writes_are_reverted(tmp_path):
    broken = dict(PARAMS, triggerButton='["Sağ Tık","shift"]')
    data = _game(tmp_path, broken)
    npc = data / "Npc.json"
    npc.write_text(json.dumps([None, {"id": 1, "name": "Emma'cık"}]), encoding="utf-8")
    game = json.loads((data / "Map001.json").read_text(encoding="utf-8"))
    game["events"][1]["name"] = "Emma'cık"
    (data / "Map001.json").write_text(json.dumps(game), encoding="utf-8")
    write_translations_mv_mz(data, {"右クリック": "Sağ Tık", "Emma": "Emma'cık"}, log=lambda m: None)
    assert json.loads(npc.read_text(encoding="utf-8"))[1]["name"] == "Emma"
    game = json.loads((data / "Map001.json").read_text(encoding="utf-8"))
    assert game["events"][1]["name"] == "Emma"
    assert game["events"][1]["pages"][0]["list"][0]["parameters"][4] == "Emma'cık", "ad kutusu metindir"
    assert '["右クリック","shift"]' in (data.parent / "js" / "plugins.js").read_text(encoding="utf-8").replace('\\"', '"')


def test_long_translation_gets_extra_message_page(tmp_path):
    data = _game(tmp_path, PARAMS)
    game = json.loads((data / "Map001.json").read_text(encoding="utf-8"))
    page = game["events"][1]["pages"][0]["list"]
    lines = [f"Line {i} is short enough for the window." for i in range(40)]
    page[1:2] = [{"code": 401, "indent": 0, "parameters": [ln]} for ln in lines[:3]]
    game["events"][1]["pages"].append({"list": [{"code": 401, "indent": 0, "parameters": [ln]} for ln in lines]})
    (data / "Map001.json").write_text(json.dumps(game), encoding="utf-8")
    long = "Bu satırın çevirisi pencereye sığmayacak kadar uzun ve bölünmesi gerekiyor."
    write_translations_mv_mz(data, {lines[0]: long, lines[1]: long}, log=lambda m: None)
    page = json.loads((data / "Map001.json").read_text(encoding="utf-8"))["events"][1]["pages"][0]["list"]
    codes = [c["code"] for c in page]
    assert codes.count(101) == 2, "dört satırı aşan mesaj yeni bir sayfayla sürer"
    assert page[codes.index(101, 1)]["parameters"][:4] == page[0]["parameters"][:4], "yeni sayfa aynı yüz ve konumla"
    texts = [c["parameters"][0] for c in page if c["code"] == 401]
    assert " ".join(texts[:-1]).split()[:5] == long.split()[:5] and texts[-1] == lines[2]
    import text_fit
    assert all(text_fit.rpgm_width(t) <= max(text_fit.rpgm_width(x) for x in lines) for t in texts)
