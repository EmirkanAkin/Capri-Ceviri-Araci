"""Capri'siz yama: dosya listesi en eski yedeğe göre çıkarılır; zip'teki betik yamayı uygular ve geri alır."""
import json
import subprocess
import time
import zipfile

import pytest

import standalone_patch as sp
from backup_system import create_game_backup, list_game_backups


def _game(tmp_path):
    root = tmp_path / "Oyun"
    (root / "data").mkdir(parents=True)
    (root / "data" / "Map001.json").write_text('{"t": "Hello"}', encoding="utf-8")
    (root / "data" / "System.json").write_text('{"t": "Menu"}', encoding="utf-8")
    (root / "Game.exe").write_bytes(b"MZ")
    return root


def test_entries_compare_with_the_oldest_backup(tmp_path):
    root = _game(tmp_path)
    files = [root / "data" / "Map001.json", root / "data" / "System.json"]
    create_game_backup(root, "rpgmaker", files, log=lambda m: None, created=[root / "data" / "font.ttf"])
    (root / "data" / "Map001.json").write_text('{"t": "Merhaba"}', encoding="utf-8")
    (root / "data" / "font.ttf").write_bytes(b"F")
    time.sleep(1.1)                                                    # yedek klasörleri saniyeye göre adlanır
    create_game_backup(root, "rpgmaker", files, log=lambda m: None)    # ikinci çeviri: Map001 zaten çevrili
    backups = [b.path for b in reversed(list_game_backups(root))]
    assert sorted(sp.from_backups(root, backups)) == [("+", "data/font.ttf"), ("~", "data/Map001.json")]
    assert not sp._safe_rel("../x") and not sp._safe_rel("C:/x") and not sp._safe_rel("_capri_backups/a")


def test_build_writes_folder_with_scripts_and_list(tmp_path):
    root = _game(tmp_path)
    out = sp.build(root, [("~", "data/Map001.json"), ("+", "data/font.ttf"), ("~", "../evil")], tmp_path / "y.zip",
                   "Demo: Oyun", "1.0", log=lambda m: None)
    names = zipfile.ZipFile(out).namelist()
    folder = "Demo Oyun - Capri yamasi"
    assert f"{folder}/dosyalar/data/Map001.json" in names and f"{folder}/Yamayi_uygula.cmd" in names
    assert not any("evil" in n or "font" in n for n in names), "güvensiz ya da olmayan dosya alınmaz"
    assert zipfile.ZipFile(out).read(f"{folder}/capri_yama.ps1").startswith(b"\xef\xbb\xbf")
    assert sp.build(root, [], tmp_path / "bos.zip", "x") is None


@pytest.mark.skipif(not __import__("shutil").which("powershell"), reason="PowerShell yok")
def test_script_applies_and_restores_without_capri(tmp_path):
    root = _game(tmp_path)
    patched = tmp_path / "patched"
    (patched / "data").mkdir(parents=True)
    (patched / "data" / "Map001.json").write_text('{"t": "Merhaba"}', encoding="utf-8")
    (patched / "data" / "yeni.ttf").write_bytes(b"F")
    out = sp.build(patched, [("~", "data/Map001.json"), ("+", "data/yeni.ttf")], tmp_path / "y.zip", "Oyun", log=lambda m: None)
    zipfile.ZipFile(out).extractall(root)                                # oyuncunun yaptığı: oyun klasörüne çıkar
    script = next(root.glob("* - Capri yamasi")) / "capri_yama.ps1"
    run = lambda mode: subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                                       "-Mode", mode, "-NoPause"], capture_output=True, text=True, timeout=120)
    assert run("apply").returncode == 0
    assert json.loads((root / "data" / "Map001.json").read_text(encoding="utf-8"))["t"] == "Merhaba"
    assert (root / "data" / "yeni.ttf").exists()
    assert run("restore").returncode == 0
    assert json.loads((root / "data" / "Map001.json").read_text(encoding="utf-8"))["t"] == "Hello"
    assert not (root / "data" / "yeni.ttf").exists(), "yamanın eklediği dosya geri alınınca silinir"


def test_script_refuses_when_not_in_the_game_folder(tmp_path):
    root = _game(tmp_path)
    out = sp.build(root, [("~", "data/Map001.json")], tmp_path / "y.zip", "Oyun", log=lambda m: None)
    elsewhere = tmp_path / "baska"
    zipfile.ZipFile(out).extractall(elsewhere)
    script = next(elsewhere.glob("* - Capri yamasi")) / "capri_yama.ps1"
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-NoPause"],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 1 and not (elsewhere / "data").exists()


def test_same_size_change_in_the_middle_of_a_big_file_is_caught(tmp_path):
    root = _game(tmp_path)
    big = root / "data" / "resources.assets"
    big.write_bytes(b"A" * 300_000)
    create_game_backup(root, "unity", [big], log=lambda m: None)
    data = bytearray(big.read_bytes())
    data[150_000:150_005] = b"Merha"                                    # aynı boyut, yalnız ortası değişti
    big.write_bytes(bytes(data))
    backups = [b.path for b in reversed(list_game_backups(root))]
    assert sp.from_backups(root, backups) == [("~", "data/resources.assets")]


def test_bridge_entries_after_a_real_translation(tmp_path, monkeypatch, fake_ollama):
    import app_modern
    import providers
    from test_app import make_bridge, make_rpgmaker_game, run_sync
    game = make_rpgmaker_game(tmp_path / "game")
    bridge = make_bridge(tmp_path, monkeypatch, model="ollama")
    monkeypatch.setattr(app_modern.prov, "load_provider_config", lambda: providers.ProviderConfig(ollama_host=fake_ollama))
    bridge._select_game(str(game))
    assert bridge._standalone_entries(game) == [], "çeviri yokken yama boş"
    run_sync(bridge, "translate")
    entries = bridge._standalone_entries(game)
    assert entries and all(kind == "~" for kind, _rel in entries)
    assert any(rel.endswith("Map001.json") for _kind, rel in entries)
