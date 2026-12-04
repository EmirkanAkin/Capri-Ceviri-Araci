"""
Capri — RPG Maker oyunları
==========================
MV / MZ: `data/*.json` (diyalog, seçenekler, veritabanı, terimler) ve `js/plugins.js` arayüz metinleri.
XP / VX / VX Ace: Ruby Marshal veri dosyaları (rgss_marshal) ve şifreli arşivler (rgss_archive).
"""
import copy
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
from fileio import atomic_write
import rgss_scripts
from rpgm_scripts import replace_literals, script_literals
import rpgm_plugin_meta
import rpgm_slots
import text_fit

# engine_common modülünden gerekli içe aktarımlar
from engine_common import (
    LogFn
)

# RPG Maker kontrol kodları
PROTECTED_RPGM = re.compile(
    r"(\\[A-Za-z]+\[[^\]\r\n]*\]"      # \C[27], \V[1], \name[...] ve eklenti kodları
    r"|\\[A-Za-z]+<[^>\r\n]*>"         # \pop<1> gibi eklenti kodları
    r"|%\d+"                           # savaş mesajlarındaki %1, %2
    r"|\b(?:if|en)\([^()\r\n]*\)"      # seçenek koşulları (MPP_ChoiceEX: "Seçenek if(s[108])")
    r"|\\[CVNPIGcvnpig]\[\d+\]"
    r"|\\[{}]"
    r"|\\[<>]"
    r"|\\[.!|^$]"
    r"|\\[A-Za-z]+(?![A-Za-z\[<])"        # köşeli parantezsiz eklenti kodları (\wm, \ws)
    r"|(?<![A-Za-z0-9])_[A-Z][A-Z0-9]*_(?![A-Za-z0-9])"   # sahne yer tutucuları (_HERO_, _ENEMY_)
    r"|<[^>]+>"
    r"|\\[Ff]\[[^\]]+\]"
    r"|\\[Xx]\[[^\]]+\]"
    r"|%[sd]"
    r")",
    re.IGNORECASE,
)

# Satır başındaki konuşmacı adı (\name[勇者] Hoş geldin!): ad ve satır ayrı çevrilir, sonra birleştirilir.
# Böylece aynı ad her satırda aynı çevrilir, Japonca/Çince ad satırın çevrilmesini engellemez ve editörde ikisi de
# ayrı düzenlenebilir. İçinde kod olan adlara (\name[\V[4]]) dokunulmaz.
RPGM_SPEAKER = re.compile(r"^(\s*\\name\[)([^\]\\\r\n]+)(\]\s*)(.*)$", re.IGNORECASE | re.DOTALL)
RPGM_EXTRA_INSTRUCTION = (
    "RPG Maker metinleri: ters bölüyle başlayan kodları (\\C[3], \\V[1], \\N[1], \\pop<1>, \\!, \\., \\|), %1, %2 "
    "ve _HERO_, _ENEMY_ gibi alt çizgili yer tutucuları harfi harfine koru. Köşeli parantez içindeki sıradan kelimeler ([Axe], [Accessories] gibi) etiket "
    "değildir; onları da çevir. Tek başına gelen kısa metinler genellikle karakter adı ya da menü terimidir."
)


# Ad kutusu kullanmayan oyunlarda konuşmacı mesajın ilk satırına yazılır ("Emma:" ve alt satırda konuşma): ad da
# ayrı birimdir; böylece her mesajda aynı çevrilir ve sözlükteki karşılığı (ya da "adı koru" kuralı) uygulanır.
_LABEL_LINE = re.compile(r"^([ \t]*)([^\r\n:：\\<>\[\]{}]{1,24}?)([ \t]*[:：][ \t]*\r?\n)(.*)$", re.DOTALL)


def _speaker_parts(text: str):
    """(önek, ad, ayraç, gövde): satır başındaki \\name[ad] ya da tek başına "Ad:" satırı; yoksa None."""
    m = RPGM_SPEAKER.match(text) or _LABEL_LINE.match(text)
    if not m or not re.search(r"[^\W\d_]", m.group(2)):
        return None
    if m.re is _LABEL_LINE and (len(m.group(2).split()) > 3 or not m.group(4).strip()):
        return None                              # cümle ya da tek başına başlık: konuşmacı etiketi değil
    return m.group(1), m.group(2), m.group(3), m.group(4)


def split_speaker(text: str) -> tuple:
    """(ad, gövde); mesaj çevrilebilir bir konuşmacı adıyla (\\name[...] ya da "Ad:" satırı) başlamıyorsa (None, metin)."""
    parts = _speaker_parts(text)
    return (parts[1], parts[3]) if parts else (None, text)


# Mesajın sonraki satırlarının başındaki konuşmacı adları: gövdede kod olarak korunur, ad ayrıca çevrilip yerine konur
_LINE_SPEAKER = re.compile(r"^(\s*\\name\[)([^\]\\\r\n]+)(\])", re.IGNORECASE | re.MULTILINE)


def _line_speakers(body: str) -> List[str]:
    return [m.group(2) for m in _LINE_SPEAKER.finditer(body) if re.search(r"[^\W\d_]", m.group(2))]


def _speaker_name(name: str, translations: Dict[str, str]) -> str:
    return re.sub(r"[\]\\\r\n]", "", translations.get(name) or name).strip() or name


def speaker_sources(texts: List[str]) -> List[str]:
    """Çevirmene gidecek benzersiz metinler: konuşmacı adları ile mesaj gövdesi ayrı öğelerdir."""
    out: List[str] = []
    for text in texts:
        name, body = split_speaker(text)
        out += ([name] if name is not None else []) + _line_speakers(body)
        if body.strip():
            out.append(body)
    return list(dict.fromkeys(out))


