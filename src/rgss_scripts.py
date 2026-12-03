"""
Capri — RPG Maker XP / VX / VX Ace Ruby betiklerindeki metinler
==============================================================
İki yerde Ruby kodu bulunur:

1. **Olay betik komutları** (355 betik, 655 devamı; VX Ace'te 122 "değişkene betik sonucu"): satırdaki dizge
   sabitlerinden cümle eşiğini geçenler çevrilir (MV/MZ'deki script_literals ile aynı kural).
2. **Scripts dosyası** (Scripts.rxdata / .rvdata / .rvdata2): zlib ile sıkıştırılmış betik bölümleri. Her bölüm bir
   kanaldır: bölümdeki dizgelerin çoğu okunacak metinse (Vocab, görev metinleri…) etiketler de çevrilir; diğer
   bölümlerde yalnızca tek başına açık cümleler alınır.

Karşılaştırılan (==, !=, when), anahtar (=>) ya da dizin (a["x"]) olarak kullanılan dizgelere dokunulmaz. `#{…}`
araya eklemeleri korunur: çeviri aynı araya eklemeleri taşımıyorsa yazılmaz. Dizge yeniden tırnaklanırken birebir
geri okunamıyorsa (alışılmadık kaçış) o dizge atlanır.
"""
from __future__ import annotations

import re
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Tuple

import text_discovery as td

LogFn = Callable[[str], None]

_TOKEN = re.compile(r"""#[^\n]*|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|===|==|!=|=>|<<|[{}\[\]:(),.;=?]"""
                    r"""|[A-Za-z_$@][\w]*[?!]?|\d[\w.]*""", re.S)
_INTERP = re.compile(r"#\{[^}\n]*\}")
# RPG Maker mesaj kodları, %s / %d biçimleri, #{…} araya eklemeleri
PROTECTED_RUBY = re.compile(r"\\[A-Za-z]+\[[^\]\r\n]*\]|\\[A-Za-z{}|.!<>^$]|%[-+ 0#]*\d*(?:\.\d+)?[sdifx]|%\d+"
                            r"|#\{[^}\n]*\}")
_COMPARE = {"===", "==", "!=", "=>", "when", "case"}
_D_ESC = {"n": "\n", "t": "\t", "r": "\r", "s": " ", "e": "\x1b", "0": "\0", "\\": "\\", '"': '"', "#": "#"}


@dataclass
class Literal:
    start: int
    end: int
    quote: str
    text: str


def ruby_unquote(tok: str) -> Optional[str]:
    """Dizge sabitinin değeri; bilinmeyen kaçış varsa None (birebir geri yazılamaz)."""
    q, body = tok[0], tok[1:-1]
    out, i = [], 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            if q == "'":
                out.append(nxt if nxt in "'\\" else "\\" + nxt)
            elif nxt in _D_ESC:
                out.append(_D_ESC[nxt])
            else:
                return None
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def ruby_quote(text: str, quote: str) -> str:
    if quote == "'":
        return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"
    body = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
    return '"' + body + '"'


def literals(source: str) -> List[Literal]:
    """Metin olabilecek dizge sabitleri: karşılaştırma, anahtar ya da dizin olarak kullanılmayanlar."""
    toks = [m for m in _TOKEN.finditer(source) if not m.group(0).startswith("#")]
    out = []
    for i, m in enumerate(toks):
        tok = m.group(0)
        if tok[:1] not in "'\"" or len(tok) < 2:
            continue
        prev = toks[i - 1].group(0) if i else ""
        nxt = toks[i + 1].group(0) if i + 1 < len(toks) else ""
        before = toks[i - 2].group(0) if i > 1 else ""
        if prev in _COMPARE or nxt in _COMPARE or nxt == ":" or (prev == "[" and re.match(r"[\w)\]]", before)):
            continue
        text = ruby_unquote(tok)
        if text is None or not text.strip() or ruby_quote(text, tok[0]) != tok:
            continue
        out.append(Literal(m.start(), m.end(), tok[0], text))
    return out


