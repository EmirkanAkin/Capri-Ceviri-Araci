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


def test_short_line_engine_can_be_chosen(tmp_path, monkeypatch):
    import app_modern
    import engine_common
    import gpu_runtime
    import local_llm
    from test_app import make_bridge
    bridge = make_bridge(tmp_path, monkeypatch, model="gemini", hybrid=True)
    ready = {"opus": False, "nllb": True}
    monkeypatch.setattr(app_modern.prov, "get_offline_model_status", lambda kind: {"is_ready": ready[kind], "backend": "ct2", "dir": str(tmp_path)})
    monkeypatch.setattr(gpu_runtime, "ct2_ready", lambda: True)
    made = []

    class FakeEngine:
        def __init__(self, **kw):
            made.append(("offline", kw["model_kind"]))

        def translate_batch(self, lines):
            return {x: "TR " + x for x in lines}

        def unload_model(self):
            pass

    monkeypatch.setattr(engine_common, "TranslationEngine", FakeEngine)
    monkeypatch.setattr(engine_common, "make_llm_engine",
                        lambda kind, model, host, *a, **k: made.append((kind, model, host)) or FakeEngine(model_kind=kind))
    bridge._short_translator()(["Yes"])
    assert made[0] == ("offline", "nllb"), "auto: OPUS-MT yoksa NLLB"
    bridge.update_settings({"hybrid_engine": "opus"})
    assert bridge._short_translator() is None, "seçilen OPUS-MT hazır değil: bulut çevirir"
    assert any("OPUS-MT" in str(p) and "hazır değil" in str(p) for _e, p in bridge._ui.events), "günlüğe yazılır"

    bridge.update_settings({"hybrid_engine": "local"})
    monkeypatch.setattr(local_llm, "server_exe", lambda: "llama-server.exe")
    monkeypatch.setattr(local_llm, "model_installed", lambda m: m == "fast-model")
    monkeypatch.setattr(bridge, "_local_model_id", lambda ocr=False: "fast-model" if ocr else "big-model")
    made.clear()
    assert bridge._short_translator()(["No"]) == {"No": "TR No"}
    assert made[0] == ("local", "fast-model", ""), "kısa satırlarda hızlı tek satır modeli"

    bridge.update_settings({"hybrid_engine": "ollama"})
    cfg = app_modern.prov.load_provider_config()
    monkeypatch.setattr(app_modern.prov, "load_provider_config",
                        lambda: type("C", (), {"ollama_host": "http://127.0.0.1:11434", "ollama_model": "demo-mt",
                                               "__getattr__": lambda s, n: getattr(cfg, n)})())
    monkeypatch.setattr(app_modern.prov, "test_ollama_service", lambda host: (False, [], "kapalı"))
    assert bridge._short_translator() is None
    monkeypatch.setattr(app_modern.prov, "test_ollama_service", lambda host: (True, ["demo-mt"], ""))
    made.clear()
    bridge._short_translator()(["Ok"])
    assert made[0] == ("ollama", "demo-mt", "http://127.0.0.1:11434")


def test_excluded_lines_wait_for_the_next_run():
    tp.begin(exclude={"b", "c"})
    assert tp.prepare(["a", "b", "c", "d"], None, {}) == ["a", "d"]
    plan = tp.end()
    assert (plan.skipped, plan.sent) == (2, 2)


def _renpy_game(root):
    game = root / "game"
    (game / "story").mkdir(parents=True)
    (root / "Demo.exe").write_bytes(b"")
    (game / "ch1.rpy").write_text('label ch1:\n    e "Welcome to the first chapter."\n', encoding="utf-8")
    (game / "story" / "ch2.rpy").write_text('label ch2:\n    e "The second chapter begins."\n', encoding="utf-8")
    (game / "story" / "ch2.rpyc").write_bytes(b"x" * 10)
    (game / "zz_turkish_autoload.rpy").write_text("# capri\n", encoding="utf-8")
    tl = game / "tl" / "Turkish"
    (tl / "story").mkdir(parents=True)
    block = 'translate Turkish {0}:\n\n    # e "{1}"\n    e ""\n\n'
    (tl / "ch1.rpy").write_text(block.format("a1", "Welcome to the first chapter.") + block.format("s1", "See you soon."),
                                encoding="utf-8")
    (tl / "story" / "ch2.rpy").write_text(block.format("b1", "The second chapter begins.")
                                          + block.format("s2", "See you soon."), encoding="utf-8")
    (tl / "common.rpy").write_text('translate Turkish strings:\n\n    old "Start game"\n    new ""\n', encoding="utf-8")
    return tl


