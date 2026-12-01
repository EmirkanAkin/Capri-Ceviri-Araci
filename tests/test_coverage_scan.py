"""Motordan bağımsız kapsam taraması: oyunun dosyalarında olup Capri'nin çeviriye almadığı kaynak dil cümleleri."""
import json
from pathlib import Path

import coverage_scan as cs


def _game(root: Path) -> Path:
    (root / "game").mkdir(parents=True)
    (root / "game" / "script.rpy").write_text(
        'label start:\n    e "Welcome to the old library."\n    $ renpy.notify("The door is locked now.")\n'
        '    show bg room\n    play music "audio/theme.ogg"\n', encoding="utf-8")
    (root / "game" / "strings.json").write_text(json.dumps(
        {"title": "Quest of the Lost Key", "lines": ["You found a rusty key!", "Where did everyone go?"],
         "icon": "ui/key_icon.png", "id": "item_rusty_key"}), encoding="utf-8")
    (root / "game" / "talk.js").write_text("var msg = 'That\\'s not how it works, you know.';\n", encoding="utf-8")
    (root / "Data_Data").mkdir()
    blob = b"\x00\x13garbage\x7fQH?@A=?\x00" + b"Are you sure you want to delete all saved data?\x00\x24\x00\x00\x00" + \
        "Press any key to continue the story.".encode("utf-16-le") + b"\x00\x00" + b"Pause in Circle\x00"
    (root / "Data_Data" / "level0.assets").write_bytes(blob)
    for skipped in ("renpy", "_capri_backups", "BepInEx"):
        (root / skipped).mkdir()
        (root / skipped / "x.json").write_text(json.dumps(["This sentence must never be reported here."]),
                                               encoding="utf-8")
    (root / "README.txt").write_text("Thanks for playing our little game, have fun!", encoding="utf-8")
    return root


def test_found_strings_cover_text_and_binary_files_but_skip_engine_folders(tmp_path):
    found = {(w, v) for w, v in cs.iter_strings(_game(tmp_path))}
    texts = {v for _w, v in found}
    assert {"Welcome to the old library.", "The door is locked now.", "You found a rusty key!",
            "That's not how it works, you know.", "Are you sure you want to delete all saved data?",
            "Press any key to continue the story."} <= texts
    assert "This sentence must never be reported here." not in texts, "motor klasörleri ve yedekler taranmaz"
    assert not any("Thanks for playing" in v for v in texts), "benioku / yama notu oyun metni değil"
    assert not any("QH?" in v for v in texts) and "Pause in Circle" not in texts, "ikili gürültü ve nesne adları"


def test_gaps_are_what_capri_did_not_extract(tmp_path):
    root = _game(tmp_path)
    total, places = cs.gaps(root, ["Welcome to the old library.", "You found a rusty key!", "Where did everyone go?",
                                   "Quest of the Lost Key"], "en")
    missed = {s for p in places for s in p.samples}
    assert total == 4 and {"The door is locked now.", "That's not how it works, you know."} <= missed
    assert {p.where for p in places} == {"game/script.rpy", "game/talk.js", "Data_Data/level0.assets"}


def test_tags_and_line_prefixes_do_not_count_as_differences():
    assert cs.units("#2@1You're overstepping.") & cs.units("You're overstepping.")
    assert cs.units("\\c[4]Hello\\c[0] there, friend!") & cs.units("Hello there, friend!")
    assert cs.units("First line\nSecond line here") >= {"first line", "second line here"}
