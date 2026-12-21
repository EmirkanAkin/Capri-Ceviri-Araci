/* Capri arayüzü — Python köprüsü: window.pywebview.api (app_modern.CapriBridge) */
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const icon = (name) => `<svg class="i"><use href="#i-${name}"/></svg>`;
const fmt = (n) => Number(n || 0).toLocaleString(window.I18N ? I18N.locale : "tr-TR");
/* İçerik değişmediyse DOM'a dokunulmaz: düğmeler titremez, tıklamalar kaybolmaz, görseller yeniden çözülmez. */
function setHtml(el, html) { if (el.__html !== html) { el.innerHTML = html; el.__html = html; } }
function setText(el, text) { if (el.textContent !== text) el.textContent = text; }
function setBg(el, uri) { if (el.__uri !== uri) { el.style.backgroundImage = uri ? `url("${uri}")` : ""; el.__uri = uri; } }
/* Aynı karede art arda gelen olaylar tek çizime iner. */
const queued = new Set();
function later(fn) {
  if (queued.has(fn)) return;
  queued.add(fn);
  requestAnimationFrame(() => { queued.delete(fn); fn(); });
}
function fmtDur(sec) {
  const t = Math.max(0, Math.round(sec));
  if (t < 60) return `${t} sn`;
  if (t < 3600) return t % 60 ? `${Math.floor(t / 60)} dk ${t % 60} sn` : `${t / 60} dk`;
  const m = Math.floor((t % 3600) / 60);
  return `${Math.floor(t / 3600)} sa${m ? ` ${m} dk` : ""}`;
}
const keyOf = (path) => String(path || "").toLowerCase();

// Kütüphane sekmeleri: projenin çeviri durumuna göre
const STATUS_FILTERS = [["all", "Tümü"], ["done", "Çevrilen"], ["progress", "Devam eden"], ["new", "Çevrilmeyen"]];
const statusGroup = (p) => p.status === "translated" ? "done" : ["paused", "translating", "error"].includes(p.status) ? "progress" : "new";
const STATUS = {
  new: ["Yeni proje", ""], analyzed: ["Çeviriye hazır", ""], translating: ["Çevriliyor", "warn"],
  translated: ["Çevrildi", "lime"], error: ["Çeviri başarısız", "error"], restored: ["Orijinal dosyalar", ""],
  paused: ["Durduruldu", "warn"],
};
const PROVIDERS = [
  { id: "gemini", short: "G", group: "cloud", title: "Google Gemini", tag: "Bulut · en hızlı", desc: "Hızlı ve doğal çeviri. Birden fazla anahtar paralel kullanılır; kotası dolan modelden sonrakine geçilir.",
    fields: [["gemini_keys", "API anahtarları (her satıra bir tane)", "textarea", "full"], ["gemini_model", "Model", "gemini-select", "full"]], test: "gemini_keys" },
  { id: "openai", short: "AI", group: "cloud", title: "OpenAI", tag: "Bulut · GPT", desc: "GPT modelleriyle bağlamsal, akıcı çeviri.",
    fields: [["openai_key", "API anahtarı", "password", ""], ["openai_model", "Model", "text", ""]], test: "openai_key" },
  { id: "anthropic", short: "C", group: "cloud", title: "Anthropic Claude", tag: "Bulut · edebi ton", desc: "Diyalog akıcılığı ve karakter tonunu korumada güçlü.",
    fields: [["anthropic_key", "API anahtarı", "password", ""], ["anthropic_model", "Model", "text", ""]], test: "anthropic_key" },
  { id: "deepl", short: "D", group: "cloud", title: "DeepL", tag: "Bulut · makine çevirisi", desc: "Dilbilgisine sadık çeviri (Free anahtarlar “:fx” ile biter).",
    fields: [["deepl_key", "API anahtarı", "password", "full"]], test: "deepl_key" },
  { id: "local", short: "L", group: "local", title: "Yerel model", tag: "Capri'nin içinde · internetsiz", desc: "Capri'nin içinde çalışan çeviri modelleri. Ek program, internet ya da kota gerekmez.", fields: [], test: "local" },
  { id: "ollama", short: "O", group: "local", title: "Ollama", tag: "Harici program", desc: "Ollama programıyla çalışan yerel modeller. Ollama kurulu ve açık olmalı.",
    fields: [["ollama_host", "Sunucu adresi", "text", ""], ["ollama_model", "Model", "ollama-select", "full"]], test: "ollama_host" },
];
const SAMPLES = [
  ["Diyalog", "Welcome to our tavern, hero! What brings you here tonight?"],
  ["Görev", "Find the ancient crystal hidden deep within the dragon's lair."],
  ["Romantik", "I've been waiting for you all night... come closer."],
  ["Menü", "Save Game / Load Game / Settings / Return to Title"],
  ["Etiketli", "{i}Hey [mc]{/i}, did you see {color=#f00}that{/color}?"],
];
const GLOSSARY_KINDS = [["general", "Genel"], ["rpgmaker", "RPG Maker"]];

const S = {
  api: null, state: null, settings: {}, projects: [], providers: {}, models: {}, gpu: null, stats: null,
  busy: false, busyLabel: "", progress: null, status: null, analysis: null, lastLog: "",
  filter: "all", search: "",
  log: [], notifs: [], unread: 0, drawerTab: "notifs",
  provSel: null, editor: null, glossary: { kind: "general", rows: [], filter: "" },
};

/* ── Köprü ─────────────────────────────────────────────────────────── */
async function call(name, ...args) {
  if (!S.api) return null;
  try {
    return await S.api[name](...args);
  } catch (err) {
    toast({ title: "Beklenmeyen hata", text: `${name}: ${err && err.message ? err.message : err}`, tone: "error" });
    return null;
  }
}

const HANDLERS = {
  log: (lines) => appendLog(lines),
  status: (d) => { S.status = d; later(renderHero); },
  toast: (d) => toast({ title: d.text, tone: d.tone }),
  notify: (n) => addNotif(n),
  progress: (d) => { S.progress = d; S.progressAt = Date.now(); renderProgress(); later(renderEngineCard); },
  notice: (d) => { S.notice = { text: d.text, at: Date.now() }; renderProgress(); },
  stage: (d) => { S.stageAt = Date.now(); S.stage = d; S.progress = null; (S.stagesSeen = S.stagesSeen || new Set()).add(d.key); later(renderHero); },
  task_error: (d) => {
    if (d.label === "Analiz") { S.analysisError = d; later(renderAnalysis); return; }
    S.taskError = d; later(renderHero);
  },
  analyzing: (d) => {
    S.analyzing = d.active ? d.path : null;
    if (d.active) S.analysisError = null;
    later(renderHero); later(renderAnalysis);
  },
  estimate: (d) => { if (S.analysis) { S.analysis.estimate = d; later(renderAnalysis); later(renderHero); } },
  busy: (d) => {
    const prevLabel = S.busyLabel;
    S.busy = d.busy; S.busyLabel = d.label || ""; S.cancelling = false; S.stage = null; S.progress = null;
    if (d.busy) { S.taskStart = Date.now(); S.taskError = null; S.stagesSeen = new Set(); S.notice = null; S.shownPct = 0; }
    renderHero(); renderEngineCard(); renderProgress(); renderModels(); renderAnalysis(); renderQueue();
    if (!d.busy && $("#page-editor").classList.contains("active")) loadEditor(true);
    if (!d.busy && /BepInEx/.test(prevLabel) && activeProject()) call("analyze", true);
    if (!d.busy && prevLabel === "Model indirme" && S.ollamaInfo) {   // Ollama modeli indi: listeyi ve seçimi yenile
      S.ollamaInfo = null;
      call("ollama_models").then((m) => { if (m) { S.ollamaInfo = m; S.providers.ollama_model = m.current; renderProviders(); } });
    }
  },
  analysis: (d) => { S.analysis = d; S.analysisError = null; renderAnalysis(); renderHero(); maybeGameTour(); },
  project: (p) => upsertProject(p),
  gpu: (g) => { S.gpu = g; renderEngineCard(); renderGpu(); },
  stats: (st) => { S.stats = st; },
  models: (m) => { S.models = m; renderModels(); renderProviders(); },
  backups: (list) => renderBackups(list),
  confirm: (d) => openConfirm(d),
  scan: (d) => { S.scan = d; later(renderScan); },
  queue: (q) => { setQueue(q); if ((q.items || []).length) S.queueOpen = true; later(renderQueue); later(syncQueueButtons); },
  update: (info) => { S.update = info; $("#updateDot").classList.toggle("hidden", !info.available); renderUpdate(); },
  update_progress: (p) => { S.updateProgress = p; renderUpdate(); },
  done: () => {},
  gpu_opt: (g) => { S.gpuOpt = g; S.gpuBusy = false; renderGpu(); renderEngineCard(); },
  ocr: (o) => { S.ocr = o; renderOcr(); renderEngineCard(); },
  ocr_history: (item) => { S.ocrHistory = [item, ...(S.ocrHistory || [])].slice(0, 50); renderOcrHistory(); },
};
window.OT = { receive(events) { for (const { e, d } of events) if (HANDLERS[e]) HANDLERS[e](d); } };

/* ── Açılış ────────────────────────────────────────────────────────── */
async function boot(api) {
  if (S.api) return;
  S.api = api;
  const st = await call("get_state");
  if (!st) return;
  Object.assign(S, { state: st, settings: st.settings, projects: st.projects || [], providers: st.providers,
    models: st.models, gpu: st.gpu, busy: st.busy, gpuOpt: st.gpu_opt, ocr: st.ocr, scan: st.scan });
  // Ek bulut sağlayıcıları (DeepSeek, Mistral, Grok, Groq, OpenRouter… Google Çeviri, Microsoft Translator) arka uçtan gelir
  for (const p of st.provider_catalog || []) if (!PROVIDERS.some((x) => x.id === p.id)) PROVIDERS.splice(PROVIDERS.findIndex((x) => x.group === "local"), 0, p);
  S.provSel = S.settings.model;
  S.ui = st.ui || { language: "tr", languages: [], dict: {} };
  I18N.set(S.ui.language, S.ui.dict);
  applyAppearance();
  renderLangMenu();
  renderSelects();
  renderHero();
  renderEngineCard();
  renderAnalysis();
  renderLibraries();
  renderScan();
  renderProviders();
  renderModels();
  renderTourButtons();
  renderSamples();
  renderTranslator();
  renderGpu();
  renderOcr();
  renderDrawer();
  appendLog([`Capri ${st.version} hazır.`]);
  if (S.ui.pending) setUiLanguage(S.ui.language, true);   // bu dilin arayüzü henüz üretilmemiş: arka planda hazırla
  if (!S.settings.tour_done) setTimeout(() => startTour(), 0);   // ilk açılış: arayüz çizilir çizilmez
}

/* ── Görünüm: tema (koyu / açık / sistem) ve yazı boyutu (CSS yakınlaştırması) ─────────── */
function applyAppearance() {
  const st = S.settings || {};
  const pref = st.ui_theme || "dark";
  const light = pref === "light" || (pref === "system" && matchMedia("(prefers-color-scheme: light)").matches);
  document.documentElement.dataset.theme = light ? "light" : "dark";
  const z = Number(st.ui_scale) || 1;
  document.documentElement.style.zoom = z === 1 ? "" : String(z);
  $$("[data-theme-set]").forEach((b) => b.classList.toggle("on", b.dataset.themeSet === pref));
  $$("[data-scale-set]").forEach((b) => b.classList.toggle("on", Number(b.dataset.scaleSet) === z));
}
matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => { if ((S.settings || {}).ui_theme === "system") applyAppearance(); });
/* Yakınlaştırmada getBoundingClientRect büyütülmüş, style.left/top ise yakınlaştırılmadan önceki birimdedir:
   tur ve maskot konumları bu birime çevrilir. */
const uiZoom = () => parseFloat(document.documentElement.style.zoom) || 1;
const viewW = () => innerWidth / uiZoom();
const viewH = () => innerHeight / uiZoom();
function zbox(el) {
  const r = el.getBoundingClientRect(), z = uiZoom();
  return { left: r.left / z, top: r.top / z, right: r.right / z, bottom: r.bottom / z, width: r.width / z, height: r.height / z };
}

/* ── Gezinme ───────────────────────────────────────────────────────── */
function showPage(id) {
  $$(".page").forEach((p) => p.classList.toggle("active", p.id === `page-${id}`));
  maybePageTour(id);
  $$(".nav").forEach((n) => n.classList.toggle("active", n.dataset.page === id || n.dataset.also === id));
  $("#scroll").scrollTop = 0;
  renderProgress();
  if (id === "backups") loadBackups();
  if (id === "models" || id === "providers") call("model_status").then((m) => { if (m) { S.models = m; renderModels(); renderProviders(); renderEngineCard(); } });
  if (id === "translator") setTimeout(() => $("#txInput").focus(), 50);
  if (id === "ocr") call("ocr_status").then((o) => { if (o) { S.ocr = o; renderOcr(); } });
  if (id === "ocr") call("ocr_history").then((h) => { S.ocrHistory = h || []; renderOcrHistory(); });
  if (id === "ocr") loadOcrWindows();
  if (id === "editor") loadEditor(true);
  if (id === "library") call("queue_state").then((q) => { if (q) { setQueue(q); renderQueue(); syncQueueButtons(); } });
  if (id === "glossary") loadGlossary();
  if (id === "json") $("#jsonModel").textContent = `Motor: ${S.state.model_labels[S.settings.model]}`;
}

/* ── Vitrin ────────────────────────────────────────────────────────── */
const activeProject = () => S.projects.find((p) => p.active) || null;

function artFallback(p, withName = true) {
  const initial = `<div class="initial">${esc((p.title || "?").trim()[0] || "?")}</div>`;
  return withName ? `${initial}<div class="name">${esc(p.title)}</div><div class="eng">${esc(p.engine_label)}</div>` : initial;
}

function setArt(el, uri, p) {
  setBg(el, uri);
  el.classList.toggle("art-fallback", !uri);
  setHtml(el, uri ? "" : artFallback(p));
}

function renderHero() {
  if (!S.state) return;
  const p = activeProject();
  $("#hero").classList.toggle("empty", !p);
  $("#heroIcon").classList.toggle("hidden", !!p);
  $("#heroEngines").classList.toggle("hidden", !!p);
  $("#heroTag").classList.toggle("hidden", !p);
  $("#heroPoster").classList.toggle("hidden", !p);
  const actions = $("#heroActions");
  const meta = $("#heroMeta");

  if (!p) {
    setText($("#heroTitle"), "Oyununu buraya sürükle");
    setHtml(meta, "");
    setText($("#heroDesc"), "Capri oyunun motorunu tanır, değişecek dosyaların yedeğini alır ve tek tıkla çevirir.");
    setHtml(actions, `<button class="cta" data-action="pick">${icon("plus")}Oyun klasörü seç</button>
                         <button class="ghost" data-action="scan-now">${icon("search")}Bilgisayarımdaki oyunları bul</button>`);
    showHeroError(null);
  } else {
    setArt($("#heroPoster"), p.poster, p);
    setText($("#heroTitle"), p.title);
    // Stüdyo yalnızca etkin projeyi gösterir (diğerleri "Projelerim" listesinde)
    const chips = [p.engine_label];
    const stats = (S.analysis && S.analysis.stats) || {};
    const lines = p.unique || stats.unique;
    if (lines) chips.push(`${stats.exact === false ? "~" : ""}${fmt(lines)} satır`);
    else if (S.analysis && S.analysis.meta) chips.push(S.analysis.meta);
    chips.push(S.state.model_labels[S.settings.model].replace(/ \(.*\)/, ""));
    chips.push(`${S.settings.source.toUpperCase()} → ${S.settings.target.toUpperCase()}`);
    setHtml(meta, chips.map((c) => `<span class="meta-chip">${esc(c)}</span>`).join(""));
    const view = heroActive(p);
    setHero(view.tag, view.tone);
    setText($("#heroDesc"), view.desc);
    setHtml(actions, view.actions);
    showHeroError(view.error || null);
  }
  const running = !!(p && p.active && (S.busy || S.analyzing));
  $("#heroProgress").classList.toggle("hidden", !running);

    renderProgress();
}

function setHero(tag, tone) {
  const el = $("#heroTag");
  setText(el, tag);
  el.className = `eyebrow ${tone}`;
}

function showHeroError(err) {
  const box = $("#heroError");
  box.classList.toggle("hidden", !err);
  if (!err) return;
  setHtml(box, `<div class="he-title">${icon("alert")}${esc(err.title)}</div><p>${esc(err.hint)}</p>
    ${err.detail ? `<details><summary>Teknik ayrıntılar</summary><code class="selectable">${esc(err.detail)}</code></details>` : ""}`);
}

/* Etkin proje için tek doğruluk kaynağı: etiket, açıklama ve düğmeler aynı durumdan türetilir. */
function heroActive(p) {
  const r = p.last_result || {};
  const editor = `<button class="ghost" data-page="editor">${icon("edit")}Editör</button>`;
  const restore = `<button class="ghost" data-action="restore">${icon("undo")}Orijinale dön</button>`;
  const folder = `<button class="ghost" data-action="open-game">${icon("folder")}Oyun klasörü</button>`;
  const play = `<button class="ghost" data-action="play-game">${icon("play")}Oyna</button>`;
  const reanalyze = `<button class="ghost" data-action="analyze">${icon("scan")}Yeniden analiz</button>`;
  // Büyük oyunlarda önce küçük bir parça: oyunda bakılır, beğenilirse "Kaldığı yerden devam et"
  const trial = `<button class="ghost" data-action="translate-trial" title="Önce ilk satırları çevirip oyunda bak; beğenirsen kalanını çevir">${icon("play")}İlk ${fmt(TRIAL_LINES)} satırı dene</button>`;
  const pick = p.engine !== "unreal" && p.engine ? `<button class="ghost" data-action="translate-pick" title="Yalnızca seçtiğin dosyaları (ör. ilk bölüm, haritalar ya da sahneler) çevir; kalanı sonra kaldığı yerden">${icon("folder")}Dosya seç</button>` : "";
  const bx = S.analysis && S.analysis.bepinex;
  const bepinex = !bx || !bx.needed ? ""
    : !bx.installed ? `<button class="ghost" data-action="bepinex-install">${icon("download")}BepInEx kur</button>`
    : bx.managed ? `<button class="ghost" data-action="bepinex-uninstall">${icon("trash")}BepInEx'i kaldır</button>` : "";
  const stop = S.cancelling ? `<button class="stop-btn" disabled><span class="spinner"></span>Durduruluyor…</button>`
    : `<button class="stop-btn" data-action="cancel">${icon("stop")}Durdur</button>`;

  if (S.busy && S.busyLabel === "Çeviri") {
    return { tag: "Çeviri devam ediyor", tone: "run",
      desc: S.cancelling ? "Geçerli parti bitince duracak. Yapılan çeviriler kaydediliyor." : ((S.stage && S.stage.label) || "Çeviri başlatılıyor") + "…",
      actions: `<button class="cta is-running" disabled><span class="spinner dark"></span>Çeviri devam ediyor<span class="cta-pct" id="ctaPct"></span></button>${stop}` };
  }
  if (S.busy) {
    return { tag: `${S.busyLabel || "İşlem"} sürüyor`, tone: "run", desc: (S.status && S.status.text) || "Lütfen bekle…",
      actions: `<button class="cta is-running" disabled><span class="spinner dark"></span>${esc(S.busyLabel || "İşlem")} sürüyor</button>${stop}` };
  }
  if (S.analyzing) {
    return { tag: "Analiz ediliyor", tone: "run",
      desc: "Metinler taranıyor; bu sırada başka bir projeye geçebilirsin.",
      actions: `<button class="cta is-running" disabled><span class="spinner dark"></span>Analiz ediliyor</button>${editor}` };
  }
  const err = S.taskError || (p.status === "error" ? p.last_error : null);
  if (err) {
    const go = err.action && err.action.page ? `<button class="ghost" data-page="${esc(err.action.page)}">${esc(err.action.label)}</button>`
      : err.action && err.action.update ? `<button class="ghost" data-action="update-open">${icon("download")}${esc(err.action.label)}</button>` : "";
    return { tag: p.status === "error" ? "Çeviri başarısız" : "İşlem yapılamadı", tone: "err", desc: "Çeviri durdu; şu an çalışan bir işlem yok.", error: err,
      actions: `<button class="cta" data-action="translate">${icon("undo")}Tekrar dene</button>${go}
        <button class="ghost" data-action="show-log">${icon("terminal")}Teknik günlük</button>${reanalyze}` };
  }
  if (p.status === "translated") {
    const parts = [r.written !== undefined ? `${fmt(r.written)} satır oyuna yazıldı` : "Çeviri oyuna yazıldı"];
    if (r.took) parts.push(fmtDur(r.took));
    if (p.last_action_at) parts.push(relTime(p.last_action_at));
    if (r.failed) parts.push(`${fmt(r.failed)} satır incelenmeli`);
    return { tag: "Çeviri tamamlandı", tone: "ok", desc: `${parts.join(" · ")}.`,
      actions: `<button class="cta is-done" disabled>${icon("check")}Çeviri tamamlandı</button>
        ${play}<button class="ghost" data-action="translate">${icon("undo")}Baştan çevir</button>${editor}${folder}${bepinex}${restore}` };
  }
  if (p.status === "paused") {
    const pct = p.paused_total ? Math.round((p.paused_done / p.paused_total) * 100) : 0;
    return { tag: "Durduruldu", tone: "warn",
      desc: pct ? `%${pct} tamamlanmıştı. Devam edince kaldığı yerden sürer, tekrar ödemezsin.` : "Devam edince kaldığı yerden sürer, tekrar ödemezsin.",
      actions: `<button class="cta" data-action="translate">${icon("play")}Kaldığı yerden devam et</button>${pick}${bepinex}${reanalyze}${editor}${restore}` };
  }
  const est = S.analysis && S.analysis.estimate;
  const desc = est && est.pending && est.text ? `Çeviriye hazır: ${fmt(est.pending)} satır, ${est.text}. İstediğin an durdurabilirsin.`
    : est && est.lines && !est.pending ? "Tüm satırlar önbellekte hazır; çeviri birkaç saniyede biter, API harcanmaz."
    : "Tek tıkla çevir; istediğin an durdur, düzelt ya da orijinal dosyalarına dön.";
  return { tag: p.status === "restored" ? "Orijinal dosyalar" : "Çeviriye hazır", tone: "", desc,
    actions: `<button class="cta" data-action="translate">${icon("play")}Çeviriyi başlat</button>${est && est.pending > TRIAL_LINES * 2 ? trial : ""}${pick}${bepinex}${reanalyze}${editor}${play}${restore}` };
}

