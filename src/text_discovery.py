"""
Capri — çevrilecek metni bulma
==============================
Motor ayrıştırıcıları yalnızca "bilinen" yerleri (mesaj komutu, seçenek…) okursa, metni başka yoldan geçiren oyunların
büyük kısmı İngilizce kalır ve kimse fark etmez. Bu modül motordan bağımsız üç parça sağlar:

1. ``sentence_score``: bir dizgi kaynak dilde okunacak bir metin mi (cümle, menü etiketi), yoksa dosya adı, tanımlayıcı,
   kod mu? 0..1 arası puan. Oyun kodları (``\\c[3]``, ``@1``) motorun koruma deseniyle önce ayıklanır.
2. ``decide_channels``: aynı yerden gelen dizgiler ("kanal": ör. "ortak olay #45'in 2. dizge argümanı") birlikte
   değerlendirilir. Kanal çoğunlukla okunacak metin taşıyorsa çevrilir, değilse hiç dokunulmaz; tek tek dizgiye karar
   verilmediği için sonuç tutarlıdır. Oyun mantığında karşılaştırılan değerler (``blocked``) asla çevrilmez.
3. ``QuotedTextFile``: oyunun çalışırken okuduğu metin dosyalarındaki tırnaklı metinler, satır satır. Yalnızca kaynak
   dildeki satırlar çevrilir; satır başı önekleri (``[ENG]``, ``@1``, ``#2``) korunur.

Kapsam denetimi (``coverage``): çeviriden sonra oyunda kaynak dilde kalan cümleler, nerede kaldıklarıyla.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, Hashable, Iterable, List, Optional, Pattern, Sequence, Set, Tuple

# Sık kullanılan İngilizce kelimeler: cümle mi, tek tek kelime yığını mı ayrımı için
_EN = set("""a an the and or but if then so to of in on at by for with from into onto over under about after before
again all any are as be been being can could did do does doing done don't down each few he her here hers him his how
i i'm i'll i've i'd is isn't it it's its just let me more most my no nor not now off once only other our out own same
she should some such than that that's their them there these they this those through too up very was wasn't we were
what when where which while who whom why will won't would you you're your yours yes oh ok okay hey well right please
thank thanks sorry sir miss mister ma'am have has had get got go going gone come came see saw know knew think want
need like look make made take took say said tell told give gave one two three good bad new old first last never always
still even also really already maybe something nothing anything everything someone anyone everyone somewhere""".split())
_TR = set("""ve bir bu da de ne için ile mi mı mu mü çok daha ama gibi ben sen biz siz onlar evet hayır var yok değil
şey nasıl neden şimdi bana sana beni seni olan kadar sonra önce her hiç bile vay hadi tamam peki yani şu bunu şunu
burada orada artık hemen sadece belki
degil cok sey nasil simdi guzel gercekten tesekkur sag ol haydi valla basim yasasin iyi misin""".split())
_TR_LETTERS = re.compile(r"[ğışĞİŞçöüÇÖÜ]")
# Diğer Avrupa dillerinin sık kelimeleri: İngilizce kaynakta bunlarla dolu satır başka dildedir (çok dilli oyunlar)
_OTHER = set("""que de la el los las una por para con del pero muy esto eso voy vas estoy eres tienes también aquí
não você está isso uma muito obrigado então aqui vou não sim agora porque mas meu minha
le les des une est pas vous nous avec mais pour dans sur très c'est je tu il elle oui
und der die das ist nicht ich du sie wir mit auf für sehr aber auch noch
che non sono per una della questo quello anche molto
сто это как что не да нет
y o e um ao dos das nos lo al ya si sí más eu ele ela seu sua esse essa ahora nada todo bem bien""".split())
_SHARED = {"a", "me", "no", "so", "as", "do", "in", "on", "to", "i", "is", "come", "come", "son", "pas", "die", "can"}
_OTHER_LETTERS = re.compile(r"[ñãõáéíóúâêôàèìòùäëïüßœæåøçÿ¿¡]", re.I)
_CJK = re.compile(r"[\u3040-\u30fa\u30fc-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uff66-\uff9f]")   # ・ (U+30FB) noktalama, sayılmaz
_PATH = re.compile(r"^[\w ./\\()\-\[\]~]+\.(png|jpe?g|bmp|gif|webp|ogg|wav|mp3|m4a|mid|midi|mps|dat|txt|csv|json|js|ttf|otf"
                   r"|woff2?|ico|webm|mp4|avi|wolf|rpgmvp|png_|ogg_)$", re.I)
_URL = re.compile(r"https?://|www\.\w", re.I)
_CODE = re.compile(r"=>|\bfunction\b|\$game|\$data|\bthis\.[A-Za-z_$]|[;{}]|\b\w+\(\s*\)|==|!=|&&|\|\||\bnew\s+[A-Z]"
                   r"|^\s*(?:local|elseif|end|var|let|const|import|def|class)\b|^\s*(?:if|for|while)\b.*\b(?:then|do)\s*$")
_IDENT = re.compile(r"^[A-Za-z_$][\w$]*$")
_IDENT_SHAPE = re.compile(r"_|[a-z][A-Z]|^[A-Z0-9_]+$|\d")     # snake_case, camelCase, SABİT, rakamlı
# Motor kendi etiket desenini vermezse: yaygın yer tutucular ve biçim etiketleri ({MCName}, {0}, <b>, \c[1], %s)
GENERIC_TAGS = re.compile(r"\{[A-Za-z_][\w.]*\}|\{\d+\}|</?[A-Za-z][\w-]*(?:=[^<>\n]{0,40})?>|\\[A-Za-z]+\[[^\]\n]*\]"
                          r"|%[sd]|\$\{[^}\n]*\}")
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
CJK_LANGS = {"ja", "zh", "zh-CN", "zh-TW", "ko"}
DEFAULT_LANG = "en"      # oyunların kaynak dili (uygulama ayardan günceller; "auto" ise İngilizce varsayılır)


def set_source_language(code: str) -> None:
    global DEFAULT_LANG
    DEFAULT_LANG = code if code and code != "auto" else "en"


def sentence_score(text: str, lang: str = "en", protect: Optional[Pattern[str]] = None) -> float:
    """Dizginin kaynak dilde okunacak metin olma olasılığı (0..1). 0,7 üstü cümle, 0,3 üstü etiket ("Attack")."""
    t = (protect if protect is not None else GENERIC_TAGS).sub(" ", text)
    t = t.strip().strip("\"'“”「」『』")
    if not t or len(t) > 8000 or _PATH.match(t) or _URL.search(t):
        return 0.0
    if lang in CJK_LANGS:
        if _CODE.search(t):
            return 0.0                                     # kod satırı (Japonca yorumlu betik)
        cjk = len(_CJK.findall(t))
        return 0.0 if cjk < 2 else min(1.0, 0.4 + cjk / 10)
    letters = sum(ch.isalpha() for ch in t)
    # Oran boşluksuz ve tekrarlı işaretler teke indirilerek ölçülür: ". . . . ." ya da "-----" süslü metni elemesin
    dense = re.sub(r"([^\w\s])(?:\s*\1)+", r"\1", re.sub(r"\s+", "", t)) if letters >= 2 else t
    if letters < 2 or letters / max(1, len(dense)) < 0.45:
        return 0.0
    if _CJK.search(t) and len(_CJK.findall(t)) > letters / 3:
        return 0.0                                         # Japonca satır: İngilizce kaynak için metin değil
    if _CODE.search(t):
        return 0.05
    if " " not in t and _IDENT.match(t) and _IDENT_SHAPE.search(t):
        return 0.0                                         # isOpen, MAX_HP, item_3
    if " " not in t and re.search(r"[_\-/]\w", t) and not re.search(r"[.!?…]$", t):
        return 0.0                                         # FIG_Npc-Stone_01a, ui/menu-bg
    if re.match(r"[a-z][\w\-]*/\S", t):
        return 0.0                                         # sfx/[pool] impact, voice/girl 01: kaynak yolu
    words = _WORD.findall(t)
    if not words:
        return 0.0
    if len(words) == 1 and " " not in t:
        return 0.35 if t[0].isupper() or not t.isascii() else 0.2   # "Attack", "Potion"
    score = 0.45
    if lang == "en":
        lowered = [w.lower() for w in words]
        hits = sum(1 for w in lowered if w in _EN)
        turkish = sum(1 for w in lowered if w in _TR or _TR_LETTERS.search(w))
        if turkish >= max(1, hits):
            return 0.25                                    # zaten Türkçe (çevrilmiş) satır
        foreign = sum(1 for w in lowered if (w in _OTHER and w not in _EN) or _OTHER_LETTERS.search(w))
        if foreign:
            # Başka dile özgü kelime varsa, iki dilde de olan kelimeler (a, me, no) İngilizce kanıtı sayılmaz
            hits = sum(1 for w in lowered if w in _EN and w not in _SHARED)
            if foreign >= max(1, hits) and foreign >= 0.25 * len(words):
                return 0.2                                 # başka bir dil (çok dilli oyunun diğer dil satırı)
        score += 0.4 * min(1.0, 3 * hits / len(words))
    else:
        score += 0.25
    punctuated = bool(re.search(r"[.!?…,:;]\s*$|[.!?…,]\s", t))
    if punctuated:
        score += 0.15
    shaped = sum(1 for w in t.split() if _IDENT.match(w) and _IDENT_SHAPE.search(w) and not w.isupper())
    score -= 0.5 * shaped / max(1, len(t.split()))
    if len(words) < 3 and not punctuated:
        score = min(score, 0.55)                           # "MY ROOM", "OK-ID": etiket, cümle değil
    return max(0.0, min(1.0, score))


def strong_sentence(text: str, lang: str = "en", protect: Optional[Pattern[str]] = None) -> bool:
    """Kanalı reddedilse de tek başına çevrilebilecek kadar açık bir cümle (en az dört kelime)."""
    clean = (protect if protect is not None else GENERIC_TAGS).sub(" ", text)
    return len(_WORD.findall(clean)) >= 4 and sentence_score(text, lang, protect) >= 0.9


# İki dilli dizgiler: "日本語の台詞\r\n[ENG]English line" — oyun dil seçimine göre işaretten sonrasını gösterir
_LANG_MARK = re.compile(r"\[(?:ENG?|EN-US|English)\]", re.I)


def source_block(text: str) -> Optional[Tuple[int, int]]:
    """Dizgide dil işaretiyle ayrılmış kaynak dil bölümü (başlangıç, bitiş); yoksa None (dizginin tamamı)."""
    m = _LANG_MARK.search(text)
    if not m:
        return None
    start = m.end()
    nxt = re.search(r"\[[A-Z]{2,4}\]", text[start:])
    end = start + nxt.start() if nxt else len(text)
    while end > start and text[end - 1] in "\r\n \t":
        end -= 1
    return (start, end) if end > start else None


TEXT, LABEL = 0.7, 0.3          # cümle ve etiket eşikleri


@dataclass
class ChannelStat:
    key: Hashable
    values: int = 0
    sentences: int = 0
    labels: int = 0
    accepted: bool = False
    samples: List[str] = field(default_factory=list)


def decide_channels(items: Iterable[Tuple[Hashable, str]], lang: str = "en",
                    protect: Optional[Pattern[str]] = None, blocked: Set[str] = frozenset(),
                    always: Callable[[Hashable], bool] = lambda key: False) -> Dict[Hashable, ChannelStat]:
    """
    Kanal kanal karar: benzersiz değerlerin en az yarısı okunacak metinse (ve en az biri cümleyse) kanal çevrilir.
    ``always``: kesin metin taşıdığı bilinen kanallar (mesaj komutu gibi) yine de istatistiğe girer.
    """
    seen: Dict[Hashable, Set[str]] = defaultdict(set)
    for key, value in items:
        if value and value.strip() and value not in blocked:
            seen[key].add(value)
    stats: Dict[Hashable, ChannelStat] = {}
    for key, values in seen.items():
        st = ChannelStat(key, len(values))
        for value in values:
            score = sentence_score(value, lang, protect)
            if score >= TEXT:
                st.sentences += 1
                if len(st.samples) < 3:
                    st.samples.append(value[:80])
            if score >= LABEL:
                st.labels += 1
        st.accepted = always(key) or (st.sentences >= 1 and st.labels >= 0.5 * st.values)
        stats[key] = st
    return stats


def translatable(value: str, lang: str = "en", protect: Optional[Pattern[str]] = None,
                 blocked: Set[str] = frozenset()) -> bool:
    """Kabul edilmiş bir kanalda tek değerin çevrilip çevrilmeyeceği (etiket eşiği; karşılaştırılan değer değil)."""
    return value not in blocked and sentence_score(value, lang, protect) >= LABEL


# ── Oyunun okuduğu metin dosyaları ───────────────────────────────────────────
_QUOTED = re.compile(r'"((?:[^"\\]|\\.)*)"', re.S)
_LINE_PREFIX = re.compile(r"^(\s*(?:\[[A-Za-z]{2,4}\]|@-?\d+|#-?\d+|\\[A-Za-z]+\[[^\]]*\]|\s)*)")


@dataclass
class FileLine:
    start: int            # metnin dosyadaki konumu (önek sonrası)
    end: int
    text: str


def quoted_lines(source: str) -> List[FileLine]:
    """Tırnaklı metinlerin satırları (yorum satırları dışında). Satır başı önekleri metne dahil edilmez."""
    out: List[FileLine] = []
    comments = [(m.start(), m.end()) for m in re.finditer(r"^\s*(?://|#!|;).*$", source, re.M)]

    def in_comment(pos: int) -> bool:
        return any(a <= pos < b for a, b in comments)

    for m in _QUOTED.finditer(source):
        if in_comment(m.start()):
            continue
        body_start = m.start(1)
        offset = 0
        for line in m.group(1).split("\n"):
            raw = line.rstrip("\r")
            prefix = _LINE_PREFIX.match(raw).group(1)
            text = raw[len(prefix):]
            if text.strip():
                start = body_start + offset + len(prefix)
                out.append(FileLine(start, start + len(text), text))
            offset += len(line) + 1
    return out


def read_text_file(data: bytes) -> Tuple[str, str]:
    """(metin, kodlama). UTF-8 (BOM'lu/BOM'suz) olmazsa Shift-JIS; o da olmazsa cp1252."""
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8"), "utf-8-sig"
    for enc in ("utf-8", "cp932"):
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return data.decode("cp1252", errors="replace"), "cp1252"


def rewrite_lines(source: str, lines: Sequence[FileLine], translations: Dict[str, str]) -> Tuple[str, int]:
    """Çevirisi olan satırları yerine koyar; çeviride tırnak varsa dosya bozulmasın diye “ ” ile değiştirilir."""
    parts, last, count = [], 0, 0
    for line in sorted(lines, key=lambda x: x.start):
        new = translations.get(line.text)
        if not new or new == line.text:
            continue
        safe = re.sub(r'"([^"]*)"', r"“\1”", new).replace('"', "”").replace("\n", " ")
        parts += [source[last:line.start], safe]
        last = line.end
        count += 1
    return "".join(parts) + source[last:], count


# ── Kapsam denetimi ──────────────────────────────────────────────────────────
@dataclass
class Leftover:
    where: str
    count: int
    samples: List[str]


def coverage(found: Iterable[Tuple[str, str]], lang: str = "en", protect: Optional[Pattern[str]] = None,
             limit: int = 12) -> Tuple[int, List[Leftover]]:
    """(kaynak dilde kalan benzersiz cümle sayısı, yer yer liste). found: (yer, dizgi)."""
    by_place: Dict[str, Set[str]] = defaultdict(set)
    for where, value in found:
        if sentence_score(value, lang, protect) >= TEXT:
            by_place[where].add(value)
    total = len({v for values in by_place.values() for v in values})
    places = sorted(by_place.items(), key=lambda kv: -len(kv[1]))[:limit]
    return total, [Leftover(where, len(values), sorted(values, key=len)[:3]) for where, values in places]
