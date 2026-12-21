"""
Özellik testleri: bulut çevirisi, iptal/devam, paralel Gemini,
çeviri editörü, inceleme raporu, sözlük editörü, JSON çevirici ve yama paylaşımı.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import app_modern
import providers
from test_app import make_bridge, make_rpgmaker_game, run_sync


def notices(bridge):
    return [d for e, d in bridge._ui.events if e == "notify"]


def map_lines(game):
    return json.loads((game / "www/data/Map001.json").read_text(encoding="utf-8"))["events"][1]["pages"][0]["list"]


class _FakeCloud(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "text" in body:  # DeepL
            out = {"translations": [{"text": "TR " + t} for t in body["text"]]}
        else:  # OpenAI
            items = json.loads(body["messages"][1]["content"].split("\n", 1)[1])
            out = {"choices": [{"message": {"content": json.dumps({"translations": [f"TR {x}" for x in items]})}}]}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture
def fake_cloud(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), _FakeCloud)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(providers, "OPENAI_URL", base + "/openai")
    monkeypatch.setattr(providers, "DEEPL_URLS", {"free": base + "/deepl", "pro": base + "/deepl"})
    yield base
    server.shutdown()


def test_cloud_model_without_key_is_reported(tmp_path, monkeypatch):
    game = make_rpgmaker_game(tmp_path / "game")
    bridge = make_bridge(tmp_path, monkeypatch, model="deepl")
    monkeypatch.setattr(app_modern.prov, "load_provider_config", lambda: providers.ProviderConfig(deepl_key=""))
    bridge._select_game(str(game))
    run_sync(bridge, "translate")
    assert any("API anahtarı yok" in n["text"] for n in notices(bridge))
    assert map_lines(game)[1]["parameters"][0].startswith("Welcome")


def test_cloud_translation_keeps_tags_and_caches(tmp_path, fake_cloud):
    cfg = providers.ProviderConfig(openai_key="k", deepl_key="k:fx")
    for provider in ("openai", "deepl"):
        cache, failed = {}, set()
        path = tmp_path / f"{provider}.json"
        providers.translate_with_cloud(provider, ["Hello {0}", "Open the [door]"], cache, path, cfg,
                                       log=lambda s: None, failed_out=failed)
        assert cache["Hello {0}"] == "TR Hello {0}" and not failed
        assert json.loads(path.read_text(encoding="utf-8"))["Open the [door]"] == "TR Open the [door]"
    assert providers.placeholders_valid("Hi {0} \\C[1]", "Selam \\C[1] {0}")
    assert not providers.placeholders_valid("Hi {0}", "Selam")


def test_cloud_failed_lines_get_a_second_round_and_a_reason(tmp_path, monkeypatch):
    """İlk turda düşen satır küçük partilerle bir kez daha istenir; yine düşerse nedeni günlükte yazar."""
    for heals in (True, False):
        phase, logs = [1], []

        def batch(provider, items, system, cfg):
            if "flaky" in items and (phase[0] == 1 or not heals):
                return None                                    # satır sayısı tutmayan yanıt
            return [f"TR {s}" for s in items]

        def log(line):
            logs.append(line)
            phase[0] = 2 if "küçük partilerle" in line else phase[0]

        monkeypatch.setattr(providers, "_llm_batch", batch)
        monkeypatch.setattr(providers.time, "sleep", lambda s: None)
        cache, failed = {}, set()
        lines = [f"line {i}" for i in range(45)] + ["flaky"]
        providers.translate_with_cloud("openai", lines, cache, tmp_path / "c.json",
                                       providers.ProviderConfig(openai_key="k"), log=log, failed_out=failed)
        assert cache["line 0"] == "TR line 0"
        if heals:
            assert not failed and cache["flaky"] == "TR flaky" and any("1/1 satır kurtarıldı" in s for s in logs)
        else:
            assert failed == {"flaky"} and any("geçersiz yanıt: 1" in s for s in logs), logs[-2:]
            assert "flaky" not in json.loads((tmp_path / "c.json").read_text(encoding="utf-8"))


def test_rpgmaker_end_to_end_with_openai(tmp_path, monkeypatch, fake_cloud):
    game = make_rpgmaker_game(tmp_path / "game")
    bridge = make_bridge(tmp_path, monkeypatch, model="openai")
    monkeypatch.setattr(app_modern.prov, "load_provider_config", lambda: providers.ProviderConfig(openai_key="k"))
    bridge._select_game(str(game))
    run_sync(bridge, "translate")
    assert map_lines(game)[1]["parameters"][0] == "TR Welcome to our village, traveler."


def test_cancel_keeps_progress_and_marks_paused(tmp_path, monkeypatch, fake_cloud):
    game = make_rpgmaker_game(tmp_path / "game")
    bridge = make_bridge(tmp_path, monkeypatch, model="openai")
    monkeypatch.setattr(app_modern.prov, "load_provider_config", lambda: providers.ProviderConfig(openai_key="k"))
    bridge._select_game(str(game))
    original_progress = bridge._progress

    def progress_then_cancel(done, total):
        bridge._cancel.set()  # ilk parti bitince kullanıcı "Durdur"a bastı
        original_progress(done, total)

    bridge._progress = progress_then_cancel
    run_sync(bridge, "translate")
    assert bridge._library.get(game)["status"] == "paused"
    assert json.loads(bridge._cache_path().read_text(encoding="utf-8")), "iptalde çeviriler önbellekte kalmalı"
    assert any(n["title"] == "Çeviri durduruldu" for n in notices(bridge))
    assert map_lines(game)[2]["parameters"][0] == "The king is waiting for you.", "iptalde oyuna yarım yazılmamalı"


def test_gemini_parallel_workers_use_all_keys(tmp_path, monkeypatch):
    import engine_renpy
    used = []

    class Resp:
        def __init__(self, items):
            text = json.dumps([f"TR {x}" for x in items])
            self.data = json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return self.data

    def fake_urlopen(req, timeout=0):
        used.append(req.headers.get("X-goog-api-key"))
        threading.Event().wait(0.003)          # gerçek istek gibi biraz sürer: işçiler ortak kuyruğu paylaşır
        prompt = json.loads(req.data)["contents"][0]["parts"][0]["text"]
        return Resp(json.loads(prompt[prompt.index("\n[") + 1:]))

    monkeypatch.setattr(engine_renpy.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(engine_renpy, "load_gemini_api_keys", lambda: ["key-a", "key-b", "key-c"])
    monkeypatch.setattr(engine_renpy.time, "sleep", lambda s: None)
    missing = [f"Line number {i}" for i in range(400)]
    cache = {}
    engine_renpy.translate_with_gemini(missing, cache, tmp_path / "g.json", "key-a", log=lambda s: None)
    assert all(cache[m] == f"TR {m}" for m in missing)
    assert set(used) == {"key-a", "key-b", "key-c"}


def test_editor_save_and_apply_rpgmaker(tmp_path, monkeypatch, fake_ollama):
    game = make_rpgmaker_game(tmp_path / "game")
    bridge = make_bridge(tmp_path, monkeypatch, model="ollama")
    monkeypatch.setattr(app_modern.prov, "load_provider_config", lambda: providers.ProviderConfig(ollama_host=fake_ollama))
    bridge._select_game(str(game))
    run_sync(bridge, "translate")
    src = "Welcome to our village, traveler.\nThe king is waiting for you."
    data = bridge.editor_load("ollama", query="king")
    assert data["total"] == 1 and data["items"][0]["src"] == src, "mesaj editörde tek birim"
    assert not bridge.editor_save("ollama", {src: "Hoş geldin.\nKral bekliyor {0}"})["ok"], "fazla etiket reddedilmeli"
    assert bridge.editor_save("ollama", {src: "Köyümüze hoş geldin, yolcu.\nKral seni bekliyor."})["ok"]
    run_sync(bridge, "editor_apply", "ollama")
    lines = map_lines(game)
    assert lines[1]["parameters"][0] == "Köyümüze hoş geldin, yolcu."
    assert lines[2]["parameters"][0] == "Kral seni bekliyor."


def test_review_report_lists_failed_lines(tmp_path, monkeypatch):
    bridge = make_bridge(tmp_path, monkeypatch, model="gemini")
    bridge._select_game(str(make_rpgmaker_game(tmp_path / "game")))
    cache_path = bridge._cache_path()
    app_modern._write_json(cache_path, {"Good line": "İyi satır"})
    bridge._record_review(cache_path, {"Broken line"})
    data = bridge.editor_load("gemini", only_review=True)
    assert [i["src"] for i in data["items"]] == ["Broken line"]
    assert bridge.editor_sources()[0]["review"] == 1
    bridge.editor_save("gemini", {"Broken line": "Bozuk satır"})
    assert bridge.editor_sources()[0]["review"] == 0


def test_glossary_roundtrip_keeps_meta(tmp_path, monkeypatch):
    bridge = make_bridge(tmp_path, monkeypatch)
    monkeypatch.setattr(app_modern, "GLOSSARY_DIR", tmp_path)
    (tmp_path / "glossary_nsfw.json").write_text(json.dumps({"_aciklama": "not", "a": "b"}), encoding="utf-8")
    assert bridge.glossary_load("nsfw") == [["a", "b"]]
    assert bridge.glossary_save("nsfw", [["x", "y"], ["", "boş"]])["count"] == 1
    assert json.loads((tmp_path / "glossary_nsfw.json").read_text(encoding="utf-8")) == {"_aciklama": "not", "x": "y"}


def test_json_translator_page(tmp_path, monkeypatch, fake_ollama):
    bridge = make_bridge(tmp_path, monkeypatch, model="ollama")
    monkeypatch.setattr(app_modern.prov, "load_provider_config", lambda: providers.ProviderConfig(ollama_host=fake_ollama))
    src = tmp_path / "ui_strings.json"
    src.write_text(json.dumps({"menu": {"start": "Start the adventure", "quit": "Quit game"}, "id": "btn_01"}), encoding="utf-8")
    run_sync(bridge, "json_translate", str(src), "")
    out = json.loads((tmp_path / "ui_strings_tr.json").read_text(encoding="utf-8"))
    assert out["menu"]["start"] == "TR(Start the adventure)"
    assert json.loads(src.read_text(encoding="utf-8"))["menu"]["start"] == "Start the adventure"


def test_patch_export_import(tmp_path, monkeypatch):
    bridge = make_bridge(tmp_path, monkeypatch, model="gemini")
    bridge._select_game(str(make_rpgmaker_game(tmp_path / "game")))
    app_modern._write_json(bridge._cache_path(), {"Hello": "Merhaba"})
    target = tmp_path / "demo.capripatch"

    class Win:
        def create_file_dialog(self, kind, **kw):
            return str(target) if kw.get("save_filename") else [str(target)]

    bridge._window = Win()
    assert bridge.export_patch() == str(target)
    app_modern._write_json(bridge._cache_path(), {})
    assert bridge.import_patch() is True
    assert json.loads(bridge._cache_path().read_text(encoding="utf-8")) == {"Hello": "Merhaba"}


def test_open_project_does_not_reanalyze(tmp_path, monkeypatch):
    bridge = make_bridge(tmp_path, monkeypatch)
    bridge._select_game(str(make_rpgmaker_game(tmp_path / "game")))
    run_sync(bridge, "analyze")
    calls = []
    original = bridge._analyze_rpgmaker
    monkeypatch.setattr(bridge, "_analyze_rpgmaker", lambda game: calls.append(1) or original(game))
    assert bridge.analyze() is True and not calls, "analiz sonucu varken tekrar analiz edilmemeli"
    run_sync(bridge, "analyze", True)
    assert len(calls) == 1


def test_csv_roundtrip_takes_only_safe_edits_for_this_game(tmp_path, monkeypatch):
    """Excel'de düzeltilen tablo geri alınır: yalnızca oyunda olan satırlar, etiket kuralına uyanlar; ayraç kendiliğinden."""
    import patch_safety
    cache = {"Hello, [mc]!": "Merhaba, [mc]!", 'She said "hi"; then left.': "Selam dedi; sonra gitti.",
             "Save": "Kaydet"}
    text = patch_safety.csv_export(cache, ["Load"])
    assert text.startswith("﻿Kaynak;Çeviri;İncelenmeli\r\n")
    edited = (text.replace("Merhaba, [mc]!", "Selam, [mc]!")
                  .replace("Selam dedi; sonra gitti.", "Merhaba dedi; sonra gitti {a=https://x.y}link{/a}")
                  .replace(";Kaydet;", ";Kaydet;") + "Unknown line;Bilinmeyen;\r\nLoad;Yükle;\r\n")
    result = patch_safety.csv_import(edited, cache, set(cache) | {"Load"}, "renpy")
    assert result["changes"] == {"Hello, [mc]!": "Selam, [mc]!", "Load": "Yükle"}
    assert result["rejected"] == 1 and result["unknown"] == 1 and result["unchanged"] >= 1
    comma = 'Source,Translation\r\n"Hello, [mc]!","Hey, [mc]!"\r\n'
    assert patch_safety.csv_import(comma, cache, set(cache), "renpy")["changes"] == {"Hello, [mc]!": "Hey, [mc]!"}


