"""Editör: bir satırı birden fazla hazır motorla aynı anda çevirip karşılaştırma."""
import time

import app_modern
import gpu_runtime
import providers
from test_app import make_bridge


def _cfg(**keys):
    cfg = providers.ProviderConfig()
    for k, v in keys.items():
        setattr(cfg, k, v)
    return cfg


def test_ready_engines_lists_selected_first_and_only_ready_ones(tmp_path, monkeypatch):
    bridge = make_bridge(tmp_path, monkeypatch, model="deepl", target="tr")
    monkeypatch.setattr(app_modern.prov, "load_provider_config", lambda: _cfg(gemini_keys=["k"], openai_key="o"))
    monkeypatch.setattr(app_modern.prov, "get_offline_model_status",
                        lambda kind: {"is_ready": kind == "opus", "backend": "ct2"})
    monkeypatch.setattr(gpu_runtime, "ct2_ready", lambda: True)
    engines = bridge._ready_engines()
    assert engines[0] == "deepl"                              # seçili motor başta
    assert "gemini" in engines and "openai" in engines and "opus" in engines
    assert "anthropic" not in engines and "nllb" not in engines
    bridge._settings["target"] = "de"                          # OPUS yalnızca İngilizce → Türkçe
    assert "opus" not in bridge._ready_engines()


def test_compare_runs_engines_in_parallel_and_isolates_failures(tmp_path, monkeypatch):
    bridge = make_bridge(tmp_path, monkeypatch, model="gemini", target="tr")
    monkeypatch.setattr(bridge, "_ready_engines", lambda: ["gemini", "openai", "opus", "deepl"])

    def fake_translate(text, source="", target="", model=""):
        time.sleep(0.3)
        if model == "openai":
            raise RuntimeError("bağlantı yok")
        return {"ok": True, "text": f"{model}: {text}", "latency": 300, "model": model.upper()}

    monkeypatch.setattr(bridge, "translate_text", fake_translate)
    started = time.time()
    results = bridge.editor_compare("Hello [mc]!")
    assert time.time() - started < 0.8                         # paralel (sırayla olsa ~0,9 sn)
    assert [r["id"] for r in results] == ["gemini", "openai", "opus"]   # en çok 3, sıra korunur
    assert results[0]["ok"] and results[0]["text"] == "gemini: Hello [mc]!"
    assert results[1]["ok"] is False and "bağlantı" in results[1]["text"]
