"""Kendiliğinden kaydırmayan motorlar: çeviri, oyunun kaynak satırlarından ölçülen genişliğe göre kaydırılır."""
import text_fit as tf


def test_wrap_breaks_only_long_lines_and_keeps_codes_together():
    text = ("\\font[0]Selin: Artık kendine dürüst ol ve izin ver.\\i[0] Okul günlerini bizimle geçirmeye ne dersin?"
            "\nFufu\\i[0]")
    out = tf.wrap_text(text, 40, tf.wolf_width)
    lines = out.split("\n")
    assert all(tf.wolf_width(ln) <= 40 for ln in lines) and lines[-1] == "Fufu\\i[0]"
    assert lines[0].startswith("\\font[0]Selin:"), "kod ve ad ilk satırda kalır"
    assert out.replace("\n", " ").split() == text.replace("\n", " ").split(), "kelime kaybı ya da bölünmüş kod yok"
    assert tf.wrap_text("Kısa satır.", 40, tf.wolf_width) == "Kısa satır."


def test_wolf_width_ignores_codes_and_counts_icons():
    assert tf.wolf_width("\\font[0]\\c[2]Ab\\i[3]") == 4
    assert tf.wolf_width("@1\nあ") == 2


def test_wrap_keeps_indent_and_reflows_when_too_many_lines():
    text = "　Bir iki üç dört beş altı yedi sekiz dokuz on\r\nkısa"
    out = tf.wrap_text(text, 24, tf.wolf_width)
    assert out.split("\r\n")[1].startswith("　"), "devam satırı girintiyi korur"
    many = "a b\nc d\ne f g h i j k l m n o p q r s t"
    assert len(tf.wrap_text(many, 12, tf.wolf_width, max_lines=2).split("\n")) < \
        len(tf.wrap_text(many, 12, tf.wolf_width).split("\n"))


def test_budgets_come_from_multiline_sources_only():
    items = [("msg", f"Line number {i} of the story\nand the second line here") for i in range(10)]
    items += [("name", f"Name {i}") for i in range(20)]
    budgets = tf.wrap_budgets(items, tf.char_units)
    assert set(budgets) == {"msg"} and budgets["msg"] == (tf.char_units("Line number 0 of the story"), 2, tf.char_units("Line number 0 of the story"))


def test_rpgm_message_is_laid_out_into_pages():
    src = ["Short line.", "Another short line."]
    tr = "Bu çeviri satırı pencereye sığmayacak kadar uzun olmuş durumda.\nİkinci satır da uzun sayılır."
    pages = tf.layout_message(src, tr, 30, 2)
    assert len(pages) >= 2 and all(len(p) <= 2 for p in pages)
    assert all(tf.rpgm_width(ln) <= 30 for p in pages for ln in p)
    assert " ".join(ln for p in pages for ln in p).split() == tr.split(), "kelime kaybı yok"
    assert tf.layout_message(src, "Kısa.\nİkinci.", 30, 4) == [["Kısa.", "İkinci."]], "sığan çeviriye dokunulmaz"
    wide = tf.layout_message(["x" * 40], "y " * 30, 30, 4)
    assert len(wide) == 1 and len(wide[0]) == 2, "kaynağı taşan mesaj sayfa artmıyorsa yine bölünür"
    assert tf.layout_message(["x" * 40], "y " * 30, 30, 1) == [["y " * 30]], "bölmek sayfa açacaksa oyun kaydırır"
    assert len(tf.layout_message(["a", "b"], "1\n2\n3\n4\n5", 30, 4)) == 2, "satır sayısı pencereyi aşarsa yeni sayfa"
    scroll = tf.layout_message(["a"], "uzun " * 20, 30, 0)
    assert len(scroll) == 1 and len(scroll[0]) == 4 and all(len(ln) <= 30 for ln in scroll[0]), "kayan yazı: sayfa yok"


def test_fixed_line_count_messages_are_balanced():
    src = ["The first line of the message", "and the second one."]
    assert tf.fit_lines(src, "Tek satırlık çeviri", 2) == ["Tek satırlık çeviri", ""]
    out = tf.fit_lines(src, "Bir\niki\nüç dört beş altı yedi sekiz", 2)
    assert len(out) == 2 and " ".join(out).split() == "Bir iki üç dört beş altı yedi sekiz".split()


def test_line_units_never_exceed_the_games_own_lines():
    lines = [("x" * 50, False)] * 40
    units = tf.rpgm_line_units(".", "mv", lines)
    assert units["plain"] == 50 and units["face"] <= 50