def test_csv_import_through_the_bridge_updates_cache_and_review(tmp_path, monkeypatch):
    import json
    import app_modern
    bridge = make_bridge(tmp_path, monkeypatch) if "make_bridge" in globals() else None
    if bridge is None:
        import pytest
        pytest.skip("köprü yardımcısı yok")
    game = tmp_path / "g"
    game.mkdir()
    bridge._game = {"root": str(game), "type": "rpgmaker", "title": "Örnek"}
    path = bridge._cache_path("gemini")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"Hello": "Merhaba"}), encoding="utf-8")
    app_modern.review_path_for(path).parent.mkdir(parents=True, exist_ok=True)
    app_modern.review_path_for(path).write_text(json.dumps(["Hello", "Bye"]), encoding="utf-8")
    csv_file = tmp_path / "t.csv"
    csv_file.write_bytes("Kaynak;Çeviri\r\nHello;Selam\r\nBye;Hoşça kal\r\n".encode("cp1254"))   # Excel'in ANSI kaydı
    assert bridge._apply_csv_file(csv_file, "gemini")
    assert json.loads(path.read_text(encoding="utf-8")) == {"Hello": "Selam", "Bye": "Hoşça kal"}
    assert not app_modern.review_path_for(path).exists()


def test_lost_game_terms_are_flagged_for_review(tmp_path, monkeypatch):
    """Karakter/yer adı kaynakta var, çeviride yoksa satır incelenmeye düşer; ekli hâli ("Elena'ya") sorun değildir."""
    import json
    import app_modern
    cache = {"Elena smiled.": "Elena gülümsedi.", "Talk to Elena now.": "Şimdi Helen ile konuş.",
             "Give it to Elena.": "Onu Elena'ya ver.", "Go to Rivermoor.": "Nehirbayır'a git.",
             "Rivermoor is far.": "Nehir köyü uzak.", "the elena flower": "elena çiçeği", "Bye": "Bye"}
    terms = {"Elena": "Elena", "Rivermoor": "Nehirbayır", "ab": "x", "Ghost": ""}
    assert sorted(app_modern.term_inconsistencies(cache, terms)) == ["Rivermoor is far.", "Talk to Elena now."]
    bridge = make_bridge(tmp_path, monkeypatch)
    path = tmp_path / "c.json"
    path.write_text(json.dumps(cache), encoding="utf-8")
    bridge._record_review(path, {"Bye"}, terms)
    review = json.loads(app_modern.review_path_for(path).read_text(encoding="utf-8"))
    assert review == ["Bye", "Rivermoor is far.", "Talk to Elena now."]


