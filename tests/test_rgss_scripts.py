"""RPG Maker XP / VX / VX Ace: Ruby betik satırlarındaki ve Scripts dosyasındaki metinler."""
import zlib

import engine_rpgmaker as er
import rgss_marshal as rm
import rgss_scripts as rs

S = rm.Sym


def s(text):
    return rm.RString(text.encode(), ivars=[(S(b"E"), True)])


def cmd(code, params):
    return rm.RObject(S(b"RPG::EventCommand"), [(S(b"@code"), code), (S(b"@indent"), 0),
                                                (S(b"@parameters"), rm.RArray(params))])


def test_literals_skip_keys_comparisons_and_indexes():
    src = ('if name == "The door is locked now"\n  h["Where did you put the key"] = 1\n'
           '  x = {"You can not go there yet" => 2}\n# "a comment that should be ignored entirely"\n'
           '  msg = "Hello #{actor.name}, welcome to our little town!"\n  t = \'It\\\'s quiet today, isn\\\'t it?\'\nend')
    texts = [lit.text for lit in rs.literals(src)]
    assert texts == ["Hello #{actor.name}, welcome to our little town!", "It's quiet today, isn't it?"]


def test_quote_roundtrip_and_interpolation_guard():
    for tok in ('"Line one\\nLine two"', "'C:\\\\path'", '"Say \\"hi\\" to them"'):
        assert rs.ruby_quote(rs.ruby_unquote(tok), tok[0]) == tok
    src = 'say("Hello #{name}, nice to see you again today!")'
    lits = rs.literals(src)
    out, n = rs.replace(src, lits, {lits[0].text: "Merhaba, seni tekrar görmek güzel!"})   # #{name} kayboldu
    assert n == 0 and out == src
    out, n = rs.replace(src, lits, {lits[0].text: "Merhaba #{name}, seni tekrar görmek güzel!"})
    assert n == 1 and out == 'say("Merhaba #{name}, seni tekrar görmek güzel!")'


def _scripts(sections):
    return rm.RArray([rm.RArray([i, s(title), rm.RString(zlib.compress(src.encode()))])
                      for i, (title, src) in enumerate(sections)])


def test_event_script_lines_and_scripts_file_roundtrip(tmp_path):
    data = tmp_path / "Data"
    data.mkdir()
    commands = rm.RArray([cmd(355, [s('$game_message.add("The old bridge has finally collapsed!")')]),
                          cmd(655, [s('$game_switches[3] = true if $game_variables[1] == "Yes"')]),
                          cmd(0, [])])
    troop = rm.RObject(S(b"RPG::Troop"), [(S(b"@name"), s("Slime")), (S(b"@pages"), rm.RArray([
        rm.RObject(S(b"RPG::Troop::Page"), [(S(b"@list"), commands)])]))])
    (data / "Troops.rvdata2").write_bytes(rm.dumps(rm.RArray([None, troop])))
    vocab = ('module Vocab\n  ShopBuy = "Buy"\n  ShopSell = "Sell"\n'
             '  Victory = "%s was victorious!"\n  Defeat = "%s was defeated."\nend\n')
    engine = ('class Game_Foo\n  def bar\n    load_data("Data/Foo.rvdata2")\n    @mode = "normal"\n'
              '    raise "Something went wrong while loading the save file." unless ok\n  end\nend\n')
    (data / "Scripts.rvdata2").write_bytes(rm.dumps(_scripts([("Vocab", vocab), ("Engine", engine)])))

    texts = {t.original for t in er.extract_texts_vxace(data, log=lambda m: None)}
    assert {"The old bridge has finally collapsed!", "Buy", "Sell", "%s was victorious!",
            "Something went wrong while loading the save file."} <= texts
    assert not texts & {"Yes", "normal", "Data/Foo.rvdata2"}

    tr = {"The old bridge has finally collapsed!": "Eski köprü sonunda çöktü!", "Buy": "Satın al",
          "%s was victorious!": "%s kazandı!"}
    assert er.write_translations_vxace(data, tr, log=lambda m: None) == 3
    line = rm.loads((data / "Troops.rvdata2").read_bytes()).items[1].get("@pages").items[0].get("@list").items[0]
    assert line.get("@parameters").items[0].text == '$game_message.add("Eski köprü sonunda çöktü!")'
    secs = rm.loads((data / "Scripts.rvdata2").read_bytes()).items
    new_vocab = zlib.decompress(secs[0].items[2].data).decode()
    assert 'ShopBuy = "Satın al"' in new_vocab and 'Victory = "%s kazandı!"' in new_vocab
    assert zlib.decompress(secs[1].items[2].data).decode() == engine