def test_renpy_translates_only_the_chosen_script_files(tmp_path, monkeypatch):
    import engine_renpy
    import providers
    tl = _renpy_game(tmp_path)
    info = engine_renpy.analyze_game(tmp_path, log=lambda s: None)
    names = engine_renpy.script_names(info)
    assert [x["name"] for x in names] == ["ch1", "story/ch2"], "çeviri ve Capri dosyaları listelenmez"
    assert names[1]["size"] > 10, "kaynağı varsa onun boyutu"
    entries, _ = engine_renpy.collect_empty_entries(tl, {})
    outside = engine_renpy.sources_outside(entries, tl, {"ch1"}, {x["name"] for x in names})
    assert outside == {"The second chapter begins."}, "seçilen dosyada da geçen satır ve ortak metinler çevrilir"

    sent = []

    def fake_cloud(provider, missing, cache, cache_path, **kw):
        sent.append(sorted(missing))
        cache.update({m: "TR " + m for m in missing})
        return len(missing)

    monkeypatch.setattr(providers, "translate_with_cloud", fake_cloud)
    tp.begin(exclude=outside)
    engine_renpy.translate_templates(tl, tmp_path, tmp_path / "c.json", None, log=lambda s: None, model_kind="cohere")
    plan = tp.end()
    assert sent == [["See you soon.", "Start game", "Welcome to the first chapter."]]
    assert (plan.skipped, plan.sent) == (1, 3)
    ch2 = (tl / "story" / "ch2.rpy").read_text(encoding="utf-8")
    assert 'e "The second chapter begins."' + engine_renpy.PENDING_MARK in ch2 and 'e "TR See you soon."' in ch2
    engine_renpy.translate_templates(tl, tmp_path, tmp_path / "c.json", None, log=lambda s: None, model_kind="cohere")
    assert sent[1] == ["The second chapter begins."], "sonraki çeviride kalan dosya çevrilir"


def test_script_names_include_archived_scripts():
    import engine_renpy
    from pathlib import Path
    arch = engine_renpy.ArchiveInfo(Path("x.rpa"), "3.0", {"day1.rpyc": [(0, 500, b"")], "day1.rpy": [(0, 900, b"")],
                                                            "tl/turkish/day1.rpy": [(0, 1, b"")],
                                                            "images/bg.png": [(0, 5, b"")]}, 1, 1)
    info = type("I", (), {"game_dir": Path("does-not-exist"), "archives": [arch]})()
    assert engine_renpy.script_names(info) == [{"name": "day1", "size": 900}]


def test_bridge_partial_translation_pauses_with_the_rest_pending(tmp_path, monkeypatch):
    from test_app import make_bridge, run_sync
    _renpy_game(tmp_path / "g")
    bridge = make_bridge(tmp_path, monkeypatch, model="gemini")
    bridge._select_game(str(tmp_path / "g"))
    monkeypatch.setattr(bridge, "_check_model_ready", lambda kind: None)
    seen = {}

    def fake_renpy(game, failed):
        seen["only"] = game.get("only_files")
        tp.current().exclude = {"x", "y"}
        tp.prepare(["a", "x", "y"], None, {})
        return 1

    monkeypatch.setattr(bridge, "_translate_renpy", fake_renpy)
    assert [x["name"] for x in bridge.translatable_files()] == ["ch1", "story/ch2"]
    run_sync(bridge, "translate", 0, ["ch1"])
    entry = bridge._library.get(bridge._game["root"])
    assert seen["only"] == ["ch1"]
    assert entry["status"] == "paused" and (entry["paused_done"], entry["paused_total"]) == (1, 3)
    assert entry["last_action"] == "Seçilen dosyalar çevrildi"
    assert "only_files" not in bridge._game, "seçim bir sonraki çeviriye taşınmaz"


