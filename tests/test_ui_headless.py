"""
Arayüz regresyon testi: web/index.html headless Edge'de, gerçek köprünün (CapriBridge) yanıtlarıyla açılır.
Bütün sayfalar gezilir; JavaScript hatası olmamalı, sağlayıcılar iki grupta olmalı ve arayüz İngilizce seçildiğinde
ekranda çevrilmemiş (Türkçe harfli) metin kalmamalı. Edge yoksa atlanır. Pencere açılmaz, genel girdi gönderilmez.
"""
import json
import shutil
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

from cdp_client import CDP
from i18n_en import EN
from test_app import make_bridge

ROOT = Path(__file__).resolve().parent.parent
EDGE = next((p for p in (Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                         Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")) if p.exists()), None)
pytestmark = pytest.mark.skipif(EDGE is None, reason="Microsoft Edge bulunamadı")

STUB = r"""
(() => {
  const REC = __REC__;
  window.__errs = [];
  window.addEventListener("error", (e) => __errs.push(String(e.message)));
  window.addEventListener("unhandledrejection", (e) => __errs.push(String(e.reason)));
  const api = new Proxy({}, { get: (_, name) => async (...args) =>
    (name in REC ? JSON.parse(JSON.stringify(REC[name])) : null) });
  window.pywebview = { api };
})();
"""

LEAKS = r"""
(() => {
  const SKIP = "textarea, input, code, pre, .cell-src, .cell-tr, .selectable, #logBox, #txOutput, [data-no-i18n], script, style, .demo";
  const out = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode())) {
    const el = n.parentElement;
    if (!el || el.closest(SKIP)) continue;
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    const t = n.textContent.replace(/\s+/g, " ").trim();
    if (/[çğıöşüÇĞİÖŞÜ]/.test(t)) out.add(t);
  }
  return [...out];
})()
"""

PAGES = ["studio", "library", "editor", "backups", "glossary", "json", "providers", "models", "translator", "ocr", "guide"]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def ui(tmp_path, monkeypatch):
    import secrets_store
    monkeypatch.setattr(secrets_store, "PREFIX", "CapriTest/")      # kullanıcının gerçek anahtarları okunmaz
    bridge = make_bridge(tmp_path, monkeypatch)
    rec = {"get_state": bridge.get_state(), "model_status": bridge.model_status(), "ocr_status": bridge.ocr_status(),
           "glossary_load": bridge.glossary_load("general"), "list_backups": [], "editor_sources": [],
           "ocr_windows": {"windows": [{"hwnd": 5, "title": "Demo Game", "width": 1920, "height": 1080}], "selected": 5}}
    port = _free_port()
    profile = tmp_path / "edge"
    proc = subprocess.Popen([str(EDGE), "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
                             "--window-size=1440,900", "--no-first-run", "--disable-extensions", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        page = None
        for _ in range(150):
            try:
                pages = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2))
                page = next(p for p in pages if p.get("type") == "page")
                break
            except Exception:
                time.sleep(0.1)
        assert page, "Edge başlatılamadı"
        c = CDP(page["webSocketDebuggerUrl"])
        c.call("Page.enable")
        c.call("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        c.call("Page.addScriptToEvaluateOnNewDocument",
               {"source": STUB.replace("__REC__", json.dumps(rec, ensure_ascii=False, default=str))})
        c.call("Page.navigate", {"url": (ROOT / "web" / "index.html").as_uri()})
        for _ in range(150):
            if c.js("typeof S !== 'undefined' && !!S.state && !!S.ui"):
                break
            time.sleep(0.1)
        c.js("typeof stopDemo === 'function' && stopDemo()")
        yield c
    finally:
        try:
            c.call("Browser.close")
        except Exception:
            pass
        try:
            proc.wait(10)
        except Exception:
            proc.kill()
        shutil.rmtree(profile, ignore_errors=True)


def _visit_all(c) -> None:
    for page in PAGES:
        c.js(f"document.querySelector('[data-page=\"{page}\"]').click()")
        time.sleep(0.25)
        if page == "models":                                    # ayrıntılı model listesi de taransın
            c.js("document.querySelector('[data-action=\"llm-all\"]') && document.querySelector('[data-action=\"llm-all\"]').click()")
            time.sleep(0.25)
        if page == "providers":
            for prov in c.js("[...document.querySelectorAll('[data-prov]')].map(e => e.dataset.prov)"):
                c.js(f"document.querySelector('[data-prov=\"{prov}\"]').click()")


def test_every_page_renders_without_javascript_errors(ui):
    _visit_all(ui)
    assert ui.js("__errs") == []
    ui.js("document.querySelector('[data-page=\"providers\"]').click()")
    assert ui.js("[...document.querySelectorAll('.prov-group')].map(e => e.textContent)") == ["Bulut", "Bilgisayarında"]
    ui.js("showPage('studio')")
    assert ui.js("document.querySelector('#hero').classList.contains('empty')"), "proje yokken Stüdyo bırakma alanını gösterir"
    assert "Ren'Py" in ui.js("document.querySelector('#heroEngines').textContent")
    assert ui.js("!!document.querySelector('#heroActions [data-action=\"pick\"]')")


def test_english_interface_leaves_no_turkish_text_on_screen(ui):
    ui.js(f"I18N.set('en', {json.dumps(EN, ensure_ascii=False)})")
    leaks = {}
    for page in PAGES:
        ui.js(f"document.querySelector('[data-page=\"{page}\"]').click()")
        time.sleep(0.3)
        for y in (0, 900, 1800, 2700):
            ui.js(f"document.querySelector('#scroll').scrollTop = {y}")
            time.sleep(0.05)
            for text in ui.js(LEAKS) or []:
                leaks.setdefault(text, page)
    assert not leaks, "İngilizce arayüzde çevrilmemiş metin: " + "; ".join(f"{p}: {t[:80]}" for t, p in leaks.items())
    assert ui.js("__errs") == []


def test_ctrl_s_saves_editor_changes(ui):
    ui.js("document.querySelector('[data-page=\"editor\"]').click()")
    time.sleep(0.3)
    ui.js("""window.__calls = []; call = async (name, ...args) => { __calls.push([name, ...args]); return {ok: true, msg: "ok"}; };
             S.editor = {model: "gemini", dirty: {"Hello": "Merhaba"}, items: [], offset: 0};
             document.querySelector('#editorBody').insertAdjacentHTML('beforeend', '<button id="edSave">Kaydet</button>');""")
    ui.js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 's', ctrlKey: true, bubbles: true}))")
    time.sleep(0.3)
    assert ["editor_save", "gemini", {"Hello": "Merhaba"}] in ui.js("__calls")
    ui.js("__calls.length = 0; S.editor.dirty = {}")
    ui.js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 's', ctrlKey: true, bubbles: true}))")
    time.sleep(0.2)
    assert not [c for c in ui.js("__calls") if c[0] == "editor_save"], "değişiklik yoksa kaydetmez"