const STEPS = [["backup", "Yedek"], ["prepare", "Hazırlık"], ["translate", "Çeviri"], ["write", "Yazma"]];

function progressFacts() {
  const pr = S.progress;
  const elapsed = (Date.now() - (S.taskStart || Date.now())) / 1000;
  const facts = [];
  const est = S.analysis && S.analysis.estimate;
  const firstWait = (Date.now() - (S.stageAt || S.taskStart || Date.now())) / 1000;
  if (pr && pr.done > 0 && pr.eta_s !== null && pr.eta_s !== undefined) {
    const left = Math.max(0, pr.eta_s - (Date.now() - S.progressAt) / 1000);
    facts.push(["Kalan süre", left < 2 ? "az kaldı" : `~${fmtDur(left)}`]);
  } else if (S.stage && S.stage.key === "translate") {
    // İlk sonuç gelmeden: tahmin geri sayılır; aşılırsa bunu dürüstçe söyler
    const left = est && est.seconds ? est.seconds - firstWait : null;
    facts.push(["Kalan süre", left === null ? "hesaplanıyor…" : left > 5 ? `~${fmtDur(left)} (tahmin)` : "ilk sonuç bekleniyor"]);
  }
  if (pr && pr.rate) facts.push(["Hız", pr.rate]);
  if (S.busy) facts.push(["Geçen", fmtDur(elapsed)]);
  return facts;
}

/* Çubuk yalnızca ileri gider: parti arasında gerçek hıza göre ilerler, bir sonraki partiyi geçmez. */
function shownPercent() {
  const pr = S.progress;
  if (!S.busy || !S.stage || S.stage.key !== "translate" || !pr || !pr.total) return pr ? pr.pct : null;
  const elapsed = (Date.now() - (S.progressAt || Date.now())) / 1000;
  const est = S.analysis && S.analysis.estimate;
  const rate = pr.done > 0 && pr.eta_s ? (pr.total - pr.done) / Math.max(pr.eta_s, 1)
    : est && est.seconds ? (est.pending || pr.total) / est.seconds : 0;
  const ahead = Math.min(rate * elapsed, Math.max(pr.total * 0.08, 30) * 0.9);
  const pct = Math.min(99, ((pr.done + ahead) / pr.total) * 100);
  S.shownPct = Math.max(S.shownPct || 0, pct, pr.pct);
  return S.shownPct;
}

function renderProgress() {
  const pr = S.progress;
  const pct = shownPercent();
  for (const bar of [$("#heroBar"), $("#taskBar")]) {
    bar.classList.toggle("indeterminate", pct === null);
    bar.firstElementChild.style.width = pct === null ? "" : `${pct}%`;
  }
  const translating = S.busy && S.busyLabel === "Çeviri";
  const label = S.analyzing && !S.busy ? "Analiz ediliyor" : (S.stage && S.stage.label) || (S.busy ? `${S.busyLabel || "İşlem"} sürüyor` : "");
  setText($("#progPct"), pr && pr.done > 0 ? `%${Math.floor(pr.pct)}` : `${label}…`);
  setText($("#progMeta"), pr ? `${fmt(pr.done)} / ${fmt(pr.total)} ${pr.unit || ""}`.trim() : "");
  const current = translating && S.stage ? STEPS.findIndex(([k]) => k === S.stage.key) : -1;
  const seen = S.stagesSeen || new Set();
  const isDone = (k, i) => i !== current && (i < current || seen.has(k));
  setHtml($("#progSteps"), translating ? STEPS.map(([k, name], i) => `<span class="ps ${isDone(k, i) ? "done" : i === current ? "now" : ""}">
    <b>${isDone(k, i) ? icon("check") : i + 1}</b>${name}</span>`).join("") : "");
  const facts = progressFacts();
  setHtml($("#progFacts"), facts.map(([k, v]) => `<span><em>${k}</em>${esc(v)}</span>`).join("")
    + (S.notice && Date.now() - S.notice.at < 20000 ? `<span class="hint warn">${esc(S.notice.text)}</span>`
      : translating && S.stage && S.stage.key === "translate" && !(pr && pr.done) ? `<span class="hint">İlk sonuçlar bekleniyor; gelince süre netleşir.</span>` : ""));
  const ctaPct = $("#ctaPct");
  if (ctaPct) setText(ctaPct, pr ? `%${Math.floor(pr.pct)}` : "");
  const heroShowsIt = $("#page-studio").classList.contains("active") && !!activeProject();
  $("#taskbar").classList.toggle("hidden", !S.busy || heroShowsIt);
  setText($("#taskLabel"), (S.stage && S.stage.label) || S.busyLabel || "İşlem");
  const left = facts.find(([k]) => k === "Kalan süre");
  setText($("#taskMeta"), pr ? `%${Math.floor(pr.pct)} · ${fmt(pr.done)}/${fmt(pr.total)}${left ? ` · kalan ${left[1]}` : ""}` : "hazırlanıyor…");
}
/* İlerleme olayları arasında kalan/geçen süre saniye saniye akar. */
setInterval(() => { if (S.busy && document.visibilityState === "visible") renderProgress(); }, 1000);

/* Metindeki oyun etiketleri ({...}, [...], \C[n]) vurgulanır (editör satırları). */
function highlightTags(text) {
  return esc(text).replace(/(\{[^}]*\}|\[[^\]]*\]|\\C\[\d+\])/g, '<span class="tag">$1</span>');
}

/* ── Kenar çubuğu motor kartı ──────────────────────────────────────── */
function providerStatus(id) {
  const pv = S.providers || {};
  if (id === "gemini") return pv.gemini_keys && pv.gemini_keys.length ? [`Hazır · ${pv.gemini_keys.length} anahtar`, "ok"] : ["Anahtar gerekli", "warn"];
  if (["openai", "anthropic", "deepl"].includes(id)) return pv[`${id}_key`] ? ["Hazır", "ok"] : ["Anahtar gerekli", "warn"];
  if (id === "custom") return pv.custom_base_url ? ["Hazır", "ok"] : ["Adres gerekli", "warn"];
  if (PROVIDERS.some((p) => p.id === id && p.kind)) return pv[`${id}_key`] ? ["Hazır", "ok"] : ["Anahtar gerekli", "warn"];
  if (id === "ollama") return ["Yerel sunucu", ""];
  if (id === "local") {
    const using = LOCAL_ENGINES.includes(S.settings.model) ? localEngines().find((e) => e.using) : null;
    if (using && using.ready) return [`Hazır · ${using.title}`, "ok"];
    const ready = localEngines().find((e) => e.ready);
    return ready ? [`Hazır · ${ready.title}`, "ok"] : ["İndirilmedi", "warn"];
  }
  const m = S.models && S.models[id];
  return m && m.is_ready ? ["Kurulu", "ok"] : ["Kurulu değil", "warn"];
}

function renderEngineCard() {
  if (!S.state) return;
  const title = S.state.model_labels[S.settings.model] || S.settings.model;
  $("#engineTitle").textContent = title;
  $("#engineTitle").title = title;
  const [text, tone] = S.busy ? [S.progress ? `%${Math.floor(S.progress.pct)}` : (S.busyLabel || "İşlem"), "warn"]
    : providerStatus(S.settings.model);
  setText($("#engineState"), text);
  $(".engine-chip").dataset.tone = tone || "";
  const o = S.ocr || {};
    $("#ocrDot").classList.toggle("hidden", !o.pin_active);
  $("#libraryDot").classList.toggle("hidden", !((S.scan && S.scan.found && S.scan.found.length) || S.projects.some((p) => p.status === "translating")));
}

/* ── Ayarlar ───────────────────────────────────────────────────────── */
function renderSelects() {
  const st = S.state;
  $("#sourceSelect").innerHTML = st.source_languages.map((l) => `<option value="${esc(l.code)}">${esc(l.label)}</option>`).join("");
  $("#targetSelect").innerHTML = st.target_languages.map((l) => `<option value="${esc(l.code)}">${esc(l.label)}</option>`).join("");
  const group = (label, ids) => `<optgroup label="${label}">${ids.map((m) => `<option value="${m}">${esc(st.model_labels[m])}</option>`).join("")}</optgroup>`;
  $("#modelSelect").innerHTML = group("Bulut", ["gemini", "openai", "anthropic", "deepl"]) + group("Yerel", ["local", "ollama", "opus", "nllb"]);
  syncSettingsUi();
}

function syncSettingsUi() {
  $("#sourceSelect").value = S.settings.source;
  $("#targetSelect").value = S.settings.target;
  $("#modelSelect").value = S.settings.model;
  $("#backupToggle").checked = !!S.settings.backup;
  $("#nsfwToggle").checked = !!S.settings.nsfw;
  $("#qualityToggle").checked = !!S.settings.quality_pass;
  $("#compileToggle").checked = S.settings.renpy_compile_check !== false;
  $("#soundToggle").checked = S.settings.sound !== false;
  $("#notifyToggle").checked = S.settings.notify !== false;
  $("#memoryToggle").checked = S.settings.memory !== false;
  $("#namesToggle").checked = S.settings.auto_names !== false;
  $("#hybridToggle").checked = !!S.settings.hybrid;
  $("#hybridEngineRow").hidden = !S.settings.hybrid;
  $("#hybridEngine").value = S.settings.hybrid_engine || "auto";
  const p = PROVIDERS.find((x) => x.id === S.settings.model);
  const [st] = providerStatus(S.settings.model);
  $("#modelHint").textContent = p ? `${p.tag} · ${st}` : "";
}

async function updateSettings(patch) {
  Object.assign(S.settings, patch);
  syncSettingsUi(); renderEngineCard(); renderHero(); renderProviders(); renderOcr();
  if ("ui_theme" in patch || "ui_scale" in patch) applyAppearance();
  const saved = await call("update_settings", patch);
  if (saved) S.settings = saved;
}

function renderAnalysis() {
  const box = $("#analysisPanel");
  const active = activeProject();
  const a = S.analysis;
  const tile = (ic, label, value, sub, tone = "") => `<div class="an-tile ${tone}"><div class="an-label">${icon(ic)}${label}</div>
    <div class="an-value">${value}</div><div class="an-sub">${sub}</div></div>`;
  if (!active) {
    setHtml(box, "");
    return;
  }
  if (S.analyzing) {
    setHtml(box, `<div class="an-state"><span class="spinner"></span><div><b>Oyun analiz ediliyor</b><p>Metinler, fontlar ve dosya yapısı kontrol ediliyor. Sonucu bir sonraki açılışta anında gelir.</p></div></div>`);
    return;
  }
  if (S.analysisError) {
    const e = S.analysisError;
    setHtml(box, `<div class="an-state warn">${icon("alert")}<div><b>Analiz tamamlanamadı: ${esc(e.title)}</b><p>${esc(e.hint)}</p>
      ${e.detail ? `<details><summary>Teknik ayrıntılar</summary><code class="selectable">${esc(e.detail)}</code></details>` : ""}
      <div class="row-actions"><button class="btn" data-action="analyze">${icon("scan")}Tekrar dene</button></div></div></div>`);
    return;
  }
  if (!a) {
    setHtml(box, `<p class="an-empty">Analiz bekleniyor…</p>`);
    return;
  }
  const st = a.stats || {};
  const est = a.estimate || {};
  const approx = st.exact === false ? "yaklaşık " : "";
  const done = active.status === "translated";
  let tiles = "";
  tiles += tile("gamepad", "Oyun motoru", esc(a.engine_detail || active.engine_label), esc(active.title));
  if (st.unique) {
    tiles += done
      ? tile("check", "Çevrilecek metin", "Kalmadı", `${approx}${fmt(st.unique)} satırın tamamı işlendi`, "ok")
      : tile("lines", "Çevrilecek metin", `${est.exact === false ? "~" : ""}${fmt(est.pending ?? st.unique)} satır`,
          `Toplam ${approx}${fmt(st.unique)} satır · ${approx}${fmt(st.words)} kelime`);
    tiles += tile("archive", "Hazır çeviri", `${fmt(est.cached)} satır`,
      est.cached ? "Önbellekte; tekrar ücret ödemezsin" : "Bu motorla henüz çevrilmiş satır yok");
    tiles += done ? tile("zap", "Süre", active.last_result && active.last_result.took ? fmtDur(active.last_result.took) : "Tamamlandı", "Son çevirinin süresi")
      : tile("zap", "Tahmini süre", est.pending ? esc(est.text || "—") : "Birkaç saniye",
        !est.pending ? "Tüm satırlar önbellekte"
          : `${esc(est.model || "")}${est.workers > 1 ? ` · ${est.workers} anahtar` : ""}<br>${est.basis === "learned" ? "Önceki çevirilerindeki hızına göre" : "Ortalama hıza göre; çeviri başlayınca netleşir"}`
            + (est.cost ? `<br>Maliyet: ${esc(est.cost.text)} (fiyatlar değişebilir)` : ""));
  } else {
    tiles += tile("lines", "Çevrilecek metin", "Bulunamadı", "Dosyalarda okunabilir metin yok", "warn");
  }
  if (a.font) tiles += tile("type", "Türkçe harfler", esc(a.font.text), a.font.ok ? "Oyunun fontu destekliyor" : "Oyun içinde kontrol et", a.font.ok ? "" : "warn");
  const advice = (a.advice || []).map((x) => `<div class="an-advice ${esc(x.tone)}">${icon(x.tone === "warn" ? "alert" : "sparkle")}<span>${esc(x.text)}</span>${
    x.action ? `<button class="btn sm" data-action="${esc(x.action)}" ${S.busy ? "disabled" : ""}>${esc(x.action_label || "")}</button>` : ""}</div>`).join("");
  const tech = (a.notes || []).length ? `<details class="an-tech"><summary>Teknik ayrıntılar</summary>
    <ul class="notes">${a.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul></details>` : "";
  const fontBox = a.font_file ? `<div class="an-font" id="fontPreview"><span class="spinner"></span></div>` : "";
  setHtml(box, `<div class="an-grid">${tiles}</div>${fontBox}${advice ? `<div class="an-list"><div class="an-list-title">Çeviriden önce bil</div>${advice}</div>` : ""}${tech}`);
  if (a.font_file) renderFontPreview(a.font_file);
}

/* Font önizlemesi: oyunun fontuyla örnek satır; yedek font indirilmişse eksik harfleri yedekten alan ikinci satır */
async function renderFontPreview(path) {
  S.fontPrev = S.fontPrev || {};
  const key = `${path}|${S.settings.target}`;
  const fp = S.fontPrev[key] || (S.fontPrev[key] = await call("font_preview", path));
  const box = $("#fontPreview");
  if (!box) return;
  if (!fp || !fp.image) { box.remove(); return; }
  setHtml(box, `<div class="an-font-row"><span class="an-label">${icon("type")}Oyunun fontuyla · ${esc(fp.name)}</span><img src="${fp.image}" alt="${esc(fp.text)}"></div>
    ${fp.fallback ? `<div class="an-font-row"><span class="an-label">${icon("check")}Yedek fontla (çeviriden sonra)</span><img src="${fp.fallback}" alt="${esc(fp.text)}"></div>` : ""}`);
}

/* ── Kütüphane ─────────────────────────────────────────────────────── */
function upsertProject(p) {
  const i = S.projects.findIndex((x) => keyOf(x.path) === keyOf(p.path));
  if (p.active) S.projects.forEach((x) => { x.active = false; });
  if (i >= 0) S.projects[i] = { ...S.projects[i], ...p };
  else S.projects.unshift(p);
  later(renderHero); later(renderLibraries); later(renderEngineCard);
}

function filtered() {
  const q = S.search.trim().toLocaleLowerCase("tr-TR");
  return S.projects.filter((p) => (S.filter === "all" || statusGroup(p) === S.filter) &&
    (!q || p.title.toLocaleLowerCase("tr-TR").includes(q) || keyOf(p.path).includes(q)));
}

function filtersHtml() {
  return `<div class="filters" role="tablist">${STATUS_FILTERS.map(([id, name]) => {
    const count = id === "all" ? S.projects.length : S.projects.filter((p) => statusGroup(p) === id).length;
    return `<button class="filter ${S.filter === id ? "on" : ""}" role="tab" aria-selected="${S.filter === id}" data-filter="${id}">${name}<span>${count}</span></button>`;
  }).join("")}</div>`;
}

function cardHtml(p) {
  const art = p.poster ? `<div class="card-art" style="background-image:url('${p.poster}')"></div>`
    : `<div class="card-art art-fallback">${artFallback(p, false)}</div>`;
  const [label, tone] = STATUS[p.status] || ["Yeni proje", ""];
  const meta = [p.engine_label, p.unique ? `${fmt(p.unique)} satır` : ""].filter(Boolean).join(" · ");
  const pct = p.status === "paused" && p.paused_total ? Math.round((p.paused_done / p.paused_total) * 100) : null;
  const queued = inQueue(p.path);
  return `<div class="card ${p.active ? "active" : ""}" data-action="open" data-path="${esc(p.path)}" title="${esc(p.path)}" tabindex="0" role="button" aria-label="${esc(p.title)}">
    ${art}
    <div class="card-body">
      <div class="card-title">${esc(p.title)}</div>
      <div class="card-meta">${esc(meta)}</div>
      <div class="card-status ${tone}"><i></i>${esc(label)}${pct !== null ? ` · %${pct}` : ""}</div>
      ${pct !== null ? `<div class="bar card-bar"><i style="width:${pct}%"></i></div>` : ""}
    </div>
    <div class="card-tools">
      ${p.status !== "translated" ? `<button class="card-queue ${queued ? "on" : ""}" data-action="queue-add" data-path="${esc(p.path)}" title="${queued ? "Toplu çeviri sırasında" : "Toplu çeviri sırasına ekle"}">${icon(queued ? "check" : "play")}</button>` : ""}
      <button class="card-remove" data-action="remove" data-path="${esc(p.path)}" title="Kütüphaneden kaldır">${icon("x")}</button>
    </div></div>`;
}

function renderLibraries() {
  const items = filtered();
  const empty = S.search ? `<div class="empty">“${esc(S.search)}” için sonuç yok.</div>` : "";
  $("#homeLibrary").closest(".section").classList.toggle("hidden", !S.projects.length);
  if (!S.projects.length) {
    setHtml($("#homeLibrary"), "");
    setHtml($("#libFilters"), "");
    setHtml($("#fullLibrary"), `<div class="empty">Henüz proje yok. “Oyun ekle” ile ilk oyununu seç.</div>`);
    return;
  }
  setHtml($("#homeLibrary"), `<div class="grid">${S.projects.slice(0, 6).map(cardHtml).join("")}</div>`);
  setHtml($("#libFilters"), filtersHtml());
  setHtml($("#fullLibrary"), items.length ? `<div class="grid">${items.map(cardHtml).join("")}</div>` : empty);
}

async function selectProject(p) {
  if (!p) return;
  if (S.analysis && keyOf(S.analysis.path) !== keyOf(p.path)) S.analysis = null;   // aynı oyunun sonucu önce gelmiş olabilir
  S.status = null;
  S.taskError = null;
  S.analysisError = null;
  upsertProject(p);
  renderHero(); renderAnalysis();
  showPage("studio");
}
/* Disk yavaşsa tıklanan kart hemen tepki verir; hızlıysa hiç titremez. */
const openProject = async (path) => {
  const timer = setTimeout(() => $$(`.card[data-path="${CSS.escape(path)}"]`).forEach((c) => c.classList.add("is-loading")), 150);
  const project = await call("open_project", path);
  clearTimeout(timer);
  $$(".card.is-loading").forEach((c) => c.classList.remove("is-loading"));
  await selectProject(project);
};
const pickFolder = async () => selectProject(await call("pick_folder"));
/* Düğme anında tepki verir; arka plandan gelen olaylar durumu doğrular. */
const TRIAL_LINES = 300;
async function startTranslate(trial = 0, only = null) {
  Object.assign(S, { busy: true, busyLabel: "Çeviri", taskStart: Date.now(), taskError: null, stage: null, progress: null });
  renderHero(); renderEngineCard();
  if ((await call("translate", trial, only)) !== true) { S.busy = false; S.busyLabel = ""; renderHero(); renderEngineCard(); }
}

/* Dosya seçerek çeviri: oyunun betik / harita / sahne dosyaları listelenir, yalnızca seçilenlerin satırları çevrilir */
async function openScriptPicker() {
  const files = (await call("translatable_files")) || [];
  if (!files.length) { toast({ title: "Çevrilecek dosya bulunamadı", tone: "warn" }); return; }
  const renpy = files.some((f) => f.size !== undefined);
  const kb = (n) => n >= 1048576 ? `${(n / 1048576).toFixed(1).replace(".", ",")} MB` : `${fmt(Math.max(1, Math.round(n / 1024)))} KB`;
  const wrap = document.createElement("div");
  wrap.className = "modal-wrap";
  wrap.innerHTML = `<div class="modal pick-modal" role="dialog" aria-modal="true"><h3>Çevrilecek dosyaları seç</h3>
    <p>Yalnızca seçtiğin dosyaların satırları çevrilir. Kalanı sonra "Kaldığı yerden devam et" ile çevrilir; çevrilen satırlar için yeniden ödemezsin.</p>
    ${renpy ? `<p>Oyunun ortak menü metinleri her zaman çevrilir.</p>` : ""}
    <div class="pick-tools"><button class="btn sm" data-pick-all="1">Tümünü seç</button><button class="btn sm" data-pick-all="0">Hiçbirini</button><span class="pick-count"></span></div>
    <div class="pick-list">${files.map((f) => `<label class="pick-row"><input type="checkbox" value="${esc(f.name)}"><span class="pick-name"><span data-no-i18n>${esc(f.name)}</span>${f.label ? ` <span class="pick-label" data-no-i18n>${esc(f.label)}</span>` : ""}</span><span class="pick-size">${f.lines !== undefined ? `${fmt(f.lines)} satır` : kb(f.size)}</span></label>`).join("")}</div>
    <div class="row-actions"><button class="btn" data-pick-cancel>Vazgeç</button><button class="btn lime" data-pick-go disabled>${icon("play")}Seçilenleri çevir</button></div></div>`;
  const boxes = () => [...wrap.querySelectorAll(".pick-list input")];
  const sync = () => {
    const n = boxes().filter((b) => b.checked).length;
    wrap.querySelector(".pick-count").textContent = `${fmt(n)} / ${fmt(files.length)} dosya`;
    wrap.querySelector("[data-pick-go]").disabled = !n;
  };
  wrap.addEventListener("change", sync);
  wrap.addEventListener("click", (ev) => {
    const all = ev.target.closest("[data-pick-all]");
    if (all) { boxes().forEach((b) => { b.checked = all.dataset.pickAll === "1"; }); sync(); return; }
    if (ev.target === wrap || ev.target.closest("[data-pick-cancel]")) { wrap.remove(); return; }
    if (ev.target.closest("[data-pick-go]")) {
      const chosen = boxes().filter((b) => b.checked).map((b) => b.value);
      wrap.remove();
      if (chosen.length) startTranslate(0, chosen);
    }
  });
  wrap.addEventListener("keydown", (ev) => { if (ev.key === "Escape") wrap.remove(); });
  document.body.appendChild(wrap);
  sync();
  wrap.querySelector("[data-pick-all]").focus();
}