def join_speaker(texts: List[str], translations: Dict[str, str]) -> Dict[str, str]:
    """speaker_sources ile ayrılan çevirileri asıl metinlere geri birleştirir: {asıl metin: çeviri}."""
    result: Dict[str, str] = {}
    for text in texts:
        name, body = split_speaker(text)
        if name is None:
            if text not in translations:
                continue
            joined = translations[text]
        else:
            prefix, _name, sep, _body = _speaker_parts(text)
            new_body = (translations.get(body) or body) if body.strip() else body
            joined = f"{prefix}{_speaker_name(name, translations)}{sep}{new_body}"
        if _line_speakers(body):
            joined = _LINE_SPEAKER.sub(lambda s: s.group(1) + _speaker_name(s.group(2), translations) + s.group(3), joined)
        result[text] = joined
    return result


@dataclass
class RPGMakerGameInfo:
    root: Path
    data_dir: Path
    engine_type: str  # 'mv', 'mz', 'vxace', 'vx', 'xp'
    version_label: str
    json_files: list[Path]
    map_count: int
    has_encrypted_archive: bool
    archive_path: Optional[Path]

def detect_rpgmaker_game(selected: Union[str, Path]) -> RPGMakerGameInfo:
    """Oyun dizininden RPG Maker sürümünü tespit eder."""
    root = Path(selected)
    
    # MZ Kontrolü
    if (root / "data" / "System.json").exists() and (root / "js").exists() and not (root / "www").exists():
        data_dir = root / "data"
        json_files = list(data_dir.glob("*.json"))
        return RPGMakerGameInfo(
            root=root, data_dir=data_dir, engine_type='mz', version_label='RPG Maker MZ',
            json_files=json_files, map_count=len(list(data_dir.glob("Map[0-9]*.json"))),
            has_encrypted_archive=False, archive_path=None
        )
    
    # MV Kontrolü
    if (root / "www" / "data").exists():
        data_dir = root / "www" / "data"
        json_files = list(data_dir.glob("*.json"))
        return RPGMakerGameInfo(
            root=root, data_dir=data_dir, engine_type='mv', version_label='RPG Maker MV',
            json_files=json_files, map_count=len(list(data_dir.glob("Map[0-9]*.json"))),
            has_encrypted_archive=False, archive_path=None
        )
    elif (root / "data" / "System.json").exists() and (root / "www").exists():
        data_dir = root / "data"
        json_files = list(data_dir.glob("*.json"))
        return RPGMakerGameInfo(
            root=root, data_dir=data_dir, engine_type='mv', version_label='RPG Maker MV',
            json_files=json_files, map_count=len(list(data_dir.glob("Map[0-9]*.json"))),
            has_encrypted_archive=False, archive_path=None
        )
        
    # VX Ace Kontrolü
    vxace_archive = root / "Game.rgss3a"
    if (root / "Data").exists() and list((root / "Data").glob("*.rvdata2")):
        data_dir = root / "Data"
        return RPGMakerGameInfo(
            root=root, data_dir=data_dir, engine_type='vxace', version_label='RPG Maker VX Ace',
            json_files=[], map_count=len(list(data_dir.glob("Map[0-9]*.rvdata2"))),
            has_encrypted_archive=vxace_archive.exists(), archive_path=vxace_archive if vxace_archive.exists() else None
        )
    elif vxace_archive.exists():
        return RPGMakerGameInfo(
            root=root, data_dir=root / "Data", engine_type='vxace', version_label='RPG Maker VX Ace',
            json_files=[], map_count=0,
            has_encrypted_archive=True, archive_path=vxace_archive
        )
        
    # VX Kontrolü
    vx_archive = root / "Game.rgss2a"
    if (root / "Data").exists() and list((root / "Data").glob("*.rvdata")):
        data_dir = root / "Data"
        return RPGMakerGameInfo(
            root=root, data_dir=data_dir, engine_type='vx', version_label='RPG Maker VX',
            json_files=[], map_count=len(list(data_dir.glob("Map[0-9]*.rvdata"))),
            has_encrypted_archive=vx_archive.exists(), archive_path=vx_archive if vx_archive.exists() else None
        )
    elif vx_archive.exists():
        return RPGMakerGameInfo(
            root=root, data_dir=root / "Data", engine_type='vx', version_label='RPG Maker VX',
            json_files=[], map_count=0, has_encrypted_archive=True, archive_path=vx_archive
        )
        
    # XP Kontrolü
    xp_archive = root / "Game.rgssad"
    if (root / "Data").exists() and list((root / "Data").glob("*.rxdata")):
        data_dir = root / "Data"
        return RPGMakerGameInfo(
            root=root, data_dir=data_dir, engine_type='xp', version_label='RPG Maker XP',
            json_files=[], map_count=len(list(data_dir.glob("Map[0-9]*.rxdata"))),
            has_encrypted_archive=xp_archive.exists(), archive_path=xp_archive if xp_archive.exists() else None
        )
    elif xp_archive.exists():
        return RPGMakerGameInfo(
            root=root, data_dir=root / "Data", engine_type='xp', version_label='RPG Maker XP',
            json_files=[], map_count=0, has_encrypted_archive=True, archive_path=xp_archive
        )
        
    raise ValueError(f"Geçerli bir RPG Maker oyunu bulunamadı: {selected}")

# Şifreli arşivler (Game.rgssad / .rgss2a / .rgss3a): rgss_archive modülü

# Ruby Marshal parsing
class RubyObject:
    def __init__(self, class_name: str, instance_vars: dict):
        self.class_name = class_name
        self.instance_vars = instance_vars
        
    def __repr__(self):
        return f"RubyObject({self.class_name}, {self.instance_vars})"

class RubySymbol:
    def __init__(self, name: str):
        self.name = name
    def __repr__(self):
        return f":{self.name}"