def replace(source: str, lits: List[Literal], translations: Dict[str, str]) -> Tuple[str, int]:
    parts, last, count = [], 0, 0
    for lit in lits:
        new = translations.get(lit.text)
        if not new or new == lit.text or sorted(_INTERP.findall(new)) != sorted(_INTERP.findall(lit.text)):
            continue
        parts += [source[last:lit.start], ruby_quote(new, lit.quote)]
        last = lit.end
        count += 1
    return "".join(parts) + source[last:], count


def line_texts(line: str, lang: Optional[str] = None) -> List[Literal]:
    """Olay betik satırındaki çevrilecek dizgeler (cümle eşiği)."""
    lang = lang or td.DEFAULT_LANG
    return [lit for lit in literals(line) if td.sentence_score(lit.text, lang, PROTECTED_RUBY) >= td.TEXT]


# ── Scripts dosyası ─────────────────────────────────────────────────────────────────────────────────────────
def scripts_path(data_dir: Path, ext: str) -> Path:
    return Path(data_dir) / f"Scripts{ext}"


def sections(obj) -> Iterator[Tuple[int, str, object, str]]:
    """(sıra, başlık, sıkıştırılmış RString, kaynak) — okunamayan bölümler atlanır."""
    from rgss_marshal import RArray, RString
    if not isinstance(obj, RArray):
        return
    for i, sec in enumerate(obj.items):
        if not (isinstance(sec, RArray) and len(sec.items) >= 3 and isinstance(sec.items[2], RString)):
            continue
        title = sec.items[1].text if isinstance(sec.items[1], RString) else str(i)
        try:
            source = zlib.decompress(sec.items[2].data).decode("utf-8")
        except (zlib.error, UnicodeDecodeError):
            continue
        yield i, title, sec.items[2], source


def select(found: List[Tuple[int, str, str, List[Literal]]], lang: Optional[str] = None) -> Dict[int, List[Literal]]:
    """Bölüm kanallarına karar verir; bölüm sırası → çevrilecek dizgeler."""
    lang = lang or td.DEFAULT_LANG
    stats = td.decide_channels(((i, lit.text) for i, _t, _s, lits in found for lit in lits), lang, PROTECTED_RUBY)
    out: Dict[int, List[Literal]] = {}
    for i, _title, _source, lits in found:
        accepted = i in stats and stats[i].accepted
        keep = [lit for lit in lits
                if (accepted and td.translatable(lit.text, lang, PROTECTED_RUBY))
                or td.strong_sentence(lit.text, lang, PROTECTED_RUBY)]
        if keep:
            out[i] = keep
    return out


def read_scripts(path: Path, lang: Optional[str] = None):
    """(Marshal nesnesi, bölüm sırası → (başlık, sıkıştırılmış düğüm, kaynak, dizgeler)) ya da (None, {})."""
    import rgss_marshal
    if not path.is_file():
        return None, {}
    obj = rgss_marshal.loads(path.read_bytes())
    secs = list(sections(obj))
    found = [(i, title, source, literals(source)) for i, title, _node, source in secs]
    nodes = {i: node for i, _t, node, _s in secs}
    chosen = select(found, lang)
    return obj, {i: (title, nodes[i], source, chosen[i]) for i, title, source, _l in found if i in chosen}


def write_scripts(path: Path, translations: Dict[str, str], log: LogFn = print) -> int:
    import rgss_marshal
    from fileio import atomic_write
    obj, picked = read_scripts(path)
    total = 0
    for _i, (title, node, source, lits) in picked.items():
        new, count = replace(source, lits, translations)
        if count:
            node.data = zlib.compress(new.encode("utf-8"))
            total += count
    if total:
        atomic_write(path, rgss_marshal.dumps(obj))
        log(f"Güncellendi: {path.name} ({total} betik metni)")
    return total


__all__ = ["Literal", "literals", "line_texts", "replace", "ruby_quote", "ruby_unquote", "read_scripts",
           "write_scripts", "scripts_path", "PROTECTED_RUBY"]