def test_window_size_plugins_are_read(tmp_path):
    data, plugins = tmp_path / "data", tmp_path / "js" / "plugins"
    data.mkdir()
    plugins.mkdir(parents=True)
    (tmp_path / "js" / "plugins.js").write_text(
        'var $plugins =\n[\n{"name":"Win","status":true,"description":"","parameters":{}},\n'
        '{"name":"Off","status":false,"description":"","parameters":{}}\n];\n', encoding="utf-8")
    (plugins / "Win.js").write_text(
        "Window_Message.prototype.windowWidth = function() {\n    return 720;\n};\n"
        "Window_Message.prototype.standardFontSize = function () { return 20; };\n"
        "Window_Message.prototype.numVisibleRows = function() { return 3; };\n", encoding="utf-8")
    (plugins / "Off.js").write_text("Window_Message.prototype.numVisibleRows = function() { return 9; };",
                                    encoding="utf-8")
    assert tf.window_overrides(data) == {"windowWidth": 720, "standardFontSize": 20, "numVisibleRows": 3}
    assert tf.rpgm_message_rows(data) == 3
    units = tf.rpgm_message_units(data, "mv")
    assert units["plain"] > 60 and units["face"] < units["plain"]
    assert tf.rpgm_line_units(data, "mv", [("x" * 30, False)] * 40) == units, "eklentiden okunan ölçü kesindir"


def test_split_even_balances_lines():
    lines = tf.split_even("Mağazaya gidiyordum ama kapalıydı, ben de eve döndüm.", 2)
    assert len(lines) == 2 and " ".join(lines) == "Mağazaya gidiyordum ama kapalıydı, ben de eve döndüm."
    assert tf.split_even("Kısa", 3) == ["Kısa"], "satır uydurulmaz"


def test_wrap_widens_up_to_the_widest_shown_line_before_overflowing_rows():
    text = "bir iki üç dört beş altı yedi sekiz dokuz on"
    assert len(tf.wrap_text(text, 12, tf.wolf_width, max_lines=3).split("\n")) > 3
    out = tf.wrap_text(text, 12, tf.wolf_width, max_lines=3, widest=20)
    assert len(out.split("\n")) <= 3 and all(tf.wolf_width(ln) <= 20 for ln in out.split("\n"))
    assert out.split() == text.split(), "kelime kaybı yok"


def test_wolf_rewraps_translations_already_in_the_game_and_flags_overlong(tmp_path):
    from types import SimpleNamespace
    import engine_wolf as ew
    import wolf_formats as wf

    channel = ("cmd", 122, 0, 3000011)
    sources = [f"Line {i} of a story that is long\nand its second line" for i in range(10)]
    slots = [wf.Slot(i * 100, 10, b"", t, "", channel) for i, t in enumerate(sources)]
    memory = {"Short source line one.": "Bu çeviri oyuna önceden yazılmış ve uzun",
              "Another source.": " ".join(["çokuzunbirsözcük"] * 12)}
    placed_slots = [wf.Slot(2000 + i * 100, 10, b"", t, "", channel) for i, t in enumerate(memory.values())]
    doc = SimpleNamespace(slots=list(slots), candidates=slots + placed_slots, utf8=True)
    overlong = {}
    out, placed = ew._fit_lines([("map", "Map.mps", b"", doc)], {}, lambda s: None, memory, overlong)
    first = out[placed_slots[0].text]
    assert first == "Bu çeviri oyuna önceden\nyazılmış ve uzun"
    assert [s.offset for s in placed[id(doc)]] == sorted(s.offset for s in slots + placed_slots), "yazılacak yerler"
    assert set(overlong) == {"Another source."}, "kaydırılsa da sığmayan editöre"


def test_shortening_edits_may_change_line_breaks_but_not_tags():
    import json
    from engine_renpy import quality_edit_pairs
    src = "A very long source line,\r\nwith a second line [name]."
    draft = "Çok uzun bir kaynak satırı,\r\nikinci satırıyla birlikte [name]."
    replies = iter([json.dumps([{"id": 0, "tr": "Kısa satır, ikinci kısım [name]."}]),
                    json.dumps([{"id": 0, "tr": "Kısa satır, etiket yok."}])])
    issue = {src: "too long for the text box: keep it to at most 30 characters"}
    edits = quality_edit_pairs([src], {src: draft}, lambda system, user: next(replies), log=lambda s: None, issues=issue)
    assert edits == {src: "Kısa satır, ikinci kısım [name]."}
    assert quality_edit_pairs([src], {src: draft}, lambda system, user: next(replies), log=lambda s: None,
                              issues=issue) == {}, "etiketi düşüren öneri alınmaz"


