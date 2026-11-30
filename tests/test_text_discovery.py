"""Metin bulma motoru: cümle puanı, kanal kararı, oyunun okuduğu metin dosyaları, iki dilli dizgiler, kapsam denetimi."""
import re

import pytest

import text_discovery as td

WOLF_TAGS = re.compile(r"\\[A-Za-z]+\[[^\]\r\n]{0,40}\]|\\[A-Za-z]+\d*|^@\d+", re.MULTILINE)


@pytest.mark.parametrize("text,low,high", [
    ("Applicants require certain documents to pass through a checkpoint.", 0.9, 1.0),
    ("Go ahead, sir.", 0.9, 1.0),
    ("I see.", 0.7, 1.0),
    ("Attack", 0.3, 0.5),                       # etiket
    ("Mossy Valley", 0.3, 0.6),
    ("MY ROOM", 0.3, 0.6),                      # kısa ifade: etiket, cümle değil
    ("isOpen", 0.0, 0.0), ("MAX_HP", 0.0, 0.0), ("FIG_Npc-Stone_01a", 0.0, 0.0),
    ("Data/Import/UserText.txt", 0.0, 0.0), ("img/pictures/Ghost.png", 0.0, 0.0),
    ("\\cself[8] \\cself[7]", 0.0, 0.0),
    ("this.drawText(x, y)", 0.0, 0.1),
    ("最新セーブデータ番号", 0.0, 0.0),            # İngilizce kaynak için Japonca metin değil
    ("Kapı kilitli, anahtarı bul.", 0.0, 0.3),  # zaten Türkçe
    ("Vay be...!", 0.0, 0.3),
])
def test_sentence_score(text, low, high):
    assert low <= td.sentence_score(text, "en", WOLF_TAGS) <= high


def test_cjk_source_and_strong_sentences():
    assert td.sentence_score("最新のセーブデータです", "ja") >= 0.7
    assert td.sentence_score("Hello there", "ja") == 0.0
    assert td.strong_sentence("The pat down command lets you inspect the applicant.")
    assert not td.strong_sentence("Pay for Sex") and not td.strong_sentence("I see.")


def test_channels_are_decided_together_and_blocked_values_never_translate():
    items = [("call", "Go ahead, sir."), ("call", "I see."), ("call", "Welcome"), ("call", "Open the gate now."),
             ("ids", "flag_key"), ("ids", "item_3"), ("ids", "Welcome"),
             ("files", "pic.png"), ("files", "bgm/town.ogg")]
    stats = td.decide_channels(items, blocked={"Open the gate now."})
    assert stats["call"].accepted and not stats["ids"].accepted and not stats["files"].accepted
    assert stats["call"].values == 3, "karşılaştırılan değer kanala hiç girmez"
    assert td.translatable("Welcome") and not td.translatable("Open the gate now.", blocked={"Open the gate now."})


def test_bilingual_block():
    text = "面倒な仕事。\r\n[ENG]I got used to it.\r\nMy coworkers are fine.\r\n"
    a, b = td.source_block(text)
    assert text[a:b] == "I got used to it.\r\nMy coworkers are fine."
    assert td.source_block("Just English.") is None


def test_text_file_lines_keep_prefixes_and_stay_valid():
    source = ('//Notes "not this"\r\nstring Entry = "お願いします。\r\n[ENG]Go ahead, sir.";\r\n'
              'string Face = "@1\r\n#2Hold on a second!";\r\nstring Key = "True-Orgasm";\r\n')
    lines = [x for x in td.quoted_lines(source) if td.translatable(x.text)]
    assert [x.text for x in lines] == ["Go ahead, sir.", "Hold on a second!"], "anahtar adları (True-Orgasm) metin değil"
    out, count = td.rewrite_lines(source, lines, {"Go ahead, sir.": 'Buyrun "efendim".', "Hold on a second!": "Bir saniye!"})
    assert count == 2
    assert '[ENG]Buyrun “efendim”.";' in out and "@1\r\n#2Bir saniye!" in out, "önekler ve tırnak yapısı korunur"
    assert '//Notes "not this"' in out and "お願いします。" in out


def test_text_file_encodings():
    assert td.read_text_file("Merhaba".encode("utf-8-sig")) == ("Merhaba", "utf-8-sig")
    assert td.read_text_file("お願い".encode("cp932"))[1] == "cp932"


def test_coverage_groups_leftovers_by_place():
    total, places = td.coverage([("Map1", "I see."), ("Map1", "Go ahead, sir."), ("Map1", "Kapı kilitli."),
                                 ("Db", "Potion"), ("Db", "I see.")])
    assert total == 2 and places[0].where == "Map1" and places[0].count == 2
