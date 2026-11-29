"""Editör araçları: bul ve değiştir (etiketlere dokunmadan), tutarlılık grupları ve TMX alışverişi."""
import json

import pytest

import app_modern
import editor_tools as et
from test_app import make_bridge, make_rpgmaker_game


def test_find_replace_skips_tags_and_respects_case_and_whole_word():
    cache = {"a": "Siz {siz} [b]siz[/b] gelin", "b": "Sizinle", "c": "Tamam", "d": "<color=siz>SİZ</color>"}
    out = et.find_replace(cache, "siz", "sen")
    assert out["a"] == "sen {siz} [b]sen[/b] gelin"          # etiketlerin içi aynen
    assert out["b"] == "seninle" and "c" not in out
    assert et.find_replace(cache, "siz", "sen", whole=True) == {"a": "sen {siz} [b]sen[/b] gelin",
                                                               "d": "<color=siz>sen</color>"}   # büyük harf "SİZ" de
    assert et.find_replace(cache, "Siz", "Sen", case=True) == {"a": "Sen {siz} [b]siz[/b] gelin", "b": "Seninle"}
    assert et.find_replace(cache, "", "x") == {}
    assert et.find_replace({"x": "\\C[3]Selam"}, "C", "D") == {}, "kontrol kodu etiket sayılır"


def test_inconsistent_groups_and_unify_keep_each_lines_shape():
    cache = {"Save": "Kaydet", "save": "kaydet", "Save.": "Kurtar.", "SAVE!": "Kaydet!", "Load": "Yükle", "load": "yükle",
             "Item": "Eşya", "Quit": "Quit"}
    groups = et.inconsistent_groups(cache)
    assert [g["key"] for g in groups] == ["save"], "harf farkı tutarsızlık değil; yalnızca farklı karşılık"
    g = groups[0]
    assert g["best"] == "Kaydet" and len(g["items"]) == 4
    changes = et.unify(cache, [i["src"] for i in g["items"]], g["best"])
    assert changes == {"Save.": "Kaydet."}
    assert et.adapt("içeri gir", "Enter!") == "İçeri gir!" and et.adapt("Işık", "light") == "ışık"


def test_tmx_roundtrip_and_language_matching():
    pairs = {"Hello <b>you</b> & me": "Merhaba <b>sen</b> & ben", "Untranslated": "Untranslated", "Empty": ""}
    text = et.tmx_dump(pairs, "en", "tr", "1.0.10")
    assert text.count("<tu>") == 1 and "&amp;" in text and "&lt;b&gt;" in text
    assert et.tmx_load(text, "en-US", "tr-TR") == {"Hello <b>you</b> & me": "Merhaba <b>sen</b> & ben"}
    assert et.tmx_load(text, "en", "de") == {}


def test_tmx_rejects_entities_and_garbage():
    bomb = '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]><tmx><body/></tmx>'
    with pytest.raises(ValueError, match="DOCTYPE"):
        et.tmx_load(bomb, "en", "tr")
    with pytest.raises(ValueError):
        et.tmx_load("<not xml", "en", "tr")
    with pytest.raises(ValueError, match="TMX"):
        et.tmx_load("<root/>", "en", "tr")


# ── Köprü: Editör'deki bul-değiştir, tutarlılık ve TMX ─────────────────────

def _bridge_with_cache(tmp_path, monkeypatch, cache):
    bridge = make_bridge(tmp_path, monkeypatch, model="ollama")
    bridge._select_game(str(make_rpgmaker_game(tmp_path / "game")))
    path = bridge._cache_path("ollama")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return bridge, path


def test_bridge_replace_preview_then_apply(tmp_path, monkeypatch):
    bridge, path = _bridge_with_cache(tmp_path, monkeypatch, {"Hi {name}": "Siz {name} gelin", "Bye": "Güle güle"})
    preview = bridge.editor_replace("ollama", "siz", "sen")
    assert preview["count"] == 1 and preview["samples"][0]["new"] == "sen {name} gelin"
    assert json.loads(path.read_text(encoding="utf-8"))["Hi {name}"] == "Siz {name} gelin", "önizleme yazmaz"
    assert bridge.editor_replace("ollama", "siz", "sen", apply=True)["ok"]
    assert json.loads(path.read_text(encoding="utf-8"))["Hi {name}"] == "sen {name} gelin"


def test_bridge_inconsistent_groups_and_unify(tmp_path, monkeypatch):
    bridge, path = _bridge_with_cache(tmp_path, monkeypatch, {"Save": "Kaydet", "save": "kaydet", "Save.": "Kurtar."})
    groups = bridge.editor_inconsistent("ollama")
    assert len(groups) == 1 and groups[0]["best"] == "Kaydet"
    assert bridge.editor_unify("ollama", ["Save", "save", "Save."], "Kaydet")["ok"]
    assert json.loads(path.read_text(encoding="utf-8"))["Save."] == "Kaydet."
    assert bridge.editor_inconsistent("ollama") == [], "dosya değişince yeniden hesaplanır"


def test_bridge_tmx_import_skips_broken_tags(tmp_path, monkeypatch):
    bridge, path = _bridge_with_cache(tmp_path, monkeypatch, {"Hello": "Merhaba"})
    tmx = tmp_path / "mem.tmx"
    tmx.write_text(et.tmx_dump({"Hello": "Selam", "Hi {name}": "Selam {name}", "Bad {x}": "Kötü"}, "en", "tr"), encoding="utf-8")
    assert bridge._apply_tmx_file(tmx, "ollama")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["Hello"] == "Selam" and data["Hi {name}"] == "Selam {name}" and "Bad {x}" not in data
    assert app_modern.APP_VERSION