/* Ekran çevirisi: izlenecek alan, oyun penceresinin görüntüsü üzerinde sürüklenerek (ya da ok tuşlarıyla) ayarlanır */
const AREA_MIN = 0.02;
const clamp = (v, low, high) => Math.min(high, Math.max(low, v));
const AREA_NOTE = { found: "Altyazı bulundu. Kutuyu sürükleyerek ya da köşelerinden çekerek düzeltebilirsin.",
  saved: "Bu pencerede en son izlediğin alan. Oyun değiştiyse “Yeniden bul”a bas.",
  none: "Altyazı bulunamadı. Kutuyu konuşmaların çıktığı yere sen taşı." };
function moveArea([x, y, w, h], dx, dy, grip) {
  if (!grip) return [clamp(x + dx, 0, 1 - w), clamp(y + dy, 0, 1 - h), w, h];
  let [x1, y1] = [x + w, y + h];
  if (grip.includes("w")) x = clamp(x + dx, 0, x1 - AREA_MIN);
  if (grip.includes("e")) x1 = clamp(x1 + dx, x + AREA_MIN, 1);
  if (grip.includes("n")) y = clamp(y + dy, 0, y1 - AREA_MIN);
  if (grip.includes("s")) y1 = clamp(y1 + dy, y + AREA_MIN, 1);
  return [x, y, x1 - x, y1 - y];
}
function openAreaPicker(first) {
  const wrap = document.createElement("div");
  wrap.className = "modal-wrap";
  wrap.innerHTML = `<div class="modal area-modal" role="dialog" aria-modal="true"><h3>İzlenecek alan</h3>
    <p class="area-note"></p>
    <div class="area-stage"><img alt="" draggable="false"><div class="area-box" tabindex="0" role="group" aria-label="İzlenecek alan">
      ${["nw", "n", "ne", "e", "se", "s", "sw", "w"].map((g) => `<i data-grip="${g}"></i>`).join("")}</div></div>
    <div class="area-read"><span>Bu alanda okunan</span><b data-no-i18n></b></div>
    <p class="area-keys">Ok tuşları kutuyu taşır, Shift + ok tuşları boyutunu değiştirir.</p>
    <div class="row-actions"><button class="btn" data-area="search">Yeniden bul</button><span class="grow"></span><button class="btn" data-area="cancel">Vazgeç</button><button class="btn lime" data-area="go">${icon("pin")}İzlemeye başla</button></div></div>`;
  const q = (s) => wrap.querySelector(s);
  const [stage, box, read] = [q(".area-stage"), q(".area-box"), q(".area-read b")];
  let area, drag = null, timer = null, turn = 0;
  const showText = (text) => { read.textContent = text || "—"; };
  const draw = () => ["left", "top", "width", "height"].forEach((k, i) => { box.style[k] = `${area[i] * 100}%`; });
  const reread = () => {
    clearTimeout(timer);
    const mine = ++turn;                                       /* geç gelen eski okuma yenisinin üstüne yazmasın */
    timer = setTimeout(async () => { const text = await call("ocr_area_text", area); if (mine === turn) showText(text); }, 250);
  };
  const load = (r) => {
    turn++;
    area = r.area;
    q("img").src = r.image;
    q(".area-note").textContent = AREA_NOTE[r.origin];
    showText(r.text);
    draw();
  };
  const close = (chosen) => { clearTimeout(timer); turn++; wrap.remove(); call("ocr_area_watch", chosen); };
  box.addEventListener("pointerdown", (ev) => {
    if (ev.button) return;
    ev.preventDefault();
    box.focus();
    box.setPointerCapture(ev.pointerId);
    drag = { x: ev.clientX, y: ev.clientY, from: area, grip: ev.target.dataset.grip || "" };
  });
  box.addEventListener("pointermove", (ev) => {
    if (!drag) return;
    const r = stage.getBoundingClientRect();
    area = moveArea(drag.from, (ev.clientX - drag.x) / r.width, (ev.clientY - drag.y) / r.height, drag.grip);
    draw();
  });
  for (const name of ["pointerup", "pointercancel"]) box.addEventListener(name, () => { if (drag) { drag = null; reread(); } });
  wrap.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") { close(null); return; }
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[ev.key];
    if (!step || ev.target !== box) return;
    ev.preventDefault();
    area = moveArea(area, step[0] * 0.01, step[1] * 0.01, ev.shiftKey ? "se" : "");
    draw();
    reread();
  });
  wrap.addEventListener("click", async (ev) => {
    const act = ev.target.closest("[data-area]");
    if (!act) return;
    if (act.dataset.area !== "search") { close(act.dataset.area === "go" ? area : null); return; }
    act.disabled = true;
    const r = await call("ocr_area_preview", 0, true);
    act.disabled = false;
    if (r && r.ok && wrap.isConnected) load(r);
    else if (r && !r.ok) toast({ title: "Pencere önizlemesi açılamadı", text: r.error, tone: "warn" });
  });
  load(first);
  document.body.appendChild(wrap);
  box.focus();
}

/* ── Toplu çeviri ──────────────────────────────────────────────────── */
/* Kuyruk değişince kütüphane ızgarası yeniden çizilmez: yalnızca kartlardaki ▶ düğmeleri güncellenir. */
function setQueue(q) {
  S.queue = q;
  S.queueKeys = new Set(((q && q.items) || []).map((i) => keyOf(i.path)));
}
const inQueue = (path) => !!(S.queueKeys && S.queueKeys.has(keyOf(path)));
function syncQueueButtons() {
  $$(".card-queue").forEach((b) => {
    const on = inQueue(b.dataset.path);
    if (b.classList.contains("on") === on) return;
    b.classList.toggle("on", on);
    b.title = I18N.t(on ? "Toplu çeviri sırasında" : "Toplu çeviri sırasına ekle");
    b.innerHTML = icon(on ? "check" : "play");
  });
}
const QUEUE_STATE = { waiting: ["Bekliyor", ""], running: ["Çevriliyor", "warn"], done: ["Çevrildi", "ok"],
  failed: ["Hata", "error"], skipped: ["Atlandı", ""] };

function renderQueue() {
  const box = $("#queuePanel");
  if (!box) return;
  const q = S.queue || { items: [], running: false };
  const items = q.items || [];
  if (!S.queueOpen && !items.length) { setHtml(box, ""); return; }
  const waiting = items.filter((i) => i.state === "waiting").length;
  const pending = S.projects.filter((p) => p.status !== "translated" && !inQueue(p.path)).length;
  const rows = items.map((i) => {
    const [label, tone] = QUEUE_STATE[i.state] || QUEUE_STATE.waiting;
    return `<div class="list-row">
      <div class="list-icon">${i.state === "running" ? '<span class="spinner"></span>' : icon(i.state === "done" ? "check" : i.state === "failed" ? "alert" : "gamepad")}</div>
      <div class="grow"><div class="title">${esc(i.title)} <span class="pill ${tone}">${label}</span></div>
        ${i.note ? `<div class="sub">${esc(I18N.t(i.note))}</div>` : ""}</div>
      ${i.state !== "running" ? `<button class="btn" data-action="queue-remove" data-path="${esc(i.path)}" title="Sıradan çıkar">${icon("x")}</button>` : ""}</div>`;
  }).join("");
  setHtml(box, `<div class="panel scan-panel">
    <div class="panel-head"><div><div class="panel-title">Toplu çeviri</div>
      <p class="panel-desc">${q.running ? "Oyunlar sırayla çevriliyor. Durdurursan çevrilen satırlar kaybolmaz."
        : items.length ? `${fmt(waiting)} oyun sırada. Seçili motor ve dil her oyun için kullanılır; önbellekteki satırlar ücretsiz.`
          : "Oyunları sıraya ekle, gece boyunca teker teker çevrilsin. Kartlardaki ▶ düğmesiyle de ekleyebilirsin."}</p></div>
      <div class="row-actions" style="margin:0">
        ${pending && !q.running ? `<button class="btn" data-action="queue-add-pending">${icon("plus")}Çevrilmemişleri ekle (${fmt(pending)})</button>` : ""}
        ${items.length && !q.running ? `<button class="btn" data-action="queue-clear">${icon("trash")}Temizle</button>` : ""}
        ${q.running ? `<button class="stop-btn" data-action="cancel">${icon("stop")}Durdur</button>`
          : `<button class="btn lime" data-action="queue-start" ${waiting && !S.busy ? "" : "disabled"}>${icon("play")}Başlat</button>`}
      </div></div>
    ${rows ? `<div class="list">${rows}</div>` : ""}
  </div>`);
}

/* ── Otomatik oyun tarama ──────────────────────────────────────────── */
function renderScan() {
  const sc = S.scan || { found: [], folders: [] };
  const found = sc.found || [];
  const rows = found.slice(0, 30).map((g) => `<div class="list-row">
      <div class="list-icon">${icon("gamepad")}</div>
      <div class="grow"><div class="title">${esc(g.title)} <span class="pill">${esc(g.engine_label)}</span>${g.lines ? ` <span class="pill">~${fmt(g.lines)} satır</span>` : ""}</div>
        <div class="sub selectable">${esc(g.path)}</div></div>
      <button class="btn" data-action="scan-dismiss" data-path="${esc(g.path)}" title="Bu öneriyi gizle">${icon("x")}</button>
      <button class="btn lime" data-action="scan-add" data-path="${esc(g.path)}">${icon("plus")}Ekle</button></div>`).join("");
  const chips = (sc.folders || []).map((f) => `<button class="chip" data-action="scan-remove-folder" data-path="${esc(f)}" title="Taramadan çıkar">${esc(f)} ${icon("x")}</button>`).join("");
  const open = !!S.scanOpen;
  const text = sc.running ? "Bilgisayarındaki oyunlar taranıyor…"
    : found.length ? `Bilgisayarında ${fmt(found.length)} çevrilebilir oyun bulundu.`
    : "Steam, Epic, GOG ve Games/Oyunlar klasörleri taranır; yalnızca okunur, hiçbir dosya değişmez.";
  setHtml($("#scanPanel"), `<div class="scan-bar">
    ${sc.running ? '<span class="spinner"></span>' : icon("search")}<span class="grow">${text}</span>
    ${found.length > 1 && open ? `<button class="btn sm" data-action="scan-add-all">${icon("plus")}Tümünü ekle</button>` : ""}
    <button class="btn sm" data-action="scan-toggle" aria-expanded="${open}">${open ? "Gizle" : found.length ? "Göster" : "Ayarlar"}</button>
  </div>
  <div class="panel scan-panel ${open ? "" : "hidden"}">
    <div class="row-actions" style="margin:0">
      <button class="btn" data-action="scan-folder">${icon("folder")}Klasör ekle</button>
      <button class="btn" data-action="scan-now" ${sc.running ? "disabled" : ""}>${sc.running ? '<span class="spinner"></span>' : icon("scan")}Şimdi tara</button>
      <label class="tx-auto"><span class="switch"><input type="checkbox" id="scanAuto" ${sc.on_start ? "checked" : ""}><i></i></span>Açılışta otomatik tara</label>
    </div>
    ${rows ? `<div class="list">${rows}</div>` : ""}
    ${found.length > 30 ? `<p class="panel-desc">…ve ${fmt(found.length - 30)} oyun daha.</p>` : ""}
    ${chips ? `<div class="chips">${chips}</div>` : ""}
  </div>`);
  const auto = $("#scanAuto");
  auto.onchange = () => { S.scan.on_start = auto.checked; updateSettings({ scan_on_start: auto.checked }); };
  $("#libraryDot").classList.toggle("hidden", !found.length && !S.projects.some((p) => p.status === "translating"));
}

/* ── Çeviri editörü ────────────────────────────────────────────────── */
async function loadEditor(reset) {
  const box = $("#editorBody");
  const active = activeProject();
  setHtml($("#edProject"), S.projects.map((p) => `<option value="${esc(p.path)}" ${p.active ? "selected" : ""}>${esc(p.title)}</option>`).join(""));
  $("#edProject").classList.toggle("hidden", !S.projects.length);
  $("#qualityBtn").classList.toggle("hidden", !active);
  syncEditorButtons();
  if (!active) { box.innerHTML = `<div class="empty">Editörü kullanmak için önce kütüphaneden bir proje aç.</div>`; return; }
  if (S.editor) S.editor.compare = null;     // satırlar yeniden yüklenince açık karşılaştırma kapanır
  const sources = (await call("editor_sources")) || [];
  const reviewTotal = sources.reduce((a, s) => a + s.review, 0);
  $("#reviewCount").textContent = reviewTotal;
  $("#reviewCount").classList.toggle("hidden", !reviewTotal);
  if (!sources.length) { box.innerHTML = `<div class="empty">Bu proje için henüz çeviri yok. Stüdyo'dan çeviriyi başlat.</div>`; return; }
  const ed = S.editor && S.editor.path === active.path ? S.editor : { path: active.path, model: null, query: "", onlyReview: false, onlyDirty: false, dirty: {} };
  if (!ed.model || !sources.some((s) => s.model === ed.model)) ed.model = (sources.find((s) => s.model === S.settings.model) || sources[0]).model;
  ed.sources = sources;
  S.editor = ed;
  if (reset) { ed.items = []; ed.offset = 0; }
  const [res, incons] = await Promise.all([call("editor_load", ed.model, ed.query, ed.onlyReview, ed.offset, 80),
    reset || !ed.incons ? call("editor_inconsistent", ed.model) : Promise.resolve(ed.incons)]);
  ed.incons = incons || [];
  if (!res) return;
  ed.total = res.total;
  ed.undo = res.undo || "";
  ed.items = reset ? res.items : ed.items.concat(res.items);
  renderEditor();
}

/* Başlıktaki Kaydet / Oyuna uygula düğmeleri editörün durumunu izler */
function syncEditorButtons() {
  const ed = S.editor;
  const n = ed && ed.dirty ? Object.keys(ed.dirty).length : 0;
  const save = $("#edSave");
  save.disabled = !n;
  save.innerHTML = `${icon("check")}Kaydet${n ? ` (${n})` : ""}`;
  $('[data-ed="apply"]').disabled = !ed || !activeProject() || S.busy;
}

function renderEditor() {
  const ed = S.editor;
  const dirtyCount = Object.keys(ed.dirty).length;
  const source = ed.sources.find((x) => x.model === ed.model) || {};
  const shown = ed.items.map((it, i) => [it, i]).filter(([it]) => !ed.onlyDirty || it.src in ed.dirty);
  const rows = shown.map(([it, i]) => {
    const value = it.src in ed.dirty ? ed.dirty[it.src] : it.tr;
    const why = (it.why || []).map((w) => I18N.t(w)).join(" · ");
    return `<div class="trow ${it.flag ? "flag" : ""} ${it.src in ed.dirty ? "dirty" : ""}">
      <span class="row-dot" aria-hidden="true"></span>
      <div class="cell-src selectable">${highlightTags(it.src)}${it.flag ? `<div class="cell-why">${esc(why || I18N.t("İncelenmeli"))}</div>` : ""}</div>
      <div class="cell-tr"><textarea rows="1" data-edit="${i}" spellcheck="false" aria-label="Çeviri">${esc(value)}</textarea></div>
      <div class="cell-act"><button class="sq ed-cmp" data-cmp="${i}" title="Başka modellerle karşılaştır">${icon("swap")}</button>
        ${it.src in ed.dirty ? `<button class="sq" data-revert="${i}" title="Değişikliği geri al">${icon("undo")}</button>` : ""}</div>
      ${ed.compare && ed.compare.i === i ? compareBox(ed.compare) : ""}</div>`;
  }).join("");
  const tab = ed.onlyIncons ? "incons" : ed.onlyDirty ? "dirty" : ed.onlyReview ? "review" : "all";
  const incons = ed.incons || [];
  const tabs = [["all", "Tümü", source.count || ed.total], ["review", "İncelenmeli", source.review || 0],
    ["incons", "Tutarsız", incons.length], ["dirty", "Düzenlenen", dirtyCount]]
    .map(([id, label, n]) => `<button class="filter ${tab === id ? "on" : ""}" role="tab" aria-selected="${tab === id}" data-edtab="${id}">${label}<span>${fmt(n)}</span></button>`).join("");
  $("#editorBody").innerHTML = `
    <div class="toolbar ed-bar">
      <div class="filters" role="tablist">${tabs}</div>
      ${tab === "review" && source.review ? `<button class="btn" id="edFix" ${S.busy ? "disabled" : ""} title="Turuncu satırları sorunlarıyla birlikte bir sohbet modeline (Gemini, OpenAI, Claude, Ollama, yerel Gemma 4) düzelttirir">${icon("sparkle")}İncelenmelileri düzelt</button>` : ""}
      <span class="tx-spacer"></span>
      ${ed.undo ? `<button class="btn" id="edUndo" ${S.busy ? "disabled" : ""} title="Geri al: ${esc(ed.undo)}" aria-label="Geri al: ${esc(ed.undo)}">${icon("undo")}Geri al</button>` : ""}
      ${ed.sources.length > 1 ? `<select class="input" id="edModel" aria-label="Çeviri motoru">${ed.sources.map((x) => `<option value="${x.model}" ${x.model === ed.model ? "selected" : ""}>${esc(x.label)}</option>`).join("")}</select>` : ""}
      <input class="input ed-search" id="edSearch" placeholder="Kaynak veya çeviride ara" value="${esc(ed.query)}" spellcheck="false">
      <button class="btn ${ed.find ? "on" : ""}" id="edFindBtn" aria-expanded="${!!ed.find}">${icon("search")}Bul ve değiştir</button>
    </div>
    ${ed.find ? findBox(ed.find) : ""}
    ${tab === "incons" ? inconsBox(incons) : `<div class="table ed-table"><div class="trow head"><span></span><div>Kaynak</div><div>Çeviri</div><div></div></div>${rows || `<div class="empty" style="margin:16px;border:0">Eşleşen satır yok.</div>`}
      <div class="ed-foot"><span>${fmt(Math.min(ed.items.length, ed.total))} / ${fmt(ed.total)} satır</span>
        ${ed.items.length < ed.total ? `<button class="btn sm" id="edMore">Daha fazla yükle (${fmt(ed.total - ed.items.length)} kaldı)</button>` : ""}</div></div>`}`;
  $$("#editorBody textarea").forEach(autoGrow);
  syncEditorButtons();
}

/* Bul ve değiştir paneli: önizleme sunucuda bütün çevirilerde yapılır (etiketlerin içine dokunulmaz) */
function findBox(f) {
  const p = f.preview;
  return `<div class="find-box">
    <div class="find-row">
      <input class="input" id="edFind" placeholder="Bul" value="${esc(f.find || "")}" spellcheck="false">
      <input class="input" id="edRepl" placeholder="Yerine" value="${esc(f.repl || "")}" spellcheck="false">
      <label class="tx-auto"><input type="checkbox" id="edCase" ${f.case ? "checked" : ""}>Büyük/küçük harf</label>
      <label class="tx-auto"><input type="checkbox" id="edWhole" ${f.whole ? "checked" : ""}>Tam sözcük</label>
      <button class="btn sm" id="edFindPreview">Önizle</button>
      <button class="btn sm lime" id="edFindApply" ${p && p.count ? "" : "disabled"}>Hepsini değiştir${p ? ` (${fmt(p.count)})` : ""}</button>
    </div>
    ${p ? (p.count ? `<div class="find-list">${p.samples.map((x) => `<div class="find-item"><span class="old">${highlightTags(x.old)}</span>
        ${icon("right")}<span>${highlightTags(x.new)}</span></div>`).join("")}${p.count > p.samples.length ? `<div class="field-hint">…ve ${fmt(p.count - p.samples.length)} satır daha</div>` : ""}</div>`
      : `<p class="field-hint">Eşleşen çeviri yok.</p>`) : ""}
  </div>`;
}

/* Tutarsız sekmesi: sözlükteki terimi kaybeden satırlar, terim başına bir grup */
function termGroup(g, gi) {
  const more = g.count - g.items.length;
  return `<section class="inc-group">
      <div class="inc-head">${icon("book")}<span>Sözlük</span><span data-no-i18n><b>${esc(g.key)}</b> → <b>${esc(g.target)}</b></span><span class="muted">${fmt(g.count)} satırda çeviride yok</span></div>
      <div class="inc-rows">${g.items.map((x) => `<div class="inc-row"><span class="cell-src selectable">${highlightTags(x.src)}</span><span class="selectable">${esc(x.tr)}</span></div>`).join("")}${more > 0 ? `<div class="field-hint">…ve ${fmt(more)} satır daha</div>` : ""}</div>
      <div class="inc-act"><button class="btn sm lime" data-term-fix="${gi}" ${S.busy ? "disabled" : ""} title="Bu satırları sözlükteki karşılığı kullanarak bir sohbet modeline düzelttirir">${icon("sparkle")}Sözlükle düzelt</button></div>
    </section>`;
}

