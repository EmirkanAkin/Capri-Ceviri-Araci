"""Deneme çevirisinden sonra "Kaldığı yerden devam et": sonuç, oyunun tek seferde çevrilmiş hâliyle birebir aynı olmalı.
Dosyaları yerinde değişen motorlarda denemede yazılan çeviriler yeniden kaynak sayılırsa satırlar iki kez çevrilir."""
import json

import pytest

import app_modern
import providers
import test_godot
import test_kag
import test_roadmap
import test_rpgmaker_mz
import test_ux
import test_wolf
from test_app import make_bridge, make_rpgmaker_game, run_sync


def _godot(root):
    root.parent.mkdir(parents=True, exist_ok=True)
    test_godot._game(root.parent, "godot4_demo.pck", root.name)


def _kirikiri(root):
    root.mkdir(parents=True)
    (root / "krkr.exe").write_bytes(b"MZ")
    text = "*start\r\n【アリス】\r\n「おはよう」[p]\r\n【アリス】\r\n「また明日ね」[p]\r\n"
    test_kag._xp3(root / "data.xp3", {"scenario/first.ks": text.encode("cp932"), "startup.tjs": b"// startup"})


GAMES = {"mv": make_rpgmaker_game, "mz": test_rpgmaker_mz.make_mz_game, "vxace": test_roadmap._vxace_game,
         "wolf": test_wolf._game, "godot": _godot, "tyrano": test_kag._tyrano_game, "kirikiri": _kirikiri,
         "unity": test_ux._unity_game}


TRIAL = {"wolf": 3}             # ilk satır etiketli: sahte çevirmen etiketi bozduğu için tek başına yazılmaz


def _files(root):
    def data(p):                 # Godot'nun override.cfg'sinde oyunun tam yolu yazar; boş satırın yeri önemsiz
        raw = p.read_bytes()
        return b"\n".join(raw.replace(root.as_posix().encode(), b"<oyun>").split()) if p.name == "override.cfg" else raw
    return {p.relative_to(root).as_posix(): data(p) for p in sorted(root.rglob("*"))
            if p.is_file() and not any("capri" in part.lower() and "backup" in part.lower() for part in p.parts)}


def _open(base, monkeypatch, fake_ollama, make, backup):
    base.mkdir()
    root = base / "Game"
    make(root)
    bridge = make_bridge(base, monkeypatch, model="ollama", backup=backup)
    monkeypatch.setattr(bridge, "_ask", lambda *a, **k: True)
    monkeypatch.setattr(app_modern.prov, "load_provider_config", lambda: providers.ProviderConfig(ollama_host=fake_ollama))
    before = _files(root)
    bridge._select_game(str(root))
    run_sync(bridge, "analyze")
    return bridge, root, before


@pytest.mark.parametrize("backup", [True, False], ids=["yedekli", "yedeksiz"])
@pytest.mark.parametrize("engine", list(GAMES))
def test_trial_then_resume_equals_a_single_run(tmp_path, monkeypatch, fake_ollama, engine, backup):
    bridge, root, before = _open(tmp_path / "once", monkeypatch, fake_ollama, GAMES[engine], backup)
    run_sync(bridge, "translate")
    wanted = _files(root)
    assert wanted != before, "oyuna çeviri yazıldı"

    bridge, root, before = _open(tmp_path / "twice", monkeypatch, fake_ollama, GAMES[engine], backup)
    run_sync(bridge, "translate", TRIAL.get(engine, 1))
    assert bridge._library.get(bridge._game["root"])["status"] == "paused"
    run_sync(bridge, "translate")
    assert bridge._library.get(bridge._game["root"])["status"] == "translated"
    cache = json.loads(bridge._cache_path().read_text(encoding="utf-8"))
    assert not [k for k in cache if "TR(" in k], "oyundaki çeviri kaynak sayılmaz"
    after = _files(root)
    assert sorted(after) == sorted(wanted)
    assert [name for name in wanted if after[name] != wanted[name]] == []
    if backup:
        run_sync(bridge, "restore_backup", "")
        assert _files(root) == before, "orijinale dönünce ilk dosyalar gelir"