def test_diagnostics_package_has_log_info_and_no_secrets(tmp_path, monkeypatch):
    import json
    import zipfile
    import app_modern
    bridge = make_bridge(tmp_path, monkeypatch)
    bridge._settings["openai_key_test"] = "sk-GIZLI"
    log = app_modern.DATA_DIR / "capri.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_bytes(("x" * 3_000_000 + "\nson satır\n").encode("utf-8"))
    target = bridge._write_diagnostics(tmp_path / "out" / "tani.zip")
    with zipfile.ZipFile(target) as archive:
        names = set(archive.namelist())
        settings = json.loads(archive.read("ayarlar.json"))
        tail = archive.read("capri.log").decode("utf-8")
        info = archive.read("bilgi.txt").decode("utf-8")
    assert names == {"bilgi.txt", "ayarlar.json", "capri.log"}
    assert settings["openai_key_test"] == "<gizli>" and settings["quality_pass"] is False
    assert tail.endswith("son satır\n") and len(tail) <= 2_000_000
    assert info.startswith(f"Capri {app_modern.APP_VERSION}")


def test_diagnostics_hide_the_windows_user_folder(tmp_path, monkeypatch):
    import json
    import zipfile
    from pathlib import Path as _P
    import app_modern
    bridge = make_bridge(tmp_path, monkeypatch)
    home = str(_P.home())
    bridge._settings["scan_folders"] = [home + "/Games"]
    log = app_modern.DATA_DIR / "capri.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_bytes(f"Oyun açıldı: {home}/Desktop/Oyun ve {json.dumps(home)}".encode("utf-8"))
    target = bridge._write_diagnostics(tmp_path / "t.zip")
    with zipfile.ZipFile(target) as archive:
        everything = b"".join(archive.read(n) for n in archive.namelist()).decode("utf-8")
    assert _P.home().name not in everything and "%USERPROFILE%" in everything


