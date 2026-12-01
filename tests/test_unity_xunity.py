"""Unity: oyunun İngilizcesi XUnity çeviri paketinden geliyorsa (hayran çevirisi) Türkçe o paketten yapılır.
Paketin İngilizce tarafı çevrilir, aynı dosya adlarıyla tr klasörüne Japonca=Türkçe yazılır, XUnity Türkçeye geçer;
paketin karşılık verdiği Japonca senaryo satırları ayrıca "İngilizceden" çevrilmez."""
from pathlib import Path
from types import SimpleNamespace

import unity_xunity as ux
from test_app import make_bridge

LINES = ["帰りどっかで食ってくか？=Shall we eat somewhere on the way home?",
         "帰りどっかで食ってくか？\t=Shall we eat somewhere on the way home?",
         "おはよう=Good morning, everyone.", "設定=Configuration", "1\\=2=One equals two\\nreally."]
LINES += [f"台詞{i}=This is line number {i} of the story." for i in range(25)]


def _game(root: Path) -> Path:
    text = root / "BepInEx" / "Translation" / "en" / "Text"
    text.mkdir(parents=True)
    (text / "ManualTranslations.txt").write_text("\n".join(LINES) + "\n", encoding="utf-8-sig")
    (text / "_Substitutions.txt").write_text("", encoding="utf-8")
    (root / "BepInEx" / "config").mkdir()
    (root / "BepInEx" / "config" / "AutoTranslatorConfig.ini").write_text(
        "[Service]\nEndpoint=\n\n[General]\nLanguage=en\nFromLanguage=ja\n", encoding="utf-8")
    (root / "winhttp.dll").write_bytes(b"")
    return root


def test_escape_round_trip_and_line_split():
    assert ux.unescape(ux.escape("a=b\nc\\d")) == "a=b\nc\\d"
    assert ux.split_line("1\\=2=One equals two\\nreally.") == ("1\\=2", "One equals two\nreally.")
    assert ux.split_line("// yorum") is None and ux.split_line("r:\"^(.+)$\"=x") is None


def test_pack_is_found_only_in_source_language(tmp_path):
    root = _game(tmp_path)
    pack = ux.find_pack(root, "en", "tr")
    assert pack and [p.name for p in pack.files] == ["ManualTranslations.txt"]
    assert pack.pairs["帰りどっかで食ってくか？"] == "Shall we eat somewhere on the way home?"
    assert "Shall we eat somewhere on the way home?" in pack.values and len(pack.values) == 29
    assert ux.find_pack(root, "en", "en") is None and ux.find_pack(root, "fr", "tr") is None


def test_written_pack_keeps_keys_and_switches_language(tmp_path):
    root = _game(tmp_path)
    pack = ux.find_pack(root, "en", "tr")
    backup, created = ux.outputs(pack, "tr")
    assert [p.name for p in backup] == ["AutoTranslatorConfig.ini"] and [p.name for p in created] == ["ManualTranslations.txt"]
    tr = {v: "TR " + v.replace("\n", " ") for v in pack.values}
    tr["One equals two\nreally."] = "Bir eşittir iki\ngerçekten = evet."
    assert ux.write_pack(pack, tr, "tr", log=lambda m: None) == len(LINES)
    out = (root / "BepInEx/Translation/tr/Text/ManualTranslations.txt").read_text(encoding="utf-8-sig").splitlines()
    assert out[0] == "帰りどっかで食ってくか？=TR Shall we eat somewhere on the way home?"
    assert out[1].startswith("帰りどっかで食ってくか？\t="), "anahtar dosyadaki hâliyle kalır"
    assert out[4] == "1\\=2=Bir eşittir iki\\ngerçekten \\= evet."
    assert "Language=tr" in (root / "BepInEx/config/AutoTranslatorConfig.ini").read_text(encoding="utf-8")
    assert (root / "BepInEx/Translation/en/Text/ManualTranslations.txt").read_text(encoding="utf-8-sig").splitlines() == LINES


def test_bridge_uses_pack_instead_of_scenario_and_adds_fallback_font(tmp_path, monkeypatch):
    root = _game(tmp_path / "game")
    bridge = make_bridge(tmp_path, monkeypatch)
    scenario = [SimpleNamespace(original="帰りどっかで食ってくか？", format_type="utage"),
                SimpleNamespace(original="Options", format_type="i2")]
    info = SimpleNamespace(root=root, font_turkish_support=False)
    texts, pack = bridge._with_xunity_pack(info, scenario)
    assert pack and [t.original for t in texts] == ["Options"], "pakette karşılığı olan senaryo satırı ayrıca çevrilmez"
    bridge._write_xunity_pack(info, pack, {v: "TR" for v in pack.values})
    config = (root / "BepInEx/config/AutoTranslatorConfig.ini").read_text(encoding="utf-8")
    assert "Language=tr" in config and "FallbackFontTextMeshPro=" in config