/* Tutarsız sekmesi: aynı sayılan satırların farklı çevirileri; önerilen çeviri düzenlenip hepsine verilir */
function inconsBox(groups) {
  if (!groups.length) return `<div class="empty">Tutarsız çeviri yok. Aynı cümlenin her yerde aynı çevrildiği görülüyor.</div>`;
  return `<div class="inc-list">${groups.map((g, gi) => g.kind === "term" ? termGroup(g, gi) : `<section class="inc-group">
      <div class="inc-rows">${g.items.map((x) => `<div class="inc-row"><span class="cell-src selectable">${highlightTags(x.src)}</span><span class="selectable">${esc(x.tr)}</span></div>`).join("")}</div>
      <div class="inc-act"><input class="input" data-inc-best="${gi}" value="${esc(g.best)}" aria-label="Önerilen çeviri" spellcheck="false">
        <button class="btn sm lime" data-unify="${gi}">${icon("check")}Hepsini bununla eşle</button></div>
    </section>`).join("")}</div>`;
}

async function saveEditor() {
  const ed = S.editor;
  if (!ed || !Object.keys(ed.dirty).length) return;
  const res = await call("editor_save", ed.model, ed.dirty);
  if (!res) return;
  toast({ title: res.msg, tone: res.ok ? "ok" : "error" });
  if (res.ok) { ed.dirty = {}; ed.onlyDirty = false; loadEditor(true); }
}

function applyEditor() {
  const ed = S.editor;
  if (!ed) return;
  if (Object.keys(ed.dirty).length) { toast({ title: "Önce değişiklikleri kaydet", tone: "warn" }); return; }
  call("editor_apply", ed.model);
}

/* Editör: bir satırı birkaç motorla karşılaştır, beğendiğini seç */
function compareBox(c) {
  if (c.loading) return `<div class="cmp-box"><span class="spinner"></span> Hazır motorlarla çevriliyor…</div>`;
  return `<div class="cmp-box">${c.results.map((r, k) => `<div class="cmp-row ${r.ok ? "" : "bad"}">
      <div class="cmp-head"><b>${esc(r.model)}</b>${r.ok && r.latency ? `<span>${fmt((r.latency / 1000).toFixed(1))} sn</span>` : ""}</div>
      <div class="cmp-text">${r.ok ? highlightTags(r.text) : esc(r.text)}</div>
      ${r.ok ? `<button class="btn sm" data-cmp-use="${k}">${icon("check")}Kullan</button>` : ""}</div>`).join("")}
    <button class="btn sm ghost" data-cmp-close>Kapat</button></div>`;
}

function autoGrow(el) { el.style.height = "auto"; el.style.height = `${el.scrollHeight}px`; }

/* ── Sözlük ────────────────────────────────────────────────────────── */
async function loadGlossary() {
  const g = S.glossary;
  const active = activeProject();
  if (g.kind === "project" && !active) g.kind = "general";
  const kinds = active ? [["project", `Bu oyun · ${active.title}`], ...GLOSSARY_KINDS] : GLOSSARY_KINDS;
  $("#glossaryTabs").innerHTML = kinds.map(([id, label]) => `<button class="filter ${g.kind === id ? "on" : ""}" data-gkind="${id}">${esc(label)}</button>`).join("");
  const panel = $("#glossaryProject");
  if (g.kind === "project") {
    const data = (await call("project_glossary_load")) || { rows: [], address: "sen", notes: "" };
    g.rows = data.rows;
    g.address = data.address;
    const scannable = ["renpy", "rpgmaker"].includes(data.engine);
    panel.classList.remove("hidden");
    panel.innerHTML = `
      <div class="panel-head"><div><div class="panel-title">Oyuna özel bağlam</div>
        <p class="panel-desc">Bu bilgiler yapay zekâya talimat olarak gider; terimler tüm motorlarda kullanılır.</p></div>
        <button class="btn" id="gScan" ${scannable ? "" : "disabled title='Bu motor için desteklenmiyor'"}>${icon("scan")}Karakterleri tara</button></div>
      <div class="form-grid">
        <div><div class="field-label">Hitap</div>
          <div class="seg" id="gAddress"><button data-addr="sen" class="${data.address !== "siz" ? "on" : ""}">Sen (samimi)</button><button data-addr="siz" class="${data.address === "siz" ? "on" : ""}">Siz (resmi)</button></div></div>
        <div class="full"><div class="field-label">Oyun hakkında notlar</div>
          <textarea class="input" id="gNotes" rows="3" placeholder="Ör. Ortaçağ fantastik dünya. Elena kraliçe, Marcus onun ağabeyi. Küfürler yumuşatılmasın.">${esc(data.notes)}</textarea></div>
        ${data.engine === "unreal" ? `<div class="full"><div class="field-label">AES anahtarı <span style="color:var(--muted);font-weight:400">· yalnızca paketleri şifreli Unreal oyunları için</span></div>
          <input class="input" style="font-family:var(--mono)" id="gAes" value="${esc(data.aes_key || "")}" placeholder="0x… (64 hane onaltılık veya base64)" spellcheck="false"></div>` : ""}
      </div>`;
  } else {
    panel.classList.add("hidden");
    g.rows = (await call("glossary_load", g.kind)) || [];
  }
  renderGlossary();
}

function renderGlossary() {
  const g = S.glossary;
  const q = g.filter.toLocaleLowerCase("tr-TR");
  const rows = g.rows.map((r, i) => [r, i]).filter(([r]) => !q || r.join(" ").toLocaleLowerCase("tr-TR").includes(q));
  $("#glossaryTable").innerHTML = `<div class="trow head"><div>Kaynak terim</div><div>Karşılığı</div><div></div></div>` +
    rows.map(([r, i]) => `<div class="trow"><div class="cell-src"><input data-g="${i}" data-c="0" value="${esc(r[0])}" spellcheck="false"></div>
      <div class="cell-tr"><input data-g="${i}" data-c="1" value="${esc(r[1])}" spellcheck="false"></div>
      <div class="cell-act"><button data-gdel="${i}" title="Sil">${icon("trash")}</button></div></div>`).join("");
}

/* ── Yedekler ──────────────────────────────────────────────────────── */
async function loadBackups() {
  renderBackups(activeProject() ? await call("list_backups") : null);
}

function renderBackups(list) {
  const active = activeProject();
  $("#backupsSub").textContent = "Her çeviriden önce değişecek dosyalar saklanır. Geri yükleyince oyun o anki hâline döner.";
  const box = $("#backupList");
  if (!active) { box.innerHTML = `<div class="empty">Yedekleri görmek için önce kütüphaneden bir proje aç.</div>`; return; }
  if (!list || !list.length) { box.innerHTML = `<div class="empty">Bu proje için henüz yedek yok. Çeviri başlatıldığında otomatik alınır.</div>`; return; }
  const oldest = list.length - 1 - [...list].reverse().findIndex((b) => !b.archive);
  const total = list.reduce((a, b) => a + (b.size || 0), 0);
  const rows = list.map((b, i) => b.archive ? `
    <div class="bk-row">
      <div class="grow"><div class="title">Şifreli arşiv · ${esc(b.archive)} <span class="pill">Açıldı</span></div>
        <div class="sub">${esc(b.date)} · ${fmt(b.files)} dosya çıkarıldı · orijinal arşiv ${(b.size / 1048576).toFixed(1)} MB</div></div>
      <button class="btn sm" data-action="open-path" data-path="${esc(b.path)}">${icon("folder")}Göster</button>
      <button class="btn sm" data-action="restore-archive" ${S.busy ? "disabled" : ""}>${icon("undo")}Arşivi geri koy</button>
    </div>` : `
    <div class="bk-row">
      <div class="grow"><div class="title">${esc(b.date)}${i === oldest ? ' <span class="pill lime">En eski · orijinal</span>' : ""}</div>
        <div class="sub">${esc(b.engine)} · ${fmt(b.files)} dosya · ${(b.size / 1048576).toFixed(2)} MB</div></div>
      <button class="btn sm" data-action="open-path" data-path="${esc(b.path)}">${icon("folder")}Göster</button>
      <button class="btn sm" data-action="restore" data-path="${esc(b.path)}" ${S.busy ? "disabled" : ""}>${icon("undo")}Geri yükle</button>
    </div>`).join("");
  box.innerHTML = `<p class="bk-total">${fmt(list.length)} yedek · ${(total / 1048576).toFixed(1)} MB</p>
    <section class="bk-group"><h3>${esc(active.title)}</h3>${rows}</section>`;
}

/* ── Sağlayıcılar ──────────────────────────────────────────────────── */
const LOCAL_ENGINES = ["local", "opus", "nllb"];   // Capri'nin içinde çalışan motorlar tek kartta gösterilir
const providerOf = (id) => (LOCAL_ENGINES.includes(id) ? "local" : id);

function localEngines() {
  const l = (S.models && S.models.llm) || {};
  const rows = (l.models || []).filter((m) => m.game !== false).map((m) => ({
    engine: "local", id: m.id, title: m.label, sub: m.use, ready: !!m.installed,
    using: S.settings.model === "local" && l.selected === m.id }));
  const gpu = { opus: ["OPUS-MT", "İngilizce → Türkçe, çok hızlı · ekran kartı"], nllb: ["NLLB-200", "200 dil · ekran kartı"] };
  for (const k of ["opus", "nllb"]) {
    const m = (S.models && S.models[k]) || {};
    rows.push({ engine: k, id: k, title: gpu[k][0], sub: gpu[k][1], ready: !!m.is_ready, using: S.settings.model === k });
  }
  return rows;
}

function providerValue(field) {
  const v = S.providers[field];
  return Array.isArray(v) ? v.join("\n") : (v || "");
}

function renderProviders() {
  if (!S.state) return;
  const sel = providerOf(S.provSel);
  const card = (p) => {
    const [st, tone] = providerStatus(p.id);
    return `<button class="prov ${sel === p.id ? "sel" : ""}" data-prov="${p.id}">
      <span class="prov-icon">${p.short}</span>
      <span class="prov-main"><span class="prov-name">${esc(p.title)}${providerOf(S.settings.model) === p.id ? '<span class="prov-star">Varsayılan</span>' : ""}</span>
        <span class="prov-tag">${esc(p.tag)}</span></span>
      <span class="prov-state ${tone}">${esc(st)}</span></button>`;
  };
  $("#providerGrid").innerHTML = [["cloud", "Bulut"], ["local", "Bilgisayarında"]].map(([g, label]) =>
    `<div class="prov-group">${label}</div>${PROVIDERS.filter((p) => p.group === g).map(card).join("")}`).join("");
  const p = PROVIDERS.find((x) => x.id === sel) || PROVIDERS[0];
  const isDefault = providerOf(S.settings.model) === p.id;
  const fields = p.fields.map(([name, label, type, span]) => `<div class="${span}"><div class="field-label">${label}</div>
    ${type === "textarea" ? `<textarea class="input code" data-field="${name}" spellcheck="false">${esc(providerValue(name))}</textarea>`
      : type === "gemini-select" ? geminiSelect(name)
      : type === "ollama-select" ? ollamaSelect(name)
      : type === "model" ? modelInput(p, name)
      : `<input class="input" data-field="${name}" type="${type}" value="${esc(providerValue(name))}" spellcheck="false">`}</div>`).join("");
  let extra = "";
  if (p.id === "local") {
    extra = `<div class="list">${localEngines().map((e) => `<div class="list-row"><div class="grow">
        <div class="title">${esc(e.title)}${e.using ? ' <span class="pill lime">Kullanılıyor</span>' : ""}</div><div class="sub">${esc(e.sub)}</div></div>
        ${!e.ready ? `<button class="btn sm" data-page="models">${icon("download")}İndir</button>`
          : e.using ? "" : `<button class="btn sm lime" data-action="engine-use" data-engine="${e.engine}" data-id="${e.id}">${icon("check")}Kullan</button>`}
      </div>`).join("")}</div>
      <div class="row-actions"><button class="btn sm" data-page="models">${icon("cpu")}Yerel modeller</button></div>`;
  }
  $("#providerDetail").innerHTML = `
    <div class="panel-head"><div><div class="panel-title">${esc(p.title)}</div><p class="panel-desc">${esc(p.desc)}</p></div></div>
    ${fields ? `<div class="form-grid">${fields}</div>` : ""}${extra}
    <div class="row-actions">
      ${p.fields.length ? `<button class="btn" data-action="save-provider">${icon("check")}Kaydet</button>` : ""}
      <button class="btn" data-action="test-provider">${icon("zap")}${p.fields.length ? "Bağlantıyı test et" : "Durumu kontrol et"}</button>
      ${p.id === "local" ? "" : `<button class="btn ${isDefault ? "" : "lime"}" data-action="default-provider" ${isDefault ? "disabled" : ""}>${icon("check")}${isDefault ? "Varsayılan motor" : "Varsayılan yap"}</button>`}
      ${p.key_url ? `<button class="btn" data-action="open-url" data-path="${esc(p.key_url)}">${icon("globe")}Anahtar al</button>` : ""}
      <span class="status-msg" id="provStatus"></span>
    </div>`;
}

/* Model alanı: elle yazılabilir; bağlantı testi sağlayıcının model listesini öneri olarak doldurur. Boş bırakılırsa
   önerilen model (yoksa listeden hızlı bir sohbet modeli) kullanılır. */
function modelInput(p, name) {
  const models = (S.providerModels && S.providerModels[p.id]) || [];
  const hint = p.default_model ? `Boş: ${p.default_model}` : "Boş: otomatik seçilir";
  return `<input class="input" data-field="${name}" list="models-${p.id}" value="${esc(providerValue(name))}" placeholder="${esc(hint)}" spellcheck="false">
    <datalist id="models-${p.id}">${models.map((m) => `<option value="${esc(m)}">`).join("")}</datalist>
    ${models.length ? `<div class="field-hint">${fmt(models.length)} model bulundu; listeden seçebilirsin.</div>` : ""}`;
}

function ollamaSelect(name) {
  const current = providerValue(name) || "translategemma:4b";
  const info = S.ollamaInfo;
  if (!info && !S.ollamaLoading) {
    S.ollamaLoading = true;
    call("ollama_models").then((m) => { S.ollamaInfo = m || { presets: [], installed: [] }; S.ollamaLoading = false; if (S.provSel === "ollama") renderProviders(); });
  }
  const presets = (info && info.presets) || [];
  const cards = presets.map((p) => {
    const rec = info && info.recommended === p.model;
    const using = current === p.model;
    const action = p.installed
      ? `<button class="btn sm ${using ? "" : "lime"}" data-action="ollama-use" data-model="${esc(p.model)}" ${using ? "disabled" : ""}>${icon("check")}${using ? "Seçili" : "Kullan"}</button>`
      : `<button class="btn sm lime" data-action="ollama-pull" data-model="${esc(p.model)}" ${S.busy || !(info && info.running) ? "disabled" : ""}>${icon("download")}Kur (${fmt(p.size_gb)} GB)</button>`;
    return `<div class="list-row"><div class="grow"><div class="title">${esc(p.label)}${rec ? ' <span class="pill lime">Ekran kartına önerilen</span>' : ""}${p.installed ? ' <span class="pill ok">Kurulu</span>' : ""}</div>
      <div class="sub">${esc(p.note)}</div></div>${action}</div>`;
  }).join("");
  const state = !info ? "Ollama denetleniyor…"
    : !info.running ? "Ollama çalışmıyor. ollama.com'dan kurup açtıktan sonra modeli buradan tek tıkla indirebilirsin."
    : info.family === "chat" ? "Seçili model genel bir sohbet modeli; çeviri için yukarıdaki modeller önerilir."
    : "Çeviri modelleri yalnızca çeviri yapar; kalite editörü için Gemini kullanılır.";
  return `<input class="input" data-field="${name}" type="text" value="${esc(current)}" spellcheck="false">
    <div class="field-hint">${state}</div><div class="field-hint">TranslateGemma ve MiLMMT, Gemma kullanım şartlarına tabidir.</div>
    <div class="list" style="margin-top:8px">${cards}</div>`;
}

function geminiSelect(name) {
  const current = providerValue(name) || "auto";
  const models = S.geminiModels || [];
  const list = models.includes(current) || current === "auto" ? models : [current, ...models];
  if (!S.geminiModels && !S.geminiLoading) {
    S.geminiLoading = true;
    call("gemini_models").then((m) => { S.geminiModels = m || []; S.geminiLoading = false; if (S.provSel === "gemini") renderProviders(); });
  }
  return `<select class="input" data-field="${name}">
    <option value="auto" ${current === "auto" ? "selected" : ""}>Otomatik (önerilen)</option>
    ${list.map((m) => `<option value="${esc(m)}" ${m === current ? "selected" : ""}>Önce ${esc(m)}, sonra diğerleri</option>`).join("")}
  </select><div class="field-hint">${models.length ? `${models.length} uygun model bulundu. Seçilen model önce denenir; çalışmazsa diğerlerine geçilir.` : "Modeller yükleniyor…"}</div>`;
}

function collectProviders() {
  const data = {};
  $$("#providerDetail [data-field]").forEach((el) => { data[el.dataset.field] = el.value; });
  return data;
}

async function saveProviders(active) {
  const data = collectProviders();
  if (active) data.active = active;
  const res = await call("save_providers", data);
  if (!res) return;
  for (const [k, v] of Object.entries(data)) {
    if (k === "gemini_keys") S.providers[k] = v.split("\n").map((x) => x.trim()).filter(Boolean);
    else if (k !== "active") S.providers[k] = v;
  }
  S.settings = res.settings;
  syncSettingsUi(); renderProviders(); renderEngineCard(); renderHero();
  toast({ title: active ? `${S.state.model_labels[active]} varsayılan motor yapıldı` : "Sağlayıcı ayarları kaydedildi", tone: "ok" });
}

async function testProvider() {
  const p = PROVIDERS.find((x) => x.id === providerOf(S.provSel)) || PROVIDERS[0];
  const field = $(`#providerDetail [data-field="${p.test}"]`);
  const value = field ? field.value.split("\n")[0].trim() : "";
  const status = $("#provStatus");
  status.className = "status-msg";
  status.textContent = "Kontrol ediliyor…";
  const res = await call("test_provider", p.id, value);
  if (!res) return;
  if (res.models && res.models.length) {
    (S.providerModels = S.providerModels || {})[p.id] = res.models;
    const keep = collectProviders();
    renderProviders();
    for (const [k, v] of Object.entries(keep)) { const el = $(`#providerDetail [data-field="${k}"]`); if (el) el.value = v; }
  }
  const st = $("#provStatus");
  st.className = `status-msg ${res.ok ? "ok" : "error"}`;
  st.textContent = res.msg;
}

/* ── Yerel modeller ────────────────────────────────────────────────── */
const LLM_TIERS = [
  ["light", "Hafif · zayıf bilgisayarlar", "Ekran kartı olmadan ya da 2-4 GB ekran kartıyla çalışır. Dizüstü ve eski bilgisayarlar için."],
  ["medium", "Orta · çoğu oyun bilgisayarı", "6-8 GB ekran kartı belleğiyle hızlı çalışır; kalite ve hız dengesi."],
  ["heavy", "Ağır · güçlü ekran kartları", "10 GB ve üstü ekran kartı belleği ister; en yüksek çeviri kalitesi."],
];

function llmRequirement(m, vram) {
  const need = m.kind === "classic" ? `${m.ram_gb} GB RAM yeterli; ekran kartı gerekmez`
    : m.tier === "light"
    ? `${m.vram_gb} GB ekran kartı belleği ya da ${m.ram_gb} GB RAM yeterli`
    : `${m.vram_gb} GB+ ekran kartı belleği, ${m.ram_gb} GB RAM`;
  const short = vram != null && vram < m.vram_gb;
  return { need, warn: short ? `Ekran kartın ${fmt(vram)} GB: bu model kısmen işlemciye taşar ve yavaş çalışır.` : "" };
}

/* Sade görünüm: kalite ve hız sözle; sayılar yalnızca "Tüm modeller" listesinde */
function llmQualityWord(m) {
  const tr = (m.quality || {}).tr || 0;
  return tr >= 55 ? ["Çok iyi", 4] : tr >= 52 ? ["İyi", 3] : tr >= 48 ? ["Orta", 2] : ["Zayıf", 1];
}

function llmSpeedWord(m) {
  const r = m.rate || 0;
  return r >= 2 ? "Çok hızlı" : r >= 0.9 ? "Hızlı" : r >= 0.3 ? "Orta hız" : "Yavaş";
}

function llmActions(m, l, detail = false) {
  if (m.kind === "classic") {                    // OPUS-MT / NLLB: CTranslate2 ile (eski kurulumlar PyTorch), kendi indirme yolu
    const st = (S.models && S.models[m.id]) || {};
    const using = S.settings.model === m.id;
    const main = !st.is_ready
      ? `<button class="btn" data-action="download-model" data-id="${m.id}" ${S.busy ? "disabled" : ""}>${icon("download")}İndir (${fmt(Math.round(m.size / 1e8) / 10)} GB)</button>`
      : `<button class="btn ${using ? "" : "lime"}" data-action="classic-use" data-id="${m.id}" ${using ? "disabled" : ""}>${icon("check")}${using ? "Kullanılıyor" : "Kullan"}</button>`;
    if (!detail) return main;
    return main + (st.is_ready ? `<button class="btn" data-action="download-model" data-id="${m.id}" ${S.busy ? "disabled" : ""}>${icon("shield")}Doğrula</button>` : "")
      + (st.is_ready && st.backend === "torch" && !st.compact ? `<button class="btn" data-action="compact-model" data-id="${m.id}" ${S.busy ? "disabled" : ""}>${icon("zap")}Küçült (fp16)</button>` : "")
      + (st.dir ? `<button class="btn" data-action="open-path" data-path="${esc(st.dir)}">${icon("folder")}Klasörü aç</button>` : "");
  }
  const selected = l.selected === m.id && S.settings.model === "local";
  if (!m.installed) return `<button class="btn ${m.recommended ? "lime" : ""}" data-action="llm-download" data-id="${m.id}" ${S.busy ? "disabled" : ""}>${icon("download")}İndir (${fmt(Math.round(m.size / 1e8) / 10)} GB)</button>`;
  return `<button class="btn ${selected ? "" : "lime"}" data-action="llm-use" data-id="${m.id}" ${selected ? "disabled" : ""}>${icon("check")}${selected ? "Kullanılıyor" : "Kullan"}</button>
    <button class="btn" data-action="llm-remove" data-id="${m.id}" ${S.busy ? "disabled" : ""}>${icon("trash")}Sil</button>`;
}

