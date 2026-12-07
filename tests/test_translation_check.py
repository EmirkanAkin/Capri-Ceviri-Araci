"""Çeviri çıktısı denetimi, Gemini'de ikinci model, model sırası ve RPG Maker mesajlarının tek birim olarak çevrilmesi."""
import io
import json

import engine_renpy
import providers
import translation_check as tc
from languages import language_names, lower, upper
from engine_rpgmaker import join_speaker, speaker_sources


def test_problem_flags_only_certain_signs():
    assert tc.problem("This seems a little strange...", "Bu biraz tuhaf görünけど...") == "yabancı alfabe karışmış"
    assert tc.problem("Ouch?! That hurts!", "Aу?! Acıdı ama!"), "Latin harfine benzeyen Kiril harfi"
    assert tc.problem("自分で見たわけじゃないでしょう…？", "You didn't see it with your own eyes, did you...?") \
        == tc.SOURCE_LANGUAGE
    assert tc.problem("I want you to show me your sincerity.", "I want you to show me your sincerity.")
    assert not tc.problem("Hey, don't you ignore meー", "Hey, beni görmezden gelmeー"), "kaynaktaki karakter serbest"
    assert not tc.problem("Hey, Emma?", "Hey, Emma?") and not tc.problem("Mmph! Fuu!", "Mmph! Fuu!")
    assert not tc.problem("I can do it for her.", "Her şeyi onun için yapabilirim, can."), "Türkçe 'her' / 'can'"
    assert not tc.problem("Hello", "こんにちは", "ja"), "hedef dilin kendi alfabesi"
    assert tc.acceptable_retry("And then there were none", "And then there were none"), "iki model de bıraktıysa"
    assert not tc.acceptable_retry("Why?", "Neden?けど")
    assert not tc.acceptable_retry("夢魔の世界に乗り込んだ英雄", "the hero who went into the world of succubi and won")


def test_unreliable_models_go_last(tmp_path, monkeypatch):
    monkeypatch.setattr(tc, "_path", tmp_path / "q.json")
    monkeypatch.setattr(tc, "_health", {})
    tc.record("bad-model", 100, 10)
    tc.record("good-model", 100, 0)
    assert tc.rank(["bad-model", "good-model", "new-model"]) == ["good-model", "new-model", "bad-model"]
    assert json.loads((tmp_path / "q.json").read_text(encoding="utf-8"))["bad-model"][:2] == [100, 10]