def test_diagnostics_include_project_checks(tmp_path, monkeypatch):
    import zipfile
    bridge = make_bridge(tmp_path, monkeypatch)
    root = tmp_path / "Oyun"
    root.mkdir()
    bridge._library.upsert(root, status="translated", last_action="Çeviri tamamlandı", runtime_missing="ğ")
    bridge._game = {"root": str(root), "type": "renpy", "title": "Oyun",
                    "analysis": {"lines": 10, "notes": ["not"], "advice": [],
                                 "runtime_errors": [{"file": "game/tl/Turkish/a.rpy", "line": 3, "message": "NameError"}]},
                    "compile_check": {"ran": True, "ok": True, "reverted": 1, "errors": []}}
    target = bridge._write_diagnostics(tmp_path / "t.zip")
    with zipfile.ZipFile(target) as archive:
        info = archive.read("bilgi.txt").decode("utf-8")
    assert "Oyun içi hata: game/tl/Turkish/a.rpy:3 NameError" in info
    assert "geri alınan=1" in info and "kutu görünen harfler: ğ" in info


def test_ocr_history_keeps_last_distinct_translations(tmp_path, monkeypatch):
    bridge = make_bridge(tmp_path, monkeypatch)
    for i in range(60):
        bridge._remember_ocr(f"line {i}", f"satır {i}")
        bridge._remember_ocr(f"line {i}", f"satır {i}")          # aynı altyazı art arda yazılmaz
    history = bridge.ocr_history()
    assert len(history) == 50 and history[0]["src"] == "line 59" and history[-1]["src"] == "line 10"
    assert bridge.ocr_history_clear() and bridge.ocr_history() == []