def _tiny_font(widths: dict, upm: int = 1000) -> bytes:
    """En küçük TrueType: {karakter: ilerleme} (cmap biçim 4, hmtx)."""
    import struct
    chars = sorted(widths)
    advances = [upm // 2] + [widths[c] for c in chars]
    head = bytearray(54)
    struct.pack_into(">H", head, 18, upm)
    hhea = bytearray(36)
    struct.pack_into(">H", hhea, 34, len(advances))
    hmtx = b"".join(struct.pack(">Hh", a, 0) for a in advances)
    ends = [ord(c) for c in chars] + [0xFFFF]
    starts = list(ends)
    deltas = [(i + 1 - ord(c)) & 0xFFFF for i, c in enumerate(chars)] + [1]
    seg = len(ends)
    sub = struct.pack(">HHHHHHH", 4, 16 + 8 * seg, 0, 2 * seg, 0, 0, 0)
    sub += struct.pack(f">{seg}H", *ends) + b"\0\0" + struct.pack(f">{seg}H", *starts)
    sub += struct.pack(f">{seg}H", *deltas) + struct.pack(f">{seg}H", *([0] * seg))
    cmap = struct.pack(">HHHHI", 0, 1, 3, 1, 12) + sub
    tables = [(b"cmap", cmap), (b"head", bytes(head)), (b"hhea", bytes(hhea)), (b"hmtx", hmtx)]
    out = struct.pack(">IHHHH", 0x00010000, len(tables), 0, 0, 0)
    offset = 12 + 16 * len(tables)
    body = b""
    for tag, data in tables:
        out += struct.pack(">4sIII", tag, 0, offset + len(body), len(data))
        body += data + b"\0" * (-len(data) % 4)
    return out + body


def test_rpgm_lines_are_measured_with_the_games_own_font(tmp_path):
    fonts, data = tmp_path / "fonts", tmp_path / "data"
    fonts.mkdir()
    data.mkdir()
    (fonts / "Narrow.ttf").write_bytes(_tiny_font({"i": 250, "W": 1000, " ": 250}))
    (fonts / "gamefont.css").write_text('@font-face { font-family: GameFont; src: url("Narrow.ttf"); }', encoding="utf-8")
    measure = tf.rpgm_measure(data, "mv")
    assert measure("iiii") == 2 and measure("WW") == 4, "yarım genişlik birimi: 1 = yazı boyunun yarısı"
    assert measure("ğ") == 1, "yazı tipinde olmayan harf eş aralıklı sayılır"
    assert tf.rpgm_measure(tmp_path / "yok" / "data", "mv") is tf.char_units, "yazı tipi yoksa kestirim"
    width = lambda t: tf.rpgm_width(t, measure)
    src = ["i" * 70]                       # orantılı yazı tipinde dar: 35 birim, pencere 40
    tr = "W" * 8 + " " + "W" * 8 + " " + "W" * 8
    pages = tf.layout_message(src, tr, 40, 4, width)
    assert pages == [["W" * 8 + " " + "W" * 8, "W" * 8]], "kaynak sığıyor; taşan çeviri bölünür"
    assert tf.layout_message(src, tr, 40, 4) == [[tr]], "eş aralıklı kestirim kaynağı taşıyor sanar, bölmez"


def _woff(ttf: bytes) -> bytes:
    """TTF'yi WOFF 1'e sarar (tablolar zlib ile sıkıştırılır)."""
    import struct
    import zlib
    count = struct.unpack_from(">H", ttf, 4)[0]
    entries, body = [], b""
    offset = 44 + 20 * count
    for i in range(count):
        tag, _sum, at, length = struct.unpack_from(">4sIII", ttf, 12 + 16 * i)
        raw = ttf[at:at + length]
        packed = zlib.compress(raw)
        data = packed if len(packed) < length else raw
        entries.append(struct.pack(">4sIIII", tag, offset + len(body), len(data), length, 0))
        body += data + b"\0" * (-len(data) % 4)
    header = b"wOFF" + struct.pack(">IIHHIHHIIIII", 0x00010000, 44 + 20 * count + len(body), count, 0, len(ttf),
                                   1, 0, 0, 0, 0, 0, 0)
    return header + b"".join(entries) + body


def test_font_checker_and_line_measure_share_one_reader_that_opens_woff(tmp_path):
    # Yazı tipi denetimi WOFF'u okuyamıyor ve bütün harfleri eksik sayıyordu (MZ'nin varsayılan yazı tipi WOFF)
    from engine_common import FontChecker
    ttf = _tiny_font({"a": 500, "ş": 500, "ğ": 500})
    woff = tmp_path / "Game.woff"
    woff.write_bytes(_woff(ttf))
    result = FontChecker.check_turkish_support(woff, "aşğı")
    assert result["supported_chars"] == ["a", "ğ", "ş"] and result["missing_chars"] == ["ı"]
    assert FontChecker.missing_in_bytes(ttf, "aı") == ["ı"]
    assert tf.font_measure(woff)("aaaa") == 4