@dataclass
class ExtractedText:
    file_path: Path
    json_path: str
    original: str
    context: str
    speaker: str = ""
    face: bool = False      # 401: mesajda yüz görseli var (satır daha dar)
    laid_out: bool = False  # mesaj: yazarken pencereye göre satırlara bölünür (taşma denetimi gerekmez)


def _plugin_arg_texts(slot, cat, json_file: Path) -> List[ExtractedText]:
    """MZ eklenti komutu (357): argümanlar eklentinin bildirdiği türle (@command / @arg), yoksa ad / değer sezgisiyle."""
    found: List[ExtractedText] = []
    plugin, command = slot.plugin
    for arg, value in slot.holder[slot.key].items():
        def visit(name, leaf, spec, _arg=arg):
            if isinstance(leaf, str) and cat.is_text(name, leaf, spec, _plugin_value_is_text):
                found.append(ExtractedText(json_file, f"{slot.path}.{_arg}", leaf, "plugin"))
            return leaf
        cat.walk(plugin, cat.arg(plugin, command, str(arg)), str(arg), value, visit)
    return found


def _slot_texts(json_file: Path, slot, cat, commands: Optional["MvCommands"] = None) -> List[ExtractedText]:
    if slot.kind == "message":                  # mesajın satırları tek birim (cümleler satırlara bölünmüş olabilir)
        text = rpgm_slots.message_text(slot)
        return [ExtractedText(json_file, slot.path, text, slot.context, slot.speaker, face=slot.face,
                              laid_out=True)] if text.strip() else []
    value = slot.holder[slot.key]
    if slot.kind == "script":
        # Betik satırındaki gösterilen metinler (ör. $gameVariables.setValue(5, "So, what next?"))
        return [ExtractedText(json_file, f"{slot.path}#{k}", site.text, "dialogue")
                for k, site in enumerate(script_literals(value))]
    if slot.kind == "mv_command":
        parts = commands.text(value) if commands else None
        return [ExtractedText(json_file, slot.path, parts.text, "plugin")] if parts else []
    if slot.kind == "plugin_args":
        return _plugin_arg_texts(slot, cat, json_file)
    if isinstance(value, str) and value.strip():
        return [ExtractedText(json_file, slot.path, value, slot.context, slot.speaker, face=slot.face)]
    return []