def test_cloud_network_failure_is_not_split_and_comes_back_in_the_second_round(tmp_path, monkeypatch):
    import requests
    phase, first_round = [1], []

    def batch(provider, items, system, cfg):
        if phase[0] == 1:
            first_round.append(len(items))
            raise requests.ConnectionError("bağlantı yok")
        return [f"TR {s}" for s in items]

    def log(line):
        phase[0] = 2 if "küçük partilerle" in line else phase[0]

    monkeypatch.setattr(providers, "_llm_batch", batch)
    monkeypatch.setattr(providers.time, "sleep", lambda s: None)
    cache, failed = {}, set()
    providers.translate_with_cloud("openai", [f"line {i}" for i in range(40)], cache, tmp_path / "c.json",
                                   providers.ProviderConfig(openai_key="k"), log=log, failed_out=failed)
    assert first_round == [40, 40, 40], "3 deneme, bölme yok"
    assert not failed and cache["line 39"] == "TR line 39"


def test_cloud_batches_are_sent_in_parallel_and_stop_is_honoured(tmp_path, monkeypatch):
    import time
    import threading
    lock, active, peak, sent = threading.Lock(), [0], [0], []

    def batch(provider, items, system, cfg):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
            sent.append(items[0])
        time.sleep(0.05)
        with lock:
            active[0] -= 1
        return [f"TR {s}" for s in items]

    monkeypatch.setattr(providers, "_llm_batch", batch)
    lines = [f"line {i}" for i in range(400)]                     # 10 parti
    cache = {}
    providers.translate_with_cloud("openai", lines, cache, tmp_path / "c.json", providers.ProviderConfig(openai_key="k"),
                                   log=lambda s: None)
    assert peak[0] == providers.cloud_parallel("openai") > 1 and cache["line 399"] == "TR line 399"
    assert providers.cloud_parallel("custom") == 1, "kendi sunucusuna tek istek"

    sent.clear()

    class Stop(Exception):
        pass

    def progress(done, total):
        raise Stop()

    try:
        providers.translate_with_cloud("openai", [f"other {i}" for i in range(400)], {}, tmp_path / "d.json",
                                       providers.ProviderConfig(openai_key="k"), log=lambda s: None, progress=progress)
    except Stop:
        pass
    time.sleep(0.2)
    assert len(sent) <= 1 + 2 * providers.cloud_parallel("openai"), "durdurunca sıradaki partiler gönderilmez"