/* Ayrıntılı satır ("Tüm modeller"): puanlar sayıyla, gereksinim ve hız */
function llmDetailRow(m, l) {
  const req = llmRequirement(m, l.vram_gb);
  const q = m.quality || {};
  const facts = [q.tr != null ? `Türkçe ${fmt(Math.round(q.tr))}` : "", q.avg != null ? `14 dil ${fmt(Math.round(q.avg))}` : (m.kind === "classic" ? "Yalnızca İngilizce → Türkçe" : ""),
    q.tags != null ? `Etiket %${fmt(Math.round(q.tags * 100))}` : "", req.need, m.speed].filter(Boolean);
  return `<div class="list-row llm-row">
    <div class="grow"><div class="title"><span class="llm-rank num">${fmt(m.rank)}</span>${esc(m.label)}
      ${m.best_in_tier ? '<span class="pill lime">Bu grubun en iyisi</span>' : ""}
      ${m.recommended ? '<span class="pill lime">Senin bilgisayarına önerilen</span>' : ""}${m.installed ? '<span class="pill ok">İndirildi</span>' : ""}</div>
      <div class="sub">${esc(m.use)}</div>
      <div class="sub llm-facts">${facts.map(esc).join(" · ")}</div>${req.warn ? `<div class="sub warn-text">${esc(req.warn)}</div>` : ""}</div>
    <div class="row-actions" style="margin:0">${llmActions(m, l, true)}</div></div>`;
}

/* Tablo satırı: model, kalite, hız, boyut ve düğmeler */
function llmTableRow(m, l) {
  const [word, level] = llmQualityWord(m);
  const dots = [1, 2, 3, 4].map((i) => `<i class="${i <= level ? "on" : ""}"></i>`).join("");
  return `<div class="mt-row">
    <div class="mt-name"><b>${esc(m.label)}</b><span>${esc(m.short || m.use)}</span></div>
    <span class="llm-dots" title="Türkçe çeviri kalitesi">${dots}<b>${esc(word)}</b></span>
    <span class="mt-muted">${esc(llmSpeedWord(m))}</span>
    <span class="mt-muted num">${fmt(Math.round(m.size / 1e8) / 10)} GB</span>
    <div class="mt-act">${m.installed || ((S.models[m.id] || {}).is_ready) ? '<span class="pill ok">İndirildi</span>' : ""}${llmActions(m, l)}</div></div>`;
}

function renderLlm() {
  const l = S.models.llm;
  const box = $("#llmPanel");
  if (!box) return;
  if (!l) { box.innerHTML = ""; return; }
  const runtime = (l.runtimes || []).find((r) => r.installed);
  const models = l.models || [];
  const rec = models.find((m) => m.recommended) || models[0];
  const [word] = rec ? llmQualityWord(rec) : [""];
  const reason = l.vram_gb ? `${fmt(l.vram_gb)} GB ekran kartına tamamen sığan en iyi model`
    : "Ekran kartı bulunamadı: işlemcide en iyi çalışan model";
  const have = (m) => m.installed || ((S.models[m.id] || {}).is_ready);
  const tab = S.llmTab || "all";
  const tabs = [["all", "Tümü"], ...LLM_TIERS.map(([id, title]) => [id, title.split(" · ")[0]]), ["have", "İndirilen"]];
  const shown = models.filter((m) => tab === "all" || (tab === "have" ? have(m) : m.tier === tab));
  const all = LLM_TIERS.map(([tier, title, desc]) => {
    const items = models.filter((m) => m.tier === tier);
    return items.length ? `<div class="llm-tier"><div class="llm-tier-head"><b>${esc(title)}</b><span>${esc(desc)}</span></div>
      <div class="list">${items.map((m) => llmDetailRow(m, l)).join("")}</div></div>` : "";
  }).join("");
  setHtml(box, `${rec ? `<section class="llm-card big">
      <div class="llm-card-head">Senin bilgisayarın için önerilen</div>
      <div class="llm-card-title">${esc(rec.label)}${have(rec) ? '<span class="pill ok">İndirildi</span>' : ""}</div>
      <div class="llm-card-desc">${esc(rec.short || rec.use)}</div>
      <div class="llm-card-reason">${icon("check")}${esc(reason)}</div>
      <div class="llm-card-facts"><span>${esc(word)}</span><span>${esc(llmSpeedWord(rec))}</span><span>${fmt(Math.round(rec.size / 1e8) / 10)} GB</span></div>
      <div class="row-actions" style="margin:0">${llmActions(rec, l)}</div></section>` : ""}
    <div class="mt-bar"><h3 class="section-title small">Tüm modeller</h3>
      <span class="pill ${runtime ? "ok" : ""}">${runtime ? "Çalışma ortamı kurulu" : "Çalışma ortamı ilk indirmede kurulur"}</span>
      <div class="filters" role="tablist">${tabs.map(([id, label]) => `<button class="filter ${tab === id ? "on" : ""}" role="tab" aria-selected="${tab === id}" data-llmtab="${id}">${esc(label)}</button>`).join("")}</div></div>
    <div class="mt-table"><div class="mt-row head"><span>Model</span><span>Kalite</span><span>Hız</span><span>Boyut</span><span></span></div>
      ${shown.map((m) => llmTableRow(m, l)).join("") || `<div class="empty" style="margin:16px;border:0">Bu grupta model yok.</div>`}</div>
    <button class="btn llm-toggle ${S.llmAll ? "open" : ""}" data-action="llm-all">${icon("chev-r")}${S.llmAll ? "Ayrıntıları gizle" : "Puanları ve gereksinimleri göster"}</button>
    ${S.llmAll ? `${all}
      <p class="field-hint">Puanlar Capri'nin kendi testinden: WMT24++ (İngilizce → 14 dil, Türkçe 60 cümle) chrF++ ve 24 oyun satırında etiket koruma. Hızlar RTX 5070 ile ölçüldü (OPUS-MT ve NLLB işlemcide).</p>
      <p class="field-hint">TranslateGemma ve MiLMMT Gemma kullanım şartlarına, Gemma 4 ve Hy-MT2 Apache 2.0, OPUS-MT CC-BY 4.0, NLLB CC-BY-NC 4.0 (ticari olmayan) lisansına tabidir.</p>` : ""}`);
}

function renderModels() {
  renderLlm();
  // PyTorch ve CUDA yalnızca eski (PyTorch biçimli) OPUS-MT / NLLB kurulumları içindir; yeni indirmeler CTranslate2
  // ile çalışır. Bu bölüm yalnızca eski biçimde kurulu bir model varsa gösterilir.
  const classic = ["opus", "nllb"].some((k) => (S.models[k] || {}).is_ready && (S.models[k] || {}).backend === "torch");
  const rt = S.models.runtime || { ready: true };
  $("#classicHead").classList.toggle("hidden", !classic);
  $("#gpuPanel").classList.toggle("hidden", !classic);
  $("#runtimePanel").classList.toggle("hidden", !classic || !!rt.ready);
  if (classic && !rt.ready) $("#runtimePanel").innerHTML = `
    <div class="panel-head"><div><div class="panel-title">OPUS-MT ve NLLB için PyTorch kurulu değil</div>
      <p class="panel-desc">Bu iki eski model PyTorch ile çalışır (NVIDIA kartta ≈2,9 GB, kartsız ≈260 MB). Kitaplıktaki diğer modellerin buna ihtiyacı yok: kendi küçük çalışma ortamlarıyla (37 MB) ekran kartında çalışırlar.</p></div>
      <span class="pill warn">PyTorch eksik</span></div>
    <div class="row-actions"><button class="btn lime" data-action="install-runtime" ${S.busy ? "disabled" : ""}>${icon("download")}PyTorch'u kur</button>
      <span class="status-msg">Yalnızca OPUS-MT ya da NLLB'yi kullanacaksan gerekir.</span></div>`;
  // NVIDIA kart + CTranslate2 biçimli OPUS-MT / NLLB kurulu ama cuBLAS yoksa: ekran kartında çalıştırma önerisi
  const ct2 = ["opus", "nllb"].some((k) => (S.models[k] || {}).is_ready && (S.models[k] || {}).backend === "ct2");
  setHtml($("#modelPanels"), ct2 && rt.nvidia && !rt.cublas_ready ? `<section class="panel">
    <div class="panel-head"><div><div class="panel-title">OPUS-MT ve NLLB'yi ekran kartında çalıştır</div>
      <p class="panel-desc">Şu an işlemcide çalışıyorlar. NVIDIA'nın cuBLAS kitaplığı kurulunca toplu çeviri yaklaşık 5 kat hızlanır (RTX 5070'te 60 cümle: 4,1 sn → 0,7 sn).</p></div>
      <span class="pill">İsteğe bağlı</span></div>
    <div class="row-actions"><button class="btn lime" data-action="install-cublas" ${S.busy ? "disabled" : ""}>${icon("zap")}Ekran kartını kullan (≈${fmt(rt.cublas_mb || 553)} MB)</button>
      <span class="status-msg">Bir kez indirilir; diğer yerel modelleri etkilemez.</span></div></section>` : "");
}

/* ── Metin çevirici ────────────────────────────────────────────────── */
const TX_HISTORY_KEY = "omnitrans.tx.history";
let txTimer = null, txSeq = 0;

function renderSamples() {
  $("#samples").innerHTML = SAMPLES.map(([label], i) => `<button class="chip" data-sample="${i}">${esc(label)}</button>`).join("");
}

function txHistory() {
  try { return JSON.parse(localStorage.getItem(TX_HISTORY_KEY) || "[]"); } catch { return []; }
}

function renderTranslator() {
  const st = S.state;
  const opt = (list, val) => list.map((l) => `<option value="${esc(l.code)}" ${l.code === val ? "selected" : ""}>${esc(l.label)}</option>`).join("");
  $("#txSource").innerHTML = opt(st.source_languages, S.settings.source);
  $("#txTarget").innerHTML = opt(st.target_languages, S.settings.target);
  $("#txModel").innerHTML = Object.entries(st.model_labels).map(([id, label]) => `<option value="${id}" ${id === S.settings.model ? "selected" : ""}>${esc(label)}</option>`).join("");
  renderTxHistory();
}

function renderTxHistory() {
  const items = txHistory();
  $("#txHistory").innerHTML = items.length ? items.map((h, i) => `<button class="tx-item" data-tx-history="${i}">
      <span>${esc(h.src)}</span><span>${esc(h.tr)}</span><small>${esc(h.model)}</small></button>`).join("")
    : `<div class="empty" style="margin-top:0;padding:22px">Henüz çeviri yok.</div>`;
}

async function runTranslate(force) {
  const text = $("#txInput").value;
  $("#txCount").textContent = `${fmt(text.length)} karakter`;
  if (!text.trim()) { $("#txOutput").innerHTML = '<span class="tx-placeholder">Çeviri burada görünecek.</span>'; $("#txMeta").textContent = ""; return; }
  const seq = ++txSeq;
  $("#txMeta").className = "status-msg num";
  $("#txMeta").textContent = "Çevriliyor…";
  $("#txGo").disabled = true;
  const res = await call("translate_text", text, $("#txSource").value, $("#txTarget").value, $("#txModel").value);
  $("#txGo").disabled = false;
  if (!res || seq !== txSeq) return;
  $("#txOutput").textContent = res.text;
  $("#txMeta").className = `status-msg num ${res.ok ? "" : "error"}`;
  $("#txMeta").textContent = res.ok ? `${res.model} · ${fmt(res.latency)} ms` : "Çeviri başarısız";
  if (res.ok && (force || text.length > 2)) {
    const items = txHistory().filter((h) => h.src !== text);
    items.unshift({ src: text, tr: res.text, model: res.model });
    try { localStorage.setItem(TX_HISTORY_KEY, JSON.stringify(items.slice(0, 20))); } catch { /* depolama kapalı olabilir */ }
    renderTxHistory();
  }
}

