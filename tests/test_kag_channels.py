"""KAG / TyranoScript: listede olmayan etiket parametreleri (eklenti etiketleri) kanal kanal değerlendirilir."""
import kag_script as ks

SCRIPT = ('[mybutton graphic="btn.png" caption="Open the old wooden door" target="*door"]\n'
          '[mybutton graphic="btn2.png" caption="Leave" target="*leave"]\n'
          '[mybutton caption="Look around the dusty room carefully"]\n'
          '[effect mode="fade_slow_in" storage="bg1.jpg"]\n'
          '[effect mode="cross_fade_out"]\n'
          '[popup msg="You found a rusty key under the bed."]\n')


def test_unknown_tag_attributes_are_channel_candidates():
    units = ks.extract(SCRIPT, "first.ks", "tyrano", {})
    cands = {(u.channel, u.original) for u in units if u.context == "candidate"}
    assert (("mybutton", "caption"), "Leave") in cands
    assert not any(u.attr in ("graphic", "target", "storage", "mode") for u in units), "bilinen teknik parametreler aday değil"
    accepted = ks.decide(units)
    assert ("mybutton", "caption") in accepted
    picked = {u.original for u in ks.select(units, accepted)}
    assert {"Open the old wooden door", "Leave", "Look around the dusty room carefully",
            "You found a rusty key under the bed."} <= picked


def test_selected_candidates_are_written_back():
    units = ks.select(ks.extract(SCRIPT, "first.ks", "tyrano", {}), ks.decide(ks.extract(SCRIPT, "first.ks", "tyrano", {})))
    new, changed = ks.apply(SCRIPT, units, {"Leave": "Ayrıl", "You found a rusty key under the bed.": "Yatağın altında paslı bir anahtar buldun."})
    assert changed == 2
    assert 'caption="Ayrıl" target="*leave"' in new and 'msg="Yatağın altında paslı bir anahtar buldun."' in new
    assert 'graphic="btn.png"' in new
