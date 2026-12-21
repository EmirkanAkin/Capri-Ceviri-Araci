"""RPG Maker MV / MZ: eklenti dosyalarında (js/plugins/*.js) duran oyun metinleri.

Bazı oyunlar sahneleri, karakter tanımlarını ve açıklamaları veri dosyalarına değil eklenti dosyalarına JavaScript
nesneleri olarak yazar:

    { type: XX_TYPE__MESSAGE, param1: XX_SUBJECT__ENEMY, param2: ['Birinci satır', 'İkinci satır'] }
    { type: XX_TYPE__CHOICE,  param1: 'Seçenek 1', param2: 'Seçenek 2' }
    Cast.enemies.Ghost = { name: 'Ghost', encountMessages: { accept: ['Good boy.'] }, sbdPicture: 'Ghost' }

İki yol birlikte çalışır:
- Türü MESSAGE / CHOICE / TITLE ile biten nesnelerin paramN dizgileri her zaman metindir.
- Diğer dizgiler, bulundukları anahtar yoluna göre kanal kanal değerlendirilir ("encountMessages.accept",
  "longDescription"): bütün etkin eklentilerde o kanal çoğunlukla okunacak metin taşıyorsa çevrilir (text_discovery).
  Kanalı reddedilse de açık bir tam cümle tek başına çevrilir.
Asla çevrilmeyenler: nesne anahtarı olarak, dizin erişiminde (obj['Ghost']), karşılaştırmada (== 'x', case 'x') geçen
değerler, oyundaki bir dosyanın adıyla aynı olan değerler ve işlev gövdelerindeki dizgiler (kod).

Dosya tam bir JavaScript ayrıştırıcısıyla değil, dizge ve yorumları tanıyan hafif bir belirteçleyiciyle okunur;
yazdıktan sonra aynı dosya yeniden okunur, dizge sayısı ya da çevrilen yerler tutmazsa o dosya yazılmaz.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

import text_discovery as td
from fileio import atomic_write

LogFn = Callable[[str], None]

_TEXT_TYPE = re.compile(r"_(?:MESSAGE|CHOICE|TITLE)$")
_PARAM_KEY = re.compile(r"param\d+$")
_TOKEN = re.compile(r"""//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*"|`(?:\\.|[^`\\])*`"""
                    r"""|===|!==|==|!=|=>|[{}\[\]:(),.;=?]|[A-Za-z_$][\w$]*|\d[\w.]*""", re.S)
_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}
_KIND = {"MESSAGE": "dialogue", "CHOICE": "choice", "TITLE": "plugin"}
_COMPARE = {"===", "!==", "==", "!="}
_BLOCK_OPENERS = {")", "=>", "else", "try", "finally", "do"}       # bunlardan sonra gelen { bir kod bloğudur


@dataclass
class Site:
    start: int
    end: int
    quote: str
    text: str
    kind: str                       # dialogue | choice | plugin
    channel: tuple = ()             # ("type", tür) | ("key", "anahtar.yolu")


@dataclass
class Scan:
    sites: List[Site] = field(default_factory=list)     # metin olabilecek dizgiler (tür ya da anahtar kanalıyla)
    blocked: Set[str] = field(default_factory=set)       # anahtar / dizin / karşılaştırma değerleri
    literals: int = 0                                     # dosyadaki bütün dizge sayısı (yazma denetimi)


def js_unquote(literal: str) -> str:
    """JavaScript dizge değeri ('...' ya da "..."). Bilinmeyen kaçışlarda ters bölü düşer (JS'teki gibi)."""
    body, out, i = literal[1:-1], [], 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            if nxt == "u" and re.fullmatch(r"[0-9a-fA-F]{4}", body[i + 2:i + 6]):
                out.append(chr(int(body[i + 2:i + 6], 16)))
                i += 6
                continue
            if nxt == "x" and re.fullmatch(r"[0-9a-fA-F]{2}", body[i + 2:i + 4]):
                out.append(chr(int(body[i + 2:i + 4], 16)))
                i += 4
                continue
            if nxt != "\n":                       # satır devamı: ikisi de düşer
                out.append(_ESCAPES.get(nxt, nxt))
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def js_quote(text: str, quote: str) -> str:
    body = text.replace("\\", "\\\\").replace(quote, "\\" + quote).replace("\n", "\\n").replace("\r", "\\r")
    return quote + body + quote


