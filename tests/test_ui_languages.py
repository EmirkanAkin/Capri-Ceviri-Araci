"""
Arayüzün her dilde doğru göründüğünü denetler (headless Edge, pencere açılmaz): bütün sayfalar, oyun açıkken Stüdyo,
örnek satırlı Editör ve bütün turların her adımı; çevrilmeden kalan Türkçe metin, kutusuna sığmayan / kırılan
düğme ve sekme yazıları ve yana taşan sayfa aranır. İki pencere genişliğinde (1440 ve 1180 piksel) çalışır.
"""
import json
import re
import time
from pathlib import Path

import pytest

from i18n_en import EN
from test_ui_headless import ui  # noqa: F401

LANG_DIR = Path(__file__).resolve().parent.parent / "data" / "ui_lang"
LANGS = ["en"] + sorted(p.stem for p in LANG_DIR.glob("*.json"))
PAGES = ["studio", "library", "editor", "backups", "glossary", "json", "providers", "models", "translator", "ocr", "guide"]

DEMO = r"""
S.projects = [
  {path: "C:/G/a", title: "Demo A", engine: "renpy", engine_label: "Ren'Py", active: true, status: "analyzed", unique: 12480},
  {path: "C:/G/b", title: "Demo B", engine: "unity", engine_label: "Unity", status: "paused", unique: 5400, paused_done: 2200, paused_total: 5400},
  {path: "C:/G/c", title: "Demo C", engine: "rpgmaker", engine_label: "RPG Maker", status: "translated", unique: 3100}];
S.analysis = {path: "C:/G/a", engine_detail: "Ren'Py 8", stats: {unique: 12480, words: 91000},
  estimate: {pending: 12480, cached: 0, text: "25 dk", model: "Google Gemini", basis: "avg"}, font: {text: "x", ok: false},
  advice: [{tone: "warn", text: "x", action: "font-fallback", action_label: "Yedek font ekle"}]};
S.settings.tour_done = true; S.settings.tours_seen = Object.keys(TOURS);
renderHero(); renderAnalysis(); renderLibraries();
"""
EDITOR = r"""
S.editor = {model: "gemini", query: "", onlyReview: false, onlyDirty: false, total: 120, dirty: {"Save": "Kaydet"}, compare: null,
  sources: [{model: "gemini", label: "Google Gemini", count: 120, review: 4}, {model: "local", label: "Yerel model", count: 3, review: 0}],
  items: [{src: "Save", tr: "Kaydet"}, {src: "Quit?", tr: "Quit?", flag: true, why: ["İngilizce kalmış"]}]};
renderEditor();
"""

# Türkçeye özgü harfler: Almanca (ö ü), Fransızca (ç) gibi dillerde doğal olarak geçenler İngilizce dışında aranmaz
TR_ONLY = "[ğıışŞĞİ]"
TR_ALL = "[çğıöşüÇĞİÖŞÜ]"

AUDIT = r"""
((trRe) => {
  const re = new RegExp(trRe);
  const SKIP = "textarea, input, code, pre, .cell-src, .cell-tr, .selectable, #logBox, #txOutput, [data-no-i18n], script, style, .card-title, .hero-title, .art-fallback, .lang-menu, #edProject, option";
  const shown = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const leaks = new Set(), over = new Set();
  // Sözlükte çevirisi olan bir Türkçe metin ekranda aynen duruyorsa çevrilmemiştir (Türkçe harf içermese de)
  const norm = (s) => s.replace(/\{\d+\}/g, "{}").replace(/\d[\d.,]*/g, "{}").replace(/\s+/g, " ").trim();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode())) {
    const el = n.parentElement;
    if (!el || el.closest(SKIP) || !shown(el)) continue;
    const t = n.textContent.replace(/\s+/g, " ").trim();
    if (re.test(t) || (window.__src && window.__src.has(norm(t)))) leaks.add(t.slice(0, 90));
  }
  const SEL = "button, .filter, .pill, .nav, .kbd, .hotkey, .meta-chip, .ss-more, .link-more, .tb-btn, .prov-star, .card-status, .ec-state, .page-tabs button";
  for (const el of document.querySelectorAll(SEL)) {
    if (!shown(el) || !el.textContent.trim() || getComputedStyle(el).textOverflow === "ellipsis") continue;
    if (el.scrollWidth > el.clientWidth + 2 || el.scrollHeight > el.clientHeight + 2) over.add(el.textContent.replace(/\s+/g, " ").trim().slice(0, 60));
  }
  // Seçim kutusunda seçili yazı kutuya sığıyor mu (ok simgesi ve iç boşluk ≈ 44 px)
  const ctx = document.createElement("canvas").getContext("2d");
  for (const sel of document.querySelectorAll("select")) {
    if (!shown(sel) || sel.selectedIndex < 0 || sel.closest(SKIP)) continue;
    const cs = getComputedStyle(sel);
    ctx.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    const text = sel.options[sel.selectedIndex].text;
    if (ctx.measureText(text).width + 44 > sel.clientWidth) over.add("seçim: " + text.slice(0, 50));
  }
  // Maskotun söz balonu tek satırdır (ok işareti ölçüme girer): yalnızca pencereden taşıyor mu bakılır
  for (const el of document.querySelectorAll(".m-say")) {
    const r = el.getBoundingClientRect();
    if (r.width && (r.left < 0 || r.right > innerWidth)) over.add("balon: " + el.textContent.trim());
  }
  const sc = document.querySelector("#scroll");
  return {leaks: [...leaks], over: [...over], page: sc.scrollWidth > sc.clientWidth + 2};
})
"""


