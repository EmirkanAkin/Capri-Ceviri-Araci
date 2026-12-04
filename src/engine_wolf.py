"""
Capri — WOLF RPG Editor oyunları
===============================
Haritalardaki (MapData/*.mps) ve ortak olaylardaki (BasicData/CommonEvent.dat) konuşmalar, seçenekler ve metin
resimleri ile veritabanlarındaki (DataBase, CDataBase) eşya/beceri/karakter adları, açıklamalar ve savaş mesajları
çevrilir. Metni başka yoldan geçiren oyunlar için (ör. mesajı ortak olaya argüman olarak veren, dize değişkenine
yazan) diğer komutların dizgeleri kanal kanal değerlendirilir (text_discovery); oyunun çalışırken okuduğu ve
verisinde adı geçen metin dosyaları (ör. Data/Import/*.txt) da çevrilir. Dağıtılan oyunların çoğu verisini şifreli Data.wolf arşivinde tutar: analizde yalnızca metin dosyaları geçici
bir klasöre açılır, çeviride arşiv oyun klasörüne açılıp yedeklenir (wolf_archive). WOLF Pro arşivleri açılamaz.
Dosya biçimi için bkz. wolf_formats.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple, Union

import text_discovery as td
import wolf_archive as wa
import wolf_formats as wf
from fileio import atomic_write

LogFn = Callable[[str], None]
# \cself[1] \c[2] \f[20] \i[3] \s[0] \v[5] \E \- … ve satır başındaki yüz kodu (@1)
PROTECTED_WOLF = re.compile(r"\\[A-Za-z]+\[[^\]\r\n]{0,40}\]|\\[A-Za-z]+\d*|\\[-<>.^|!\\]|^@\d+|<[A-Z]{1,3}>", re.MULTILINE)
WOLF_EXTRA_INSTRUCTION = ("\\cself[1], \\c[2], \\f[20] gibi ters bölüyle başlayan kodları ve satır başındaki @1 gibi "
                          "yüz kodlarını aynen koru. Satır sonlarını (\\n) mümkün olduğunca koru.")


@dataclass
class WolfText:
    file: str
    original: str
    context: str


DATABASES = ("DataBase", "CDataBase")       # SysDatabase (değişken adları, dosya listeleri) çevrilmez


@dataclass
class WolfGameInfo:
    root: Path
    data_dir: Path
    files: List[Tuple[str, str]] = field(default_factory=list)      # (tür, data_dir'e göre yol)
    archived: bool = False
    utf8: Optional[bool] = None
    encrypted_files: List[str] = field(default_factory=list)
    label: str = "WOLF RPG"
    parsed: Dict[str, Tuple[Tuple[int, int], wf.WolfDoc]] = field(default_factory=dict)   # yol → ((boy, mtime), belge)
    archives: List[str] = field(default_factory=list)               # oyun köküne göre .wolf yolları
    archive_label: str = ""                                         # ör. "WOLF 3.50"
    archive_error: str = ""                                         # açılamıyorsa nedeni
    file_stems: Optional[set] = None                                # oyundaki dosya adları (veritabanında korunur)
    lang: str = field(default_factory=lambda: td.DEFAULT_LANG)    # kaynak dil (kanal kararı ve kapsam denetimi)
    extra_sources: Dict[str, int] = field(default_factory=dict)     # bilinen komutlar dışında bulunan metinler
    decided: Optional[tuple] = None                                 # (belgelerin damgası, kabul edilen kanallar)
    text_files: Optional[List[str]] = None                          # data_dir'e göre oyunun okuduğu metin dosyaları
    overlong: Dict[str, int] = field(default_factory=dict)          # son yazmada pencereye sığmayan: kaynak → en çok birim

    @property
    def archive_supported(self) -> bool:
        return bool(self.archives) and not self.archive_error


def _scan(root: Path) -> Optional[WolfGameInfo]:
    data = root / "Data"
    basic, maps = data / "BasicData", data / "MapData"
    if not (basic.is_dir() and ((basic / "CommonEvent.dat").is_file() or (basic / "Game.dat").is_file())):
        return None
    info = WolfGameInfo(root, data)
    if (basic / "CommonEvent.dat").is_file():
        info.files.append(("common", "BasicData/CommonEvent.dat"))
    for stem in DATABASES:
        if (basic / f"{stem}.dat").is_file() and (basic / f"{stem}.project").is_file():
            info.files.append(("db", f"BasicData/{stem}.dat"))
    for path in sorted(maps.glob("*.mps")) if maps.is_dir() else []:
        info.files.append(("map", f"MapData/{path.name}"))
    return info


def detect_wolf(selected: Union[str, Path]) -> Optional[WolfGameInfo]:
    root = Path(selected)
    if not root.is_dir() or not any(root.glob("*.exe")):
        return None
    # Arşiv klasörün yerine geçer: BasicData.wolf varken açık BasicData klasörü motor tarafından okunmaz
    archives = [p for p in wa.find_archives(root) if p.stem.lower() in ("data", "basicdata", "mapdata")]
    info = None if archives else _scan(root)
    if info:
        return info
    if not archives:
        return None
    info = WolfGameInfo(root, root / "Data", [], True)
    info.archives = [p.relative_to(root).as_posix() for p in wa.find_archives(root)]
    state = wa.probe(root)
    info.archive_label = str(state["label"])
    info.archive_error = str(state["reason"])
    info.label = f"WOLF RPG · şifreli arşiv ({info.archive_label})" if info.archive_supported \
        else "WOLF RPG · açılamayan şifreli arşiv"
    return info


def _stems(info: WolfGameInfo) -> set:
    """Oyundaki dosya adları (uzantısız). Veritabanında bir dosya adıyla birebir aynı olan değer, oyun onu dosya yolu
    kurmak için kullanabileceğinden çevrilmez."""
    if info.file_stems is None:
        stems = set()
        if info.data_dir.is_dir():
            stems |= {p.stem for p in info.data_dir.rglob("*") if p.is_file()}
        info.file_stems = stems
    return info.file_stems


def _docs(info: WolfGameInfo, log: LogFn) -> List[Tuple[str, str, bytes, wf.WolfDoc]]:
    """Dosyaları çözümler. Analizde çözümlenen belge, dosya (boy + değişme zamanı) değişmediyse yazmada yeniden
    kullanılır; LZ4 açma ve çözümleme iki kez yapılmaz."""
    docs = []
    for kind, rel in info.files:
        path = info.data_dir / rel
        st = path.stat()
        stamp = (st.st_size, st.st_mtime_ns)
        project = path.with_suffix(".project") if kind == "db" else None
        if project is not None:
            pst = project.stat()
            stamp = stamp + (pst.st_size, pst.st_mtime_ns)
        held = info.parsed.get(rel)
        if held and held[0] == stamp:
            doc, data = held[1], None
        else:
            data = path.read_bytes()
            try:
                doc = wf.parse(kind, data, project.read_bytes() if project is not None else b"")
            except (wf.WolfFormatError, OSError) as exc:
                log(f"WOLF dosyası okunamadı (atlandı): {rel}: {exc}")
                continue
            doc.total = len(doc.slots)
            doc.candidates = list(doc.slots)
            info.parsed[rel] = (stamp, doc)
            info.decided = None
        if doc.encrypted:
            if rel not in info.encrypted_files:
                info.encrypted_files.append(rel)
            continue
        if info.utf8 is None:
            info.utf8 = doc.utf8
        docs.append((kind, rel, data, doc))
    _select(info, docs)
    return docs


CHANNEL_LABELS = {"call": "ortak olaya verilen metin", "cmd": "komut", "db": "veritabanı", "cmp": "karşılaştırma"}


def _select(info: WolfGameInfo, docs) -> None:
    """Belgelerde çevrilecek dizgeler: mesaj/seçenek/metin resmi ve dosya türü olmayan veritabanı alanları her zaman;
    diğer kanallar değerlerine göre (text_discovery.decide_channels). Kanalı reddedilse de açık bir tam cümle tek
    başına çevrilir. Karşılaştırılan değerler ve oyunun dosya adları hiçbir yerde çevrilmez."""
    stamp = tuple(id(doc) for *_x, doc in docs)
    if info.decided and info.decided[0] == stamp:
        return
    blocked = {s.text for *_x, doc in docs for s in doc.candidates if s.channel[:1] == ("cmp",)}
    blocked |= _stems(info)
    stats = td.decide_channels(((s.channel, unit(s.text)) for *_x, doc in docs for s in doc.candidates
                                if s.channel and not s.context and s.channel[0] != "cmp"),
                               info.lang, PROTECTED_WOLF, blocked)
    accepted = {key for key, st in stats.items() if st.accepted}
    for *_x, doc in docs:
        chosen = []
        for slot in doc.candidates:
            text = unit(slot.text)
            if slot.text.strip() in blocked or slot.channel[:1] == ("cmp",):
                continue
            if slot.context:
                chosen.append(slot)
            elif ((slot.channel in accepted and td.translatable(text, info.lang, PROTECTED_WOLF, blocked))
                  or td.strong_sentence(text, info.lang, PROTECTED_WOLF)):
                context = "dialogue" if "\n" in text or len(text) > 40 else "ui"
                chosen.append(replace(slot, context=context))     # aday listesi değişmez (karar yinelenebilir)
        doc.slots = chosen
    info.decided = (stamp, accepted)


def unit(text: str) -> str:
    """Çevrilecek bölüm: iki dilli dizgide ("日本語\r\n[ENG]English") yalnızca kaynak dil bölümü."""
    block = td.source_block(text)
    return text[block[0]:block[1]] if block else text


def _full_translations(docs, translations: Dict[str, str]) -> Dict[str, str]:
    """İki dilli dizgilerin çevirisi: bölümün çevirisi dizginin içine yerleştirilir, diğer dil aynen kalır."""
    out = dict(translations)
    for *_x, doc in docs:
        for slot in doc.slots:
            block = td.source_block(slot.text)
            if block:
                new = translations.get(slot.text[block[0]:block[1]])
                if new:
                    out[slot.text] = slot.text[:block[0]] + new + slot.text[block[1]:]
    return out


# ── Oyunun okuduğu metin dosyaları (ör. Data/Import/UserText101.txt) ─────────
_TEXT_EXT = (".txt", ".csv")
_SKIP_DIRS = {"autobackup1", "autobackup2", "autobackup3", "_capri_backups", "save"}
_CODE_IN_PATH = re.compile(r"\\[A-Za-z]+\[[^\]]*\]")


def _group(slot) -> tuple:
    """Satır genişliği grubu: mesaj / seçenek / resim yazısı ya da kanal (ör. veritabanı alanı)."""
    return slot.channel if slot.channel else (slot.context,)


def _fit_lines(docs, translations: Dict[str, str], log: LogFn, memory: Optional[Dict[str, str]] = None,
               overlong: Optional[Dict[str, int]] = None) -> Tuple[Dict[str, str], Dict[int, list]]:
    """WOLF satırları kendiliğinden kaydırmaz: çeviri, aynı yerdeki kaynak metinlerin satır genişliğine göre
    kelime sınırından kaydırılır (text_fit.wrap_text). Tek satırlık yerlere (ad, menü) satır sonu eklenmez.
    memory (çeviri belleği): yedeği olmayan, daha önce çevrilip yazılmış oyunda yerindeki çeviri tanınır; ölçü özgün
    metinden alınır ve yerindeki çeviri de kaydırılır. Kaynak dilde olmadığı için çeviri seçiminden düşen bu yerler
    (ör. dizge değişkenine yazılan diyaloglar) ikinci değerde belge başına yazılacak yer listesiyle döner.
    overlong: kaydırılsa da pencerenin satır sayısını aşan metinler buraya yazılır (kaynak → sığacak en çok birim)."""
    import text_fit
    overlong = {} if overlong is None else overlong
    reverse: Dict[bool, Dict[str, str]] = {}

    def spaced(text: str) -> str:          # önceden kaydırılmış çeviri bellektekinden yalnızca boşlukta ayrılır
        return " ".join(text.split())

    def original(slot, utf8: bool) -> Optional[str]:
        if not memory or slot.text in translations:
            return None
        if utf8 not in reverse:
            seen: Dict[str, set] = {}
            for src, tgt in memory.items():
                if isinstance(tgt, str) and tgt and tgt != src:
                    seen.setdefault(spaced(wf.stored(tgt, utf8)), set()).add(src)
            reverse[utf8] = {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}
        return reverse[utf8].get(spaced(slot.text))

    pairs, placed = [], {}
    for *_x, doc in docs:
        slots = list(doc.slots)
        if memory:
            taken = {s.offset for s in slots}
            extra = [s for s in doc.candidates if s.offset not in taken and s.channel[:1] != ("cmp",)
                     and original(s, doc.utf8)]
            if extra:
                slots = sorted(slots + extra, key=lambda s: s.offset)
                placed[id(doc)] = slots
        pairs += [(slot, original(slot, doc.utf8)) for slot in slots]
    budgets = text_fit.wrap_budgets(((_group(s), src or s.text) for s, src in pairs), text_fit.wolf_width)
    out = dict(translations)
    wrapped = 0
    overlong.clear()
    for slot, src in pairs:
        budget = budgets.get(_group(slot))
        target = translations.get(slot.text) or (slot.text if src else None)
        if not budget or not target or (target == slot.text and not src):
            continue
        source = src or slot.text
        rows = max(budget[1], source.count("\n") + 1)     # özgünü daha çok satırlıysa o kadar sığar
        new = text_fit.wrap_text(target, budget[0], text_fit.wolf_width, rows, budget[2])
        if new.count("\n") + 1 > rows:
            # Kaydırmayla da sığmıyor: kısaltılmak üzere editöre (kaynak → sığacak en çok birim)
            key = src or unit(slot.text)
            limit = max(int(budget[0] * rows * 0.9), text_fit.wolf_width(source))
            overlong[key] = min(limit, overlong.get(key, limit))
        prev = out.get(slot.text)
        # Aynı metin birden çok yerde: en dar yerin kaydırması (daha çok satır sonu) seçilir
        if new != target and (prev in (None, target) or new.count("\n") > prev.count("\n")):
            out[slot.text] = new
            wrapped += 1
    if wrapped:
        log(f"WOLF RPG: pencereden taşacak {wrapped} metin satır sınırına göre kaydırıldı")
    if overlong:
        log(f"WOLF RPG: {len(overlong)} metin kaydırılsa da pencereye sığmıyor; editörde kısaltılmak üzere işaretlendi")
    return out, placed


def _references(docs) -> List[Tuple[Tuple[str, ...], str, bool]]:
    """Oyun verisinde geçen dosya yolları: (klasörler, ad, adın sonu değişken mi).
    "Data/Import/UserText\\cself[5].txt" → (("import",), "usertext", True)."""
    refs = set()
    for *_x, doc in docs:
        for slot in doc.candidates:
            text = slot.text.strip()
            if "\n" in text or not re.search(r"\.(txt|csv)\b|/", text, re.I):
                continue
            path = _CODE_IN_PATH.sub("*", text).replace("\\", "/")
            parts = [p for p in path.split("/") if p]
            if not parts:
                continue
            name = re.sub(r"\.(txt|csv)$", "", parts[-1], flags=re.I).lower()
            dirs = tuple(d for d in (re.sub(r"^<<[^>]*>>", "", p).lower() for p in parts[:-1]) if d and d != "data")
            wildcard = "*" in name
            name = name.split("*")[0]
            if len(name) >= 3:
                refs.add((dirs, name, wildcard))
    return sorted(refs)


def text_files(info: WolfGameInfo, docs=None) -> List[str]:
    """Oyunun verisinde yolu geçen (klasörü ve adı ya da adının başı tutan) ve içinde kaynak dilde metin olan
    .txt / .csv dosyaları. Geliştirici dökümleri gibi oyunun okumadığı dosyalar alınmaz."""
    if info.text_files is not None:
        return info.text_files
    docs = docs if docs is not None else _docs(info, lambda m: None)
    refs = _references(docs)
    found = []
    for path in sorted(info.data_dir.rglob("*")) if info.data_dir.is_dir() else []:
        if path.suffix.lower() not in _TEXT_EXT or not path.is_file():
            continue
        rel = path.relative_to(info.data_dir)
        dirs = tuple(p.lower() for p in rel.parts[:-1])
        if any(part in _SKIP_DIRS for part in dirs):
            continue
        stem = path.stem.lower()
        if not any((not ref_dirs or ref_dirs == dirs) and (stem == name or (wild and stem.startswith(name)))
                   for ref_dirs, name, wild in refs):
            continue
        text, _enc = td.read_text_file(path.read_bytes())
        lines = td.quoted_lines(text)
        if sum(1 for line in lines if td.sentence_score(line.text, info.lang, PROTECTED_WOLF) >= td.TEXT) >= 3:
            found.append(rel.as_posix())
    info.text_files = found
    return found


def _file_lines(info: WolfGameInfo, rel: str):
    raw = (info.data_dir / rel).read_bytes()
    text, enc = td.read_text_file(raw)
    lines = [line for line in td.quoted_lines(text) if td.translatable(line.text, info.lang, PROTECTED_WOLF)]
    return text, enc, lines


def _encode_text(text: str, enc: str) -> Tuple[bytes, bool]:
    if enc in ("utf-8", "utf-8-sig"):
        return (b"\xef\xbb\xbf" if enc == "utf-8-sig" else b"") + text.encode("utf-8"), False
    data, lost = wf.encode(text, False, b"") if enc == "cp932" else (text.encode(enc, errors="replace"), False)
    return data, lost


def coverage(info: WolfGameInfo, log: LogFn = print):
    """Oyunda kaynak dilde kalan cümleler (yer yer). Çeviri yazıldıktan sonra çağrılır."""
    docs = _docs(info, log)
    found = []
    for _kind, rel, _data, doc in docs:
        for slot in doc.candidates:
            if slot.channel[:1] != ("cmp",):
                label = CHANNEL_LABELS.get(slot.channel[0], "") if slot.channel else ""
                found.append((f"{rel}" + (f" · {label}" if label else ""), unit(slot.text)))
    for rel in text_files(info, docs):
        text, _enc = td.read_text_file((info.data_dir / rel).read_bytes())
        found += [(rel, line.text) for line in td.quoted_lines(text)]
    return td.coverage(found, info.lang, PROTECTED_WOLF)


def extract_texts(info: WolfGameInfo, log: LogFn = print) -> List[WolfText]:
    if info.archived:
        return preview_texts(info, log) if info.archive_supported else []
    out = []
    docs = _docs(info, log)
    for _kind, rel, _data, doc in docs:
        out += [WolfText(rel, unit(s.text), s.context) for s in doc.slots
                if re.search(r"[^\W\d_]", PROTECTED_WOLF.sub("", unit(s.text)))]
    files = text_files(info, docs)
    for rel in files:
        out += [WolfText(rel, line.text, "dialogue") for line in _file_lines(info, rel)[2]]
    found_by = defaultdict(int)
    for *_x, doc in docs:
        for slot in doc.slots:
            if slot.channel and slot.channel[0] != "db":
                found_by[CHANNEL_LABELS[slot.channel[0]]] += 1
    info.extra_sources = dict(found_by)
    if files:
        info.extra_sources["metin dosyası"] = sum(1 for t in out if t.file in files)
    if found_by or files:
        log("WOLF RPG: ek kaynaklar — " + ", ".join(f"{n} dize ({label})" for label, n in found_by.items())
            + (f"{', ' if found_by else ''}{len(files)} metin dosyası" if files else ""))
    version = "3.x (UTF-8)" if info.utf8 else "2.x (Shift-JIS)" if info.utf8 is False else ""
    info.label = "WOLF RPG " + version if version else "WOLF RPG"
    return out


def preview_texts(info: WolfGameInfo, log: LogFn = print, workdir: Optional[Path] = None) -> List[WolfText]:
    """Arşivli oyun: metin dosyaları geçici bir klasöre açılıp okunur; oyuna dokunulmaz."""
    import shutil
    import tempfile
    tmp = Path(workdir or tempfile.mkdtemp(prefix="capri_wolf_"))
    try:
        wa.extract_data(info.root, tmp)
        (tmp / "Game.exe").write_bytes(b"")
        preview = _scan(tmp)
        if preview is None:
            return []
        preview.file_stems = set()
        for path in wa.find_archives(info.root):
            arc = wa.open_archive(path)
            preview.file_stems |= {Path(e.path).stem for e in arc.entries}
        texts = extract_texts(preview, log)
        info.utf8 = preview.utf8
        info.encrypted_files = preview.encrypted_files
        info.files = preview.files
        return texts
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def unpack_archives(info: WolfGameInfo, log: LogFn = print, progress=None) -> WolfGameInfo:
    """Arşivleri oyun klasörüne açar (arşivler yedeğe taşınır) ve açık klasörlü oyun bilgisini döndürür."""
    wa.unpack(info.root, log=log, progress=progress)
    fresh = _scan(info.root)
    if fresh is None:
        raise wf.WolfFormatError("Arşiv açıldı ama Data/BasicData bulunamadı.")
    return fresh


def files_to_backup(info: WolfGameInfo) -> List[Path]:
    out = []
    for kind, rel in info.files:
        out.append(info.data_dir / rel)
        if kind == "db":
            out.append((info.data_dir / rel).with_suffix(".project"))
    out += [info.data_dir / rel for rel in text_files(info)]
    return out


def write_translations(info: WolfGameInfo, translations: Dict[str, str], log: LogFn = print,
                       memory: Optional[Dict[str, str]] = None) -> Tuple[int, int]:
    """(yazılan dize, harfi kayıplı dize). Dosyalar özgün hâllerinden üretilir (yedek geri yüklendikten sonra).
    memory: bütün çeviri belleği (yedeksiz, önceden çevrilmiş oyunda satır kaydırma için; bkz. _fit_lines)."""
    written = lossy = 0
    docs = _docs(info, log)
    full, placed = _fit_lines(docs, _full_translations(docs, translations), log, memory, info.overlong)
    for _kind, rel, _data, doc in docs:
        new, changed, lost = wf.rebuild(doc, full, placed.get(id(doc)))
        if not new:
            continue
        atomic_write(info.data_dir / rel, new)
        written += changed
        lossy += lost
    for rel in text_files(info, docs):
        text, enc, lines = _file_lines(info, rel)
        new_text, changed = td.rewrite_lines(text, lines, translations)
        if changed:
            data, lost = _encode_text(new_text, enc)
            atomic_write(info.data_dir / rel, data)
            written += changed
            lossy += changed if lost else 0
    if written:
        log(f"WOLF RPG: {written} dize yazıldı" + (f" ({lossy} dizede Shift-JIS'e sığmayan harf sadeleştirildi)" if lossy else ""))
    return written, lossy


def files_stamp_paths(root: Path) -> List[Path]:
    root = Path(root)
    data = root / "Data"
    return (list((data / "MapData").glob("*.mps")) + list((data / "BasicData").glob("*.dat"))
            + list((data / "BasicData").glob("*.project")) + list(root.glob("*.wolf")) + list(data.glob("*.wolf")))


__all__ = ["WolfGameInfo", "WolfText", "detect_wolf", "extract_texts", "preview_texts", "unpack_archives",
           "write_translations", "files_to_backup", "PROTECTED_WOLF", "WOLF_EXTRA_INSTRUCTION"]
