"""Motordan bağımsız metin bulma kuralları: puanlama, bileşen alan adları, Addressables paketleri."""
import base64
import json
from types import SimpleNamespace

import text_discovery as td
import unity_typed


def test_decorated_text_is_still_text_and_resource_paths_are_not():
    song = "La la, hey there.♪\nOh, bright night. Oh, my day.♪ .. . . . . . . . . . . . . . . . . . . . ♪"
    assert td.sentence_score(song) >= td.TEXT, "noktalarla süslenmiş satır metindir"
    assert td.sentence_score("---- Menu ----") >= td.LABEL
    for value in ("sfx/[pool] door slam", "voice/girl 01 sigh", "1,2,3,4,5", "=====", "x = 1; y = 2"):
        assert td.sentence_score(value) < td.LABEL, value


def test_component_fields_naming_identifiers_are_skipped():
    for path in (["rows", 0, "eventKey"], ["Path"], ["scenes", 1, "animations", 3], ["lineHash"], ["reason"],
                 ["clipPaths", 2], ["ids", 0]):
        assert unity_typed._id_field(path), path
    for path in (["datas", 0, "DialogueText"], ["itemName"], ["itemDescription"], ["spotLabel"], ["defaultValue"],
                 ["catchphrases", 0, "catchphraseSentence"]):
        assert not unity_typed._id_field(path), path


def _game(tmp_path, catalog_name, bundle_size=10):
    data = tmp_path / "Game_Data"
    aa = data / "StreamingAssets" / "aa" / "StandaloneWindows64"
    aa.mkdir(parents=True)
    bundle = aa / "e0b6547afe4611cb.bundle"
    bundle.write_bytes(b"x" * bundle_size)
    (aa / "aa27_monoscripts_33d5.bundle").write_bytes(b"m")
    (aa / "localization-string-tables-en_assets_all.bundle").write_bytes(b"l")
    if catalog_name == "catalog.json":
        options = json.dumps({"m_BundleName": "e0b6547afe4611cb", "m_Crc": 123456789}).encode("utf-16-le")
        marker = b"UnityEngine.ResourceManagement.ResourceProviders.AssetBundleRequestOptions"
        extra = marker + len(options).to_bytes(4, "little") + options
        catalog = {"m_ExtraDataString": base64.b64encode(extra).decode("ascii")}
        (data / "StreamingAssets" / "aa" / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    else:
        (data / "StreamingAssets" / "aa" / "catalog.bin").write_bytes(b"\x00binary")
    info = SimpleNamespace(data_dir=data, streaming_assets_dir=data / "StreamingAssets", root=tmp_path)
    container = unity_typed.container_name(info, bundle)
    item = SimpleNamespace(format_type=unity_typed.FORMAT, source_file=container, original="Hello there, friend.")
    return info, bundle, container, item


def test_addressable_bundles_are_scanned_with_relative_names(tmp_path):
    info, bundle, container, _item = _game(tmp_path, "catalog.json")
    assert unity_typed.addressable_bundles(info) == [bundle], "yerelleştirme ve betik paketleri taranmaz"
    assert container == "StreamingAssets/aa/StandaloneWindows64/e0b6547afe4611cb.bundle"
    assert unity_typed.is_addressable(container) and not unity_typed.is_addressable("resources.assets")
    assert unity_typed.container_name(info, info.data_dir / "resources.assets") == "resources.assets"


def test_bundle_with_json_catalog_is_written_in_place(tmp_path):
    info, _bundle, container, item = _game(tmp_path, "catalog.json")
    assert unity_typed.rewritable(info, container)
    assert unity_typed.runtime_only(info, [item]) == []
    assert unity_typed.backup_files(info, [item]) == [info.streaming_assets_dir / "aa" / "catalog.json"]


def test_bundle_with_binary_catalog_or_huge_size_goes_to_runtime(tmp_path, monkeypatch):
    info, _bundle, container, item = _game(tmp_path, "catalog.bin")
    assert not unity_typed.rewritable(info, container), "ikili katalogda CRC kapatılamaz"
    assert unity_typed.runtime_only(info, [item]) == [item]
    assert unity_typed.backup_files(info, [item]) == [], "yazılmayacak paket için katalog yedeklenmez"
    info2, _b, container2, item2 = _game(tmp_path / "big", "catalog.json", bundle_size=64)
    monkeypatch.setattr(unity_typed, "MAX_REWRITE", 32)
    assert unity_typed.runtime_only(info2, [item2]) == [item2], "çok büyük paket yeniden paketlenmez"