def scan(source: str) -> Scan:
    """Dosyadaki dizgeler: metin olabilecekler kanallarıyla, kesinlikle metin olmayanlar (blocked) ayrı."""
    out = Scan()
    stack: List[dict] = []          # {"kind": "obj"|"code"|"array"|"index", "key", "type", "value", "typed": [...]}
    prev = ""                       # bir önceki anlamlı belirteç
    pending: Optional[Tuple[int, int, str, str]] = None      # son dizge (karşılaştırma / anahtar olabilir)

    def obj() -> Optional[dict]:
        for item in reversed(stack):
            if item["kind"] in ("obj", "code"):
                return item
        return None

    def key_path() -> str:
        keys = [f["key"] for f in stack if f["kind"] == "obj" and f["key"]]
        return ".".join(keys[-2:])

    def flush(blocked: bool) -> None:
        nonlocal pending
        if pending is None:
            return
        start, end, quote, text = pending
        pending = None
        if blocked:
            out.blocked.add(text)
            return
        frame = obj()
        inner = stack[-1] if stack else None
        if inner and inner["kind"] in ("index", "ckey"):
            out.blocked.add(text)
        elif frame and frame["kind"] == "obj" and frame.get("key") and _PARAM_KEY.match(frame["key"]):
            frame["typed"].append((start, end, quote, text))
        elif frame and frame["kind"] == "obj" and frame.get("key"):
            out.sites.append(Site(start, end, quote, text, "plugin", ("key", key_path())))

    for m in _TOKEN.finditer(source):
        tok = m.group(0)
        head = tok[0]
        if tok.startswith(("//", "/*")):
            continue
        if head == "`":
            out.literals += 1
            flush(False)
            prev = "tpl"
            continue
        if head in "'\"":
            out.literals += 1
            flush(False)
            pending = (m.start(), m.end(), head, js_unquote(tok))
            if prev in _COMPARE or prev == "case":
                flush(True)                               # == 'x', case 'x':
            prev = "str"
            continue
        if tok in _COMPARE:
            flush(True)                                   # 'x' == y
        elif tok == ":":
            frame = stack[-1] if stack else None
            if pending is not None and frame and frame["kind"] == "obj":
                flush(True)                               # 'anahtar': değer
            elif frame and frame["kind"] == "obj" and re.match(r"[A-Za-z_$]", prev):
                frame["key"], frame["value"] = prev, True
            elif frame and frame["kind"] == "obj" and prev == "]" and frame.get("computed"):
                frame["key"], frame["value"], frame["computed"] = "*", True, False    # [SABİT]: değer
            else:
                flush(False)
        else:
            flush(False)
        if tok == "{":
            stack.append({"kind": "code" if prev in _BLOCK_OPENERS else "obj", "key": None, "type": None,
                          "value": False, "typed": []})
        elif tok == "[":
            top = stack[-1] if stack else None
            if top and top["kind"] == "obj" and prev in ("{", ","):
                kind = "ckey"                                     # hesaplanan anahtar: { [SABİT]: … }
            elif prev != "str" and re.match(r"[\w$)\]]", prev or "") and prev not in ("return", "case", "in", "of"):
                kind = "index"                                    # nesne['ad']
            else:
                kind = "array"
            stack.append({"kind": kind})
        elif tok == "]":
            if stack and stack[-1]["kind"] in ("array", "index", "ckey"):
                if stack.pop()["kind"] == "ckey" and stack and stack[-1]["kind"] == "obj":
                    stack[-1]["computed"] = True
        elif tok == "}":
            while stack and stack[-1]["kind"] in ("array", "index", "ckey"):
                stack.pop()
            frame = stack.pop() if stack else None
            if frame and frame["kind"] == "obj" and frame["type"]:
                kind = _KIND[_TEXT_TYPE.search(frame["type"]).group(0)[1:]]
                for start, end, quote, text in frame["typed"]:
                    out.sites.append(Site(start, end, quote, text, kind, ("type", kind)))
        elif re.match(r"[A-Za-z_$]", head):
            frame = stack[-1] if stack else None
            if frame and frame["kind"] == "obj" and frame["value"] and frame["key"] == "type" and _TEXT_TYPE.search(tok):
                frame["type"] = tok
        if tok == "," and stack and stack[-1]["kind"] == "obj":
            stack[-1]["key"] = None
        if stack and stack[-1]["kind"] == "obj" and tok != ":":
            stack[-1]["value"] = False
        prev = tok
    flush(False)
    out.sites.sort(key=lambda s: s.start)
    return out


