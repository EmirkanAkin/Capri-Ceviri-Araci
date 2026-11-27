"""Ünlem / ses yansıması satırları modele gitmez ("Oh..." bir oyunda 57 yerde "Eyvallah" olmuştu); Türkçede sabit
tabloyla yazılır (Hmm → Hımm), diğer dillerde aynen kalır."""
import json

import pytest

import providers
from engine_common import interjection_only, localize_interjection


@pytest.mark.parametrize("text", [
    "Oh...", "Hmm...", "Hahaha.", "*Smnch*", "Ah, a-ah, [a]...", "{i}{size=-3}Hmm...", "*Hmngh!*, Uuff...",
    "Uff, uff, uhh, uh.", "Mhmm...", "Ngh!!", "*Slrp, smnch...*", "Ohh...", "Ugh!", "Eh.. hmmh.. [mc]...",
    "HAHAHAHAHAHA!", "A-ha.",
])
def test_sound_only_lines_are_interjections(text):
    assert interjection_only(text)


@pytest.mark.parametrize("text", [
    "Oh, really?", "I...", "Hey, [mc].", "Wow!", "Yeah.", "Ta-da!", "Okay.", "{i}It's nice, I guess.", "Hey!", "No...",
    "Oh no!", "*giggle*", "Ah, I see.", "Mom!", "Hmm, maybe.", "", "...", "Ну...", "ああ…", "Hi.", "He...",
])
def test_real_words_are_translated(text):
    assert not interjection_only(text)


def test_renpy_keeps_interjections_and_overrides_bad_cache(tmp_path, monkeypatch):
    import engine_renpy
    tl = tmp_path / "tl" / "Turkish"
    tl.mkdir(parents=True)
    (tl / "a.rpy").write_text('translate Turkish s1:\n\n    # e "Oh..."\n    e ""\n\n'
                              'translate Turkish s2:\n\n    # e "Hello there."\n    e ""\n', encoding="utf-8")
    cache_path = tmp_path / "c.json"
    cache_path.write_text(json.dumps({"Oh...": "Eyvallah"}), encoding="utf-8")   # eski çeviriden kalan hata
    sent = []

    def fake_cloud(provider, missing, cache, cache_path, **kw):
        sent.extend(missing)
        cache.update({m: "TR " + m for m in missing})
        return len(missing)

    monkeypatch.setattr(providers, "translate_with_cloud", fake_cloud)
    engine_renpy.translate_templates(tl, tmp_path, cache_path, None, log=lambda s: None, model_kind="cohere")
    text = (tl / "a.rpy").read_text(encoding="utf-8")
    assert sent == ["Hello there."]
    assert 'e "Ah..."' in text and "Eyvallah" not in text and 'e "TR Hello there."' in text


@pytest.mark.parametrize("src,tr", [
    ("Oh...", "Ah..."), ("Uh?", "Hı?"), ("Uh!", "Ah!"), ("Uhh...", "Eee..."), ("Hmm..", "Hımm.."), ("Huh?", "Ha?"),
    ("Erm...", "Eee..."), ("Shhh...", "Şşşt..."), ("Ugh...", "Of..."), ("Mhmm...", "Hı hı..."), ("HMMM!", "HIMMM!"),
    ("Oh, [mc].", "Ah, [mc]."), ("{i}{size=-3}Hmm...", "{i}{size=-3}Hımm..."), ("*Smnch*", "*Smnch*"),
    ("Haha.", "Haha."), ("Uff...", "Uff..."),
])
def test_turkish_interjection_table(src, tr):
    assert localize_interjection(src, "tr") == tr
    assert localize_interjection(src, "de") == src       # diğer dillerde aynen
