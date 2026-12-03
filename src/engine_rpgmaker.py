"""
Capri — RPG Maker oyunları
==========================
MV / MZ: `data/*.json` (diyalog, seçenekler, veritabanı, terimler) ve `js/plugins.js` arayüz metinleri.
XP / VX / VX Ace: Ruby Marshal veri dosyaları (rgss_marshal) ve şifreli arşivler (rgss_archive).
"""
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
from fileio import atomic_write
import rgss_scripts
from rpgm_scripts import replace_literals, script_literals, script_param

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


def split_speaker(text: str) -> tuple:
    """(ad, satır gövdesi); satır başında çevrilebilir bir \\name[...] yoksa (None, metin)."""
    m = RPGM_SPEAKER.match(text)
    if not m or not re.search(r"[^\W\d_]", m.group(2)):
        return None, text
    return m.group(2), m.group(4)


def speaker_sources(texts: List[str]) -> List[str]:
    """Çevirmene gidecek benzersiz metinler: konuşmacı adı ile satır gövdesi ayrı öğelerdir."""
    out: List[str] = []
    for text in texts:
        name, body = split_speaker(text)
        if name is None:
            out.append(text)
            continue
        out.append(name)
        if body.strip():
            out.append(body)
    return list(dict.fromkeys(out))


def join_speaker(texts: List[str], translations: Dict[str, str]) -> Dict[str, str]:
    """speaker_sources ile ayrılan çevirileri asıl satırlara geri birleştirir: {asıl satır: çeviri}."""
    result: Dict[str, str] = {}
    for text in texts:
        name, body = split_speaker(text)
        if name is None:
            if text in translations:
                result[text] = translations[text]
            continue
        m = RPGM_SPEAKER.match(text)
        new_name = re.sub(r"[\]\\\r\n]", "", translations.get(name) or name).strip() or name
        new_body = (translations.get(body) or body) if body.strip() else body
        result[text] = f"{m.group(1)}{new_name}{m.group(3)}{new_body}"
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

def _command_texts(json_file: Path, commands: Any, base: str) -> List[ExtractedText]:
    """Bir olay komut listesindeki oyuncunun gördüğü metinler: konuşma (401, 101 başlığındaki ad), kayan metin (405)
    ve seçenekler (102). Haritalar, ortak olaylar (CommonEvents) ve savaş olayları (Troops) aynı biçimdedir."""
    found: List[ExtractedText] = []
    if not isinstance(commands, list):
        return found
    speaker, face = "", False
    for i, cmd in enumerate(commands):
        if not isinstance(cmd, dict):
            continue
        code, params = cmd.get("code"), cmd.get("parameters") or []
        if code == 101:
            speaker = params[4] if len(params) > 4 and isinstance(params[4], str) else ""
            face = bool(params and isinstance(params[0], str) and params[0].strip())
        elif code in (401, 405) and params and isinstance(params[0], str) and params[0].strip():
            found.append(ExtractedText(json_file, f"{base}.list[{i}].parameters[0]", params[0],
                                       "dialogue" if code == 401 else "scroll", speaker if code == 401 else "",
                                       face=code == 401 and face))
        elif code == 102 and params and isinstance(params[0], list):
            for c_idx, choice in enumerate(params[0]):
                if isinstance(choice, str) and choice.strip():
                    found.append(ExtractedText(json_file, f"{base}.list[{i}].parameters[0][{c_idx}]", choice, "choice"))
        elif script_param(code, params) is not None:
            # Betik satırındaki gösterilen metinler (ör. $gameVariables.setValue(5, "So, what next?"))
            pi = script_param(code, params)
            for k, site in enumerate(script_literals(params[pi])):
                found.append(ExtractedText(json_file, f"{base}.list[{i}].parameters[{pi}]#{k}", site.text, "dialogue"))
        elif code == 356 and params and isinstance(params[0], str):
            parts = mv_command_text(params[0])
            if parts:
                found.append(ExtractedText(json_file, f"{base}.list[{i}].parameters[0]", parts[1], "plugin"))
        elif code == 357 and len(params) > 3 and isinstance(params[3], dict):
            # MZ eklenti komutu: argümanlar eklenti parametreleriyle aynı kurallarla (yalnızca metin olanlar)
            for arg, value in params[3].items():
                def visit(name, leaf, _arg=arg):
                    if isinstance(leaf, str) and _plugin_value_is_text(name, leaf):
                        found.append(ExtractedText(json_file, f"{base}.list[{i}].parameters[3].{_arg}", leaf, "plugin"))
                    return leaf
                _walk_plugin_value(str(arg), value, visit)
    return found