@pytest.mark.parametrize("engine", ["mv", "mz", "tyrano", "unity"])        # metin dosyalı motorlar
def test_update_while_paused_keeps_the_new_files(tmp_path, monkeypatch, fake_ollama, engine):
    """Denemeden sonra mağaza güncellemesi: yeni dosyanın üzerine eski yedek yazılmaz, orijinale dönünce yenisi gelir."""
    bridge, root, before = _open(tmp_path / "g", monkeypatch, fake_ollama, GAMES[engine], True)
    run_sync(bridge, "translate", TRIAL.get(engine, 1))
    backup = app_modern.list_game_backups(root)[0]
    manifest = json.loads((backup.path / "manifest.json").read_text(encoding="utf-8"))
    for item in manifest["files"]:                     # güncelleme: yeni sürümün çevrilmemiş dosyaları
        (root / item["rel_path"]).write_bytes(before[item["rel_path"]] + b"\n")
    updated = _files(root)
    run_sync(bridge, "translate")
    assert bridge._library.get(bridge._game["root"])["files_changed_at"], "güncelleme fark edildi"
    assert bridge._library.get(bridge._game["root"])["status"] == "translated"
    run_sync(bridge, "restore_backup", "")
    assert _files(root) == updated


def _power_cut(bridge):
    """Yazma sürerken bilgisayar kapandı: kütüphanede "çevriliyor" kalır, açılışta "yarım kaldı"ya döner."""
    bridge._library.upsert(bridge._game["root"], status="translating", resume_stamp="")
    bridge._library.recover_interrupted()
    assert bridge._library.get(bridge._game["root"])["status"] == "paused"


@pytest.mark.parametrize("engine", list(GAMES))
def test_resume_after_a_power_cut_while_writing(tmp_path, monkeypatch, fake_ollama, engine):
    bridge, root, before = _open(tmp_path / "once", monkeypatch, fake_ollama, GAMES[engine], True)
    run_sync(bridge, "translate")
    wanted = _files(root)
    bridge, root, before = _open(tmp_path / "cut", monkeypatch, fake_ollama, GAMES[engine], True)
    run_sync(bridge, "translate", TRIAL.get(engine, 1))           # oyuna bir kısmı yazılmış hâl
    _power_cut(bridge)
    run_sync(bridge, "translate")
    assert _files(root) == wanted
    assert len(app_modern.list_game_backups(root)) == 1, "yarım dosyalar orijinal diye yedeklenmez"
    run_sync(bridge, "restore_backup", "")
    assert _files(root) == before


def test_update_after_a_power_cut_is_not_overwritten(tmp_path, monkeypatch, fake_ollama):
    import os
    import time
    bridge, root, before = _open(tmp_path / "g", monkeypatch, fake_ollama, GAMES["mv"], True)
    run_sync(bridge, "translate", 1)
    _power_cut(bridge)
    backup = app_modern.list_game_backups(root)[0]
    later = time.time() + app_modern.WRITE_WINDOW + 60
    for item in json.loads((backup.path / "manifest.json").read_text(encoding="utf-8"))["files"]:
        path = root / item["rel_path"]
        path.write_bytes(before[item["rel_path"]] + b"\n")
        os.utime(path, (later, later))
    updated = _files(root)
    run_sync(bridge, "translate")
    run_sync(bridge, "restore_backup", "")
    assert _files(root) == updated


def test_backup_cut_short_is_neither_listed_nor_restored(tmp_path):
    import backup_system
    (tmp_path / "a.txt").write_text("ilk", encoding="utf-8")
    first = backup_system.create_game_backup(tmp_path, "wolf", [tmp_path / "a.txt"], log=lambda m: None)
    (first / "manifest.json").unlink()                             # kopyalanırken bilgisayar kapandı
    (first / backup_system.UNFINISHED).touch()
    assert backup_system.list_game_backups(tmp_path) == []
    second = backup_system.create_game_backup(tmp_path, "wolf", [tmp_path / "a.txt"], log=lambda m: None)
    assert [b.path for b in backup_system.list_game_backups(tmp_path)] == [second]
    assert [p.name for p in (tmp_path / "_capri_backups").iterdir()] == [second.name], "yarım yedek yer kaplamaz"
    assert sorted(p.name for p in second.iterdir()) == ["a.txt", "manifest.json"]