def test_running_game_is_found_by_its_folder(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    import game_scanner
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"], creationflags=0x08000000)
    try:
        import time
        deadline = time.time() + 5
        found = []
        while time.time() < deadline and not found:
            found = game_scanner.running_under(Path(sys.executable).parent)
        assert Path(sys.executable).name.lower() in [n.lower() for n in found]
        assert game_scanner.running_under(tmp_path) == []
    finally:
        child.kill()


def test_translation_done_while_game_is_open_tells_to_restart_it(tmp_path, monkeypatch):
    import game_scanner
    bridge = make_bridge(tmp_path, monkeypatch, model="openai")
    monkeypatch.setattr(game_scanner, "running_under", lambda root: ["Game.exe"])
    bridge._warn_if_running({"root": str(tmp_path)})
    assert any(n["title"] == "Oyun hâlâ açık" and "Game.exe" in n["text"] for n in notices(bridge))
    monkeypatch.setattr(game_scanner, "running_under", lambda root: [])
    before = len(notices(bridge))
    bridge._warn_if_running({"root": str(tmp_path)})
    assert len(notices(bridge)) == before


def test_time_estimate_knows_cloud_requests_run_in_parallel(tmp_path, monkeypatch):
    bridge = make_bridge(tmp_path, monkeypatch, model="openai")
    assert bridge._workers("openai") == providers.cloud_parallel("openai") == 3
    assert bridge._workers("custom") == 1 and bridge._workers("opus") == 1
