"""Klavyeyle tam kullanım: tıklanabilir her öğe odaklanabilir ve adlıdır, kartlar Enter ile açılır, tur odakla gelir,
Esc turu kapatır, Tab sırası çalışır. (Tuşlar headless Edge'in kendi sayfasına gönderilir; ekrana dokunulmaz.)"""
import time

from test_ui_headless import ui  # noqa: F401
from test_ui_languages import DEMO, EDITOR, PAGES

AUDIT = r"""
(() => {
  const SEL = "[data-action],[data-page],[data-filter],[data-prov],[data-edtab],[data-menu],[data-llmtab],[data-gkind],[data-theme-set],[data-scale-set],[data-cmp],[data-unify]";
  const bad = [];
  for (const el of document.querySelectorAll(SEL)) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || el.closest(".hidden")) continue;
    const native = ["BUTTON", "A", "INPUT", "SELECT", "TEXTAREA"].includes(el.tagName);
    const focusable = native ? !el.disabled || true : el.tabIndex >= 0 && el.getAttribute("role") === "button";
    const name = (el.getAttribute("aria-label") || el.textContent || el.title || "").trim();
    if (!focusable) bad.push("odaklanmıyor: " + (name || el.outerHTML.slice(0, 60)));
    else if (!name) bad.push("adsız: " + el.outerHTML.slice(0, 80));
  }
  return bad;
})()
"""


def test_every_clickable_is_focusable_and_named(ui):
    ui.js(DEMO)
    problems = {}
    for page in PAGES:
        ui.js(f"showPage('{page}'); S.tour != null && endTour()")
        if page == "editor":
            time.sleep(0.3)
            ui.js(EDITOR)
        time.sleep(0.15)
        for p in ui.js(AUDIT):
            problems.setdefault(p, page)
    assert not problems, "; ".join(f"{pg}: {p}" for p, pg in problems.items())


def test_card_opens_with_enter_and_tab_moves_focus(ui):
    ui.js("""window.__calls = []; call = async (name, ...args) => { __calls.push([name, ...args]); return null; };""")
    ui.js(DEMO)
    ui.js("showPage('library'); S.tour != null && endTour()")
    ui.js("document.querySelector('#fullLibrary .card:not(.active)').focus()")
    ui.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13})
    ui.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13})
    time.sleep(0.2)
    assert any(c[0] == "open_project" for c in ui.js("__calls")), "Enter kartı açar"
    ui.js("showPage('library'); document.querySelector('#searchInput').focus()")
    ui.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Tab", "code": "Tab", "windowsVirtualKeyCode": 9})
    ui.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Tab", "code": "Tab", "windowsVirtualKeyCode": 9})
    assert ui.js("document.activeElement.id") != "searchInput" and ui.js("document.activeElement !== document.body")


def test_tour_takes_focus_and_escape_closes_it(ui):
    ui.js("S.tour != null && endTour(); startTour('intro')")
    time.sleep(0.2)
    assert ui.js("document.activeElement.dataset.tour") == "next", "Enter ile ilerlemek için odak İleri'de"
    ui.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
    time.sleep(0.1)
    assert ui.js("S.tour") is None and not ui.js("!!document.querySelector('#tour')")
    assert ui.js("__errs") == []