def test_mascot_blinks_and_talks_only_with_its_own_frames(ui):
    """Söz balonu açılınca ağzı açık kareyle konuşur, sonra asıl pozuna döner; karesi olmayan poz hiç değişmez."""
    ui.js("""S.state.mascot_frames = ['selam_talk', 'selam_blink']; S.mascotLoaded = null;
             window.__srcs = []; startTour('intro');
             const img = document.querySelector('#tourMascot .m-img');
             new MutationObserver(() => __srcs.push(img.getAttribute('src'))).observe(img, {attributes: true});
             playMascotFx(document.querySelector('#tourMascot'));""")
    time.sleep(1.4)
    srcs = ui.js("__srcs")
    assert "mascot/selam_talk.webp" in srcs and srcs[-1] == "mascot/selam.webp", srcs
    assert ui.js("document.querySelector('#tourMascot').dataset.pose") == "selam"
    ui.js("__srcs.length = 0; S.state.mascot_frames = ['selam_talk']; mascotTalk(document.querySelector('#tourMascot'))")
    ui.js("const m = document.querySelector('#tourMascot'); setMascotPose(m, 'bak', false); mascotTalk(m)")
    time.sleep(0.6)
    assert set(ui.js("__srcs")) <= {"mascot/selam_talk.webp", "mascot/selam.webp", "mascot/bak.webp"}
    assert ui.js("document.querySelector('#tourMascot .m-img').getAttribute('src')") == "mascot/bak.webp"
    ui.js("__srcs.length = 0; S.state.mascot_frames = ['bak_blink']; window.__rnd = Math.random; Math.random = () => 0;"
          "mascotBlinkLoop(); Math.random = __rnd")
    time.sleep(2.8)
    srcs = ui.js("__srcs")
    assert "mascot/bak_blink.webp" in srcs and srcs[-1] == "mascot/bak.webp", srcs
    ui.js("endTour()")
    assert ui.js("__errs") == []


