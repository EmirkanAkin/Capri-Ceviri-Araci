"""Görünüm: açık ve koyu temada metinler okunur (kontrast), yazı boyutu büyükken tur ve maskot pencerede kalır."""
import time

import pytest

from test_ui_headless import ui  # noqa: F401
from test_ui_languages import DEMO, EDITOR, PAGES

# Görünen her metnin rengi ile arkasındaki ilk dolu zeminin kontrastı (WCAG). Devre dışı düğmeler ve süs yazıları hariç.
CONTRAST = r"""
(() => {
  const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(",").map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const bgOf = (el) => { for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor); if (c && c[3] > 0.5) return c; } return parse(getComputedStyle(document.body).backgroundColor); };
  const out = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode())) {
    const el = n.parentElement, t = n.textContent.trim();
    if (!el || !t || el.closest("[disabled], .hidden, svg, .tour, .mascot, option, select, .an-font, .card-art")) continue;
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || getComputedStyle(el).visibility === "hidden" || Number(getComputedStyle(el).opacity) < 0.6) continue;
    const fg = parse(getComputedStyle(el).color), bg = bgOf(el);
    if (fg && bg && ratio(fg, bg) < 3) out.add(`${t.slice(0, 40)} (${ratio(fg, bg).toFixed(2)})`);
  }
  return [...out];
})()
"""


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_every_page_is_readable_in_both_themes(ui, theme):
    ui.js(f"S.settings.ui_theme = '{theme}'; applyAppearance(); S.tour != null && endTour()")
    assert ui.js("document.documentElement.dataset.theme") == theme
    time.sleep(0.4)                       # renk geçişleri (0,15 sn) bitmeden ölçülmez
    problems = {}
    ui.js(DEMO)
    for page in PAGES:
        ui.js(f"showPage('{page}'); S.tour != null && endTour()")
        if page == "editor":
            time.sleep(0.3)
            ui.js(EDITOR)
        time.sleep(0.15)
        for text in ui.js(CONTRAST):
            problems.setdefault(text, page)
    assert not problems, f"[{theme}] okunması zor metin: " + "; ".join(f"{p}: {t}" for t, p in problems.items())
    assert ui.js("__errs") == []


def test_system_theme_and_appearance_menu(ui):
    ui.js("document.querySelector('[data-menu=\"viewMenu\"]').click()")
    assert not ui.js("document.querySelector('#viewMenu').classList.contains('hidden')")
    ui.js("""window.__calls = []; call = async (name, ...args) => { __calls.push([name, ...args]); return null; };
             document.querySelector('[data-theme-set="light"]').click()""")
    time.sleep(0.1)
    assert ui.js("document.documentElement.dataset.theme") == "light"
    assert ["update_settings", {"ui_theme": "light"}] in ui.js("__calls")
    ui.js("document.querySelector('[data-menu=\"viewMenu\"]').click(); document.querySelector('[data-scale-set=\"1.25\"]').click()")
    time.sleep(0.1)
    assert ui.js("document.documentElement.style.zoom") == "1.25"
    assert ui.js("document.querySelector('[data-scale-set=\"1.25\"]').classList.contains('on')")


def test_tour_and_mascot_stay_on_screen_when_text_is_large(ui):
    ui.js("S.settings.ui_scale = 1.25; applyAppearance(); S.tour != null && endTour(); startTour('intro')")
    for i in range(int(ui.js("TOURS.intro.steps.length"))):
        ui.js(f"S.tour = {i}; renderTour()")
        time.sleep(0.25)
        inside = ui.js("""(() => { const ok = (el) => { if (!el) return true; const r = el.getBoundingClientRect();
                          return r.left >= -2 && r.top >= -2 && r.right <= innerWidth + 2 && r.bottom <= innerHeight + 2; };
                          return [ok(document.querySelector('#tourCard')), ok(document.querySelector('#tourMascot'))]; })()""")
        assert inside == [True, True], f"adım {i + 1}: kart / maskot pencere dışında"
    assert ui.js("__errs") == []
