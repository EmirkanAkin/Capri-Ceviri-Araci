"""Editör araçları: bul ve değiştir (etiketlere dokunmadan), tutarlılık grupları ve TMX alışverişi."""
import json

import pytest

import app_modern
import editor_tools as et
from test_app import make_bridge, make_rpgmaker_game, run_sync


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


def _write_terms(bridge, terms):
    path = app_modern.project_glossary_path(app_modern.Path(bridge._game["root"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"terms": terms}, ensure_ascii=False), encoding="utf-8")


def test_inconsistent_tab_lists_lines_that_lose_a_glossary_term(tmp_path, monkeypatch):
    cache = {"Talk to Elena now.": "Şimdi onunla konuş.", "Elena smiles.": "Elena gülümsüyor.",
             "Ask Elena first.": "Önce ona sor.", "Rivermoor is far.": "Nehirkır uzakta.",
             "Is Elena in Rivermoor?": "Elena Nehirkır'da mı?", "Save": "Kaydet", "save": "kurtar"}
    bridge, path = _bridge_with_cache(tmp_path, monkeypatch, cache)
    assert all(g.get("kind") != "term" for g in bridge.editor_inconsistent("ollama")), "sözlük yokken terim grubu yok"
    _write_terms(bridge, {"Elena": "Elena", "Rivermoor": "Rivermoor"})
    groups = bridge.editor_inconsistent("ollama")
    terms = [g for g in groups if g.get("kind") == "term"]
    assert [(g["key"], g["target"], g["count"]) for g in terms] == [("Elena", "Elena", 2), ("Rivermoor", "Rivermoor", 2)]
    assert {x["src"] for x in terms[0]["items"]} == {"Talk to Elena now.", "Ask Elena first."}
    assert groups[:2] == terms and len(groups) == 3, "terim grupları önce, sonra aynı cümlenin farklı çevirileri"
    _write_terms(bridge, {"Elena": "Elena"})
    assert [g["key"] for g in bridge.editor_inconsistent("ollama") if g.get("kind") == "term"] == ["Elena"], \
        "sözlük değişince yeniden hesaplanır"


def test_term_group_fix_sends_only_that_group(tmp_path, monkeypatch):
    cache = {"Talk to Elena now.": "Şimdi onunla konuş.", "Rivermoor is far.": "Nehirkır uzakta.", "Hi.": "Hi."}
    bridge, path = _bridge_with_cache(tmp_path, monkeypatch, cache)
    _write_terms(bridge, {"Elena": "Elena", "Rivermoor": "Rivermoor"})
    sent = []

    def fake_complete(provider, system, user, cfg):
        payload = json.loads(user)
        sent.extend(p["en"] for p in payload)
        return json.dumps([{"id": p["id"], "tr": "Şimdi Elena ile konuş."} for p in payload], ensure_ascii=False)

    monkeypatch.setattr(app_modern.prov, "llm_complete", fake_complete)
    monkeypatch.setattr(bridge, "_quality_provider", lambda: "openai")
    run_sync(bridge, "editor_fix_review", "ollama", ["Talk to Elena now."])
    assert sent == ["Talk to Elena now."], "yalnızca seçilen gruptaki satır gider"
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["Talk to Elena now."] == "Şimdi Elena ile konuş." and saved["Rivermoor is far."] == "Nehirkır uzakta."
    assert [g["key"] for g in bridge.editor_inconsistent("ollama") if g.get("kind") == "term"] == ["Rivermoor"]


def test_saved_bulk_changes_can_be_undone_step_by_step(tmp_path, monkeypatch):
    bridge, path = _bridge_with_cache(tmp_path, monkeypatch, {"Hi {name}": "Siz {name} gelin", "Go": "Siz gidin"})
    read = lambda: json.loads(path.read_text(encoding="utf-8"))
    assert bridge.editor_load("ollama")["undo"] == "" and not bridge.editor_undo("ollama")["ok"]
    bridge.editor_replace("ollama", "siz", "sen", apply=True)
    bridge.editor_save("ollama", {"Go": "Git", "New": "Yeni"})
    assert bridge.editor_load("ollama")["undo"] == "Elle düzenleme"
    assert bridge.editor_undo("ollama")["msg"] == "Geri alındı: Elle düzenleme (2 satır)"
    assert read() == {"Hi {name}": "sen {name} gelin", "Go": "sen gidin"}, "önbellekte olmayan satır silinir"
    assert bridge.editor_load("ollama")["undo"] == "Bul ve değiştir"
    bridge.editor_undo("ollama")
    assert read() == {"Hi {name}": "Siz {name} gelin", "Go": "Siz gidin"}
    assert bridge.editor_load("ollama")["undo"] == ""


def test_undo_leaves_lines_changed_later_alone_and_restores_review(tmp_path, monkeypatch):
    bridge, path = _bridge_with_cache(tmp_path, monkeypatch, {"Go": "Go", "Stay": "Kal"})
    review_file = app_modern.review_path_for(path)
    review_file.parent.mkdir(parents=True, exist_ok=True)
    review_file.write_text(json.dumps(["Go"]), encoding="utf-8")
    bridge.editor_save("ollama", {"Go": "Git", "Stay": "Dur"})
    assert not review_file.exists()
    cache = json.loads(path.read_text(encoding="utf-8"))
    cache["Stay"] = "Bekle"                                           # sonradan yeni çeviri geldi
    path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    assert bridge.editor_undo("ollama")["msg"].endswith("(1 satır)")
    assert json.loads(path.read_text(encoding="utf-8")) == {"Go": "Go", "Stay": "Bekle"}
    assert json.loads(review_file.read_text(encoding="utf-8")) == ["Go"], "inceleme listesi geri gelir"


def test_undo_history_is_capped(tmp_path, monkeypatch):
    bridge, path = _bridge_with_cache(tmp_path, monkeypatch, {"A": "a"})
    monkeypatch.setattr(app_modern, "UNDO_STEPS", 3)
    for i in range(5):
        bridge.editor_save("ollama", {"A": f"a{i}"})
    history = json.loads(app_modern.undo_path_for(path).read_text(encoding="utf-8"))
    assert [h["lines"]["A"][1] for h in history] == ["a2", "a3", "a4"]
    monkeypatch.setattr(app_modern, "UNDO_LINES", 1)
    bridge.editor_save("ollama", {"A": "b", "B": "c"})
    assert len(json.loads(app_modern.undo_path_for(path).read_text(encoding="utf-8"))) == 1, "en yeni adım hep kalır"