def extract_texts_mv_mz(data_dir: Path, log: LogFn = print) -> List[ExtractedText]:
    """RPG Maker MV/MZ JSON dosyalarından çevrilebilir metinleri çıkarır."""
    extracted = []

    for json_file in data_dir.glob("*.json"):
        if json_file.name.startswith("Map") and json_file.name != "MapInfos.json":
            try:
                with open(json_file, 'r', encoding='utf-8-sig') as f:
                    data = json.load(f)
                for e_idx, event in enumerate((data or {}).get('events') or []):
                    for p_idx, page in enumerate((event or {}).get('pages') or []):
                        extracted += _command_texts(json_file, (page or {}).get('list'), f"events[{e_idx}].pages[{p_idx}]")
            except Exception as e:
                log(f"Hata {json_file.name} dosyasında okunurken: {str(e)}")

        elif json_file.name in ("CommonEvents.json", "Troops.json"):
            # Ortak olaylar (telefon, gün sonu, menüden çağrılan konuşmalar) ve savaş içi konuşmalar
            try:
                with open(json_file, 'r', encoding='utf-8-sig') as f:
                    data = json.load(f)
                for e_idx, event in enumerate(data if isinstance(data, list) else []):
                    if not event:
                        continue
                    if json_file.name == "CommonEvents.json":
                        extracted += _command_texts(json_file, event.get('list'), f"[{e_idx}]")
                    else:
                        for p_idx, page in enumerate(event.get('pages') or []):
                            extracted += _command_texts(json_file, (page or {}).get('list'), f"[{e_idx}].pages[{p_idx}]")
            except Exception as e:
                log(f"Hata {json_file.name} dosyasında okunurken: {str(e)}")

        elif json_file.name == "System.json":
            try:
                with open(json_file, 'r', encoding='utf-8-sig') as f:
                    data = json.load(f)
                
                if 'gameTitle' in data and data['gameTitle'].strip():
                    extracted.append(ExtractedText(json_file, "gameTitle", data['gameTitle'], "system_term"))
                    
                terms = data.get('terms', {})
                for k, v in enumerate(terms.get('basic', [])):
                    if v and isinstance(v, str):
                        extracted.append(ExtractedText(json_file, f"terms.basic[{k}]", v, "system_term"))
                
                for k, v in enumerate(terms.get('commands', [])):
                    if v and isinstance(v, str):
                        extracted.append(ExtractedText(json_file, f"terms.commands[{k}]", v, "system_term"))
                        
                for k, v in enumerate(terms.get('params', [])):
                    if v and isinstance(v, str):
                        extracted.append(ExtractedText(json_file, f"terms.params[{k}]", v, "system_term"))
                        
                messages = terms.get('messages', {})
                for k, v in messages.items():
                    if v and isinstance(v, str):
                        extracted.append(ExtractedText(json_file, f"terms.messages.{k}", v, "system_message"))
                        
                for list_name in ['armorTypes', 'elements', 'equipTypes', 'skillTypes', 'weaponTypes']:
                    for i, v in enumerate(data.get(list_name, [])):
                        if v and isinstance(v, str):
                            extracted.append(ExtractedText(json_file, f"{list_name}[{i}]", v, "system_term"))
                            
            except Exception as e:
                log(f"Hata System.json okumasında: {str(e)}")

        elif json_file.name in ["Actors.json", "Enemies.json", "Items.json", "Weapons.json", "Armors.json", "Skills.json", "States.json", "Classes.json"]:
            try:
                with open(json_file, 'r', encoding='utf-8-sig') as f:
                    data = json.load(f)
                    
                if not isinstance(data, list):
                    continue
                    
                for i, item in enumerate(data):
                    if not item:
                        continue
                        
                    # "note" eklentilerin okuduğu teknik alandır (<tag:değer>); oyuncu görmez, oyuna da yazılmaz
                    for key in ['name', 'nickname', 'profile', 'description', 'message1', 'message2', 'message3', 'message4']:
                        if key in item and item[key] and isinstance(item[key], str) and item[key].strip():
                            ctx = f"{json_file.stem.lower()}_{key}"
                            extracted.append(ExtractedText(json_file, f"[{i}].{key}", item[key], ctx))
                            
            except Exception as e:
                log(f"Hata {json_file.name} okumasında: {str(e)}")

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