def _rpgm_two_maps(root):
    import json as _json
    from test_app import make_rpgmaker_game
    make_rpgmaker_game(root)
    data = root / "www" / "data"
    events = [None, {"pages": [{"list": [
        {"code": 101, "parameters": ["", 0, 0, 2, ""]},
        {"code": 401, "parameters": ["The forest is quiet tonight."]},
        {"code": 401, "parameters": ["The king is waiting for you."]},
        {"code": 0, "parameters": []}]}]}]
    (data / "Map002.json").write_text(_json.dumps({"events": events}), encoding="utf-8")
    (data / "MapInfos.json").write_text(_json.dumps([None, {"id": 1, "name": "Village"}, {"id": 2, "name": "Forest"}]),
                                        encoding="utf-8")
    return root


def test_rpgmaker_files_are_listed_with_map_names(tmp_path, monkeypatch):
    from test_app import make_bridge
    _rpgm_two_maps(tmp_path / "g")
    bridge = make_bridge(tmp_path, monkeypatch, model="ollama")
    bridge._select_game(str(tmp_path / "g"))
    files = bridge.translatable_files()
    maps = [f for f in files if f["name"].startswith("Map")]
    assert maps == [{"name": "Map001.json", "lines": 2, "label": "Village"},
                    {"name": "Map002.json", "lines": 1, "label": "Forest"}]


def test_rpgmaker_translates_only_the_chosen_maps(tmp_path, monkeypatch, fake_ollama):
    import app_modern
    import providers
    from test_app import make_bridge, run_sync
    root = _rpgm_two_maps(tmp_path / "g")
    bridge = make_bridge(tmp_path, monkeypatch, model="ollama")
    monkeypatch.setattr(app_modern.prov, "load_provider_config", lambda: providers.ProviderConfig(ollama_host=fake_ollama))
    bridge._select_game(str(root))
    run_sync(bridge, "translate", 0, ["Map001.json"])
    cache = json.loads(bridge._cache_path().read_text(encoding="utf-8"))
    village = "Welcome to our village, traveler.\nThe king is waiting for you."
    forest_msg = "The forest is quiet tonight.\nThe king is waiting for you."
    assert village in cache and forest_msg not in cache, "seçilmeyen haritanın mesajı sonraya kalır"
    entry = bridge._library.get(bridge._game["root"])
    assert entry["status"] == "paused" and entry["last_action"] == "Seçilen dosyalar çevrildi"
    forest = json.loads((root / "www" / "data" / "Map002.json").read_text(encoding="utf-8"))
    texts = [c["parameters"][0] for c in forest["events"][1]["pages"][0]["list"] if c["code"] == 401]
    assert texts[0] == "The forest is quiet tonight.", "oyunda özgün kalır"
    run_sync(bridge, "translate")
    cache = json.loads(bridge._cache_path().read_text(encoding="utf-8"))
    assert forest_msg in cache
    assert bridge._library.get(bridge._game["root"])["status"] == "translated"


def test_partial_translation_cost_question_says_it_is_an_upper_bound(tmp_path, monkeypatch):
    import app_modern
    from test_app import make_bridge, run_sync
    _renpy_game(tmp_path / "g")
    bridge = make_bridge(tmp_path, monkeypatch, model="openai")
    bridge._select_game(str(tmp_path / "g"))
    bridge._game["analysis"] = {"engine": "renpy"}
    monkeypatch.setattr(bridge, "_check_model_ready", lambda kind: None)
    monkeypatch.setattr(bridge, "_wait_for_analysis", lambda: None)
    monkeypatch.setattr(bridge, "_estimate", lambda game: {"cost": {"usd": 9.5}, "pending": 40000, "seconds": 100})
    asked = []
    monkeypatch.setattr(bridge, "_ask", lambda title, text, timeout=300.0: asked.append(text) or False)
    ran = []
    monkeypatch.setattr(bridge, "_translate_renpy", lambda game, failed: ran.append(1) or 0)
    run_sync(bridge, "translate", 0, ["ch1"])
    assert asked and asked[0].startswith("Oyunun tamamı") and "9.50 $" in asked[0]
    assert not ran, "hayır denince çeviri başlamaz"
    asked.clear()
    run_sync(bridge, "translate")
    assert asked[0].startswith("Bu çeviri")
    assert app_modern.COST_CONFIRM_USD <= 9.5