def test_editor_rows_render_with_tags_and_review_marks(ui):
    """Editör satırları çizilir: oyun etiketleri vurgulanır, incelenecek satırın nedeni görünür, araç çubuğu tek satırdır."""
    ui.js("""S.editor = {model: "gemini", query: "", onlyReview: false, total: 2, dirty: {}, compare: null,
               sources: [{model: "gemini", label: "Google Gemini", count: 2, review: 1}],
               items: [{src: "{player} joined.", tr: "{player} katıldı."},
                       {src: "Quit?", tr: "Quit?", flag: true, why: ["İngilizce kalmış"]}]};
             showPage("editor"); S.tour != null && endTour(); renderEditor();""")
    time.sleep(0.2)
    assert ui.js("document.querySelectorAll('#editorBody .trow:not(.head)').length") == 2
    assert ui.js("document.querySelector('#editorBody .cell-src .tag').textContent") == "{player}"
    assert "İngilizce kalmış" in ui.js("document.querySelector('#editorBody .cell-why').textContent")
    assert ui.js("[...document.querySelectorAll('.ed-bar [data-edtab]')].map(b => b.dataset.edtab)") == ["all", "review", "incons", "dirty"]
    assert ui.js("!!document.querySelector('#page-editor .page-head [data-ed=\"apply\"]')"), "Oyuna uygula başlıkta"
    ui.js("document.querySelector('#editorBody textarea').value = 'X'; document.querySelector('#editorBody textarea').dispatchEvent(new Event('input', {bubbles: true}))")
    assert ui.js("document.querySelector('#edSave').disabled") is False, "değişiklik olunca Kaydet etkin"
    assert ui.js("__errs") == []


def test_editor_consistency_tab_and_find_replace(ui):
    """Tutarsız sekmesi grupları gösterir ve seçilen çeviriyi gönderir; bul-değiştir önce önizler, sonra uygular."""
    ui.js("""window.__calls = [];
             call = async (name, ...args) => { __calls.push([name, ...args]);
               if (name === "editor_replace") return args[5] ? {ok: true, msg: "ok", count: 1} : {ok: true, count: 1, samples: [{src: "A", old: "Siz", new: "Sen"}]};
               if (name === "editor_unify") return {ok: true, msg: "ok"};
               return null; };
             S.editor = {model: "gemini", query: "", onlyReview: false, onlyDirty: false, total: 3, dirty: {}, compare: null,
               sources: [{model: "gemini", label: "Google Gemini", count: 3, review: 0}], items: [{src: "Save", tr: "Kaydet"}],
               incons: [{key: "save", best: "Kaydet", items: [{src: "Save", tr: "Kaydet"}, {src: "Save.", tr: "Kurtar."}]}]};
             showPage("editor"); S.tour != null && endTour(); renderEditor();""")
    time.sleep(0.2)
    assert "1" in ui.js("document.querySelector('[data-edtab=\"incons\"]').textContent")
    ui.js("document.querySelector('[data-edtab=\"incons\"]').click()")
    time.sleep(0.1)
    assert ui.js("document.querySelectorAll('.inc-group .inc-row').length") == 2
    ui.js("document.querySelector('[data-inc-best=\"0\"]').value = 'Kaydet'; document.querySelector('[data-unify=\"0\"]').click()")
    time.sleep(0.2)
    assert ["editor_unify", "gemini", ["Save", "Save."], "Kaydet"] in ui.js("__calls")
    ui.js("S.editor.onlyIncons = false; renderEditor(); document.querySelector('#edFindBtn').click()")
    ui.js("""const f = document.querySelector('#edFind'); f.value = 'Siz'; f.dispatchEvent(new Event('input', {bubbles: true}));
             const r = document.querySelector('#edRepl'); r.value = 'Sen'; r.dispatchEvent(new Event('input', {bubbles: true}));""")
    assert ui.js("document.querySelector('#edFindApply').disabled") is True, "önizlemeden uygulanmaz"
    ui.js("document.querySelector('#edFindPreview').click()")
    time.sleep(0.2)
    assert ui.js("document.querySelectorAll('.find-item').length") == 1
    ui.js("document.querySelector('#edFindApply').click()")
    time.sleep(0.2)
    assert ["editor_replace", "gemini", "Siz", "Sen", False, False, True] in ui.js("__calls")
    assert ui.js("__errs") == []