# MV eklenti komutu (356) tek satırdır: "KOMUT arg1 arg2 …". Hangi parçanın metin olduğu eklentiye göre değiştiği için
# yalnızca metni bilinen komutlar çevrilir. Değer: komuttan sonraki her şey metin mi, yoksa sondaki sayı (yazı boyutu)
# ayrı mı. Eklentiler argümanları boşluklarla bölüp yeniden birleştirdiği için metindeki boşluklar sorun olmaz.
MV_TEXT_COMMANDS = {
    "GabText": False,       # YEP_GabWindow: GabText <metin>
    "D_TEXT": True,         # DTextPicture: D_TEXT <metin> [yazı boyutu]
}
_TRAILING_NUMBER = re.compile(r"\s+-?\d+(?:\.\d+)?$")


def mv_command_text(command: str) -> Optional[Tuple[str, str, str]]:
    """(önek, metin, sonek) ya da None. önek + metin + sonek == command."""
    head, sep, rest = command.partition(" ")
    if head not in MV_TEXT_COMMANDS or not rest.strip():
        return None
    suffix = ""
    if MV_TEXT_COMMANDS[head]:
        m = _TRAILING_NUMBER.search(rest)
        if m and m.start() > 0:
            rest, suffix = rest[:m.start()], m.group(0)
    text = rest.strip()
    if not re.search(r"[^\W\d_]", text) or _PLUGIN_FILE.match(text):
        return None
    lead = rest[:len(rest) - len(rest.lstrip())]
    trail = rest[len(rest.rstrip()):]
    return head + sep + lead, text, trail + suffix


def mv_command_with(command: str, translation: str) -> Optional[str]:
    """Komutu çeviriyle yeniden kurar; komutu bozacak çeviride (satır sonu, boyut sanılacak sondaki sayı) None."""
    parts = mv_command_text(command)
    if not parts or not translation.strip() or any(c in translation for c in "\r\n"):
        return None
    prefix, _text, suffix = parts
    if MV_TEXT_COMMANDS[prefix.split(" ")[0]] and not suffix and _TRAILING_NUMBER.search(translation):
        return None
    return prefix + translation.strip() + suffix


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