def test_applying_edits_while_paused_is_not_taken_for_an_update(tmp_path, monkeypatch, fake_ollama):
    bridge, root, before = _open(tmp_path / "g", monkeypatch, fake_ollama, GAMES["tyrano"], True)
    run_sync(bridge, "translate", 1)
    run_sync(bridge, "editor_apply", "ollama")
    run_sync(bridge, "translate")
    entry = bridge._library.get(bridge._game["root"])
    assert entry["status"] == "translated" and not entry.get("files_changed_at")
    assert len(app_modern.list_game_backups(root)) == 1, "orijinal yedek geçerli kalır, çevirili dosyalar yedeklenmez"
    run_sync(bridge, "restore_backup", "")
    assert _files(root) == before


def test_two_backups_in_the_same_second_do_not_overwrite_each_other(tmp_path, monkeypatch):
    import backup_system
    monkeypatch.setattr(backup_system.time, "strftime", lambda fmt, *a: "20260101_000000")
    path = tmp_path / "a.txt"
    made = []
    for text in ("ilk", "ikinci"):
        path.write_text(text, encoding="utf-8")
        made.append(backup_system.create_game_backup(tmp_path, "wolf", [path], log=lambda m: None))
    assert [(b / "a.txt").read_text(encoding="utf-8") for b in made] == ["ilk", "ikinci"]


def test_adding_files_to_the_original_backup_keeps_it_the_oldest(tmp_path):
    import os
    import backup_system
    for name in ("a.txt", "b.txt"):
        (tmp_path / name).write_text(name, encoding="utf-8")
    for i in range(2):
        path = backup_system.create_game_backup(tmp_path, "wolf", [tmp_path / "a.txt"], log=lambda m: None)
        os.utime(path, (1000 + i, 1000 + i))
    original = backup_system.list_game_backups(tmp_path)[-1]
    assert backup_system.add_to_backup(original, tmp_path, [tmp_path / "b.txt"], lambda m: None) == 1
    assert backup_system.list_game_backups(tmp_path)[-1].path == original.path


def test_restore_while_the_game_is_open_touches_nothing(tmp_path, monkeypatch, fake_ollama):
    """Oyun bir dosyayı açık tutuyorsa geri yükleme yarıda kalmaz: hiçbir dosyaya dokunulmaz, ne yapılacağı söylenir."""
    bridge, root, before = _open(tmp_path / "g", monkeypatch, fake_ollama, GAMES["mv"], True)
    run_sync(bridge, "translate")
    translated = _files(root)
    errors = []
    monkeypatch.setattr(bridge, "_task_failed", lambda label, info, tone: errors.append((info["hint"], tone)))
    names = json.loads((app_modern.list_game_backups(root)[0].path / "manifest.json").read_text(encoding="utf-8"))["files"]
    with open(root / names[-1]["rel_path"], "rb"):
        run_sync(bridge, "restore_backup", "")
    assert _files(root) == translated and errors == [(app_modern.FILES_IN_USE, "warn")]
    run_sync(bridge, "restore_backup", "")
    assert _files(root) == before


def test_backup_stops_before_copying_when_the_disk_is_full(tmp_path, monkeypatch):
    import types
    import backup_system
    from user_errors import describe_error
    (tmp_path / "a.txt").write_text("ilk", encoding="utf-8")
    monkeypatch.setattr(backup_system.shutil, "disk_usage", lambda p: types.SimpleNamespace(free=1 << 20))
    monkeypatch.setattr(backup_system, "copy_durable", lambda *a: pytest.fail("kopyalama başlamamalı"))
    with pytest.raises(OSError) as error:
        backup_system.create_game_backup(tmp_path, "wolf", [tmp_path / "a.txt"], log=lambda m: None)
    assert describe_error(error.value)["title"] == "Diskte yer kalmadı"
    assert list((tmp_path / "_capri_backups").iterdir()) == []


def test_open_game_is_reported_before_the_translation_starts(tmp_path, monkeypatch, fake_ollama):
    import game_scanner
    bridge, root, _before = _open(tmp_path / "g", monkeypatch, fake_ollama, GAMES["mv"], True)
    notes = []
    monkeypatch.setattr(bridge, "_notify", lambda title, *a, **k: notes.append(title))
    monkeypatch.setattr(game_scanner, "running_under", lambda path: ["Game.exe"])
    run_sync(bridge, "translate")
    assert notes[0] == "Oyun açık" and "Oyun hâlâ açık" in notes


