"""Çeviri planı: deneme sınırı, karma motor ve bağlam (önceki satırlar) bütün çeviri yollarında aynı kuralla."""
import json

import pytest

import translation_plan as tp
from languages import speaker_note


@pytest.fixture(autouse=True)
def _reset():
    tp.end()
    yield
    tp.end()


def test_limit_is_a_budget_across_calls_and_counts_skipped():
    tp.begin(limit=3)
    assert tp.prepare(["a", "b"], None, {}) == ["a", "b"]
    assert tp.prepare(["c", "d", "e"], None, {}) == ["c"]        # kalan hak 1
    plan = tp.end()
    assert plan.skipped == 2 and plan.limit == 0
    assert tp.prepare(["x", "y"], None, {}) == ["x", "y"], "plan bitince sınır yok"


def test_hybrid_translates_only_short_untagged_lines_and_saves_cache(tmp_path):
    seen = []
    tp.begin(short_translate=lambda lines: seen.extend(lines) or {s: s.upper() for s in lines})
    cache, path = {}, tmp_path / "c.json"
    missing = ["Save", "Load game", "Welcome back, traveler. It's late.", "{b}Exit{/b}", "Options"]
    left = tp.prepare(missing, missing, cache, path)
    assert seen == ["Save", "Load game", "Options"]
    assert left == ["Welcome back, traveler. It's late.", "{b}Exit{/b}"]
    assert json.loads(path.read_text(encoding="utf-8")) == {"Save": "SAVE", "Load game": "LOAD GAME", "Options": "OPTIONS"}
    assert tp.current().short_done == 3


def test_hybrid_failure_falls_back_to_main_engine():
    def broken(_lines):
        raise RuntimeError("model yok")
    tp.begin(short_translate=broken)
    logs = []
    assert tp.prepare(["Save"], None, {}, log=logs.append) == ["Save"] and "çalışmadı" in logs[0]


def test_context_note_lists_lines_before_the_batch_in_game_order():
    order = ["A", "B", "C", "D"]
    tp.begin()
    tp.prepare(["C", "D"], order, {})
    assert tp.context_note(["C", "D"]).endswith('["A", "B"]')
    assert tp.context_note(["A"]) == "" and tp.context_note([]) == ""
    note = speaker_note(["C"], {"C": "Elena"}, "tr")
    assert "Elena" in note and '["A", "B"]' in note, "konuşmacı ve bağlam aynı notta"
    assert '["A", "B"]' in speaker_note(["C"], None, "en") and "context only" in speaker_note(["C"], None, "en")


def test_short_line_rules():
    assert tp.is_short("Save") and tp.is_short("Load Game") and tp.is_short("HP")
    assert not tp.is_short("Go now. Hurry!") and not tp.is_short("[mc] wins") and not tp.is_short("one two three four")
    assert not tp.is_short("") and not tp.is_short("x" * 40)


def test_renpy_trial_marks_pending_lines_and_continues(tmp_path, monkeypatch):
    import engine_renpy
    from test_ct2 import _fake_ct2
    model = tmp_path / "m"
    model.mkdir()
    (model / "model.bin").write_bytes(b"x")
    monkeypatch.setitem(__import__("sys").modules, "torch", None)
    _fake_ct2(monkeypatch)
    tl = tmp_path / "tl" / "Turkish"
    tl.mkdir(parents=True)
    body = "".join(f'translate Turkish s{i}:\n\n    # e "line number {i} here"\n    e ""\n\n' for i in range(3))
    (tl / "a.rpy").write_text(body, encoding="utf-8")
    tp.begin(limit=1)
    engine_renpy.translate_templates(tl, model, tmp_path / "c.json", None, log=lambda s: None, model_kind="opus")
    assert tp.end().skipped == 2
    text = (tl / "a.rpy").read_text(encoding="utf-8")
    assert 'e "LINE NUMBER 0 HERE"' in text and text.count(engine_renpy.PENDING_MARK.strip()) == 2
    assert 'e "line number 1 here"' in text, "sırası gelmeyen satır oyunda boş görünmez"
    entries, _ = engine_renpy.collect_empty_entries(tl)
    assert [s for _p, _i, s in entries] == ["line number 1 here", "line number 2 here"]
    engine_renpy.translate_templates(tl, model, tmp_path / "c.json", None, log=lambda s: None, model_kind="opus")
    text = (tl / "a.rpy").read_text(encoding="utf-8")
    assert "capri:bekliyor" not in text and 'e "LINE NUMBER 2 HERE"' in text


def test_bridge_trial_then_resume(tmp_path, monkeypatch, fake_ollama):
    import app_modern
    import providers
    from test_app import make_bridge, make_rpgmaker_game, run_sync
    game = make_rpgmaker_game(tmp_path / "game")
    bridge = make_bridge(tmp_path, monkeypatch, model="ollama")
    monkeypatch.setattr(app_modern.prov, "load_provider_config", lambda: providers.ProviderConfig(ollama_host=fake_ollama))
    bridge._select_game(str(game))
    run_sync(bridge, "translate", 1)
    entry = bridge._library.get(str(game)) or bridge._library.get(bridge._game["root"])
    assert entry["status"] == "paused" and entry["paused_done"] == 1 and entry["paused_total"] > 1
    cache = json.loads(bridge._cache_path().read_text(encoding="utf-8"))
    assert sum(1 for k, v in cache.items() if v.startswith("TR(")) == 1
    run_sync(bridge, "translate")
    entry = bridge._library.get(bridge._game["root"])
    assert entry["status"] == "translated"
    assert bridge._short_translator() is None, "yerel motor seçiliyken karma motor devre dışı"


def test_short_translator_uses_a_ready_local_model_only_for_cloud_engines(tmp_path, monkeypatch):
    import app_modern
    import gpu_runtime
    from test_app import make_bridge
    bridge = make_bridge(tmp_path, monkeypatch, model="gemini")
    monkeypatch.setattr(app_modern.prov, "get_offline_model_status", lambda kind: {"is_ready": True, "backend": "ct2"})
    monkeypatch.setattr(gpu_runtime, "ct2_ready", lambda: True)
    assert bridge._short_translator() is None, "ayar kapalıyken yok"
    bridge.update_settings({"hybrid": True})
    assert callable(bridge._short_translator())
    monkeypatch.setattr(app_modern.prov, "get_offline_model_status", lambda kind: {"is_ready": False})
    assert bridge._short_translator() is None, "hazır yerel model yoksa ana motor çevirir"