def _walk_plugin_value(name: str, value: Any, visit) -> Any:
    """Parametre değerini dolaşır. İç içe yapılar (RPG Maker struct/list parametreleri JSON metni olarak saklanır)
    açılır, yapraklarda visit(ad, metin) çağrılır; dönen değerle aynı biçimde (sıkışık JSON) geri paketlenir."""
    if isinstance(value, str):
        stripped = value.strip()
        if stripped[:1] in ("[", "{") and stripped[-1:] in ("]", "}"):
            try:
                inner = json.loads(stripped)
            except ValueError:
                inner = None
            if isinstance(inner, (list, dict)):
                new = _walk_plugin_value(name, inner, visit)
                return value if new == inner else json.dumps(new, ensure_ascii=False, separators=(",", ":"))
        return visit(name, value)
    if isinstance(value, list):
        return [_walk_plugin_value(name, item, visit) for item in value]
    if isinstance(value, dict):
        return {k: _walk_plugin_value(str(k), v, visit) for k, v in value.items()}
    return value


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
    for index, plugin in plugins:
        if not plugin.get("status", True):
            continue
        for param, value in plugin["parameters"].items():
            def visit(name, leaf, _param=param):
                if isinstance(leaf, str) and _plugin_value_is_text(name, leaf):
                    found.append(ExtractedText(path, f"plugins[{plugin.get('name', index)}].{_param}", leaf, "plugin"))
                return leaf
            _walk_plugin_value(str(param), value, visit)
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
    changed = 0
    for index, plugin in plugins:
        if not plugin.get("status", True):
            continue
        count = 0

        def visit(name, leaf):
            nonlocal count
            if isinstance(leaf, str) and _plugin_value_is_text(name, leaf):
                new = translations.get(leaf)
                if new and new != leaf:
                    count += 1
                    return new
            return leaf
        params = {k: _walk_plugin_value(str(k), v, visit) for k, v in plugin["parameters"].items()}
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
    for i, cmd in enumerate(commands.items):
        if not isinstance(cmd, RObject):
            continue
        code = cmd.get("@code")
        params = cmd.get("@parameters")
        if not isinstance(params, RArray):
            continue
        if code in (355, 655) or (code == 122 and engine_type == "vxace" and len(params.items) > 4
                                  and params.items[3] == 4):
            value = params.items[0 if code != 122 else 4]
            if isinstance(value, RString):          # Ruby betik satırı: dizgeleri rgss_scripts ayıklar
                yield value, f"{label}[{i}].script", "script"
            continue
        index = 0 if (engine_type == "xp" and code == 101) else RGSS_EVENT_CODES.get(code)
        if index is None or index >= len(params.items):
            continue
        value = params.items[index]
        context = "choice" if code in (102, 402) else "dialogue" if code in (101, 401, 405) else "name"
        if isinstance(value, RString):
            yield value, f"{label}[{i}].p{index}", context
        elif isinstance(value, RArray):
            for j, item in enumerate(value.items):
                if isinstance(item, RString):
                    yield item, f"{label}[{i}].p{index}[{j}]", context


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
            text = node.text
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