def test_translation_order_prefers_measured_quality_over_newest_alias():
    models = ["gemini-flash-lite-latest", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.1-flash-lite-preview",
              "gemini-3.5-flash"]
    order = sorted(models, key=providers._gemini_rank)
    assert order[0] == "gemini-3.1-flash-lite" and order.index("gemini-3.5-flash-lite") > order.index(
        "gemini-3.1-flash-lite-preview") and order[-1] == "gemini-3.5-flash"
    assert engine_renpy.fast_gemini_models(models)[0] == "gemini-3.1-flash-lite"
    assert engine_renpy.fast_gemini_models(models, "gemini-3.5-flash")[0] == "gemini-3.5-flash", "kullanıcının seçimi önce"
    picked = engine_renpy.fast_gemini_models(models, "gemini-flash-lite-latest")
    assert picked[0] == "gemini-3.1-flash-lite", "bozduğu ölçülen seçim başa geçmez"


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_gemini_retries_drifted_lines_with_another_model(tmp_path, monkeypatch):
    calls = []

    def urlopen(req, timeout):
        model = req.full_url.split("models/")[1].split(":")[0]
        items = json.loads(json.loads(req.data)["contents"][0]["parts"][0]["text"].split("liste:\n", 1)[1])
        calls.append((model, list(items)))
        bad = model == "model-a"
        out = [("Bu biraz tuhaf görünけど..." if bad and "strange" in s else f"TR {s}") for s in items]
        return _Resp(json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(out)}]}}]}).encode())

    monkeypatch.setattr(engine_renpy.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(engine_renpy, "load_gemini_api_keys", lambda: ["k1"])
    monkeypatch.setattr(engine_renpy, "fast_gemini_models", lambda order, preferred="auto": ["model-a", "model-b"])
    monkeypatch.setattr(engine_renpy, "_write_cache_file", lambda *a, **k: None)
    monkeypatch.setattr(tc, "_path", tmp_path / "q.json")
    monkeypatch.setattr(tc, "_health", {})
    cache, failed = {}, set()
    engine_renpy.translate_with_gemini(["This seems a little strange...", "Good morning."], cache, tmp_path / "c.json",
                                       "k1", log=lambda s: None, failed_out=failed)
    assert cache == {"This seems a little strange...": "TR This seems a little strange...", "Good morning.": "TR Good morning."}
    assert calls[1] == ("model-b", ["This seems a little strange..."]), "yalnızca bozuk satır, başka modelle"
    assert not failed and tc._health["model-a"][:2] == [2, 1]


def test_speaker_names_on_later_message_lines_are_translated_separately():
    text = "\\name[勇者]\\C[27] Welcome!\\C[0]\n\\name[村人] Come again."
    sources = speaker_sources([text])
    assert sources[:2] == ["勇者", "村人"] and sources[2] == "\\C[27] Welcome!\\C[0]\n\\name[村人] Come again."
    tr = {"勇者": "Kahraman", "村人": "Köylü", sources[2]: "\\C[27] Hoş geldin!\\C[0]\n\\name[村人] Yine gel."}
    assert join_speaker([text], tr)[text] == "\\name[Kahraman]\\C[27] Hoş geldin!\\C[0]\n\\name[Köylü] Yine gel."


def test_speaker_label_line_is_its_own_unit():
    text = "Master:\nLet's go out!"
    assert speaker_sources([text]) == ["Master", "Let's go out!"]
    assert join_speaker([text], {"Master": "Efendi", "Let's go out!": "Hadi dışarı çıkalım!"})[text] == \
        "Efendi:\nHadi dışarı çıkalım!"
    for not_label in ("Note: this is a sentence\nsecond line", "Well then, what shall we do:\nnext", "Emma:"):
        assert speaker_sources([not_label]) == [not_label]


def test_vxace_message_is_one_unit_and_keeps_its_line_count(tmp_path):
    import engine_rpgmaker as er
    import rgss_marshal as rm
    S, s = rm.Sym, (lambda t: rm.RString(t.encode(), ivars=[(rm.Sym(b"E"), True)]))

    def cmd(code, *params):
        return rm.RObject(S(b"RPG::EventCommand"), [(S(b"@code"), code), (S(b"@indent"), 0),
                                                    (S(b"@parameters"), rm.RArray(list(params)))])
    commands = rm.RArray([cmd(101, s(""), 0, 0, 2), cmd(401, s("I have been waiting for you")),
                          cmd(401, s("since the morning.")), cmd(0)])
    page = rm.RObject(S(b"RPG::Event::Page"), [(S(b"@list"), commands)])
    event = rm.RObject(S(b"RPG::Event"), [(S(b"@name"), s("EV001")), (S(b"@pages"), rm.RArray([page]))])
    data = tmp_path / "Data"
    data.mkdir()
    (data / "Map001.rvdata2").write_bytes(rm.dumps(rm.RObject(S(b"RPG::Map"), [(S(b"@events"), rm.RHash([(1, event)]))])))
    texts = [t.original for t in er.extract_texts_vxace(data, log=lambda m: None)]
    assert texts == ["I have been waiting for you\nsince the morning."]
    er.write_translations_vxace(data, {texts[0]: "Seni sabahtan beri bekliyorum, nerede kaldın, çok merak ettim\n"
                                                 "ve endişelendim\nartık."}, log=lambda m: None)
    lines = [c.get("@parameters").items[0].text for c in
             rm.loads((data / "Map001.rvdata2").read_bytes()).get("@events").pairs[0][1].get("@pages").items[0]
             .get("@list").items[1:3]]
    assert len(lines) == 2 and " ".join(lines).split() == ("Seni sabahtan beri bekliyorum, nerede kaldın, çok merak "
                                                         "ettim ve endişelendim artık.").split()


def test_suffix_errors_follow_vowel_harmony():
    assert tc.suffix_errors("Hepsini yutiyor!") == ["yutiyor"]
    assert tc.suffix_errors("Bu çok görünuyor.") == ["görünuyor"]
    assert tc.suffix_errors("Kötü mi?") and tc.suffix_errors("Bu çok mi önemli?")
    assert tc.suffix_errors("Gelecek misın?"), "sorunun kendi ekleri karışık"
    for fine in ("Geliyor musun?", "Yutuyor.", "On saat mi?", "Kabul mü?", "Doktor Smith burada mı?", "NASA mı?",
                 "Ne yapıyorsun?", "Güzel mi?"):
        assert tc.suffix_errors(fine) == [], fine


def test_vocabulary_flags_one_off_corruptions_of_common_words():
    lines = ["Araba burada.", "Bu araba hızlı.", "Arabanın rengi ne?"] + ["Yeni araba aldım."] * 12 \
        + ["Marianne nerede?", "Bu Marianne için.", "Dün Marianne geldi.", "Sonra Marianne gitti."]
    vocab = tc.Vocabulary(lines)
    assert vocab.odd_words("Where is the car?", "Ereba nerede? Bu ereba hızlı.") == ["ereba"]
    assert vocab.odd_words("Ask her.", "Bunu Merianne için sor.") == ["Merianne"]
    assert vocab.odd_words("I drank coffee.", "Kahve içtim, araba geldi.") == []
    assert vocab.odd_words("Ask Merianne's mother.", "Bunu Merianne'nin annesine sor.") == [], "kaynakta geçen ad"
    assert tc.Vocabulary(lines, "de").odd_words("car", "Ereba ereba") == [], "uyum yalnızca Türkçede ölçülür"


def test_changed_names_and_retry_choice():
    assert tc.changed_names("Wait for me, Marianne!", "Beni bekle, Merianne!") == ["Merianne"]
    assert tc.changed_names("Skip Mode", "Atlama Modu") == [], "başlık düzeni ad sayılmaz"
    assert tc.changed_names("We went to Ukraine.", "Ukrayna'ya gittik.",
                            tc.Vocabulary(["Ukrayna güzel.", "Ukrayna uzak."])) == [], "oyunda yerleşik karşılık"
    assert tc.garbled("Wait for me, Marianne!", "Beni bekle, Merianne! Kötü mi?") == ["Merianne", "Kötü mi"]
    assert tc.better_retry("Swallow it all!", "Hepsini yutiyor!", "Hepsini yutuyor!") == "Hepsini yutuyor!"
    assert tc.better_retry("Swallow it all!", "Hepsini yutiyor!", "Hepsini yutuyorけど!") == "Hepsini yutiyor!"
    assert tc.better_retry("Swallow it all!", "Hepsini yutiyor!", "Hepsini yutiyor!") == "Hepsini yutiyor!"


def test_gemini_asks_again_for_lines_with_garbled_words(tmp_path, monkeypatch):
    calls = []

    def urlopen(req, timeout):
        model = req.full_url.split("models/")[1].split(":")[0]
        items = json.loads(json.loads(req.data)["contents"][0]["parts"][0]["text"].split("liste:\n", 1)[1])
        calls.append((model, list(items)))
        out = [("Hepsini yutiyor!" if model == "model-a" else "Hepsini yutuyor!") if "Swallow" in s else f"TR {s}"
               for s in items]
        return _Resp(json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(out)}]}}]}).encode())

    monkeypatch.setattr(engine_renpy.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(engine_renpy, "load_gemini_api_keys", lambda: ["k1"])
    monkeypatch.setattr(engine_renpy, "fast_gemini_models", lambda order, preferred="auto": ["model-a", "model-b"])
    monkeypatch.setattr(engine_renpy, "_write_cache_file", lambda *a, **k: None)
    monkeypatch.setattr(tc, "_path", tmp_path / "q.json")
    monkeypatch.setattr(tc, "_health", {})
    cache = {}
    engine_renpy.translate_with_gemini(["Swallow it all!", "Good morning."], cache, tmp_path / "c.json", "k1",
                                       log=lambda s: None)
    assert cache["Swallow it all!"] == "Hepsini yutuyor!"
    assert calls[1] == ("model-b", ["Swallow it all!"]), "yalnızca bozuk satır, başka modelle"


def test_gemini_retries_lines_with_broken_tags_with_another_model(tmp_path, monkeypatch):
    calls = []

    def urlopen(req, timeout):
        model = req.full_url.split("models/")[1].split(":")[0]
        items = json.loads(json.loads(req.data)["contents"][0]["parts"][0]["text"].split("liste:\n", 1)[1])
        calls.append((model, list(items)))
        out = [("Bana ver, [ad]." if model == "model-a" else "Bana ver, [name].") if "[name]" in s else f"TR {s}"
               for s in items]
        return _Resp(json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(out)}]}}]}).encode())

    monkeypatch.setattr(engine_renpy.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(engine_renpy, "load_gemini_api_keys", lambda: ["k1"])
    monkeypatch.setattr(engine_renpy, "fast_gemini_models", lambda order, preferred="auto": ["model-a", "model-b"])
    monkeypatch.setattr(engine_renpy, "_write_cache_file", lambda *a, **k: None)
    monkeypatch.setattr(tc, "_path", tmp_path / "q.json")
    monkeypatch.setattr(tc, "_health", {})
    cache, failed = {}, set()
    engine_renpy.translate_with_gemini(["Give it to me, [name].", "Good morning."], cache, tmp_path / "c.json", "k1",
                                       log=lambda s: None, failed_out=failed)
    assert cache["Give it to me, [name]."] == "Bana ver, [name]." and not failed
    assert calls[1] == ("model-b", ["Give it to me, [name]."])


def test_suffix_harmony_is_repaired_by_rule():
    cases = {
        "…Ben de utaniyorum…!": "…Ben de utanıyorum…!",
        "Dürüst düşüncelerimi söyliyordum.": "Dürüst düşüncelerimi söylüyordum.",
        "Utaniyorum": "Utanıyorum",
        "Şimdiden boşalacak misin yok": "Şimdiden boşalacak mısın yok",
        "Yoksa göğüs arası mi istiyordun?": "Yoksa göğüs arası mı istiyordun?",
        "Benimle öpüşür misin?": "Benimle öpüşür müsün?",
        "Az öncesine kadar direnmüyor muydun?": "Az öncesine kadar direnmiyor muydun?",
    }
    for bad, good in cases.items():
        assert tc.repair_suffixes(bad) == good
        assert not tc.suffix_errors(good)
    untouched = ["Kapıyı açıyorum, bekliyorum, yürüyorum.", "Bunu seviyor musun?", "Ne diyorsun?", "UTANIYORUM",
                 "Hepimiz ölmeye mahkûm muyuz?", "Slime mı?", "Isstiyoruuum!", "öpüyoıyorrr", ""]
    for text in untouched:
        assert tc.repair_suffixes(text) == text, text


def test_language_list_names_the_replaced_source_language_in_the_target_language():
    # Çeviri İngilizcenin yerine yazılır: "English" seçeneği Türkçeyi açar; diğer dillerin kendi adları kalır
    assert language_names(["English", "日本語", "Start"], "en", "tr") == {"English": "Türkçe", "日本語": "日本語"}
    # Menü İngilizce adlar kullanıyorsa (Naninovel: "English", "Japanese") "Japanese" normal çevrilir
    assert language_names(["ENGLISH", "Japanese"], "auto", "tr") == {"ENGLISH": "TÜRKÇE"}
    assert language_names([" english ", "日本語"], "en", "de") == {" english ": " deutsch ", "日本語": "日本語"}
    # Japonca oyunda değişen seçenek 日本語'dur; "English" İngilizceyi açmaya devam eder
    assert language_names(["日本語", "English"], "ja", "tr") == {"日本語": "Türkçe", "English": "English"}
    # Listede hedef dil zaten varsa kaynak dilin adı değişmez (iki "Türkçe" seçeneği olmaz)
    assert language_names(["English", "Türkçe", "日本語"], "en", "tr") == \
        {"English": "English", "Türkçe": "Türkçe", "日本語": "日本語"}
    assert language_names(["English", "Japanese", "Turkish"], "en", "tr") == {"English": "English"}
    # Tek bir dil adı (ör. ders adı) ya da aynı dilin iki yazımı liste değildir: normal çevrilir
    assert language_names(["English", "Math", "History"], "en", "tr") == {}
    assert language_names(["English", "ENGLISH"], "en", "tr") == {}


def test_case_conversion_follows_the_languages_own_letters():
    assert upper("istanbul ılık", "tr") == "İSTANBUL ILIK" and lower("IŞIK İZİ", "tr") == "ışık izi"
    assert upper("time", "en") == "TIME" and lower("TIME", "en") == "time"