/* ── GPU hızlandırma ───────────────────────────────────────────────── */
function renderGpu() {
  const g = S.gpuOpt;
  const cuda = S.gpu && S.gpu.cuda;
  const chip = !cuda ? `<span class="pill warn">${S.gpu && S.gpu.runtime === false ? "PyTorch gerekli" : "CUDA yok"}</span>`
    : S.gpuBusy ? '<span class="pill warn">Hazırlanıyor…</span>'
    : g && g.ok ? '<span class="pill ok">Hazır · optimize edildi</span>' : '<span class="pill">Optimize edilmedi</span>';
  const metric = (v, l) => `<div class="gpu-metric"><b>${v}</b><span>${l}</span></div>`;
  const metrics = g && g.ok ? `<div class="gpu-metrics">
      ${metric(`${g.vram_free} / ${g.vram_total} GB`, "Boş / toplam VRAM")}
      ${metric(`${g.tflops} TFLOPS`, "FP16 matris hızı")}
      ${metric(`${fmt(g.init_ms)} ms`, "CUDA başlatma (bir kez)")}
      ${metric(g.preload ? `${esc(g.preload.replace(" (çevrimdışı)", ""))}` : "—", g.preload ? `VRAM'de hazır · ${fmt(g.preload_ms)} ms` : "Ön yüklenen model")}
    </div>` : "";
  $("#gpuPanel").innerHTML = `
    <div class="panel-head"><div><div class="panel-title">OPUS-MT ve NLLB hızlandırma (CUDA)</div>
      <p class="panel-desc">${esc(S.gpu ? `${S.gpu.name}${S.gpu.detail ? " · " + S.gpu.detail : ""}` : "")}</p></div>${chip}</div>
    ${metrics}
    <div class="why">OPUS-MT ve NLLB'nin ilk çevirideki 1-3 saniyelik beklemesini önler: ekran kartını hazırlar ve seçili modeli belleğe yükler. Diğer yerel modelleri ve bulut motorlarını etkilemez.</div>
    <div class="row-actions">
      <button class="btn lime" data-action="gpu-optimize" ${!cuda || S.gpuBusy ? "disabled" : ""}>${icon("zap")}Şimdi optimize et</button>
      <label class="tx-auto"><span class="switch"><input type="checkbox" id="gpuAuto" ${S.settings.gpu_auto ? "checked" : ""}><i></i></span>Yerel motor seçiliyse açılışta hazırla</label>
    </div>`;
}

/* ── Ekran çevirisi ────────────────────────────────────────────────── */
const prettyKey = (k) => String(k || "").split("+").map((x) => x.trim()).join(" + ");

function renderOcrHistory() {
  const box = $("#ocrHistory");
  if (!box) return;
  const items = S.ocrHistory || [];
  box.innerHTML = items.length ? items.map((h) => `<div class="list-row"><div class="grow">
      <div class="title" data-no-i18n>${esc(h.tr)}</div><div class="sub" data-no-i18n>${esc(h.src)}</div></div>
      <time class="sub">${esc(relTime(h.time * 1000))}</time></div>`).join("")
    : `<div class="empty" style="margin-top:0;padding:18px">Henüz ekran çevirisi yok.</div>`;
}

// Oyun penceresi seçimi: başlıklar kullanıcı içeriğidir, çevrilmez
async function loadOcrWindows() {
  const r = await call("ocr_windows");
  const box = $("#ocrWindow");
  if (!r || !box) return;
  box.innerHTML = `<option value="0">Pencere seçilmedi (tüm ekran)</option>` + r.windows.map((w) =>
    `<option value="${w.hwnd}" data-no-i18n ${w.hwnd === r.selected ? "selected" : ""}>${esc(w.title)} · ${w.width}×${w.height}</option>`).join("");
  $("#ocrAutoBtn").disabled = !r.selected;
}

function renderOcr() {
  if (!S.state) return;
  const o = S.ocr || {};
  $("#hkOnce").value = prettyKey(S.settings.ocr_hotkey);
  $("#hkPin").value = prettyKey(S.settings.pin_hotkey);
  $("#hkOnceView").textContent = prettyKey(S.settings.ocr_hotkey);
  $("#hkPinView").textContent = prettyKey(S.settings.pin_hotkey);
  const sel = S.settings.ocr_model || "";
  const mainLabel = S.state.model_labels[S.settings.model];
  $("#ocrModel").innerHTML = `<option value="" ${!sel ? "selected" : ""}>Ana motorla aynı (${esc(mainLabel)})</option>` +
    Object.entries(S.state.model_labels).map(([id, label]) => `<option value="${id}" ${id === sel ? "selected" : ""}>${esc(label)}</option>`).join("");
  $("#ocrInterval").value = S.settings.ocr_interval || 350;
  $("#ocrIntervalVal").textContent = `${S.settings.ocr_interval || 350} ms`;
  $$("#ocrPlace button").forEach((b) => b.classList.toggle("on", b.dataset.place === (S.settings.ocr_place || "below")));
  $("#ocrSpeakToggle").checked = !!S.settings.ocr_speak;
  $("#ocrState").className = `pill ${o.available ? "ok" : "warn"}`;
  $("#ocrState").textContent = o.available ? (o.pin_active ? "Canlı çeviri açık" : "Hazır") : "Kullanılamıyor";
  const hk = o.hotkeys || {};
  const hkPill = (name) => hk[name] === undefined ? '<span class="pill">Bekleniyor</span>'
    : hk[name] ? '<span class="pill ok">Kayıtlı</span>' : '<span class="pill warn">Başka uygulamada kullanılıyor</span>';
  $("#ocrRows").innerHTML = `
    <div class="engine-row"><span>OCR motoru</span><span>${o.available ? `Windows OCR · ${esc(o.languages)}` : esc(o.error || "—")}</span></div>
    <div class="engine-row"><span>${esc(prettyKey(S.settings.ocr_hotkey))}</span><span>${hkPill("ocr")}</span></div>
    <div class="engine-row"><span>${esc(prettyKey(S.settings.pin_hotkey))}</span><span>${hkPill("pin")}</span></div>`;
  const pinBtn = $("#ocrPinBtn");
  pinBtn.dataset.action = o.pin_active ? "ocr-unpin" : "ocr-pin";
  pinBtn.innerHTML = o.pin_active ? `${icon("x")}Sabitlemeyi kaldır` : `${icon("pin")}Alanı sabitle`;
}

function comboFromEvent(e) {
  const key = e.key.length === 1 ? e.key.toUpperCase() : e.key;
  if (["Control", "Shift", "Alt", "Meta"].includes(key)) return null;
  const valid = /^[A-Z0-9]$/.test(key) || /^F([1-9]|1[0-9]|2[0-4])$/.test(key);
  if (!valid) return null;
  const mods = [e.ctrlKey && "Ctrl", e.altKey && "Alt", e.shiftKey && "Shift"].filter(Boolean);
  if (!mods.length && !key.startsWith("F")) return null;
  return [...mods, key].join("+");
}

/* ── Bildirim merkezi ──────────────────────────────────────────────── */
const NOTIF_ICON = { ok: "check", warn: "alert", error: "alert", info: "bell" };
const drawerOpen = () => $("#drawer").classList.contains("open");

function relTime(ts) {
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 45) return "az önce";
  if (s < 3600) return `${Math.round(s / 60)} dk önce`;
  if (s < 86400) return `${Math.round(s / 3600)} sa önce`;
  return new Date(ts * 1000).toLocaleDateString(window.I18N ? I18N.locale : "tr-TR", { day: "numeric", month: "short" });
}

function addNotif(n) {
  n.unread = !(drawerOpen() && S.drawerTab === "notifs");
  S.notifs.unshift(n);
  if (S.notifs.length > 200) S.notifs.length = 200;
  if (n.unread) { S.unread += 1; renderBell(); toast(n); }
  else renderDrawer();
}

function renderBell() {
  const badge = $("#bellBadge");
  badge.classList.toggle("hidden", !S.unread);
  badge.textContent = S.unread > 99 ? "99+" : S.unread;
}

function renderDrawer() {
  const tools = $("#drawerTools"), body = $("#drawerBody");
  $$("#drawerTabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === S.drawerTab));
  if (S.drawerTab === "notifs") {
    tools.innerHTML = `<span>${S.notifs.length ? `${S.notifs.length} bildirim` : ""}</span>${S.notifs.length ? '<button data-action="clear-notifs">Temizle</button>' : ""}`;
    body.innerHTML = S.notifs.length ? S.notifs.map((n) => `
      <div class="notif ${n.tone} ${n.unread ? "unread" : ""}">
        <div class="notif-icon">${icon(n.icon && n.icon !== "bell" ? n.icon : NOTIF_ICON[n.tone] || "bell")}</div>
        <div class="notif-main">
          <div class="notif-title"><span>${esc(n.title)}</span><time>${relTime(n.time)}</time></div>
          ${n.text ? `<div class="notif-text">${esc(n.text)}</div>` : ""}
          ${n.action ? `<div class="notif-action"><button class="btn sm" data-notif-action='${esc(JSON.stringify(n.action))}'>${esc(n.action.label)}</button></div>` : ""}
        </div></div>`).join("")
      : `<div class="notif-empty">${icon("bell")}<div>Henüz bildirim yok.</div><div style="font-size:12.5px;margin-top:4px">Analiz, çeviri ve yedek işlemleri burada özetlenir.</div></div>`;
    if (drawerOpen()) { S.notifs.forEach((n) => { n.unread = false; }); S.unread = 0; renderBell(); }
  } else {
    tools.innerHTML = `<span>Ayrıntılı işlem kaydı</span><span><button data-action="copy-log">Kopyala</button><button data-action="save-diagnostics">Tanı paketi</button><button data-action="clear-log">Temizle</button></span>`;
    body.innerHTML = `<div class="console selectable" id="logBox"></div>`;
    const frag = document.createDocumentFragment();
    S.log.slice(-1500).forEach((e) => frag.appendChild(lineNode(e)));
    $("#logBox").appendChild(frag);
    body.scrollTop = body.scrollHeight;
  }
}

function toggleDrawer(open, tab) {
  const next = open ?? !drawerOpen();
  if (tab) S.drawerTab = tab;
  $("#drawer").classList.toggle("open", next);
  if (next) { renderDrawer(); $("#toasts").replaceChildren(); }
}

function logClass(line) {
  if (/✔|tamamlandı|başarı/i.test(line)) return "ok";
  if (/❌|hata|traceback|error/i.test(line)) return "err";
  if (/⚠|uyarı|warn/i.test(line)) return "warn";
  return "";
}

function lineNode(entry) {
  const div = document.createElement("div");
  const cls = logClass(entry.text);
  if (cls) div.className = cls;
  div.innerHTML = `<span class="t">${entry.time}</span>${esc(entry.text)}`;
  return div;
}

function appendLog(lines) {
  const time = new Date().toLocaleTimeString(window.I18N ? I18N.locale : "tr-TR");
  const entries = lines.map((text) => ({ time, text }));
  S.log.push(...entries);
  if (S.log.length > 4000) S.log.splice(0, S.log.length - 4000);
  if (lines.length) S.lastLog = lines[lines.length - 1];
  const box = drawerOpen() && S.drawerTab === "log" ? $("#logBox") : null;
  if (box) {
    const body = $("#drawerBody");
    const stick = body.scrollHeight - body.scrollTop - body.clientHeight < 40;
    const frag = document.createDocumentFragment();
    entries.forEach((e) => frag.appendChild(lineNode(e)));
    box.appendChild(frag);
    while (box.childElementCount > 1500) box.firstElementChild.remove();
    if (stick) body.scrollTop = body.scrollHeight;
  }
}

/* ── Kısa bildirim & onay ──────────────────────────────────────────── */
function toast({ title, text = "", tone = "info", icon: ic }) {
  const el = document.createElement("div");
  el.className = `toast ${tone}`;
  el.innerHTML = `<div class="notif-icon">${icon(ic && ic !== "bell" ? ic : NOTIF_ICON[tone] || "bell")}</div><div><b>${esc(title)}</b>${text ? `<span>${esc(text)}</span>` : ""}</div>`;
  el.addEventListener("click", () => { el.remove(); toggleDrawer(true, "notifs"); });
  $("#toasts").appendChild(el);
  while ($("#toasts").childElementCount > 3) $("#toasts").firstElementChild.remove();
  const ttl = tone === "error" ? 7000 : 4500;
  setTimeout(() => { el.style.transition = "opacity .3s"; el.style.opacity = "0"; }, ttl);
  setTimeout(() => el.remove(), ttl + 350);
}

/* ── Güncelleme penceresi ─────────────────────────────────────────── */
function openUpdate(recheck) {
  if (!$("#updateModal")) {
    const wrap = document.createElement("div");
    wrap.className = "modal-wrap";
    wrap.id = "updateModal";
    wrap.innerHTML = `<div class="modal update-modal"><div class="upd-head"><span class="brand-mark">${icon("logo")}</span>
      <div><h3>Güncellemeler</h3><div class="upd-current" id="updCurrent"></div></div></div>
      <div id="updBody"></div>
      <div class="row-actions"><label class="tx-auto"><span class="switch"><input type="checkbox" id="updAuto"><i></i></span>Açılışta kontrol et</label>
        <span class="grow"></span><span id="updActions"></span></div></div>`;
    wrap.addEventListener("click", (ev) => {
      if (ev.target === wrap || ev.target.closest("[data-upd='close']")) { if (!S.updateProgress) wrap.remove(); return; }
      if (ev.target.closest("[data-upd='install']")) { S.updateProgress = { done: 0, total: (S.update || {}).asset_size || 0 }; renderUpdate(); call("apply_update"); }
      if (ev.target.closest("[data-upd='page']")) call("open_url", S.update.url);
      if (ev.target.closest("[data-upd='retry']")) checkUpdate();
    });
    $("#updAuto", wrap).addEventListener("change", (e) => updateSettings({ update_check: e.target.checked }));
    document.body.appendChild(wrap);
    $("#updAuto").checked = S.settings.update_check !== false;
  }
  if (recheck || !S.update) checkUpdate(); else renderUpdate();
}

async function checkUpdate() {
  S.update = { checking: true };
  renderUpdate();
  const info = await call("check_update", true);
  if (info) HANDLERS.update(info);
}

function renderUpdate() {
  if (!$("#updateModal")) return;
  const u = S.update || {}, p = S.updateProgress;
  const mb = (n) => (n / 1048576).toFixed(1).replace(".", ",");
  $("#updCurrent").textContent = `Kullandığın sürüm: ${S.state ? S.state.version : ""}`;
  let body = "", actions = `<button class="btn" data-upd="close">Kapat</button>`;
  if (p) {
    const pct = p.total ? Math.min(100, (p.done / p.total) * 100) : 0;
    body = p.installing
      ? `<div class="upd-state"><span class="spinner"></span><div><b>Kuruluyor…</b><p>Capri birkaç saniye içinde ${esc(u.latest || "yeni")} sürümüyle yeniden açılacak. Ayarların ve çevirilerin korunur.</p></div></div>`
      : `<div class="upd-state"><div class="grow"><b>Capri ${esc(u.latest || "")} indiriliyor</b>
          <div class="bar upd-bar"><i style="width:${pct}%"></i></div><p class="num">${mb(p.done)} / ${p.total ? mb(p.total) : "?"} MB</p></div></div>`;
    actions = "";
  } else if (u.checking) {
    body = `<div class="upd-state"><span class="spinner"></span><div><b>Kontrol ediliyor…</b></div></div>`;
  } else if (u.error) {
    body = `<div class="upd-state warn">${icon("alert")}<div><b>Kontrol edilemedi</b><p>${esc(u.error)}</p></div></div>`;
    actions = `<button class="btn" data-upd="retry">Tekrar dene</button>` + actions;
  } else if (u.available) {
    body = `<div class="upd-state ok">${icon("sparkle")}<div><b>Yeni sürüm: ${esc(u.latest)}</b><p>${u.published ? esc(u.published) + " · " : ""}${u.asset_size ? mb(u.asset_size) + " MB" : ""}</p></div></div>
      ${(u.notes || []).length ? `<div class="upd-news"><div class="upd-news-title">Yeni sürümde</div><ul>${u.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul></div>` : ""}`;
    actions = u.can_apply ? `<button class="btn" data-upd="close">Sonra</button><button class="btn lime" data-upd="install">${icon("download")}İndir ve kur</button>`
      : `<button class="btn" data-upd="close">Kapat</button><button class="btn lime" data-upd="page">${icon("globe")}Sürüm sayfası</button>`;
  } else if (u.latest) {
    body = `<div class="upd-state ok">${icon("check")}<div><b>Capri güncel</b><p>En son sürümü kullanıyorsun.</p></div></div>`;
  }
  const news = (S.state && S.state.whats_new) || [];
  if (!p && !u.available && news.length) {
    body += `<div class="upd-news"><div class="upd-news-title">Bu sürümde</div><ul>${news.map((n) => `<li>${esc(n)}</li>`).join("")}</ul></div>`;
  }
  $("#updBody").innerHTML = body;
  $("#updActions").innerHTML = actions;
}

/* ── Arayüz dili ───────────────────────────────────────────────────── */
function renderLangMenu() {
  const ui = S.ui || { language: "tr", languages: [] };
  $("#langCode").textContent = (ui.language || "tr").split("-")[0].toUpperCase();
  $("#langMenu").innerHTML = `<div class="lang-head">Arayüz dili</div>` + ui.languages.map((l) =>
    `<button data-lang="${esc(l.code)}" class="${l.code === ui.language ? "on" : ""}" data-no-i18n>
      <span>${esc(l.label)}</span>${l.code === ui.language ? icon("check") : ""}</button>`).join("");
}

async function setUiLanguage(code, silent) {
  const btn = $("#langBtn");
  btn.classList.add("loading");
  if (!silent && !["tr", "en"].includes(code)) toast({ title: "Arayüz çevriliyor…", tone: "info", icon: "globe" });
  const res = await call("set_ui_language", code);
  btn.classList.remove("loading");
  if (!res) return;
  S.ui.language = res.language;
  I18N.set(res.language, res.dict);
  Object.assign(S.settings, res.settings);
  syncSettingsUi(); renderEngineCard(); renderHero(); renderAnalysis(); renderLangMenu();
  if (!res.ok && res.error) toast({ title: res.error, tone: "warn", icon: "alert" });
  else if (res.target_changed && !silent) {
    const target = (S.state.target_languages || []).find((l) => l.code === res.settings.target);
    toast({ title: `Hedef dil de ${target ? target.label : res.settings.target} yapıldı.`, tone: "ok", icon: "check" });
  }
}

$("#langBtn").addEventListener("click", (ev) => { ev.stopPropagation(); $("#langMenu").classList.toggle("hidden"); });
$("#langMenu").addEventListener("click", (ev) => {
  const item = ev.target.closest("[data-lang]");
  if (!item) return;
  $("#langMenu").classList.add("hidden");
  if (item.dataset.lang !== S.ui.language) setUiLanguage(item.dataset.lang);
});
document.addEventListener("click", (ev) => { if (!ev.target.closest("#langPick")) $("#langMenu").classList.add("hidden"); });

function openConfirm({ id, title, text }) {
  const wrap = document.createElement("div");
  wrap.className = "modal-wrap";
  wrap.innerHTML = `<div class="modal"><h3>${esc(title)}</h3><p>${esc(text)}</p>
    <div class="row-actions"><button class="btn" data-answer="0">Vazgeç</button><button class="btn lime" data-answer="1">Onayla</button></div></div>`;
  wrap.addEventListener("click", (ev) => {
    const btn = ev.target.closest("[data-answer]");
    if (!btn) return;
    call("answer_confirm", id, btn.dataset.answer === "1");
    wrap.remove();
  });
  document.body.appendChild(wrap);
  $("[data-answer='1']", wrap).focus();
}

/* ── Olaylar ───────────────────────────────────────────────────────── */
document.addEventListener("click", async (ev) => {
  const el = ev.target.closest("[data-page],[data-action],[data-filter],[data-sample],[data-win],[data-prov],[data-gkind],[data-gdel],[data-notif-action],[data-tab]");
  if (!el) return;
  if (el.dataset.win) { call({ min: "win_minimize", max: "win_maximize", close: "win_close" }[el.dataset.win]); return; }
  if (el.dataset.notifAction) {
    const a = JSON.parse(el.dataset.notifAction);
    if (a.page === "log") { S.drawerTab = "log"; renderDrawer(); return; }
    if (a.update) { toggleDrawer(false); openUpdate(false); return; }
    if (a.url) { call("open_url", a.url); return; }
    toggleDrawer(false);
    if (a.page) showPage(a.page);
    if (a.path) call("open_path", a.path);
    return;
  }
  if (el.dataset.tab) { S.drawerTab = el.dataset.tab; renderDrawer(); return; }
  if (el.dataset.page) { showPage(el.dataset.page); return; }
  if (el.dataset.filter) { S.filter = el.dataset.filter; renderLibraries(); return; }
  if (el.dataset.sample) { $("#txInput").value = SAMPLES[Number(el.dataset.sample)][1]; runTranslate(true); return; }
  if (el.dataset.prov) { S.provSel = el.dataset.prov; renderProviders(); return; }
  if (el.dataset.gkind) { S.glossary.kind = el.dataset.gkind; loadGlossary(); return; }
  if (el.dataset.gdel) { S.glossary.rows.splice(Number(el.dataset.gdel), 1); renderGlossary(); return; }
  const path = el.dataset.path;
  switch (el.dataset.action) {
    case "pick": pickFolder(); break;
    case "open":
      if (activeProject() && keyOf(activeProject().path) === keyOf(path)) showPage("studio");
      else openProject(path);
      break;
    case "remove":
      ev.stopPropagation();
      await call("remove_project", path);
      S.projects = S.projects.filter((p) => keyOf(p.path) !== keyOf(path));
      renderHero(); renderLibraries();
      break;
    case "scan-now": call("scan_games", true); break;
    case "scan-toggle": S.scanOpen = !S.scanOpen; renderScan(); break;
    case "queue-toggle": S.queueOpen = !S.queueOpen || !!((S.queue || {}).items || []).length; renderQueue(); break;
    case "queue-add": ev.stopPropagation(); { const q = await call(inQueue(path) ? "queue_remove" : "queue_add", inQueue(path) ? path : [path]); if (q) HANDLERS.queue(q); } break;
    case "queue-add-pending": { const q = await call("queue_add", S.projects.filter((p) => p.status !== "translated").map((p) => p.path)); if (q) HANDLERS.queue(q); break; }
    case "queue-remove": { const q = await call("queue_remove", path); if (q) HANDLERS.queue(q); break; }
    case "queue-clear": { const q = await call("queue_clear"); if (q) { setQueue(q); renderQueue(); syncQueueButtons(); } break; }
    case "queue-start": call("queue_start"); break;
    case "play-game": call("play_game"); break;
    case "glossary-export": call("glossary_export", S.glossary.kind, S.glossary.rows); break;
    case "glossary-import": {
      const rows = await call("glossary_import");
      if (!rows) break;
      const map = new Map(S.glossary.rows.map((r) => [r[0], r]));
      for (const [a, b] of rows) map.set(a, [a, b]);
      S.glossary.rows = [...map.values()];
      renderGlossary();
      $("#glossaryStatus").className = "status-msg ok";
      $("#glossaryStatus").textContent = `${fmt(rows.length)} terim eklendi; kaydetmeyi unutma`;
      break;
    }
    case "scan-folder": { const r = await call("scan_pick_folder"); if (r) HANDLERS.scan(r); break; }
    case "scan-remove-folder": { const r = await call("scan_remove_folder", path); if (r) HANDLERS.scan(r); break; }
    case "scan-dismiss": { const r = await call("scan_dismiss", path); if (r) HANDLERS.scan(r); break; }
    case "scan-add": { const p = await call("scan_add", path); if (p) upsertProject(p); break; }
    case "scan-add-all":
      for (const g of [...((S.scan && S.scan.found) || [])]) { const p = await call("scan_add", g.path); if (p) upsertProject(p); }
      break;
    case "translate": startTranslate(); break;
    case "translate-trial": startTranslate(TRIAL_LINES); break;
    case "translate-pick": {            /* büyük oyunda dosyaların okunması sürebilir */
      const label = el.innerHTML;
      el.disabled = true;
      el.innerHTML = `<span class="spinner"></span>${I18N.t("Dosyalar okunuyor…")}`;
      await openScriptPicker();
      el.disabled = false;
      el.innerHTML = label;
      break;
    }
    case "cancel": S.cancelling = true; renderHero(); call("cancel"); break;
    case "show-log": S.drawerTab = "log"; toggleDrawer(true); renderDrawer(); break;
    case "open-game": { const a = activeProject(); if (a) call("open_path", a.path); break; }
    case "analyze": call("analyze", true); break;
    case "restore": call("restore_backup", path || ""); break;
    case "restore-archive": call("restore_archive"); break;
    case "install-runtime": call("install_runtime"); break;
    case "install-cublas": call("install_cublas"); break;
    case "open-url": call("open_url", path); break;
    case "open-path": call("open_path", path); break;
    case "test-provider": testProvider(); break;
    case "save-provider": saveProviders(); break;
    case "ollama-use": { const input = $('#providerDetail [data-field="ollama_model"]'); if (input) input.value = el.dataset.model; await saveProviders(); S.ollamaInfo = null; renderProviders(); break; }
    case "ollama-pull": if (await call("ollama_pull", el.dataset.model)) S.ollamaInfo = null; break;
    case "default-provider": saveProviders(S.provSel); break;
    case "download-model": call("download_model", el.dataset.id); break;
    case "llm-download": call("download_local_model", el.dataset.id); break;
    case "llm-all": S.llmAll = !S.llmAll; renderLlm(); break;
    case "tour": showPage("studio"); startTour(el.dataset.which || "intro"); break;
    case "page-tour": startTour(el.dataset.which); break;
    case "classic-use": await updateSettings({ model: el.dataset.id }); renderModels(); renderProviders(); break;
    case "llm-use": await updateSettings({ model: "local", local_model: el.dataset.id }); renderModels(); renderProviders(); break;
    case "engine-use": await updateSettings(el.dataset.engine === "local" ? { model: "local", local_model: el.dataset.id } : { model: el.dataset.engine });
      renderModels(); renderProviders(); break;
    case "llm-remove": {
      const m = ((S.models.llm || {}).models || []).find((x) => x.id === el.dataset.id);
      if (m && confirm(I18N.t(`${m.label} silinsin mi? Tekrar kullanmak için yeniden indirmen gerekir.`))) {
        const l = await call("remove_local_model", el.dataset.id);
        if (l) { S.models.llm = l; renderModels(); renderProviders(); }
      }
      break;
    }
    case "compact-model": call("compact_model", el.dataset.id); break;
    case "quality-pass": call("quality_pass"); break;
    case "update-open": openUpdate(true); break;
    case "bepinex-install": call("install_bepinex"); break;
    case "font-fallback": call("install_font_fallback"); break;
    case "bepinex-uninstall": call("uninstall_bepinex"); break;
    case "export-patch": call("export_patch"); break;
    case "import-patch": if (await call("import_patch")) loadEditor(true); break;
    case "export-csv": call("editor_export_csv", (S.editor && S.editor.model) || ""); break;
    case "import-csv": if (await call("editor_import_csv", (S.editor && S.editor.model) || "")) loadEditor(true); break;
    case "export-standalone": call("export_standalone_patch"); break;
    case "export-tmx": call("editor_export_tmx", (S.editor && S.editor.model) || ""); break;
    case "import-tmx": if (await call("editor_import_tmx", (S.editor && S.editor.model) || "")) loadEditor(true); break;
    case "json-file": case "json-folder": {
      const picked = await call("json_pick", el.dataset.action === "json-folder" ? "folder" : "file");
      if (picked) $("#jsonInput").value = picked;
      break;
    }
    case "json-run":
      if (!$("#jsonInput").value.trim()) { toast({ title: "Önce bir dosya veya klasör seç", tone: "warn" }); break; }
      call("json_translate", $("#jsonInput").value.trim(), $("#jsonOutput").value.trim());
      break;
    case "save-diagnostics": call("save_diagnostics"); break;
    case "ocr-history-clear": await call("ocr_history_clear"); S.ocrHistory = []; renderOcrHistory(); break;
    case "fix-runtime": call("repair_runtime_errors"); break;
    case "reapply": startTranslate(); break;
    case "copy-log": navigator.clipboard.writeText(S.log.map((e) => `[${e.time}] ${e.text}`).join("\n")).then(() => toast({ title: "Günlük panoya kopyalandı", tone: "ok" })); break;
    case "clear-log": S.log = []; renderDrawer(); break;
    case "clear-notifs": S.notifs = []; renderDrawer(); break;
    case "gpu-optimize": S.gpuBusy = true; renderGpu(); call("optimize_gpu", true, false); break;
    case "ocr-once": call("ocr_start_ui", "once"); break;
    case "ocr-pin": call("ocr_start_ui", "pin"); break;
    case "ocr-unpin": call("ocr_pin_stop", false); break;
    case "ocr-windows": loadOcrWindows(); break;
    case "ocr-auto":
      el.disabled = true;
      call("ocr_area_preview", Number($("#ocrWindow").value)).then((r) => {
        el.disabled = false;
        if (r && r.ok) openAreaPicker(r);
        else if (r) toast({ title: "Pencere önizlemesi açılamadı", text: r.error, tone: "warn" });
      });
      break;
    default: break;
  }
});

/* Editör etkileşimleri */
$("#editorBody").addEventListener("input", (ev) => {
  const t = ev.target;
  const f = S.editor && S.editor.find;
  if (f && ["edFind", "edRepl", "edCase", "edWhole"].includes(t.id)) {
    ({ edFind: () => { f.find = t.value; }, edRepl: () => { f.repl = t.value; }, edCase: () => { f.case = t.checked; },
       edWhole: () => { f.whole = t.checked; } })[t.id]();
    f.preview = null;
    $("#edFindApply").disabled = true;
    return;
  }
  if (t.dataset.edit === undefined) return;
  const it = S.editor.items[Number(t.dataset.edit)];
  if (t.value === it.tr) delete S.editor.dirty[it.src]; else S.editor.dirty[it.src] = t.value;
  t.closest(".trow").classList.toggle("dirty", it.src in S.editor.dirty);
  autoGrow(t);
  syncEditorButtons();
});
let edSearchTimer = null;
$("#editorBody").addEventListener("keyup", (ev) => {
  if (ev.target.id !== "edSearch") return;
  clearTimeout(edSearchTimer);
  edSearchTimer = setTimeout(async () => {
    S.editor.query = ev.target.value;
    await loadEditor(true);
    const s = $("#edSearch");
    s.focus();
    s.setSelectionRange(s.value.length, s.value.length);
  }, 300);
});
$("#edProject").addEventListener("change", async (ev) => {
  const p = await call("open_project", ev.target.value);
  if (!p) return;
  S.analysis = null; S.taskError = null; S.analysisError = null;
  upsertProject(p);
  renderHero(); renderAnalysis();
  loadEditor(true);
});
$("#editorBody").addEventListener("change", (ev) => {
  if (ev.target.id === "edModel") { S.editor.model = ev.target.value; S.editor.dirty = {}; loadEditor(true); }
});
$("#page-editor").addEventListener("click", async (ev) => {
  const btn = ev.target.closest("button");
  if (!btn) return;
  if (btn.dataset.ed === "save" || btn.id === "edSave") { saveEditor(); return; }
  if (btn.dataset.ed === "apply") { applyEditor(); return; }
  if (!S.editor) return;
  const ed = S.editor;
  if (btn.dataset.edtab) {
    const t = btn.dataset.edtab;
    const review = t === "review";
    ed.onlyDirty = t === "dirty";
    ed.onlyIncons = t === "incons";
    if (review !== ed.onlyReview) { ed.onlyReview = review; loadEditor(true); } else renderEditor();
    return;
  }
  if (btn.dataset.revert !== undefined) { delete ed.dirty[ed.items[Number(btn.dataset.revert)].src]; renderEditor(); return; }
  if (btn.dataset.cmp !== undefined) {
    const i = Number(btn.dataset.cmp), src = ed.items[i].src;
    ed.compare = { i, src, loading: true, results: [] };
    renderEditor();
    const results = (await call("editor_compare", src)) || [];
    if (ed.compare && ed.compare.i === i) { ed.compare = { i, src, loading: false, results }; renderEditor(); }
    return;
  }
  if (btn.dataset.cmpUse !== undefined && ed.compare) {
    const r = ed.compare.results[Number(btn.dataset.cmpUse)];
    ed.dirty[ed.compare.src] = r.text;          // kaydedilene kadar yalnızca işaretli değişiklik
    ed.compare = null;
    renderEditor();
    return;
  }
  if (btn.dataset.cmpClose !== undefined) { ed.compare = null; renderEditor(); return; }
  if (btn.id === "edMore") { ed.offset = ed.items.length; loadEditor(false); }
  const unsaved = () => Object.keys(ed.dirty).length && (toast({ title: "Önce değişiklikleri kaydet", tone: "warn" }), true);
  if (btn.id === "edFindBtn") { ed.find = ed.find ? null : { find: "", repl: "", case: false, whole: false }; renderEditor(); if (ed.find) $("#edFind").focus(); }
  if (btn.id === "edFindPreview" && ed.find) {
    const f = ed.find;
    f.preview = await call("editor_replace", ed.model, f.find, f.repl, f.case, f.whole, false);
    renderEditor();
  }
  if (btn.id === "edFindApply" && ed.find && !unsaved()) {
    const f = ed.find;
    const res = await call("editor_replace", ed.model, f.find, f.repl, f.case, f.whole, true);
    if (res) { toast({ title: res.msg, tone: res.ok ? "ok" : "error" }); ed.find.preview = null; loadEditor(true); }
  }
  if (btn.dataset.unify !== undefined && !unsaved()) {
    const g = ed.incons[Number(btn.dataset.unify)];
    const chosen = $(`[data-inc-best="${btn.dataset.unify}"]`).value.trim();
    if (!g || !chosen) return;
    const res = await call("editor_unify", ed.model, g.items.map((x) => x.src), chosen);
    if (res) { toast({ title: res.msg, tone: res.ok ? "ok" : "error" }); loadEditor(true); }
  }
  if (btn.id === "edUndo" && !unsaved()) {
    const res = await call("editor_undo", ed.model);
    if (res) { toast({ title: res.msg, tone: res.ok ? "ok" : "warn" }); loadEditor(true); }
    return;
  }
  if (btn.dataset.termFix !== undefined && !unsaved()) {
    const g = ed.incons[Number(btn.dataset.termFix)];
    if (g) call("editor_fix_review", ed.model, g.items.map((x) => x.src));
    return;
  }
  if (btn.id === "edFix") {
    if (Object.keys(ed.dirty).length) { toast({ title: "Önce değişiklikleri kaydet", tone: "warn" }); return; }
    call("editor_fix_review", ed.model);
  }
});

/* Sözlük etkileşimleri */
$("#glossaryTable").addEventListener("input", (ev) => {
  const t = ev.target;
  if (t.dataset.g !== undefined) S.glossary.rows[Number(t.dataset.g)][Number(t.dataset.c)] = t.value;
});
$("#glossarySearch").addEventListener("input", (ev) => { S.glossary.filter = ev.target.value; renderGlossary(); });
$("#glossaryAdd").addEventListener("click", () => {
  // "Terim ekle" tablonun altında: yeni satır sona eklenir ve görünür olur
  S.glossary.rows.push(["", ""]);
  S.glossary.filter = "";
  $("#glossarySearch").value = "";
  renderGlossary();
  const input = $(`#glossaryTable [data-g="${S.glossary.rows.length - 1}"][data-c="0"]`);
  input.scrollIntoView({ block: "center" });
  input.focus();
});
$("#glossaryProject").addEventListener("click", async (e) => {
  const addr = e.target.closest("[data-addr]");
  if (addr) {
    S.glossary.address = addr.dataset.addr;
    $$("#gAddress button").forEach((b) => b.classList.toggle("on", b === addr));
  }
  if (e.target.closest("#gScan")) {
    const res = await call("project_scan_characters");
    if (!res) return;
    toast({ title: res.ok ? `${fmt(res.found)} karakter bulundu, ${fmt(res.added)} yeni eklendi` : res.msg, tone: res.ok ? "ok" : "warn" });
    if (res.ok) loadGlossary();
  }
});
$("#glossarySave").addEventListener("click", async () => {
  const g = S.glossary;
  const res = g.kind === "project"
    ? await call("project_glossary_save", g.rows, g.address || "sen", ($("#gNotes") || {}).value || "", $("#gAes") ? $("#gAes").value : null)
    : await call("glossary_save", g.kind, g.rows);
  if (!res) return;
  $("#glossaryStatus").className = "status-msg ok";
  $("#glossaryStatus").textContent = `${fmt(res.count)} terim kaydedildi`;
  loadGlossary();
});