def find_sites(source: str) -> List[Site]:
    """Yalnızca türlü nesnelerin (MESSAGE / CHOICE / TITLE) metinleri, metin içeren olanlar."""
    return [s for s in scan(source).sites if s.channel[:1] == ("type",) and re.search(r"[^\W\d_]", s.text)]


def scripts_dir(data_dir: Path) -> Path:
    """MV: www/data → www/js/plugins, MZ: data → js/plugins"""
    return Path(data_dir).parent / "js" / "plugins"


def _read(path: Path) -> Optional[str]:
    try:
        return path.read_bytes().decode("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None


def enabled_plugins(data_dir: Path) -> List[Path]:
    """plugins.js'te etkin olan eklenti dosyaları (oyunun gerçekten yüklediği dosyalar)."""
    folder = scripts_dir(data_dir)
    listing = Path(data_dir).parent / "js" / "plugins.js"
    try:
        text = listing.read_text(encoding="utf-8-sig")
    except OSError:
        return []
    names = re.findall(r'"name"\s*:\s*"([^"]+)"\s*,\s*"status"\s*:\s*true', text)
    return [folder / f"{n}.js" for n in dict.fromkeys(names) if (folder / f"{n}.js").is_file()]


def _game_file_stems(data_dir: Path) -> Set[str]:
    root = Path(data_dir).parent
    stems: Set[str] = set()
    for sub in ("img", "audio", "movies"):
        folder = root / sub
        if folder.is_dir():
            stems |= {p.stem for p in folder.rglob("*") if p.is_file()}
    return stems


@dataclass
class Plan:
    files: Dict[Path, List[Site]] = field(default_factory=dict)     # dosya → çevrilecek yerler
    scans: Dict[Path, Scan] = field(default_factory=dict)
    blocked: Set[str] = field(default_factory=set)                  # kodda anahtar / karşılaştırma + oyun dosya adları


_PLAN_CACHE: Dict[str, Tuple[tuple, "Plan"]] = {}


def _stamp(paths: List[Path]) -> tuple:
    out = []
    for path in paths:
        try:
            st = path.stat()
            out.append((str(path), st.st_size, st.st_mtime_ns))
        except OSError:
            out.append((str(path), -1, -1))
    return tuple(out)


def plan(data_dir: Path, lang: Optional[str] = None) -> Plan:
    """Bütün etkin eklentiler birlikte: anahtar kanallarına ortak karar, sonra dosya dosya çevrilecek yerler.
    Analiz, yedekleme ve yazma aynı planı kullanır; dosyalar değişmedikçe yeniden hesaplanmaz."""
    lang = lang or td.DEFAULT_LANG
    files = enabled_plugins(data_dir)
    stamp = (lang, _stamp(files + [Path(data_dir).parent / "js" / "plugins.js"]))
    held = _PLAN_CACHE.get(str(data_dir))
    if held and held[0] == stamp:
        return held[1]
    result = _plan(data_dir, files, lang)
    _PLAN_CACHE.clear()                    # yalnız son oyun tutulur
    _PLAN_CACHE[str(data_dir)] = (stamp, result)
    return result


def _plan(data_dir: Path, files: List[Path], lang: str) -> Plan:
    from engine_rpgmaker import PROTECTED_RPGM
    result = Plan()
    blocked = _game_file_stems(data_dir)
    for path in files:
        source = _read(path)
        if source is None:
            continue
        result.scans[path] = scan(source)
        blocked |= result.scans[path].blocked
    result.blocked = blocked
    stats = td.decide_channels(((s.channel, s.text) for sc in result.scans.values() for s in sc.sites
                                if s.channel[:1] == ("key",)), lang, PROTECTED_RPGM, blocked)
    accepted = {key for key, st in stats.items() if st.accepted}
    for path, sc in result.scans.items():
        chosen = []
        for site in sc.sites:
            if not re.search(r"[^\W\d_]", site.text) or site.text in blocked:
                continue
            if site.channel[:1] == ("type",):
                chosen.append(site)
            elif ((site.channel in accepted and td.translatable(site.text, lang, PROTECTED_RPGM, blocked))
                  or td.strong_sentence(site.text, lang, PROTECTED_RPGM)):
                kind = "dialogue" if len(site.text) > 40 else "plugin"
                chosen.append(Site(site.start, site.end, site.quote, site.text, kind, site.channel))
        if chosen:
            result.files[path] = chosen
    return result


def script_files(data_dir: Path, lang: Optional[str] = None) -> List[Path]:
    """Metin taşıyan eklenti dosyaları (yedeklenecek ve yazılacak olanlar)."""
    return sorted(plan(data_dir, lang).files)


def extract_script_texts(data_dir: Path, log: LogFn = print, lang: Optional[str] = None) -> list:
    from engine_rpgmaker import ExtractedText
    found = []
    p = plan(data_dir, lang)
    for path, sites in p.files.items():
        for index, site in enumerate(sites):
            found.append(ExtractedText(path, f"{path.name}#{index}", site.text, site.kind))
    if found:
        log(f"Eklenti dosyaları: {len(p.files)} dosyada {len(found)} metin")
    return found


def write_script_translations(data_dir: Path, translations: Dict[str, str], log: LogFn = print,
                              lang: Optional[str] = None) -> int:
    changed = 0
    for path, sites in plan(data_dir, lang).files.items():
        raw = path.read_bytes()
        source = raw.decode("utf-8-sig")
        before = scan(source)
        parts, last, count, written = [], 0, 0, []
        for site in sites:
            new = translations.get(site.text)
            if new and new != site.text:
                parts += [source[last:site.start], js_quote(new, site.quote)]
                last = site.end
                count += 1
                written.append(new)
        if not count:
            continue
        result = "".join(parts) + source[last:]
        # Güvenlik: aynı sayıda dizge okunmalı ve çevrilen her metin yerinde olmalı
        after = scan(result)
        texts_after = {s.text for s in after.sites}
        if after.literals != before.literals or not all(t in texts_after or t in after.blocked for t in written):
            log(f"⚠ {path.name}: çeviri sonrası dosya yapısı tutmadı, bu dosya yazılmadı.")
            continue
        bom = "\ufeff" if raw.startswith(b"\xef\xbb\xbf") else ""
        atomic_write(path, (bom + result).encode("utf-8"), in_place_fallback=True)
        changed += count
    if changed:
        log(f"Eklenti dosyaları: {changed} metin yazıldı")
    return changed


__all__ = ["Site", "Scan", "scan", "find_sites", "plan", "script_files", "extract_script_texts",
           "write_script_translations", "enabled_plugins", "js_quote", "js_unquote", "scripts_dir"]


# ── Olay komutlarındaki betik satırları (355/655 betik, 122 değişkene betik sonucu) ──────────────────────────
def script_param(code: int, params: list) -> Optional[int]:
    """Komutun betik metnini tutan parametre sırası; betik komutu değilse None."""
    if code in (355, 655) and params and isinstance(params[0], str):
        return 0
    if code == 122 and len(params) > 4 and params[3] == 4 and isinstance(params[4], str):
        return 4
    return None


def script_literals(line: str, lang: Optional[str] = None) -> List[Site]:
    """Betik satırındaki, oyuncuya gösterilen metin olabilecek dizge sabitleri: cümle eşiğini geçen ve
    karşılaştırma, anahtar ya da dizin olarak kullanılmayanlar."""
    from engine_rpgmaker import PROTECTED_RPGM
    lang = lang or td.DEFAULT_LANG
    toks = [m for m in _TOKEN.finditer(line) if not m.group(0).startswith(("//", "/*"))]
    out = []
    for i, m in enumerate(toks):
        tok = m.group(0)
        if tok[:1] not in "'\"":
            continue
        prev = toks[i - 1].group(0) if i else ""
        nxt = toks[i + 1].group(0) if i + 1 < len(toks) else ""
        before = toks[i - 2].group(0) if i > 1 else ""
        if (prev in _COMPARE or nxt in _COMPARE or prev == "case" or (nxt == ":" and prev in ("{", ","))
                or (prev == "[" and re.match(r"[\w$)\]]", before))):
            continue
        text = js_unquote(tok)
        if td.sentence_score(text, lang, PROTECTED_RPGM) >= td.TEXT:
            out.append(Site(m.start(), m.end(), tok[0], text, "dialogue", ("script",)))
    return out


def replace_literals(line: str, sites: List[Site], translations: Dict[str, str]) -> Tuple[str, int]:
    parts, last, count = [], 0, 0
    for site in sites:
        new = translations.get(site.text)
        if new and new != site.text:
            parts += [line[last:site.start], js_quote(new, site.quote)]
            last = site.end
            count += 1
    return "".join(parts) + line[last:], count