def _dict(lang):
    if lang == "en":
        return EN
    return json.loads((LANG_DIR / f"{lang}.json").read_text(encoding="utf-8"))


def _sources(lang):
    """Çevirisi kaynaktan farklı olan Türkçe metinler (sayılar {} olarak) — ekranda aynen görünmemeli."""
    d = _dict(lang)
    out = set()
    for k, v in d.items():
        if v and v.strip() != k.strip():
            k2 = re.sub(r"\d[\d.,]*", "{}", re.sub(r"\{\d+\}", "{}", k))
            out.add(" ".join(k2.split()))
    return sorted(out)


def _audit(ui, lang, where, problems):
    res = ui.js(f"{AUDIT}({json.dumps(TR_ALL if lang == 'en' else TR_ONLY)})")
    for t in res["leaks"]:
        problems.append(f"{where}: çevrilmemiş: {t}")
    for t in res["over"]:
        problems.append(f"{where}: sığmıyor: {t}")
    if res["page"]:
        problems.append(f"{where}: sayfa yana taşıyor")


@pytest.mark.parametrize("width, zoom", [(1440, 1), (1180, 1), (1440, 1.25)])
@pytest.mark.parametrize("lang", LANGS)
def test_every_page_and_tour_in_every_language(ui, lang, width, zoom):
    ui.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": 860, "deviceScaleFactor": 1, "mobile": False})
    ui.js(f"S.settings.ui_scale = {zoom}; applyAppearance()")
    ui.js(f"I18N.set({json.dumps(lang)}, {json.dumps(_dict(lang), ensure_ascii=False)})")
    ui.js(f"window.__src = new Set({json.dumps(_sources(lang), ensure_ascii=False)})")
    ui.js("S.tour != null && endTour()")
    problems = []
    for page in PAGES:                                   # boş hâl (proje yok)
        ui.js(f"showPage('{page}'); S.tour != null && endTour()")
        time.sleep(0.15)
        _audit(ui, lang, f"{page} (boş)", problems)
    ui.js(DEMO)
    for page in ("studio", "library"):                   # oyun açık
        ui.js(f"showPage('{page}')")
        time.sleep(0.15)
        _audit(ui, lang, f"{page} (oyun)", problems)
    ui.js("$('#advToggle').click()")                     # gelişmiş ayarlar açık
    _audit(ui, lang, "studio (gelişmiş)", problems)
    ui.js("showPage('editor')")
    time.sleep(0.3)
    ui.js(EDITOR)
    _audit(ui, lang, "editor (satırlar)", problems)
    ui.js("document.querySelector('[data-menu=\"ioMenu\"]').click()")
    _audit(ui, lang, "editor (menü)", problems)
    ui.js("""S.editor.incons = [{key: "a", best: "Kaydet", items: [{src: "Save", tr: "Kaydet"}, {src: "Save.", tr: "Kurtar."}]}];
             S.editor.find = {find: "a", repl: "b", case: false, whole: false, preview: {count: 41, samples: [{src: "A", old: "a", new: "b"}]}};
             S.editor.onlyIncons = true; renderEditor();""")
    _audit(ui, lang, "editor (tutarsız + bul-değiştir)", problems)
    ui.js("S.editor.find.preview = {count: 0, samples: []}; S.editor.incons = []; renderEditor()")
    _audit(ui, lang, "editor (boş sonuçlar)", problems)
    for name in ui.js("Object.keys(TOURS)"):            # bütün turlar, her adım
        steps = ui.js(f"S.tour != null && endTour(); startTour('{name}'); TOURS['{name}'].steps.length")
        for i in range(steps):
            ui.js(f"S.tour = {i}; renderTour()")
            _audit(ui, lang, f"tur {name} {i + 1}", problems)
        ui.js("S.tour != null && endTour()")
    assert ui.js("__errs") == []
    assert not problems, f"[{lang} · {width}px · x{zoom}] " + "\n".join(dict.fromkeys(problems))
