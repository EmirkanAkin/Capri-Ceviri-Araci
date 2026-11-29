"""Capri — Editör araçları: bul ve değiştir, tutarlılık denetimi, çeviri belleği (TMX 1.4) alışverişi.

Hepsi {kaynak: çeviri} sözlüğü (bir motorun önbelleği) üzerinde çalışır ve değişiklikleri sözlük olarak döndürür;
kaydetme (etiket denetimi, inceleme listesi) Editör'ün kendi kaydetme yolundan geçer.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Dict, Iterable, List, Optional, Tuple
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

# Oyun etiketleri ve değişkenleri: bul-değiştir bunların içine dokunmaz ({name}, [mc], <color=...>, \C[3], %s, \n)
TAG_RE = re.compile(r"\{[^{}]*\}|\[[^\[\]]*\]|<[^<>]*>|\\[A-Za-z]+\[[^\]]*\]|\\[A-Za-z]|%[-+0-9.]*[sdif]")
TRAIL = " \t.!?…:;,。！？"
MAX_TMX = 64 * 1024 * 1024


# ── Bul ve değiştir ──────────────────────────────────────────────────────────
def _pattern(find: str, case: bool, whole: bool) -> re.Pattern:
    body = re.escape(find)
    if whole:
        body = rf"(?<![^\W_]){body}(?![^\W_])"
    return re.compile(body, 0 if case else re.IGNORECASE)


def replace_outside_tags(text: str, pattern: re.Pattern, repl: str) -> str:
    """Yalnızca etiketlerin dışında kalan parçalarda değiştirir."""
    out, last = [], 0
    for tag in TAG_RE.finditer(text):
        out.append(pattern.sub(lambda _m: repl, text[last:tag.start()]))
        out.append(tag.group(0))
        last = tag.end()
    out.append(pattern.sub(lambda _m: repl, text[last:]))
    return "".join(out)


def find_replace(cache: Dict[str, str], find: str, repl: str, *, case: bool = False,
                 whole: bool = False) -> Dict[str, str]:
    """{kaynak: yeni çeviri} — yalnızca gerçekten değişen satırlar."""
    if not find:
        return {}
    pattern = _pattern(find, case, whole)
    changes = {}
    for src, tr in cache.items():
        if not isinstance(tr, str) or not pattern.search(tr):
            continue
        new = replace_outside_tags(tr, pattern, repl)
        if new != tr and new.strip():
            changes[src] = new
    return changes


# ── Tutarlılık ───────────────────────────────────────────────────────────────
def _norm(text: str) -> str:
    """Büyük/küçük harf, baştaki/sondaki boşluk, tırnak ve sondaki noktalama farkı yok sayılır."""
    t = unicodedata.normalize("NFC", text).strip().strip("\"'“”‘’«»").rstrip(TRAIL).strip()
    return t.casefold()


def _trail(text: str) -> str:
    stripped = text.rstrip(TRAIL)
    return text[len(stripped):]


def _upper_first(text: str) -> str:
    if not text:
        return text
    first = {"i": "İ", "ı": "I"}.get(text[0], text[0].upper())
    return first + text[1:]


def _lower_first(text: str) -> str:
    if not text:
        return text
    first = {"I": "ı", "İ": "i"}.get(text[0], text[0].lower())
    return first + text[1:]


def adapt(translation: str, source: str) -> str:
    """Seçilen çeviriyi bir kaynağın biçimine uydurur: sondaki noktalama ve ilk harfin büyüklüğü kaynaktaki gibi."""
    core = translation.rstrip(TRAIL)
    src_core = source.strip()
    if src_core[:1].isalpha():
        core = _upper_first(core) if src_core[0].isupper() else _lower_first(core) if src_core[0].islower() else core
    return core + _trail(source.strip())


def inconsistent_groups(cache: Dict[str, str], limit: int = 500) -> List[Dict[str, object]]:
    """Aynı sayılan kaynakların (harf / noktalama farkı) farklı çevrildiği gruplar. Her grup: anahtar, satırlar
    ({src, tr}), önerilen çeviri (en sık kullanılan)."""
    groups: Dict[str, List[Tuple[str, str]]] = {}
    for src, tr in cache.items():
        if isinstance(tr, str) and tr.strip() and tr != src and re.search(r"[^\W\d_]", src):
            key = _norm(src)
            if key:
                groups.setdefault(key, []).append((src, tr))
    out = []
    for key, items in groups.items():
        if len(items) < 2:
            continue
        counts = Counter(_norm(tr) for _src, tr in items)
        if len(counts) < 2:
            continue
        best_norm = counts.most_common(1)[0][0]
        best = next(tr for _src, tr in items if _norm(tr) == best_norm)
        out.append({"key": key, "items": [{"src": s, "tr": t} for s, t in items], "best": best.rstrip(TRAIL)})
        if len(out) >= limit:
            break
    out.sort(key=lambda g: -len(g["items"]))
    return out


def unify(cache: Dict[str, str], sources: Iterable[str], chosen: str) -> Dict[str, str]:
    """Gruptaki kaynakların hepsine seçilen çeviriyi (her birinin biçimine uydurarak) verir; değişenler döner."""
    changes = {}
    for src in sources:
        if src in cache:
            new = adapt(chosen, src)
            if new != cache[src]:
                changes[src] = new
    return changes


# ── TMX 1.4 ──────────────────────────────────────────────────────────────────
def tmx_dump(pairs: Dict[str, str], src_lang: str, tgt_lang: str, version: str = "") -> str:
    """Çeviri belleğini TMX 1.4 olarak yazar (çevrilmemiş satırlar alınmaz)."""
    head = (f'<?xml version="1.0" encoding="UTF-8"?>\n<tmx version="1.4">\n'
            f'<header creationtool="Capri" creationtoolversion="{escape(version)}" segtype="sentence" o-tmf="Capri" '
            f'adminlang="en" srclang="{escape(src_lang)}" datatype="plaintext"/>\n<body>\n')
    attr = {'"': "&quot;"}
    rows = []
    for src, tr in pairs.items():
        if not isinstance(tr, str) or not tr.strip() or tr == src:
            continue
        rows.append(f'<tu><tuv xml:lang="{escape(src_lang, attr)}"><seg>{escape(src)}</seg></tuv>'
                    f'<tuv xml:lang="{escape(tgt_lang, attr)}"><seg>{escape(tr)}</seg></tuv></tu>\n')
    return head + "".join(rows) + "</body>\n</tmx>\n"


def _lang_match(value: Optional[str], lang: str) -> bool:
    if not value:
        return False
    a, b = value.lower().replace("_", "-"), lang.lower().replace("_", "-")
    return a == b or a.split("-")[0] == b.split("-")[0]


def tmx_load(text: str, src_lang: str, tgt_lang: str) -> Dict[str, str]:
    """TMX'ten {kaynak: çeviri}. DOCTYPE / varlık tanımı içeren dosyalar reddedilir (XML bombası)."""
    if len(text) > MAX_TMX:
        raise ValueError("TMX dosyası çok büyük.")
    if "<!DOCTYPE" in text[:4096].upper() or "<!ENTITY" in text.upper():
        raise ValueError("TMX dosyası desteklenmeyen bir tanım (DOCTYPE) içeriyor.")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise ValueError(f"TMX okunamadı: {error}") from error
    if root.tag != "tmx":
        raise ValueError("Bu bir TMX dosyası değil.")
    xml_lang = "{http://www.w3.org/XML/1998/namespace}lang"
    out: Dict[str, str] = {}
    for tu in root.iter("tu"):
        segs = {}
        for tuv in tu.findall("tuv"):
            lang = tuv.get(xml_lang) or tuv.get("lang")
            seg = tuv.find("seg")
            if lang and seg is not None:
                segs[lang] = "".join(seg.itertext())
        src = next((v for k, v in segs.items() if _lang_match(k, src_lang)), None)
        tr = next((v for k, v in segs.items() if _lang_match(k, tgt_lang)), None)
        if src and tr and src.strip() and tr.strip():
            out[src] = tr
    return out
