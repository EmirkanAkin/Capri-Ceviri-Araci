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
    assert set(budgets) == {"msg"} and budgets["msg"] == (tf.char_units("Line number 0 of the story"), 2)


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
