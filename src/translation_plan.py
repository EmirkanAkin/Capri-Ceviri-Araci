"""Capri — Çeviri planı: bir çeviri çalışması boyunca bütün çeviri yollarının (genel yol, Ren'Py, Unity, Unreal)
modele göndermeden hemen önce uyguladığı ortak kurallar.

- Deneme: yalnızca ilk N yeni satır modele gider; kalanlar önbelleğe girmez, sonraki tam çeviride çevrilir.
- Dosya seçimi: seçilmeyen dosyalardaki satırlar (exclude) bu çalışmada modele gitmez; sonraki çeviride çevrilir.
- Karma motor: kısa arayüz satırları (menü, düğme, eşya adı) hazır yerel modelle çevrilir; diyaloglar seçili motorla.
- Bağlam: her paketin ilk satırından önce oyunda geçen iki satır, çevrilmeyecek bağlam olarak isteme eklenir.

Uygulama çalışma başlarken begin(), bitince end() çağırır. Aynı anda tek çeviri çalıştığı için plan modül düzeyinde
tutulur (Gemini'nin paralel iş parçacıkları da aynı planı görür).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional

LogFn = Callable[[str], None]
SHORT_MAX_CHARS = 28
SHORT_MAX_WORDS = 3
CONTEXT_LINES = 2
_TAGGED = re.compile(r"[{}\[\]<>\\%]")
_SENTENCE = re.compile(r"[.!?…]\s*\S")


@dataclass
class Plan:
    limit: Optional[int] = None                                   # deneme: kalan yeni satır hakkı
    short_translate: Optional[Callable[[List[str]], Dict[str, str]]] = None
    context: Dict[str, List[str]] = field(default_factory=dict)
    skipped: int = 0                                              # deneme sınırı ya da dosya seçimi yüzünden bekleyen satır
    sent: int = 0                                                 # modele gönderilen satır
    outputs: set = field(default_factory=set)                     # oyunda duran eski çeviriler (one_line): kaynak sayılmaz
    exclude: set = field(default_factory=set)                     # seçilmeyen dosyalardaki satırlar: bu çalışmada çevrilmez
    short_done: int = 0                                           # karma motorla çevrilen kısa satır


_plan = Plan()


def begin(limit: Optional[int] = None, short_translate: Optional[Callable[[List[str]], Dict[str, str]]] = None,
          exclude: Optional[set] = None, outputs: Optional[Iterable[str]] = None) -> Plan:
    global _plan
    _plan = Plan(limit=limit, short_translate=short_translate, exclude=set(exclude or ()),
                 outputs={one_line(t) for t in outputs or ()})
    return _plan


def one_line(text: str) -> str:
    """Satır kaydırması ve boşluk farkı yok sayılmış metin (oyuna yazılırken satırlar yeniden bölünebilir)."""
    return " ".join(text.split())


def end() -> Plan:
    global _plan
    done, _plan = _plan, Plan()
    return done


def current() -> Plan:
    return _plan


def is_short(text: str) -> bool:
    """Menü / düğme gibi kısa, etiketsiz, tek parça satır (cümle değil)."""
    t = text.strip()
    return 0 < len(t) <= SHORT_MAX_CHARS and len(t.split()) <= SHORT_MAX_WORDS \
        and not _TAGGED.search(t) and not _SENTENCE.search(t)


def context_map(order: List[str], k: int = CONTEXT_LINES) -> Dict[str, List[str]]:
    """{satır: oyunda kendisinden hemen önce gelen k satır} (ilk geçtiği yere göre)."""
    out: Dict[str, List[str]] = {}
    for i, src in enumerate(order):
        if src not in out:
            out[src] = order[max(0, i - k):i]
    return out


def prepare(missing: List[str], order: Optional[List[str]], cache: dict, cache_path: Optional[Path] = None,
            log: LogFn = print) -> List[str]:
    """Modele gidecek satırları döndürür: karma motor kısa satırları önbelleğe ekler, deneme sınırı kalanı keser.
    order: satırların oyundaki sırası (bağlam için)."""
    plan = _plan
    plan.context = context_map(order) if order else {}
    if plan.outputs and missing:
        fresh = [s for s in missing if one_line(s) not in plan.outputs]
        if len(fresh) < len(missing):
            log(f"{len(missing) - len(fresh)} satır önceki çalışmada zaten çevrilmiş; yeniden gönderilmedi.")
            missing = fresh
    if plan.exclude and missing:
        kept = [s for s in missing if s not in plan.exclude]
        if len(kept) < len(missing):
            plan.skipped += len(missing) - len(kept)
            log(f"Dosya seçimi: seçilmeyen dosyalardaki {len(missing) - len(kept)} satır sonraki çeviriye kaldı.")
            missing = kept
    if plan.short_translate and missing:
        short = [s for s in missing if is_short(s)]
        got: Dict[str, str] = {}
        if short:
            try:
                got = {s: t for s, t in (plan.short_translate(short) or {}).items() if isinstance(t, str) and t.strip()}
            except Exception as error:   # noqa: BLE001 — yerel model çalışmazsa satırlar ana motora gider
                log(f"Karma motor: yerel model çalışmadı ({error}); kısa satırlar ana motorla çevrilecek.")
        if got:
            cache.update(got)
            plan.short_done += len(got)
            missing = [s for s in missing if s not in got]
            log(f"Karma motor: {len(got)} kısa satır yerel modelle çevrildi.")
            if cache_path:
                from fileio import atomic_write_text
                atomic_write_text(Path(cache_path), json.dumps(dict(cache), ensure_ascii=False))
    if plan.limit is not None:
        if len(missing) > plan.limit:
            plan.skipped += len(missing) - plan.limit
            log(f"Deneme çevirisi: {plan.limit} satır çevrilecek, {len(missing) - plan.limit} satır sonraki çeviriye kaldı.")
            missing = missing[:plan.limit]
        plan.limit -= len(missing)
    plan.sent += len(missing)
    return missing


def context_note(items: List[str], target_lang: str = "tr") -> str:
    """Paketin ilk satırından önceki satırlar (çevrilmeyecek bağlam)."""
    prev = _plan.context.get(items[0]) if items else None
    if not prev:
        return ""
    listed = json.dumps(prev, ensure_ascii=False)
    if target_lang == "tr":
        return f"\n\nBu listeden hemen önce oyunda geçen satırlar (yalnızca bağlam; çevirme, yanıta ekleme): {listed}"
    return f"\n\nLines that come right before this list in the game (context only; do not translate or include them): {listed}"