def write_translations_mv_mz(
    data_dir: Path,
    translations: Dict[str, str],
    log: LogFn = print,
    language: str = "tr",
) -> int:
    """MV/MZ JSON dosyalarına çevirileri yazar ve yapıyı korur. language: menü terimlerinin büyük harfi için."""
    changed_count = 0

    # Yalnızca bu anahtarlardaki string değerlere dokunarız.
    # "note", "formula", "script", "meta", "code" gibi motor tarafından
    # okunan teknik alanlara ASLA dokunmayız — crafting/recipe bozulmaması için.
    SAFE_KEYS = {
        "name", "description", "message1", "message2", "message3", "message4",
        "nickname", "profile", "gameTitle",
        # Map event Show Text parametreleri (list içinde) ayrıca ele alınır
    }

    # Map event diyalog komutları için code -> parametre indeksleri
    DIALOG_CODES = {
        401: [0],   # Show Text content
        102: [0],   # Show Choices (liste)
        405: [0],   # Scrolling Text
        320: [1],   # Change Actor Name
        324: [1],   # Change Actor Nickname
        325: [1],   # Change Profile
    }

    def swap(container, key, title: bool = False) -> None:
        nonlocal modified, changed_count
        s = container[key]
        if isinstance(s, str) and s in translations and translations[s] != s:
            new = translations[s]
            if title and new[:1].islower():   # menü terimi ("savaş" → "Savaş"); Türkçede i → İ
                first = "İ" if new[0] == "i" and language in ("tr", "az") else new[0].upper()
                new = first + new[1:]
            container[key] = new
            modified = True
            changed_count += 1

    def replace_system(data) -> None:
        """System.json: menü/savaş terimleri ve mesajlar listelerde durur (SAFE_KEYS ile yakalanmaz)."""
        terms = data.get("terms") if isinstance(data.get("terms"), dict) else {}
        lists = [terms.get(group) for group in ("basic", "commands", "params")]
        lists += [data.get(name) for name in ("armorTypes", "elements", "equipTypes", "skillTypes", "weaponTypes")]
        for values in lists:
            for index in range(len(values) if isinstance(values, list) else 0):
                swap(values, index, title=True)
        messages = terms.get("messages")
        for key in (list(messages) if isinstance(messages, dict) else []):
            swap(messages, key)

    def replace_safe(obj):
        nonlocal modified, changed_count
        if isinstance(obj, dict):
            if "volume" in obj and "pitch" in obj:
                return          # ses nesnesi: "name" bir dosya adıdır, çevrilmez
            for k, v in obj.items():
                if k in SAFE_KEYS and isinstance(v, str):
                    if v in translations and translations[v] != v:
                        obj[k] = translations[v]
                        modified = True
                        changed_count += 1
                elif k == "list" and isinstance(v, list):
                    # Map event komut listesi — sadece diyalog kodlarına doku
                    for cmd in v:
                        if not isinstance(cmd, dict):
                            continue
                        code = cmd.get("code")
                        params = cmd.get("parameters", [])
                        if code == 357 and len(params) > 3 and isinstance(params[3], dict):
                            hits = 0

                            def visit(name, leaf):
                                nonlocal hits
                                if isinstance(leaf, str) and _plugin_value_is_text(name, leaf):
                                    new = translations.get(leaf)
                                    if new and new != leaf:
                                        hits += 1
                                        return new
                                return leaf
                            args = {k: _walk_plugin_value(str(k), v, visit) for k, v in params[3].items()}
                            if hits:
                                params[3] = args
                                modified = True
                                changed_count += hits
                            continue
                        if script_param(code, params) is not None:
                            pi = script_param(code, params)
                            line, hits = replace_literals(params[pi], script_literals(params[pi]), translations)
                            if hits:
                                params[pi] = line
                                modified = True
                                changed_count += hits
                            continue
                        if code == 356 and params and isinstance(params[0], str):
                            parts = mv_command_text(params[0])
                            new = translations.get(parts[1]) if parts else None
                            rebuilt = mv_command_with(params[0], new) if new and new != parts[1] else None
                            if rebuilt:
                                params[0] = rebuilt
                                modified = True
                                changed_count += 1
                            continue
                        if code in DIALOG_CODES:
                            for pi in DIALOG_CODES[code]:
                                if pi < len(params):
                                    if code == 102 and isinstance(params[pi], list):
                                        # Choices: liste içindeki string'ler
                                        for ci in range(len(params[pi])):
                                            s = params[pi][ci]
                                            if isinstance(s, str) and s in translations and translations[s] != s:
                                                params[pi][ci] = translations[s]
                                                modified = True
                                                changed_count += 1
                                    else:
                                        s = params[pi]
                                        if isinstance(s, str) and s in translations and translations[s] != s:
                                            params[pi] = translations[s]
                                            modified = True
                                            changed_count += 1
                else:
                    replace_safe(v)
        elif isinstance(obj, list):
            for item in obj:
                replace_safe(item)

    for json_file in data_dir.glob("*.json"):
        try:
            with open(json_file, 'r', encoding='utf-8-sig') as f:
                data = json.loads(f.read())

            modified = False
            replace_safe(data)
            if json_file.name == "System.json" and isinstance(data, dict):
                replace_system(data)

            if modified:
                with open(json_file, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, separators=(',', ':'))

        except Exception as e:
            log(f"Dosya yazılırken hata {json_file.name}: {str(e)}")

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