def _store_update(root, before):
    """Mağaza güncellemesi: çevrilen dosyaların yeni sürümü gelir. Güncel dosyaları döndürür."""
    import os
    import time
    backup = app_modern.list_game_backups(root)[-1]
    later = time.time() + 5
    for item in json.loads((backup.path / "manifest.json").read_text(encoding="utf-8"))["files"]:
        path = root / item["rel_path"]
        path.write_bytes(before[item["rel_path"]] + b"\n")
        os.utime(path, (later, later))
    return _files(root)


@pytest.mark.parametrize("noticed", ["analiz", "hemen"])
@pytest.mark.parametrize("engine", ["mv", "mz", "tyrano", "unity"])
def test_translating_again_after_an_update_uses_the_new_files(tmp_path, monkeypatch, fake_ollama, engine, noticed):
    bridge, root, before = _open(tmp_path / "g", monkeypatch, fake_ollama, GAMES[engine], True)
    errors = []
    monkeypatch.setattr(bridge, "_task_failed", lambda label, info, tone: errors.append(info))
    run_sync(bridge, "translate")
    updated = _store_update(root, before)
    if noticed == "analiz":
        run_sync(bridge, "analyze", True)
    run_sync(bridge, "translate")
    assert not errors, errors
    assert bridge._library.get(bridge._game["root"])["status"] == "translated"
    assert _files(root) != updated, "yeni sürüme çeviri yazıldı"
    run_sync(bridge, "restore_backup", "")
    assert _files(root) == updated, "eski sürümün dosyaları geri gelmez"


@pytest.mark.parametrize("trial", [0, 1], ids=["bitmis", "deneme"])
def test_applying_edits_after_an_update_does_not_bring_old_files_back(tmp_path, monkeypatch, fake_ollama, trial):
    bridge, root, before = _open(tmp_path / "g", monkeypatch, fake_ollama, GAMES["mv"], True)
    errors = []
    monkeypatch.setattr(bridge, "_task_failed", lambda label, info, tone: errors.append(info["hint"]))
    run_sync(bridge, "translate", trial)
    updated = _store_update(root, before)
    run_sync(bridge, "editor_apply", "ollama")
    assert _files(root) == updated and "güncellenmiş" in errors[0]
    run_sync(bridge, "translate")
    assert _files(root) != updated and len(errors) == 1
    run_sync(bridge, "restore_backup", "")
    assert _files(root) == updated


@pytest.mark.parametrize("restore_first", [False, True], ids=["cevir", "orijinale-don"])
@pytest.mark.parametrize("trial", [0, 1], ids=["bitmis", "deneme"])
def test_update_that_replaces_only_some_files(tmp_path, monkeypatch, fake_ollama, trial, restore_first):
    """Güncelleme tek bir haritayı değiştirdi: öbür haritadaki eski çeviri kaynak sayılmaz, orijinali yedeklenir."""
    import os
    import time

    def two_maps(root):
        make_rpgmaker_game(root)
        first = root / "www" / "data" / "Map001.json"
        first.with_name("Map002.json").write_text(first.read_text(encoding="utf-8").replace("king", "queen"), encoding="utf-8")
    bridge, root, before = _open(tmp_path / "g", monkeypatch, fake_ollama, two_maps, True)
    run_sync(bridge, "translate", trial and 3)
    new = root / "www" / "data" / "Map002.json"
    new.write_bytes(before["www/data/Map002.json"].replace(b"queen", b"prince"))
    os.utime(new, (time.time() + 60, time.time() + 60))
    wanted = {**before, "www/data/Map002.json": new.read_bytes()}
    if restore_first:                                   # güncellenen oyunda "Orijinale dön": yeni harita kalır
        run_sync(bridge, "restore_backup", "")
        assert _files(root) == wanted
        assert bridge._library.get(bridge._game["root"])["status"] == "restored"
    run_sync(bridge, "translate")
    text = new.read_text(encoding="utf-8") + (root / "www" / "data" / "Map001.json").read_text(encoding="utf-8")
    assert "prince" in text and "TR(" in text and "TR(TR(" not in text
    run_sync(bridge, "restore_backup", "")
    assert _files(root) == wanted