$("#bellBtn").addEventListener("click", () => toggleDrawer(undefined, "notifs"));
$("#drawerClose").addEventListener("click", () => toggleDrawer(false));
$("#refreshBackups").addEventListener("click", loadBackups);
/* Metin çevirici etkileşimleri */
$("#txGo").addEventListener("click", () => runTranslate(true));
$("#txInput").addEventListener("input", () => {
  $("#txCount").textContent = `${fmt($("#txInput").value.length)} karakter`;
  clearTimeout(txTimer);
  if ($("#txAuto").checked) txTimer = setTimeout(() => runTranslate(false), 900);
});
$("#txInput").addEventListener("keydown", (e) => { if (e.ctrlKey && e.key === "Enter") { e.preventDefault(); runTranslate(true); } });
$("#txSwap").addEventListener("click", () => {
  const src = $("#txSource").value, tgt = $("#txTarget").value;
  if (src === "auto" || !$(`#txTarget option[value="${src}"]`)) { toast({ title: "Bu yön değiştirilemez", text: "Kaynak dil “Otomatik” ya da hedef listesinde değil.", tone: "warn" }); return; }
  $("#txSource").value = tgt; $("#txTarget").value = src;
  const out = $("#txOutput").textContent;
  if (out && !$("#txOutput .tx-placeholder")) { $("#txInput").value = out; runTranslate(true); }
});
["#txSource", "#txTarget", "#txModel"].forEach((id) => $(id).addEventListener("change", () => { if ($("#txInput").value.trim()) runTranslate(true); }));
$("#txClear").addEventListener("click", () => { $("#txInput").value = ""; runTranslate(false); $("#txInput").focus(); });
$("#txCopy").addEventListener("click", () => {
  if ($("#txOutput .tx-placeholder")) return;
  navigator.clipboard.writeText($("#txOutput").textContent).then(() => toast({ title: "Çeviri panoya kopyalandı", tone: "ok" }));
});
$("#txHistory").addEventListener("click", (e) => {
  const item = e.target.closest("[data-tx-history]");
  if (!item) return;
  const h = txHistory()[Number(item.dataset.txHistory)];
  $("#txInput").value = h.src; $("#txOutput").textContent = h.tr; $("#txMeta").textContent = h.model;
});
$("#txHistoryClear").addEventListener("click", () => { try { localStorage.removeItem(TX_HISTORY_KEY); } catch { /* yok say */ } renderTxHistory(); });

/* GPU ve ekran çevirisi ayarları */
document.addEventListener("change", (e) => {
  if (e.target.id === "gpuAuto") updateSettings({ gpu_auto: e.target.checked });
  if (e.target.id === "ocrModel") updateSettings({ ocr_model: e.target.value });
  if (e.target.id === "ocrWindow") { call("ocr_set_window", Number(e.target.value)); $("#ocrAutoBtn").disabled = e.target.value === "0"; }
});
$("#ocrInterval").addEventListener("input", (e) => { $("#ocrIntervalVal").textContent = `${e.target.value} ms`; });
$("#ocrInterval").addEventListener("change", (e) => updateSettings({ ocr_interval: Number(e.target.value) }));
$("#ocrPlace").addEventListener("click", (e) => { const b = e.target.closest("[data-place]"); if (b) updateSettings({ ocr_place: b.dataset.place }); });
$$(".hk-input").forEach((input) => {
  input.addEventListener("focus", () => { input.classList.add("recording"); input.value = "Tuş kombinasyonuna bas…"; });
  input.addEventListener("blur", () => { input.classList.remove("recording"); renderOcr(); });
  input.addEventListener("keydown", (e) => {
    e.preventDefault();
    if (e.key === "Escape") { input.blur(); return; }
    const combo = comboFromEvent(e);
    if (!combo) return;
    const other = input.id === "hkOnce" ? S.settings.pin_hotkey : S.settings.ocr_hotkey;
    if (combo.toLowerCase() === String(other).toLowerCase()) { toast({ title: "Bu kısayol diğer işlem için kullanılıyor", tone: "warn" }); return; }
    updateSettings({ [input.dataset.setting]: combo });
    input.blur();
    setTimeout(() => call("ocr_status").then((o) => { if (o) { S.ocr = o; renderOcr(); renderEngineCard(); } }), 400);
  });
});
$("#sourceSelect").addEventListener("change", (e) => updateSettings({ source: e.target.value }));
$("#targetSelect").addEventListener("change", (e) => updateSettings({ target: e.target.value }));
$("#modelSelect").addEventListener("change", (e) => updateSettings({ model: e.target.value }));
$("#backupToggle").addEventListener("change", (e) => updateSettings({ backup: e.target.checked }));
$("#nsfwToggle").addEventListener("change", (e) => updateSettings({ nsfw: e.target.checked }));
$("#qualityToggle").addEventListener("change", (e) => updateSettings({ quality_pass: e.target.checked }));
$("#compileToggle").addEventListener("change", (e) => updateSettings({ renpy_compile_check: e.target.checked }));
$("#soundToggle").addEventListener("change", (e) => updateSettings({ sound: e.target.checked }));
$("#notifyToggle").addEventListener("change", (e) => updateSettings({ notify: e.target.checked }));
$("#memoryToggle").addEventListener("change", (e) => updateSettings({ memory: e.target.checked }));
$("#namesToggle").addEventListener("change", (e) => updateSettings({ auto_names: e.target.checked }));
$("#hybridToggle").addEventListener("change", (e) => { $("#hybridEngineRow").hidden = !e.target.checked; updateSettings({ hybrid: e.target.checked }); });
$("#hybridEngine").addEventListener("change", (e) => updateSettings({ hybrid_engine: e.target.value }));
$("#ocrSpeakToggle").addEventListener("change", (e) => updateSettings({ ocr_speak: e.target.checked }));
$("#updateBtn").addEventListener("click", () => openUpdate(!(S.update && S.update.available)));
/* Açılır menüler (Editör'deki dışa / içe aktar): düğmeyle açılır, dışarı ya da bir seçeneğe tıklayınca kapanır */
document.addEventListener("click", (e) => {
  const opener = e.target.closest("[data-menu]");
  $$(".pop-menu").forEach((m) => { if (!opener || m.id !== opener.dataset.menu) m.classList.add("hidden"); });
  if (opener) $(`#${opener.dataset.menu}`).classList.toggle("hidden");
}, true);
$("#llmPanel").addEventListener("click", (e) => {
  const tab = e.target.closest("[data-llmtab]");
  if (tab) { S.llmTab = tab.dataset.llmtab; renderLlm(); }
});
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-theme-set],[data-scale-set]");
  if (t) updateSettings(t.dataset.themeSet ? { ui_theme: t.dataset.themeSet } : { ui_scale: Number(t.dataset.scaleSet) });
});
$("#advToggle").addEventListener("click", () => {
  const open = $("#advPanel").classList.toggle("hidden") === false;
  $("#advToggle").setAttribute("aria-expanded", String(open));
  $("#advToggle").classList.toggle("open", open);
});

const search = $("#searchInput");
search.addEventListener("input", () => { S.search = search.value; renderLibraries(); });
search.addEventListener("keydown", (e) => {
  if (e.key === "Enter") { const first = filtered()[0]; if (first) openProject(first.path); }
  if (e.key === "Escape") { search.value = ""; S.search = ""; renderLibraries(); search.blur(); }
});

document.addEventListener("keydown", (e) => {
  const k = e.key.toLowerCase();
  if (e.ctrlKey && k === "k") { e.preventDefault(); showPage("library"); search.focus(); search.select(); }
  else if (e.ctrlKey && k === "o") { e.preventDefault(); pickFolder(); }
  else if (e.ctrlKey && k === "b") { e.preventDefault(); toggleDrawer(undefined, "notifs"); }
  else if (e.ctrlKey && k === "s" && $("#page-editor").classList.contains("active")) {
    e.preventDefault();      // editörde Ctrl+S: değişiklikleri kaydet
    saveEditor();
  }
  else if (e.key === "Escape") { if (S.tour != null) endTour(); else toggleDrawer(false); }
  else if ((e.key === "Enter" || e.key === " ") && e.target.getAttribute && e.target.getAttribute("role") === "button"
           && e.target.tagName !== "BUTTON") { e.preventDefault(); e.target.click(); }    // kart gibi düğme olmayan öğeler
});
document.addEventListener("dblclick", (e) => { if (e.target.closest(".titlebar") && !e.target.closest("button")) call("win_maximize"); });
setInterval(() => {
  if (drawerOpen() && S.drawerTab === "notifs") $$("#drawerBody time").forEach((t, i) => { if (S.notifs[i]) t.textContent = relTime(S.notifs[i].time); });
}, 30000);

/* Sürükle-bırak: görsel bırakma alanı (yolu Python tarafı WebView2'den alır) */
let dragDepth = 0;
const jsonPageActive = () => $("#page-json").classList.contains("active");
function setDropzone(show) {
  $("#dropzone").classList.toggle("hidden", !show);
  $("#dropzoneSub").textContent = jsonPageActive() ? "JSON dosyasını ya da klasörünü bırak" : "Klasör, oyunun .exe dosyası ya da masaüstü kısayolu olabilir";
  $(".dropzone-title").textContent = jsonPageActive() ? "JSON dosyasını bırak" : "Oyun klasörünü bırak";
}
document.addEventListener("dragenter", (e) => { if (e.dataTransfer && [...e.dataTransfer.types].includes("Files")) { dragDepth += 1; setDropzone(true); } });
document.addEventListener("dragleave", () => { dragDepth = Math.max(0, dragDepth - 1); if (!dragDepth) setDropzone(false); });
document.addEventListener("dragover", (e) => e.preventDefault());
// Bırakılan dosyaların tam yolu: dosyalar WebView2'nin dosya kanalıyla gönderilir, Python adlarına göre eşler.
// (pywebview'in DOM olay dinleyicisi her olayı sayfa ağacıyla birlikte JSON'a çevirdiği için çok yavaştı.)
document.addEventListener("drop", (e) => {
  e.preventDefault(); dragDepth = 0; setDropzone(false);
  const files = e.dataTransfer && e.dataTransfer.files;
  const bridge = window.chrome && window.chrome.webview;
  if (!files || !files.length || !bridge || !bridge.postMessageWithAdditionalObjects) return;
  bridge.postMessageWithAdditionalObjects("FilesDropped", files);
  call("dropped_paths", [...files].map((f) => f.name)).then((paths) => { if (paths && paths.length) handleDropped(paths); });
});

async function handleDropped(paths) {
  const path = paths[0];
  if (jsonPageActive()) { $("#jsonInput").value = path; toast({ title: "JSON girişi seçildi", text: path, tone: "ok" }); return; }
  selectProject(await call("open_dropped", path));
}

window.addEventListener("pywebviewready", () => boot(window.pywebview.api));
if (window.pywebview && window.pywebview.api) boot(window.pywebview.api);

/* ── Turlar: ilk açılışta tanıtım, ilk oyun analiz edilince çeviri adımları (birer kez; Rehber'den yeniden açılır) ── */
const TOURS = {
  intro: { flag: "tour_done", steps: [
    [null, "Capri'ye hoş geldin", "Capri oyunları Türkçeye (ve başka dillere) çeviren bir araç. Bir dakikada neyin nerede olduğunu gösterelim."],
    [() => $('#heroActions [data-action="pick"]') || $('.nav[data-page="library"]'), "Oyun ekle", "Oyunun klasörünü seç. Capri oyunun motorunu kendisi tanır ve çevrilecek metinleri bulur."],
    ['.nav[data-page="studio"]', "Stüdyo", "Seçili oyunun özeti: kaç satır var, ne kadar sürer. “Çeviriyi başlat” önce yedek alır, sonra çevirir."],
    ['.nav[data-page="library"]', "Kütüphane", "Eklediğin bütün oyunlar. Birkaç oyunu sıraya ekleyip teker teker çevirtebilirsin."],
    ['.nav[data-page="editor"]', "Editör", "Çevirileri satır satır okuyup düzeltirsin. Sorunlu olabilecek satırlar turuncu işaretlenir."],
    ['.nav[data-page="backups"]', "Yedekler", "Her çeviriden önce oyunun orijinal dosyaları saklanır; tek tıkla eski hâline dönersin."],
    ['.nav[data-page="providers"]', "Çeviri motorları", "Çeviriyi yapan yapay zekâyı seçtiğin yer. Gemini, OpenAI gibi bulut motorları için API anahtarı eklenir."],
    ['.nav[data-page="models"]', "Yerel modeller", "İnternetsiz ve ücretsiz çeviri. Bilgisayarına önerilen modeli indirip “Kullan” demen yeterli."],
    ['.nav[data-page="ocr"]', "Ekran çevirisi", "Dosyası çevrilemeyen oyunlarda ekrandaki yazıyı okuyup anında çevirir. Kısayol: Ctrl+Shift+T."],
    [".engine-chip", "Aktif motor", "Şu an hangi motorla çevrildiğini ve hazır olup olmadığını buradan görürsün."],
    [null, "Hazırsın", "İlk oyununu ekleyerek başlayabilirsin. Bu turu istediğin zaman Rehber sayfasından yeniden açabilirsin."],
  ] },
  game: { flag: "game_tour_done", page: "studio", steps: [
    ["#heroTitle", "Oyunun hazır", "Capri oyunu tanıdı ve metinlerini taradı. Şimdi çeviriye geçmeden önce birkaç şeye bakalım."],
    ["#analysisPanel", "Analiz", "Kaç satır çevrileceği, tahmini süre ve maliyet burada. Font ya da şifreli dosya gibi bir sorun varsa uyarısı da burada çıkar."],
    ["#targetSelect", "Diller", "Hedef dil Türkçe seçili. Kaynak dili çoğu zaman olduğu gibi bırakabilirsin; Capri kendisi algılar."],
    ["#modelSelect", "Çeviri motoru", "Çeviriyi yapacak yapay zekâ. Anahtarın yoksa Yerel Modeller sayfasından internetsiz bir model indirip burada seçebilirsin."],
    ["#advToggle", "Gelişmiş ayarlar", "Yedek, kalite editörü ve bildirim gibi seçenekler burada. Yedek açık kalsın: beğenmezsen oyunu tek tıkla eski hâline döndürürsün."],
    ['#heroActions [data-action="translate"]', "Çeviriyi başlat", "Hazır olunca bu düğmeye bas. İlerleme burada görünür; durdurursan kaldığı yerden, yeniden ödemeden devam eder."],
    ['.nav[data-page="editor"]', "Bittikten sonra", "Çeviri Editörü'nde satırları okuyup düzeltebilir, değişiklikleri oyuna uygulayabilirsin."],
    ['.nav[data-page="backups"]', "Geri dönmek istersen", "Yedekler sayfasından oyunu tek tıkla orijinal hâline döndürürsün. İyi çeviriler!"],
  ] },
};

/* Turların maskotu: Capri (kullanıcının çizdiği çıkartmalar, web/mascot/*.webp). Her adımda anlatılana uyan bir poz,
   her tıklamada başka bir giriş efekti ve küçük bir kıvılcım patlaması; başının üstünde kısa bir söz balonu.
   Maskota tıklanınca pozu değişir. */
const MASCOT_SAY = {
  selam: "Selam!", bak: "Şuraya bak!", nasil: "Nasıl yapılır?", cevirelim: "Çevirelim!", dikkat: "Dikkat!",
  bekle: "Bekle...", sorun: "Sorun mu var?", calisiyor: "Çalışıyor...", ayarlar: "Ayarlar!", basardik: "Başardık!",
  oyun: "Hadi ekleyelim!", sunum: "Burası merkez!", kutular: "Hepsi burada!", kalem: "Düzeltelim!", kalkan: "Güvende!",
  fis: "Bağlanalım!", cip: "Kendi bilgisayarında!", kadraj: "Alanı seç!", zipla: "Hadi başla!", buyutec: "İnceleyelim!",
  dunya: "Hangi dil?", dugme: "Başlıyoruz!", geri: "Geri alırız!", liste: "Sıraya koy!", durbun: "Buldum!",
  paket: "Paketledim!", ampul: "Bir ipucu!", anahtar: "Anahtar lazım!", dosya: "Dosyayı ver!", saat: "Hepsi kayıtlı!",
};
// Adım başlığına göre poz ("tur:başlık" önce, sonra yalnız başlık); listede olmayan adımlarda kurallar devreye girer
const MASCOT_STEP = {
  "Capri'ye hoş geldin": "selam", "Oyun ekle": "oyun", "Stüdyo": "sunum", "Kütüphane": "kutular",
  "Editör": "kalem", "Çeviri Editörü": "kalem", "Yedekler": "kalkan", "Çeviri motorları": "fis", "Sağlayıcılar": "fis",
  "Yerel modeller": "cip", "Yerel Modeller": "cip", "Ekran çevirisi": "kadraj", "Ekran Çevirisi": "kadraj",
  "Aktif motor": "ayarlar", "Hazırsın": "zipla", "Gelişmiş ayarlar": "ayarlar",
  "Oyunun hazır": "oyun", "Analiz": "buyutec", "Diller": "dunya", "Çeviri motoru": "fis",
  "Kalite editörü": "kalem", "Çeviriyi başlat": "dugme", "Bittikten sonra": "nasil", "Geri dönmek istersen": "geri",
  "Toplu çeviri": "liste", "Oyun tarama": "durbun", "Turuncu satırlar": "buyutec", "Yama ve tablo": "paket",
  "Geri yükleme": "geri", "Sözlük": "nasil", "Nasıl çalışır?": "cevirelim", "İpucu": "ampul",
  "Dosya Çevirici": "dosya", "Anahtar ve test": "anahtar", "Senin bilgisayarın için önerilen": "bak",
  "Tüm modeller": "liste", "Metin Çevirici": "cevirelim", "Geçmiş": "saat",
  "editor:Nasıl kullanılır?": "nasil", "ocr:Nasıl kullanılır?": "calisiyor",
};
const MASCOT_W = 180, MASCOT_H = 190;
const MASCOT_FX = ["fx-bounce", "fx-spin", "fx-slide", "fx-jelly", "fx-drop", "fx-wiggle"];
// Poz: önce adımın başlığı, hedef yoksa metni kurala uyar; hedefli adımda kural yoksa "bak". Aynı adım yeniden
// çizilince poz değişmez, art arda iki adımda aynı poz olmaz.
const MASCOT_RULES = [
  [/yedek|geri d[öo]n|orijinal|hata|başarısız/i, "sorun"],
  [/editör|düzelt|nasıl|adım|rehber|sözlük|terim/i, "nasil"],
  [/anahtar|sağlayıcı|kısayol|ayar|hızlandır|kitaplı|model/i, "ayarlar"],
  [/analiz|tara|sıra|toplu|bekle/i, "bekle"],
  [/ekran çevirisi|canlı|anında|sabit|izlen|geçmiş/i, "calisiyor"],
  [/çevir|türkçe|dil/i, "cevirelim"],
  [/dikkat|önemli|uyarı|unutma|ücret/i, "dikkat"],
];

