"""Derlenmiş Ren'Py oyunları: rpycdec şablonunun atladığı ekran metinleri (_("…")) ayrı bir strings dosyasına eklenir;
şablonda zaten olanlar tekrar yazılmaz (Ren'Py aynı metnin ikinci çevirisini hata sayar)."""
import pickle
import struct
import zlib
from pathlib import Path

import engine_renpy as er


def _rpyc(source_snippets) -> bytes:
    """RPC2 biçiminde sahte .rpyc: 1. yuvada zlib'li pickle (ekran kodu kaynak metinleriyle saklanır)."""
    payload = zlib.compress(pickle.dumps({"code": list(source_snippets)}))
    header = b"RENPY RPC2"
    start = len(header) + 12 * 2
    return header + struct.pack("<III", 1, start, len(payload)) + struct.pack("<III", 0, 0, 0) + payload


def test_marked_strings_are_read_from_compiled_screens():
    data = _rpyc(['label _("Mouse Wheel Up")', 'text _("Hides the user interface.") style "x"',
                  'textbutton _("Back") action Rollback()', 'renpy.notify(f(_("Saved!")))', 'obj._("nope")',
                  'text _("{b}Bold{/b} \\"quoted\\"")', 'image _("123")'])
    assert er.rpyc_marked_strings(data) == ["Mouse Wheel Up", "Hides the user interface.", "Back", "Saved!",
                                            '{b}Bold{/b} \\"quoted\\"']
    assert er.rpyc_marked_strings(b"RENPY RPC2" + b"\x00" * 12) == []
    assert er.rpyc_marked_strings(b"bozuk dosya") == []


def test_missing_strings_are_added_once(tmp_path):
    tl = tmp_path / "tl" / "turkish"
    tl.mkdir(parents=True)
    (tl / "screens.rpy").write_text('translate turkish strings:\n\n    old "Back"\n    new ""\n', encoding="utf-8")
    rpyc = tmp_path / "screens.rpyc"
    rpyc.write_bytes(_rpyc(['textbutton _("Back")', 'label _("Mouse Wheel Up")', 'text _("Mouse Wheel Up")']))
    assert er.add_marked_strings(tl, "turkish", [rpyc]) == 1
    text = (tl / er.MARKED_FILE).read_text(encoding="utf-8")
    assert "translate turkish strings:" in text and text.count('old "Mouse Wheel Up"') == 1 and 'old "Back"' not in text
    entries, _ = er.collect_empty_entries(tl)
    assert "Mouse Wheel Up" in {source for _p, _i, source in entries}, "Capri'nin çeviri yolu yeni metni görür"
    assert er.add_marked_strings(tl, "turkish", [rpyc]) == 1, "yeniden çalışınca kopya oluşmaz"
    (tl / "extra.rpy").write_text('translate turkish strings:\n    old "Mouse Wheel Up"\n    new ""\n', encoding="utf-8")
    assert er.add_marked_strings(tl, "turkish", [Path(rpyc)]) == 0 and not (tl / er.MARKED_FILE).exists()


def test_unmarked_screen_strings_are_found():
    long_text = "This is a much longer help text that explains the controls of the game in detail. " * 4
    data = _rpyc(['"Start Game"', '"gui/frame.png"', '"navigation_button"', "'Extras'", '"#ffffff"',
                  'renpy.notify("You found the old key under the mat.")', 'f(_("Already marked text here."))',
                  'Character("Mia", color="#c8ffc8")', '"' + long_text + '"', '"Say \\"hi\\" now, please!"'])
    found = er.rpyc_screen_strings(data)
    assert sorted(found) == sorted(["Start Game", "Extras", "You found the old key under the mat.", long_text,
                                    'Say \\"hi\\" now, please!'])
    assert er.rpyc_screen_strings(b"bozuk") == []


def test_unmarked_strings_join_the_strings_file(tmp_path):
    tl = tmp_path / "tl" / "turkish"
    tl.mkdir(parents=True)
    rpyc = tmp_path / "screens.rpyc"
    rpyc.write_bytes(_rpyc(['"Gallery"', 'textbutton _("Back")', '"Gallery"']))
    assert er.add_marked_strings(tl, "turkish", [rpyc]) == 2
    text = (tl / er.MARKED_FILE).read_text(encoding="utf-8")
    assert text.count('old "Gallery"') == 1 and 'old "Back"' in text