def extract_texts_mv_mz(data_dir: Path, log: LogFn = print) -> List[ExtractedText]:
    """RPG Maker MV/MZ JSON dosyalarından çevrilebilir metinleri çıkarır (yerler: rpgm_slots)."""
    extracted: List[ExtractedText] = []
    cat = rpgm_plugin_meta.catalog(data_dir)
    commands = MvCommands(data_dir, cat)
    for json_file in sorted(data_dir.glob("*.json")):
        if not rpgm_slots.is_data_file(json_file.name):
            continue
        try:
            data = json.loads(json_file.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            log(f"Hata {json_file.name} dosyasında okunurken: {e}")
            continue
        for slot in rpgm_slots.slots(json_file.name, data):
            extracted += _slot_texts(json_file, slot, cat, commands)
    extracted += extract_plugin_texts(data_dir, log)
    from rpgm_scripts import extract_script_texts
    extracted += extract_script_texts(data_dir, log)      # eklenti dosyalarındaki sahne metinleri
    return extracted


# ── MV/MZ eklenti parametreleri (js/plugins.js) ──────────────────────────────
# Menü, görev penceresi, HUD gibi arayüz yazıları çoğu oyunda eklenti parametrelerindedir. Parametrelerin bir kısmı dosya
# adı, anahtar ya da oyunun çalıştırdığı JavaScript'tir: yalnızca adı metin bildiren ve değeri metne benzeyenler alınır.
_PLUGIN_TEXT_PARAM = re.compile(
    r"text|label|help|message|msg|title|vocab|term|caption|command ?name|display ?name|menu ?name|button|header|"
    r"description of|tooltip|prompt|word", re.IGNORECASE)
_PLUGIN_NON_TEXT = re.compile(
    r"image|picture|pict|face|file|folder|sound|\bse\b|bgm|bgs|\bme\b|font|icon|switch|variable|symbol|key|code|"
    r"script|eval|formula|condition|\bids?\b|colou?r|\bx\b|\by\b|width|height|opacity|offset|position|size|align|"
    r"speed|anim|json|url|link|class|tag|note|regexp?|pattern|format", re.IGNORECASE)
_PLUGIN_CODE = re.compile(r"=>|\bfunction\b|\bthis\.|\$game|\$data|\beval\b|\breturn\b|[;{}]|\(\s*\)|\bnew\s+\w")
_PLUGIN_FILE = re.compile(r"^[\w\-./\\]+\.\w{2,4}$")
_PLUGIN_IDENT = re.compile(r"^[a-z_$][\w$]*$|^[A-Z_][A-Z0-9_]+$|^\w+_\w+$")


# MV eklenti komutu (356) tek satırdır: "KOMUT arg1 arg2 …"; motor satırı yalnızca ASCII boşlukta böler. Hangi
# parçanın metin olduğu eklentiye göre değişir; bu yüzden karar komut komut değil kanal kanal verilir
# (mv_text_channels): aynı komutun aynı konumdaki değerleri çoğunlukla okunacak metinse kanal çevrilir. Baştaki
# denetim parçaları (sayı, açık/kapalı, eklenti kodunda karşılaştırılan alt komut, dosya) ve sondaki sayılar (yazı
# boyutu, süre) metne dahil değildir.
# Biçimi bilinen komutlar: değer, sondaki tek sayı yazı boyutu mu (True) yoksa metnin parçası mı (False).
MV_TEXT_COMMANDS = {
    "GabText": False,       # YEP_GabWindow: GabText <metin>
    "D_TEXT": True,         # DTextPicture: D_TEXT <metin> [yazı boyutu]
}
_TRAILING_NUMBER = re.compile(r"\s+-?\d+(?:\.\d+)?$")
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
_CODE_TOKEN = re.compile(r"[A-Z0-9_]*[0-9_][A-Z0-9_]*")          # SWITCH_601, A1, 3
_CALL_TOKEN = re.compile(r"(?<![\\\w])[A-Za-z_]\w*\([^()\s]*\)")    # Actor(1), Skill(31): komut sözdizimi
# Argümanı tek parça olan komutlarda yazar boşluk yerine "・" koyar (ShowInfo The・friendship・level…): çeviriye
# boşlukla gider, oyuna bölünmeyen boşlukla (U+00A0) döner; ekranda boşluk görünür, motor bölmez.
_CJK = "".join(map(chr, (0x3040, 0x2D, 0x30FF, 0x3400, 0x2D, 0x9FFF)))   # kana, CJK: "・" orada noktalamadır
_JOINER = re.compile(rf"(?<=[^\s{_CJK}])・(?=[^\s{_CJK}])")
NBSP = chr(0xA0)


def _control(token: str, first: bool, blocked: frozenset) -> bool:
    """Metin olmayan argüman: sayı, açık/kapalı, kod biçimli kimlik, dosya; ilk argümansa eklenti kodunda
    karşılaştırılan alt komut (Quest Add …)."""
    return (not token or bool(_NUMBER.fullmatch(token) or _CODE_TOKEN.fullmatch(token) or _PLUGIN_FILE.match(token))
            or token.lower() in ("true", "false", "on", "off") or (first and token.lower() in blocked))


@dataclass(frozen=True)
class MvCommand:
    prefix: str
    raw: str            # komuttaki biçimiyle metin
    suffix: str
    start: int          # metnin başladığı argüman
    single: bool        # metin tek argüman (boşluksuz)

    @property
    def text(self) -> str:
        return _JOINER.sub(" ", self.raw).replace(NBSP, " ")


def _mv_split(command: str, blocked: frozenset = frozenset()) -> Optional[MvCommand]:
    head, sep, rest = command.partition(" ")
    if not sep or not rest.strip():
        return None
    tokens = rest.split(" ")
    known = MV_TEXT_COMMANDS.get(head)
    start = 0
    if known is None:
        while start < len(tokens) and _control(tokens[start], start == 0, blocked):
            start += 1
    end = len(tokens)
    while end > start and not tokens[end - 1]:
        end -= 1
    while end > start + 1 and known is not False and _NUMBER.fullmatch(tokens[end - 1]):
        end -= 1                                   # sondaki sayılar: yazı boyutu, süre (bilinen komutta yalnızca bir)
        if known:
            break
    raw = " ".join(tokens[start:end])
    if not raw.strip() or not re.search(r"[^\W\d_]", raw) or _PLUGIN_FILE.match(raw.strip()):
        return None
    lead = raw[:len(raw) - len(raw.lstrip())]
    trail = raw[len(raw.rstrip()):]
    prefix = head + sep + "".join(t + " " for t in tokens[:start]) + lead
    suffix = trail + "".join(" " + t for t in tokens[end:])
    return MvCommand(prefix, raw.strip(), suffix, start, " " not in raw.strip())


def mv_command_text(command: str, blocked: frozenset = frozenset()) -> Optional[Tuple[str, str, str]]:
    """(önek, metin, sonek) ya da None. Metin okunur biçimdedir ("・" ve U+00A0 birleştiricileri boşluk olur)."""
    parts = _mv_split(command, blocked)
    return (parts.prefix, parts.text, parts.suffix) if parts else None


def mv_command_with(command: str, translation: str, blocked: frozenset = frozenset()) -> Optional[str]:
    """Komutu çeviriyle yeniden kurar; komutu bozacak çeviride (satır sonu, boyut sanılacak sondaki sayı) None.
    Kaynak tek parçaysa çevirideki boşluklar bölünmeyen boşluk olur (eklenti yalnızca ilk argümanı okuyabilir)."""
    parts = _mv_split(command, blocked)
    text = translation.strip()
    if not parts or not text or any(c in text for c in "\r\n"):
        return None
    if not parts.suffix.strip() and _TRAILING_NUMBER.search(text) and \
            MV_TEXT_COMMANDS.get(command.partition(" ")[0]) is not False:
        return None
    return parts.prefix + (text.replace(" ", NBSP) if parts.single else text) + parts.suffix


def mv_text_channels(data_dir: Path, cat=None) -> set:
    """Oyunun bütün MV eklenti komutlarına bakarak metin taşıyan kanallar: {(komut, metnin başladığı argüman)}.
    Biçimi bilinen komutlar her zaman çevrilir; eklenti kodunda karşılaştırılan değerler hiçbir zaman."""
    import text_discovery as td
    cat = cat or rpgm_plugin_meta.catalog(data_dir)
    blocked = frozenset(b.lower() for b in cat.blocked)
    items = []
    for path in sorted(Path(data_dir).glob("*.json")):
        if not rpgm_slots.is_data_file(path.name):
            continue
        try:
            raw = path.read_text(encoding="utf-8-sig")
        except OSError:
            continue
        if '"code":356' not in raw.replace(" ", ""):
            continue
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for slot in rpgm_slots.slots(path.name, data):
            if slot.kind == "mv_command":
                key = mv_channel(slot.holder[slot.key], blocked)
                if key:
                    items.append((key, _mv_split(slot.holder[slot.key], blocked).text))
    # Komut argümanları çoğunlukla ad / poz / yön sözcükleridir (skit pose boy f normal): etiket gibi görünmeleri
    # yetmez, kanalın benzersiz değerlerinin en az yarısı cümle olmalı
    values: Dict[Tuple[str, int], set] = {}
    for key, text in items:
        if text not in cat.blocked:
            values.setdefault(key, set()).add(text)
    accepted = set()
    for key, texts in values.items():
        sentences = sum(1 for t in texts if not _CALL_TOKEN.search(t)
                        and td.sentence_score(t, td.DEFAULT_LANG, PROTECTED_RPGM) >= td.TEXT)
        if key[0] in MV_TEXT_COMMANDS or (sentences and sentences * 2 >= len(texts)):
            accepted.add(key)
    return accepted


def mv_channel(command: str, blocked: frozenset = frozenset()) -> Optional[Tuple[str, int]]:
    """Komutun metin kanalı: (komut adı, metnin başladığı argüman)."""
    parts = _mv_split(command, blocked)
    return (command.partition(" ")[0], parts.start) if parts else None


class MvCommands:
    """Bir oyunun MV eklenti komutlarından çevrilecek olanlar (okuma ve yazma aynı kararı kullanır)."""

    def __init__(self, data_dir: Path, cat=None):
        cat = cat or rpgm_plugin_meta.catalog(data_dir)
        self.blocked = set(cat.blocked)
        self.lowered = frozenset(b.lower() for b in cat.blocked)
        self.channels = mv_text_channels(data_dir, cat)

    def text(self, command: str) -> Optional[MvCommand]:
        import text_discovery as td
        parts = _mv_split(command, self.lowered)
        head = command.partition(" ")[0]
        if not parts or (head, parts.start) not in self.channels:
            return None
        if head not in MV_TEXT_COMMANDS and (_CALL_TOKEN.search(parts.text) or not td.translatable(
                parts.text, td.DEFAULT_LANG, PROTECTED_RPGM, self.blocked)):
            return None
        return parts

    def rebuilt(self, command: str, translations: Dict[str, str]) -> Optional[str]:
        parts = self.text(command)
        new = translations.get(parts.text) if parts else None
        return mv_command_with(command, new, self.lowered) if new and new != parts.text else None


def plugins_file(data_dir: Path) -> Path:
    """MV: www/data → www/js/plugins.js, MZ: data → js/plugins.js"""
    return Path(data_dir).parent / "js" / "plugins.js"


def _plugin_value_is_text(name: str, value: str) -> bool:
    text = value.strip()
    if not text or len(text) > 400 or not re.search(r"[^\W\d_]", text):
        return False
    if _PLUGIN_NON_TEXT.search(name) or not _PLUGIN_TEXT_PARAM.search(name):
        return False
    if _PLUGIN_CODE.search(text) or _PLUGIN_FILE.match(text) or _PLUGIN_IDENT.match(text):
        return False
    return not text.lower() in ("true", "false", "null", "undefined", "on", "off")


def _plugin_lines(text: str):
    """plugins.js'deki eklenti satırları: [(satır no, eklenti nesnesi)]. RPG Maker her eklentiyi ayrı satıra yazar."""
    lines = text.split("\n")
    out = []
    for index, line in enumerate(lines):
        body = line.strip()
        if body.startswith("{") and body.rstrip(",").endswith("}"):
            try:
                plugin = json.loads(body.rstrip(","))
            except ValueError:
                continue
            if isinstance(plugin, dict) and isinstance(plugin.get("parameters"), dict):
                out.append((index, plugin))
    return lines, out


def extract_plugin_texts(data_dir: Path, log: LogFn = print) -> List[ExtractedText]:
    path = plugins_file(data_dir)
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as error:
        log(f"plugins.js okunamadı: {error}")
        return []
    found: List[ExtractedText] = []
    _lines, plugins = _plugin_lines(text)
    cat = rpgm_plugin_meta.catalog(data_dir)
    for index, plugin in plugins:
        if not plugin.get("status", True):
            continue
        name = str(plugin.get("name", ""))
        for param, value in plugin["parameters"].items():
            def visit(key, leaf, spec, _param=param):
                if isinstance(leaf, str) and cat.is_text(key, leaf, spec, _plugin_value_is_text):
                    found.append(ExtractedText(path, f"plugins[{plugin.get('name', index)}].{_param}", leaf, "plugin"))
                return leaf
            cat.walk(name, cat.param(name, str(param)), str(param), value, visit)
    if found:
        log(f"plugins.js: {len(found)} arayüz metni (eklenti parametreleri)")
    return found


def write_plugin_translations(data_dir: Path, translations: Dict[str, str], log: LogFn = print) -> int:
    path = plugins_file(data_dir)
    if not path.is_file():
        return 0
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    lines, plugins = _plugin_lines(text)
    cat = rpgm_plugin_meta.catalog(data_dir)
    reverse = rpgm_slots.reverse_map(translations)
    changed = 0
    for index, plugin in plugins:
        if not plugin.get("status", True):
            continue
        name = str(plugin.get("name", ""))
        visit, hits = _plugin_visit(cat, translations, reverse)
        params = {k: cat.walk(name, cat.param(name, str(k)), str(k), v, visit) for k, v in plugin["parameters"].items()}
        count = hits[0]
        if count:
            plugin["parameters"] = params
            line = lines[index]
            indent = line[: len(line) - len(line.lstrip())]
            comma = "," if line.rstrip().endswith(",") else ""
            lines[index] = indent + json.dumps(plugin, ensure_ascii=False, separators=(",", ":")) + comma + \
                ("\r" if line.endswith("\r") else "")
            changed += count
    if changed:
        bom = "﻿" if raw.startswith(b"\xef\xbb\xbf") else ""
        path.write_text(bom + "\n".join(lines), encoding="utf-8", newline="")
        log(f"plugins.js: {changed} arayüz metni yazıldı")
    return changed


# ── RPG Maker XP / VX / VX Ace (Ruby Marshal) ─────────────────────────────────
RGSS_EXT = {"vxace": ".rvdata2", "vx": ".rvdata", "xp": ".rxdata"}
# Olay komutları: kod → çevrilecek parametre indeksi
RGSS_EVENT_CODES = {401: 0, 405: 0, 102: 0, 402: 1, 320: 1, 324: 1, 325: 1}
# Veritabanı dosyaları: yalnızca oyuncunun gördüğü alanlar (dosya adları, notlar, formüller hariç)
RGSS_DB_ATTRS = {
    "Actors": ("@name", "@nickname", "@description"),
    "Classes": ("@name", "@description"),
    "Skills": ("@name", "@description", "@message1", "@message2"),
    "Items": ("@name", "@description"),
    "Weapons": ("@name", "@description"),
    "Armors": ("@name", "@description"),
    "Enemies": ("@name",),
    "States": ("@name", "@description", "@message1", "@message2", "@message3", "@message4"),
}
RGSS_SYSTEM_ATTRS = ("@game_title", "@currency_unit", "@elements", "@skill_types", "@weapon_types", "@armor_types")


def _rgss_event_list_slots(commands: Any, engine_type: str, label: str):
    from rgss_marshal import RArray, RObject, RString
    if not isinstance(commands, RArray):
        return
    # Bir mesajın satırları (101 + 401…, kayan yazı 105 + 405…; XP'de ilk satır 101'in kendisindedir) tek birimdir:
    # [RString, …] olarak döner, bütün hâlinde çevrilir.
    message: list = []
    line_code, message_label = 0, ""
    for i, cmd in enumerate(commands.items):
        code = cmd.get("@code") if isinstance(cmd, RObject) else None
        params = cmd.get("@parameters") if isinstance(cmd, RObject) else None
        first = params.items[0] if isinstance(params, RArray) and params.items else None
        if line_code and code == line_code and isinstance(first, RString):
            message.append(first)
            continue
        if message:
            yield message, message_label, "dialogue"
        message, line_code = [], 0
        if not isinstance(params, RArray):
            continue
        if code in (101, 105):
            line_code, message_label = (401 if code == 101 else 405), f"{label}[{i}].message"
            if engine_type == "xp" and code == 101 and isinstance(first, RString):
                message.append(first)
            continue
        if code in (355, 655) or (code == 122 and engine_type == "vxace" and len(params.items) > 4
                                  and params.items[3] == 4):
            value = params.items[0 if code != 122 else 4]
            if isinstance(value, RString):          # Ruby betik satırı: dizgeleri rgss_scripts ayıklar
                yield value, f"{label}[{i}].script", "script"
            continue
        index = RGSS_EVENT_CODES.get(code)
        if index is None or index >= len(params.items):
            continue
        value = params.items[index]
        context = "choice" if code in (102, 402) else "dialogue" if code in (401, 405) else "name"
        if isinstance(value, RString):
            yield value, f"{label}[{i}].p{index}", context
        elif isinstance(value, RArray):
            for j, item in enumerate(value.items):
                if isinstance(item, RString):
                    yield item, f"{label}[{i}].p{index}[{j}]", context
    if message:
        yield message, message_label, "dialogue"


def _rgss_slots(obj: Any, stem: str, engine_type: str):
    """Bir veri dosyasındaki çevrilebilir metin düğümleri: (RString, yol, bağlam)."""
    from rgss_marshal import RArray, RHash, RObject, RString
    if stem.startswith("Map") and stem[3:].isdigit() and isinstance(obj, RObject):
        events = obj.get("@events")
        for event_id, event in (events.pairs if isinstance(events, RHash) else []):
            if isinstance(event, RObject) and isinstance(event.get("@pages"), RArray):
                for p_i, page in enumerate(event.get("@pages").items):
                    if isinstance(page, RObject):
                        yield from _rgss_event_list_slots(page.get("@list"), engine_type, f"events[{event_id}].pages[{p_i}].list")
    elif stem == "CommonEvents" and isinstance(obj, RArray):
        for c_i, common in enumerate(obj.items):
            if isinstance(common, RObject):
                yield from _rgss_event_list_slots(common.get("@list"), engine_type, f"[{c_i}].list")
    elif stem == "Troops" and isinstance(obj, RArray):
        for t_i, troop in enumerate(obj.items):
            if isinstance(troop, RObject) and isinstance(troop.get("@pages"), RArray):
                for p_i, page in enumerate(troop.get("@pages").items):
                    if isinstance(page, RObject):
                        yield from _rgss_event_list_slots(page.get("@list"), engine_type, f"[{t_i}].pages[{p_i}].list")
    elif stem in RGSS_DB_ATTRS and isinstance(obj, RArray):
        for i, item in enumerate(obj.items):
            if isinstance(item, RObject):
                for attr in RGSS_DB_ATTRS[stem]:
                    value = item.get(attr)
                    if isinstance(value, RString):
                        yield value, f"[{i}].{attr[1:]}", "database"
    elif stem == "System" and isinstance(obj, RObject):
        for attr in RGSS_SYSTEM_ATTRS:
            value = obj.get(attr)
            values = [value] if isinstance(value, RString) else value.items if isinstance(value, RArray) else []
            for j, item in enumerate(values):
                if isinstance(item, RString):
                    yield item, f"{attr[1:]}[{j}]", "system"
        for group in ("@terms", "@words"):  # VX/VX Ace: Terms, XP: Words
            terms = obj.get(group)
            if not isinstance(terms, RObject):
                continue
            for key, value in terms.attrs:
                values = [value] if isinstance(value, RString) else value.items if isinstance(value, RArray) else []
                for j, item in enumerate(values):
                    if isinstance(item, RString):
                        yield item, f"{group[1:]}.{key}[{j}]", "system"


def _rgss_files(data_dir: Path, engine_type: str) -> List[Path]:
    ext = RGSS_EXT.get(engine_type, ".rvdata2")
    wanted = set(RGSS_DB_ATTRS) | {"System", "CommonEvents", "Troops"}
    return sorted(p for p in data_dir.glob(f"*{ext}")
                  if p.stem in wanted or (p.stem.startswith("Map") and p.stem[3:].isdigit()))


def extract_texts_vxace(data_dir: Path, log: LogFn = print, engine_type: str = "vxace") -> List[ExtractedText]:
    """RPG Maker XP / VX / VX Ace veri dosyalarından (Ruby Marshal) çevrilebilir metinleri çıkarır."""
    import rgss_marshal
    extracted: List[ExtractedText] = []
    files = _rgss_files(data_dir, engine_type)
    for path in files:
        try:
            obj = rgss_marshal.loads(path.read_bytes())
        except Exception as exc:
            log(f"Okunamadı: {path.name} ({exc})")
            continue
        for node, label, context in _rgss_slots(obj, path.stem, engine_type):
            text = "\n".join(n.text for n in node) if isinstance(node, list) else node.text
            if context == "script":
                extracted += [ExtractedText(file_path=path, json_path=f"{label}@{lit.start}", original=lit.text,
                                            context="dialogue") for lit in rgss_scripts.line_texts(text)]
            elif text.strip() and re.search(r"[^\W\d_]", text):
                extracted.append(ExtractedText(file_path=path, json_path=label, original=text, context=context))
    scripts = rgss_scripts.scripts_path(data_dir, RGSS_EXT.get(engine_type, ".rvdata2"))
    try:
        _obj, picked = rgss_scripts.read_scripts(scripts)
    except Exception as exc:
        log(f"Okunamadı: {scripts.name} ({exc})")
        picked = {}
    in_scripts = 0
    for i, (title, _node, _source, lits) in picked.items():
        for lit in lits:
            extracted.append(ExtractedText(file_path=scripts, json_path=f"[{i}] {title}@{lit.start}",
                                           original=lit.text, context="system"))
            in_scripts += 1
    if in_scripts:
        log(f"{scripts.name}: betiklerde {in_scripts} metin bulundu")
    log(f"{len(files)} veri dosyasından {len(extracted)} metin çıkarıldı.")
    return extracted

def _message_lines(data_dir: Path) -> List[Tuple[str, bool]]:
    """Oyundaki bütün "Metin göster" (401) satırları ve yüz görseli bilgisi (pencere genişliği ölçümü için)."""
    out: List[Tuple[str, bool]] = []
    for json_file in data_dir.glob("*.json"):
        if not rpgm_slots.is_data_file(json_file.name) or json_file.name in rpgm_slots.DB_FIELDS:
            continue
        try:
            data = json.loads(json_file.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        for slot in rpgm_slots.slots(json_file.name, data):
            if slot.context == "dialogue" and slot.kind == "message":
                out += [(line, slot.face) for line in rpgm_slots.message_text(slot).split("\n")]
            elif slot.context == "dialogue" and slot.kind == "text":
                out.append((slot.holder[slot.key], slot.face))
    return out


def message_translation(lines: List[str], translations: Dict[str, str]) -> Optional[str]:
    """Bir mesajın çevirisi (satırlar alt alta). Mesajlar eskiden satır satır çevriliyordu: bütün hâlinin çevirisi
    yoksa satırların önbellekteki çevirileri birleştirilir (eski çeviriler yeniden çevrilmeden yazılabilsin)."""
    whole = translations.get("\n".join(lines))
    if whole:
        return whole
    parts = [translations.get(line) for line in lines]
    return "\n".join(p or line for p, line in zip(parts, lines)) if any(parts) else None


def _write_message(slot, translations: Dict[str, str], units: Dict[str, int], rows: int,
                   width=None) -> Tuple[int, bool]:
    """Bütün olarak çevrilen mesajı yazar: pencereye göre satırlara bölünür, sığmayan satırlar aynı ayarlarla (yüz,
    ad, konum) açılan yeni mesaj sayfasına geçer. (yazılan satır sayısı, sayfa / satır düzeni değişti mi).
    width: oyunun yazı tipiyle ölçen satır genişliği işlevi."""
    commands, (a, b) = slot.holder, slot.key
    sources = [commands[k]["parameters"][0] for k in range(a, b)]
    target = message_translation(sources, translations)
    if not target or target == "\n".join(sources):
        return 0, False
    code, head = commands[a]["code"], commands[a - 1]
    pages = text_fit.layout_message(sources, target, units["face" if slot.face else "plain"],
                                    rows if code == 401 else 0, width)
    indent = commands[a].get("indent", head.get("indent", 0))
    block: list = []
    for n, page in enumerate(pages):
        if n:
            block.append(copy.deepcopy(head))
        block += [{"code": code, "indent": indent, "parameters": [line]} for line in page]
    commands[a:b] = block
    return b - a, len(pages) > 1 or sum(map(len, pages)) != b - a


def _title_case(text: str, language: str) -> str:
    """Menü terimi ("savaş" → "Savaş"); Türkçede i → İ."""
    if text[:1].islower():
        first = "İ" if text[0] == "i" and language in ("tr", "az") else text[0].upper()
        return first + text[1:]
    return text


def _plugin_visit(cat, translations: Dict[str, str], reverse: Dict[str, str]):
    """Eklenti değeri yazıcısı: metin olanlara çeviri; eskiden yanlışlıkla çevrilmiş seçenek / anahtar değerini geri al."""
    hits = [0]

    def visit(key, leaf, spec):
        if not isinstance(leaf, str):
            return leaf
        original = reverse.get(leaf)
        if original is not None and not cat.is_text(key, original, spec, _plugin_value_is_text):
            hits[0] += 1
            return original
        if cat.is_text(key, leaf, spec, _plugin_value_is_text):
            new = translations.get(leaf)
            if new and new != leaf:
                hits[0] += 1
                return new
        return leaf
    return visit, hits


def write_translations_mv_mz(
    data_dir: Path,
    translations: Dict[str, str],
    log: LogFn = print,
    language: str = "tr",
) -> int:
    """MV/MZ JSON dosyalarına çevirileri yazar: yalnızca okunan yerlere (rpgm_slots), yapı korunur.
    Eski sürümlerin metin olmayan yerlere yazdığı çeviriler (olay adı, eklenti seçeneği…) özgününe döndürülür.
    language: menü terimlerinin büyük harfi için."""
    changed_count = reflowed = 0
    reverse = rpgm_slots.reverse_map(translations)
    cat = rpgm_plugin_meta.catalog(data_dir)
    engine = "mz" if (data_dir.parent / "js" / "rmmz_core.js").is_file() else "mv"
    measure = text_fit.rpgm_measure(data_dir, engine)          # oyunun yazı tipiyle (orantılı yazı tipleri dar)

    def width(text: str) -> int:
        return text_fit.rpgm_width(text, measure)
    units = text_fit.rpgm_line_units(data_dir, engine, _message_lines(data_dir), width)
    rows = text_fit.rpgm_message_rows(data_dir)
    commands = MvCommands(data_dir, cat)
    for json_file in sorted(data_dir.glob("*.json")):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            log(f"Dosya okunurken hata {json_file.name}: {e}")
            continue
        changed = 0
        kept = set()
        found = list(rpgm_slots.slots(json_file.name, data)) if rpgm_slots.is_data_file(json_file.name) else []
        # Mesajlar en son ve sondan başa yazılır: satır / sayfa eklemek komut listesindeki sonraki indeksleri kaydırır
        messages = sorted((s for s in found if s.kind == "message"), key=lambda s: s.key[0], reverse=True)
        for slot in found:
            if slot.kind == "message":
                continue
            kept.add((id(slot.holder), slot.key))
            value = slot.holder[slot.key]
            if slot.kind == "script":
                line, hits = replace_literals(value, script_literals(value), translations)
                if hits:
                    slot.holder[slot.key] = line
                    changed += hits
            elif slot.kind == "mv_command":
                rebuilt = commands.rebuilt(value, translations)
                if rebuilt:
                    slot.holder[slot.key] = rebuilt
                    changed += 1
            elif slot.kind == "plugin_args":
                plugin, command = slot.plugin
                visit, hits = _plugin_visit(cat, translations, reverse)
                args = {k: cat.walk(plugin, cat.arg(plugin, command, str(k)), str(k), v, visit)
                        for k, v in value.items()}
                if hits[0]:
                    slot.holder[slot.key] = args
                    changed += hits[0]
            elif isinstance(value, str):
                new = translations.get(value)
                if new and new != value:
                    slot.holder[slot.key] = _title_case(new, language) if slot.title else new
                    changed += 1
        for slot in messages:
            hits, relaid = _write_message(slot, translations, units, rows, width)
            changed += hits
            reflowed += relaid
        reverted = rpgm_slots.revert_stray(data, kept, reverse)
        if reverted:
            log(f"{json_file.name}: metin olmayan {reverted} alan özgün hâline döndürüldü")
        if changed or reverted:
            try:
                json_file.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            except OSError as e:
                log(f"Dosya yazılırken hata {json_file.name}: {e}")
                continue
            changed_count += changed
    if reflowed:
        log(f"{reflowed} mesajın satırları pencereye göre yeniden düzenlendi")
    try:
        changed_count += write_plugin_translations(data_dir, translations, log)
    except Exception as e:      # eklenti dosyası beklenmedik biçimdeyse diğer çeviriler yine yazılmış olur
        log(f"plugins.js yazılırken hata: {e}")
    try:
        from rpgm_scripts import write_script_translations
        changed_count += write_script_translations(data_dir, translations, log)
    except Exception as e:
        log(f"Eklenti dosyalarındaki sahne metinleri yazılırken hata: {e}")
    return changed_count


def write_translations_vxace(
    data_dir: Path,
    translations: Dict[str, str],
    log: LogFn = print,
    engine_type: str = "vxace",
) -> int:
    """
    Çevirileri XP / VX / VX Ace veri dosyalarına yazar. Değiştirilmeyen her bayt korunur
    (rgss_marshal birebir yazar); yalnızca değişen dosyalar yeniden yazılır.
    """
    import rgss_marshal
    changed_total = 0
    for path in _rgss_files(data_dir, engine_type):
        try:
            obj = rgss_marshal.loads(path.read_bytes())
        except Exception as exc:
            log(f"Okunamadı: {path.name} ({exc})")
            continue
        changed = 0
        for node, _label, context in _rgss_slots(obj, path.stem, engine_type):
            if isinstance(node, list):            # mesaj: satır sayısı değişemez, çeviri satırlara dağıtılır
                sources = [n.text for n in node]
                target = message_translation(sources, translations)
                if target and target != "\n".join(sources):
                    for n, line in zip(node, text_fit.fit_lines(sources, target, len(node))):
                        n.text = line
                    changed += len(node)
                continue
            if context == "script":
                new, count = rgss_scripts.replace(node.text, rgss_scripts.line_texts(node.text), translations)
                if count:
                    node.text = new
                    changed += count
                continue
            new = translations.get(node.text)
            if new and new != node.text:
                node.text = new
                changed += 1
        if changed:
            atomic_write(path, rgss_marshal.dumps(obj))
            changed_total += changed
            log(f"Güncellendi: {path.name} ({changed} metin)")
    scripts = rgss_scripts.scripts_path(data_dir, RGSS_EXT.get(engine_type, ".rvdata2"))
    try:
        changed_total += rgss_scripts.write_scripts(scripts, translations, log)
    except Exception as exc:
        log(f"Yazılamadı: {scripts.name} ({exc})")
    return changed_total


if __name__ == "__main__":
    print("RPG Maker modülü başarıyla yüklendi.")