function mascotPose(step, first, last, target) {
  const key = `${S.tourName}:${S.tour}`;
  if (S.mascotKey === key && S.mascotPose) return S.mascotPose;
  const rule = (text) => (MASCOT_RULES.find(([re]) => re.test(text)) || [])[1];
  let pose = MASCOT_STEP[`${S.tourName}:${step[1]}`] || MASCOT_STEP[step[1]];
  if (!pose) {
    pose = first && !target ? "selam" : last && !target ? "basardik"
      : rule(step[1]) || (target ? "bak" : rule(step[2]) || "dikkat");
    if (pose === S.mascotPrev) pose = pose === "bak" ? "dikkat" : "bak";
  }
  S.mascotKey = key; S.mascotPose = pose;
  return pose;
}

function mascotBurst(m) {
  const colors = ["var(--lime)", "#5ff4ff", "#ffd84d", "#fff"];
  let html = "";
  for (let i = 0; i < 10; i++) {
    const ang = (i / 10) * Math.PI * 2 + Math.random() * 0.5, d = 38 + Math.random() * 30;
    html += `<i class="m-spark" style="--dx:${Math.cos(ang) * d}px;--dy:${Math.sin(ang) * d}px;background:${colors[i % 4]};`
      + `animation-delay:${Math.random() * 60}ms"></i>`;
  }
  const box = document.createElement("div");
  box.className = "m-burst";
  box.innerHTML = html;
  m.appendChild(box);
  setTimeout(() => box.remove(), 800);
}

function setMascotPose(m, pose, flip) {
  if (m.dataset.pose !== pose) {
    m.querySelector(".m-img").src = `mascot/${pose}.webp`;
    m.querySelector(".m-say").textContent = MASCOT_SAY[pose];
    m.dataset.pose = pose;
  }
  m.classList.toggle("flip", !!flip);
  S.mascotPrev = pose;
}

function playMascotFx(m) {
  const fig = m.querySelector(".m-fig"), say = m.querySelector(".m-say");
  S.mascotFx = ((S.mascotFx ?? -1) + 1) % MASCOT_FX.length;
  fig.classList.remove(...MASCOT_FX);
  say.classList.remove("in");
  void fig.offsetWidth;
  fig.classList.add(MASCOT_FX[S.mascotFx]);
  say.classList.add("in");
  mascotBurst(m);
  mascotTalk(m);
}

function placeMascot(c, t, follow, pose) {
  let m = $("#tourMascot");
  if (!m) {
    $("#tour").insertAdjacentHTML("beforeend", `<div class="mascot" id="tourMascot" data-tour="mascot" title="Capri" tabindex="0" role="button" aria-label="Capri">
      <div class="m-fig"><img class="m-img" alt="" draggable="false"></div><div class="m-say"></div></div>`);
    m = $("#tourMascot");
    mascotBlinkLoop();
  }
  const W = MASCOT_W, H = MASCOT_H;
  let mx, my, flip = false;
  if (!t) {                                         // karşılama/bitiş: kartın üstünde durur
    mx = c.left + c.width / 2 - W / 2; my = c.top - H + 22;
  } else {
    const tx = t.left + t.width / 2;
    // Aday yerler: kartın üst köşesi (hedef tarafı), öbür köşe, kartın yanları; hedefi örtmeyen ve ekrana sığan ilki
    const towardLeft = tx < c.left + c.width / 2;
    const cands = [
      [towardLeft ? c.left - W * 0.55 : c.right - W * 0.45, c.top - H * 0.82],
      [towardLeft ? c.right - W * 0.45 : c.left - W * 0.55, c.top - H * 0.82],
      [c.right - W * 0.1, c.bottom - H * 0.95],
      [c.left - W * 0.9, c.bottom - H * 0.95],
    ];
    const pad = 6;
    const fits = ([x, y]) => x >= 0 && y >= 44 && x + W <= viewW() && y + H <= viewH();
    const covers = ([x, y]) => x + W * 0.15 < t.right + pad && x + W * 0.85 > t.left - pad && y + H * 0.1 < t.bottom + pad && y + H > t.top - pad;
    [mx, my] = cands.find((p) => fits(p) && !covers(p)) || cands.find(fits) || cands[0];
    my = Math.max(44, my);
    flip = pose === "bak" && tx < mx + W / 2;       // yalnızca işaret eden poz hedefe döner (yazılı pozlar aynalanmaz)
  }
  Object.assign(m.style, { left: `${mx}px`, top: `${my}px` });
  setMascotPose(m, pose, flip);
  if (!follow) playMascotFx(m);
}

function preloadMascot() {
  if (S.mascotLoaded) return;
  const names = [...Object.keys(MASCOT_SAY), ...mascotFrames()];
  S.mascotLoaded = names.map((k) => { const i = new Image(); i.src = `mascot/${k}.webp`; return i; });
}

/* Göz kırpma ve konuşma: web/mascot/<poz>_blink.webp (gözü kapalı) ve <poz>_talk.webp (ağzı açık) olan pozlar ara ara
   göz kırpar, söz balonu açılınca konuşur. Hangi karelerin olduğunu Python bildirir (olmayan dosya istenmez); karesi
   olmayan poz olduğu gibi durur. Yer değiştirmeyen kare geçişi olduğu için "hareketi azalt" ayarında da çalışır. */
const mascotFrames = () => (S.state && S.state.mascot_frames) || [];

function mascotFrame(pose, kind) {
  return mascotFrames().includes(`${pose}_${kind}`) ? `mascot/${pose}_${kind}.webp` : "";
}

function showMascotFrame(m, pose, src) {
  if (m.dataset.pose === pose) m.querySelector(".m-img").src = src || `mascot/${pose}.webp`;
}

function mascotBlinkLoop() {
  clearTimeout(S.mascotBlink);
  if (!mascotFrames().length) return;
  S.mascotBlink = setTimeout(() => {
    const m = $("#tourMascot");
    if (!m) return;
    const pose = m.dataset.pose, blink = mascotFrame(pose, "blink");
    if (blink && !m.dataset.talking) {
      showMascotFrame(m, pose, blink);
      setTimeout(() => { if (!m.dataset.talking) showMascotFrame(m, pose); }, 150);
    }
    mascotBlinkLoop();
  }, 2400 + Math.random() * 2600);
}

function mascotTalk(m) {
  clearInterval(S.mascotTalk);
  delete m.dataset.talking;
  const pose = m.dataset.pose, talk = mascotFrame(pose, "talk");
  if (!talk) return;
  let n = 0;
  m.dataset.talking = "1";
  S.mascotTalk = setInterval(() => {
    if (m.dataset.pose !== pose || ++n > 7) {
      clearInterval(S.mascotTalk);
      delete m.dataset.talking;
      showMascotFrame(m, pose);
      return;
    }
    showMascotFrame(m, pose, n % 2 ? talk : "");
  }, 130);
}

function stopMascotLife() {
  clearTimeout(S.mascotBlink);
  clearInterval(S.mascotTalk);
}

function startTour(name = "intro") {
  S.tourName = name;
  S.tour = 0;
  S.mascotPrev = S.mascotKey = S.mascotPose = null;
  preloadMascot();
  if (TOURS[name].page) showPage(TOURS[name].page);
  if (!$("#tour")) document.body.insertAdjacentHTML("beforeend",
    `<div id="tour" class="tour"><div class="tour-spot" id="tourSpot"></div><div class="tour-card" id="tourCard"></div></div>`);
  renderTour();
}

function endTour() {
  const name = S.tourName || "intro";
  const flag = TOURS[name].flag;
  S.tour = null;
  watchTour(null);
  stopMascotLife();
  const el = $("#tour");
  if (el) el.remove();
  if (flag) { if (!S.settings[flag]) updateSettings({ [flag]: true }); return; }
  const seen = S.settings.tours_seen || [];          // sayfa turu: bir daha kendiliğinden açılmaz
  if (!seen.includes(name)) updateSettings({ tours_seen: [...seen, name] });
}

/* Hedef ya da sayfası sonradan büyürse / kayarsa (eşzamansız yüklenen liste, sayfa geçiş animasyonu) çerçeve izler */
function watchTour(target) {
  if (S.tourObs) S.tourObs.disconnect();
  clearTimeout(S.tourSettle);
  S.tourObs = null;
  if (!target) return;
  const follow = () => { if (S.tour != null) requestAnimationFrame(() => renderTour(true)); };
  if (window.ResizeObserver) {
    S.tourObs = new ResizeObserver(follow);
    S.tourObs.observe(target);
    const page = target.closest(".page");
    if (page) S.tourObs.observe(page);
  }
  S.tourSettle = setTimeout(follow, 260);              // sayfa geçişi (.page fade) bitince son konum
}

function tourTarget(selector) {
  const el = typeof selector === "function" ? selector() : selector ? $(selector) : null;
  return el && el.getClientRects().length ? el : null;
}

function renderTour(follow = false) {   // follow: kaydırma/boyut değişimi; yalnızca yeniden konumlandır
  const box = $("#tour");
  if (!box || S.tour == null) return;
  const steps = TOURS[S.tourName || "intro"].steps;
  const [selector, title, text] = steps[S.tour];
  const target = tourTarget(selector);
  const spot = $("#tourSpot"), card = $("#tourCard");
  const last = S.tour === steps.length - 1;
  card.innerHTML = `<div class="tour-step num">${fmt(S.tour + 1)} / ${fmt(steps.length)}</div>
    <div class="tour-title">${esc(title)}</div><p class="tour-text">${esc(text)}</p>
    <div class="tour-actions">
      ${last ? "" : `<button class="btn tour-skip" data-tour="skip">Atla</button>`}
      ${S.tour ? `<button class="btn" data-tour="back">Geri</button>` : ""}
      <button class="btn lime" data-tour="next">${last ? (S.tourName === "intro" ? "Başla" : "Anladım") : "İleri"}</button></div>`;
  if (!follow) { card.classList.remove("in"); void card.offsetWidth; card.classList.add("in"); card.querySelector('[data-tour="next"]').focus({ preventScroll: true }); }
  if (!follow) watchTour(target);
  if (!target) {
    spot.style.display = "none";
    box.classList.add("center");
    card.style.left = card.style.top = "";
    placeMascot(zbox(card), null, follow,
                follow ? $("#tourMascot")?.dataset.pose : mascotPose(steps[S.tour], S.tour === 0, last, null));
    return;
  }
  box.classList.remove("center");
  const r0 = zbox(target);
  const tall = r0.height > viewH() * 0.5;                // uzun öğe (ızgara, tablo): üstü gösterilir
  if (!follow && (r0.top < 70 || r0.bottom > viewH() - 20)) target.scrollIntoView({ block: tall ? "start" : "center" });
  const rr = zbox(target);
  const r = tall ? { left: rr.left, right: rr.right, width: rr.width, top: Math.max(rr.top, 80),
                     height: Math.min(rr.height, viewH() * 0.42), bottom: Math.max(rr.top, 80) + Math.min(rr.height, viewH() * 0.42) } : rr;
  Object.assign(spot.style, { display: "block", left: `${r.left - 6}px`, top: `${r.top - 6}px`, width: `${r.width + 12}px`, height: `${r.height + 12}px` });
  const cw = card.offsetWidth || 340, ch = card.offsetHeight || 180;
  let left = r.right + 18, top = r.top + r.height / 2 - ch / 2;
  if (left + cw > viewW() - 12) { left = Math.min(r.left, viewW() - cw - 12); top = r.bottom + 14; }
  if (top + ch > viewH() - 12) top = Math.max(12, r.top - ch - 14);
  left = Math.max(12, left);
  top = Math.max(Math.round(MASCOT_H * 0.8) + 2, top);   // kartın üstünde maskota yer kalsın
  card.style.left = `${left}px`;
  card.style.top = `${top}px`;
  placeMascot({ left, top, right: left + cw, bottom: top + ch, width: cw, height: ch }, r, follow,
              follow ? $("#tourMascot")?.dataset.pose : mascotPose(steps[S.tour], S.tour === 0, last, target));
}

/* İlk oyunun analizi bitince (bir kez) çeviri adımları anlatılır; tanıtım turu sürüyorsa onun bitmesi beklenir */
function maybeGameTour() {
  if (S.settings.game_tour_done || S.tour != null || !S.analysis || !activeProject()) return;
  setTimeout(() => { if (!S.settings.game_tour_done && S.tour == null && S.analysis) startTour("game"); }, 250);
}

document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-tour]");
  if (!b) return;
  const act = b.dataset.tour;
  const steps = TOURS[S.tourName || "intro"].steps;
  if (act === "skip") return endTour();
  if (act === "mascot") {                           // maskota tıklama: başka poz ve efekt
    const m = $("#tourMascot"), keys = Object.keys(MASCOT_SAY);
    S.mascotPose = keys[(keys.indexOf(m.dataset.pose) + 1) % keys.length];
    setMascotPose(m, S.mascotPose, false);
    return playMascotFx(m);
  }
  if (act === "back") S.tour = Math.max(0, S.tour - 1);
  if (act === "next") { if (S.tour >= steps.length - 1) return endTour(); S.tour += 1; }
  renderTour();
});
addEventListener("resize", () => renderTour(true));
$("#scroll").addEventListener("scroll", () => { if (S.tour != null) renderTour(true); }, { passive: true });
// Tur katmanı arkadaki menüleri kilitler; tekerlek yine sayfayı kaydırır (başlık çubuğu katmanın dışında kalır)
document.addEventListener("wheel", (e) => {
  if (S.tour == null || !e.target.closest("#tour")) return;
  $("#scroll").scrollBy({ top: e.deltaY, left: e.deltaX });
}, { passive: true });

/* ── Sayfa turları: bir sayfaya ilk girişte o sayfanın önemli öğeleri kısaca gösterilir (Atla / Geri / İleri).
   Başlığın yanındaki "?" düğmesi turu yeniden açar. Gösterilenler ayarlarda (tours_seen) tutulur. ─────────── */
const PAGE_TOURS = {
  library: [
    ["#fullLibrary", "Kütüphane", "Kütüphane eklediğin bütün oyunları gösterir. Bir karta tıklayınca o oyun Stüdyo'da açılır."],
    ['#page-library [data-action="queue-toggle"]', "Toplu çeviri", "Kartın köşesindeki oynat düğmesi oyunu toplu çeviri sırasına ekler; sıradaki oyunlar sen başka işle uğraşırken teker teker çevrilir."],
    ["#scanPanel", "Oyun tarama", "Capri bilgisayarındaki oyun klasörlerini de tarayıp bulduklarını önerir; tek tıkla eklersin."],
  ],
  editor: [
    ["#editorBody", "Çeviri Editörü", "Çeviri Editörü yapılmış çevirileri satır satır gösterir: solda orijinal, sağda çeviri. Bir satıra tıklayıp düzeltebilirsin."],
    ["#editorBody", "Turuncu satırlar", "Turuncu satırlar incelenmeli: çevrilmemiş, etiketi bozuk, terimi eksik ya da metin kutusuna sığmayabilecek satırlar. Nedeni satırın yanında yazar."],
    ["#editorBody", "Nasıl kullanılır?", "Düzeltmelerini “Oyuna uygula” ile yaz; bu işlem API harcamaz. “İncelenmelileri düzelt” turuncu satırları bir sohbet modeline toplu düzelttirir."],
    ['#page-editor [data-menu="ioMenu"]', "Yama ve tablo", "Çevirini yama dosyası (.capripatch) ya da tablo (CSV) olarak dışa aktarıp paylaşabilir, başkasının yamasını içe aktarabilirsin."],
  ],
  backups: [
    ["#backupList", "Yedekler", "Capri her çeviriden önce oyunun değişecek dosyalarını yedekler. Yedekler burada tarih sırasıyla listelenir."],
    ["#backupList", "Geri yükleme", "Bir yedeği geri yüklemek oyunu çeviriden önceki hâline döndürür; Capri'nin oyuna eklediği yama dosyaları da silinir."],
  ],
  glossary: [
    ["#glossaryTabs", "Sözlük", "Sözlük, belirli kelime ve cümlelerin her zaman aynı şekilde çevrilmesini sağlar: menü yazıları, karakter adları, oyun terimleri."],
    ["#glossaryTable", "Nasıl çalışır?", "Bir satır sözlükteki metinle birebir aynıysa yapay zekâya sorulmadan buradaki karşılığı kullanılır; terimler de çevirilerde korunur."],
    ["#glossaryAdd", "İpucu", "Çevrilmemesi gereken bir adı (ör. karakter adı) karşılığına da aynısını yazarak ekle."],
  ],
  json: [
    ['#page-json [data-action="json-file"]', "Dosya Çevirici", "Dosya Çevirici, kendi motorunu kullanan oyunların dil dosyalarını (JSON) ve .srt / .vtt / .ass altyazıları çevirir."],
    ['#page-json [data-action="json-run"]', "Nasıl çalışır?", "Anahtarlar, zaman kodları ve biçim etiketleri olduğu gibi kalır, yalnızca metinler çevrilir. Orijinal dosyaya dokunulmaz; çeviri sonuna “_tr” eklenmiş yeni bir dosyaya yazılır."],
  ],
  providers: [
    ["#providerGrid", "Sağlayıcılar", "Sağlayıcılar, çeviriyi yapacak yapay zekâyı seçtiğin yer. Bulut motorları (Gemini, OpenAI, Claude, DeepSeek…) için sağlayıcının sitesinden aldığın API anahtarını buraya yapıştırırsın."],
    ["#providerDetail", "Anahtar ve test", "“Varsayılan yap” seçtiğin motoru bütün çevirilerde kullanır; “Bağlantıyı test et” anahtarın çalışıp çalışmadığını gösterir. Anahtarlar Windows'ta şifreli saklanır."],
    ["#providerGrid", "İpucu", "Ücretsiz başlamak için Gemini'nin ücretsiz anahtarı ya da Yerel Modeller sayfasındaki internetsiz modeller yeterli."],
  ],
  models: [
    ["#llmPanel", "Yerel Modeller", "Yerel model, çeviriyi senin bilgisayarında yapan yapay zekâdır: internet, API anahtarı ya da ücret gerekmez, metinler bilgisayarından çıkmaz."],
    [".llm-card.big", "Senin bilgisayarın için önerilen", "\"Senin bilgisayarın için önerilen\" kartındaki modeli indir ve \"Kullan\"a bas; oyun çevirisi, metin çevirici ve ekran çevirisi bu modeli kullanır. Bilgisayarın zayıfsa Hafif gruptan, güçlü bir ekran kartın varsa Ağır gruptan seç."],
    [".llm-toggle", "Tüm modeller", "Bütün modelleri puanları, gereksinimleri ve hızlarıyla görmek için bu düğmeye bas."],
  ],
  translator: [
    ["#txInput", "Metin Çevirici", "Metin Çevirici oyundan bağımsız, hızlı çeviri içindir: metni yaz ya da yapıştır, seçili motorla anında çevrilsin."],
    ["#txHistory", "Geçmiş", "Oyun etiketleri ({isim}, \\C[2] gibi) korunur. Son çevirilerin altta geçmiş olarak durur; birine tıklayınca yeniden açılır."],
  ],
  ocr: [
    ['#page-ocr [data-action="ocr-once"]', "Ekran Çevirisi", "Ekran Çevirisi, dosyası çevrilemeyen oyunlar içindir: ekrandaki yazıyı okur (OCR) ve çevirisini hemen yanında gösterir."],
    ['#page-ocr [data-action="ocr-pin"]', "Nasıl kullanılır?", "Kısayola bas (varsayılan Ctrl+Shift+T) ve çevrilecek alanı fareyle seç. Sabit modda seçtiğin alan izlenir, metin değiştikçe kendiliğinden çevrilir."],
    ["#ocrWindow", "Oyun penceresi", "Oyunun penceresini listeden seç: yalnız o okunur. “Altyazıyı bul” konuşma alanını önizlemede gösterir; düzeltip izlemeye başlarsın."],
    [() => $("#ocrSpeakToggle") && $("#ocrSpeakToggle").closest("label"), "İpucu", "Sesli okumayı açarsan çeviriler sesli de okunur."],
  ],
};
for (const [page, steps] of Object.entries(PAGE_TOURS)) TOURS[page] = { page, steps, seen: true };

/* Sayfa başlığının yanına küçük "?" düğmesi: o sayfanın turunu yeniden açar */
function renderTourButtons() {
  for (const page of Object.keys(PAGE_TOURS)) {
    const title = $(`#page-${page} .section-title`);   // başlık metni yeniden yazılabildiği için düğme yanına konur
    if (!title || (title.nextElementSibling && title.nextElementSibling.classList.contains("tour-help"))) continue;
    title.insertAdjacentHTML("afterend", `<button class="sq tour-help" data-action="page-tour" data-which="${page}" title="Bu sayfayı tanıt" aria-label="Bu sayfayı tanıt">?</button>`);
  }
}

/* İlk girişte (tanıtım turu bittikten sonra, başka tur açık değilken) bir kez */
function maybePageTour(page) {
  if (!PAGE_TOURS[page] || !S.settings.tour_done || S.tour != null) return;
  if ((S.settings.tours_seen || []).includes(page)) return;
  setTimeout(() => { if (S.tour == null && !$(".modal-wrap") && $(`#page-${page}`).classList.contains("active")) startTour(page); }, 0);
}
