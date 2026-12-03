"""
Capri — RPG Maker MV / MZ veri dosyalarındaki metin yerleri
==========================================================
Okuma (çeviriye alma) ve yazma (oyuna geri yazma) aynı yer listesini kullanır: oyuna yalnızca okunan yerlere yazılır.
Değere göre "her name alanında bu metin varsa değiştir" yaklaşımı olay adlarını, özel veri dosyalarını ve eklentilerin
anahtar olarak kullandığı alanları da değiştiriyor, oyunları bozuyordu.

Oyuncunun gördüğü yerler (RPG Maker MV/MZ veri biçimi):
  Map###.json      displayName (haritaya girişte gösterilen ad) ve olay sayfalarının komut listeleri
  CommonEvents     komut listeleri;  Troops: savaş sayfalarının komut listeleri
  System.json      gameTitle, currencyUnit, terms (basic / commands / params / messages), tür listeleri
  Veritabanı       Actors: name, nickname, profile · Classes: name · Skills: name, description, message1-2
                   Items / Weapons / Armors: name, description · Enemies: name · States: name, message1-4
  Komutlar         101 konuşmacı adı (MZ ad kutusu) · 401 / 405 metin (bir mesajın satırları tek birim) · 102 seçenekler · 320 / 324 / 325 ad, lakap,
                   profil değiştirme · 355 / 655 / 122 betik içindeki gösterilen dizgeler · 356 MV eklenti
                   komutları (metin taşıyan komut / argüman kanalı oyunun bütün komutlarından belirlenir:
                   engine_rpgmaker.MvCommands) · 357 MZ eklenti komutu argümanları (eklentinin bildirdiği türle)
Olay adları, MapInfos, Animations, Tilesets, notlar ve oyuna özel veri dosyaları editör ya da eklenti anahtarıdır.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterator, Set, Tuple

DB_FIELDS = {
    "Actors.json": ("name", "nickname", "profile"),
    "Classes.json": ("name",),
    "Skills.json": ("name", "description", "message1", "message2"),
    "Items.json": ("name", "description"),
    "Weapons.json": ("name", "description"),
    "Armors.json": ("name", "description"),
    "Enemies.json": ("name",),
    "States.json": ("name", "message1", "message2", "message3", "message4"),
}
SYSTEM_LISTS = ("armorTypes", "elements", "equipTypes", "skillTypes", "weaponTypes")
PROFILE_CODES = {320: "actor_name", 324: "actor_nickname", 325: "actor_profile"}
# Eski sürümlerin değere göre yazdığı alanlar: yer listesinde olmayan bu alanlardaki çeviriler geri alınır
LEGACY_KEYS = {"name", "description", "message1", "message2", "message3", "message4", "nickname", "profile",
               "gameTitle"}


@dataclass
class Slot:
    holder: Any                 # dict ya da list
    key: Any                    # holder[key] metni tutar
    path: str
    context: str
    kind: str = "text"          # text | message (holder: komut listesi, key: (ilk, son+1)) | script | mv_command | plugin_args
    speaker: str = ""
    face: bool = False
    title: bool = False         # menü terimi: çevirinin ilk harfi büyütülür
    plugin: Tuple[str, str] = ("", "")


def is_data_file(name: str) -> bool:
    return (name.startswith("Map") and name != "MapInfos.json") or name in DB_FIELDS or name in (
        "CommonEvents.json", "Troops.json", "System.json")


def _block_end(commands: list, start: int, code: int) -> int:
    """start'tan başlayan, aynı koddaki ardışık metin satırlarının bittiği indeks."""
    end = start
    while end < len(commands) and isinstance(commands[end], dict) and commands[end].get("code") == code \
            and isinstance((commands[end].get("parameters") or [None])[0], str):
        end += 1
    return end


def message_text(slot: "Slot") -> str:
    """Mesaj yerinin metni: satırları alt alta (tek çeviri birimi)."""
    a, b = slot.key
    return "\n".join(slot.holder[k]["parameters"][0] for k in range(a, b))


def _commands(commands: Any, base: str) -> Iterator[Slot]:
    if not isinstance(commands, list):
        return
    from rpgm_scripts import script_param
    speaker, face = "", False
    i = 0
    while i < len(commands):
        cmd = commands[i]
        i += 1
        if not isinstance(cmd, dict):
            continue
        code, params = cmd.get("code"), cmd.get("parameters")
        if not isinstance(params, list):
            continue
        at = f"{base}.list[{i - 1}].parameters"
        if code in (101, 105):
            # Bir mesajın (101 + 401…) ya da kayan yazının (105 + 405…) satırları tek birimdir: cümleler satırlara
            # bölünmüş olsa da bütün olarak çevrilir, yazarken pencereye göre yeniden satırlara ayrılır.
            line = 401 if code == 101 else 405
            if code == 101:
                speaker = params[4] if len(params) > 4 and isinstance(params[4], str) else ""
                face = bool(params and isinstance(params[0], str) and params[0].strip())
                if speaker.strip():
                    yield Slot(params, 4, f"{at}[4]", "speaker_name")
            end = _block_end(commands, i, line)
            if end > i:
                yield Slot(commands, (i, end), f"{base}.list[{i}]", "dialogue" if code == 101 else "scroll",
                           kind="message", speaker=speaker if code == 101 else "", face=code == 101 and face)
                i = end
        elif code in (401, 405) and params and isinstance(params[0], str):
            yield Slot(params, 0, f"{at}[0]", "dialogue" if code == 401 else "scroll",
                       speaker=speaker if code == 401 else "", face=code == 401 and face)
        elif code == 102 and params and isinstance(params[0], list):
            for c, choice in enumerate(params[0]):
                if isinstance(choice, str):
                    yield Slot(params[0], c, f"{at}[0][{c}]", "choice")
        elif code in PROFILE_CODES and len(params) > 1 and isinstance(params[1], str):
            yield Slot(params, 1, f"{at}[1]", PROFILE_CODES[code])
        elif script_param(code, params) is not None:
            yield Slot(params, script_param(code, params), f"{at}[{script_param(code, params)}]", "dialogue",
                       kind="script")
        elif code == 356 and params and isinstance(params[0], str):
            yield Slot(params, 0, f"{at}[0]", "plugin", kind="mv_command")
        elif code == 357 and len(params) > 3 and isinstance(params[3], dict):
            yield Slot(params, 3, f"{at}[3]", "plugin", kind="plugin_args", plugin=(str(params[0]), str(params[1])))


def slots(name: str, data: Any) -> Iterator[Slot]:
    """Bir veri dosyasındaki bütün metin yerleri (okuma ve yazma aynı listeyi kullanır)."""
    if name.startswith("Map") and name != "MapInfos.json" and isinstance(data, dict):
        if isinstance(data.get("displayName"), str):
            yield Slot(data, "displayName", "displayName", "map_name")
        for e, event in enumerate(data.get("events") or []):
            for p, page in enumerate((event or {}).get("pages") or [] if isinstance(event, dict) else []):
                if isinstance(page, dict):
                    yield from _commands(page.get("list"), f"events[{e}].pages[{p}]")
    elif name == "CommonEvents.json" and isinstance(data, list):
        for e, event in enumerate(data):
            if isinstance(event, dict):
                yield from _commands(event.get("list"), f"[{e}]")
    elif name == "Troops.json" and isinstance(data, list):
        for t, troop in enumerate(data):
            for p, page in enumerate((troop or {}).get("pages") or [] if isinstance(troop, dict) else []):
                if isinstance(page, dict):
                    yield from _commands(page.get("list"), f"[{t}].pages[{p}]")
    elif name == "System.json" and isinstance(data, dict):
        for key in ("gameTitle", "currencyUnit"):
            if isinstance(data.get(key), str):
                yield Slot(data, key, key, "system_term")
        terms = data.get("terms") if isinstance(data.get("terms"), dict) else {}
        for group in ("basic", "commands", "params"):
            values = terms.get(group)
            for i in range(len(values) if isinstance(values, list) else 0):
                if isinstance(values[i], str):
                    yield Slot(values, i, f"terms.{group}[{i}]", "system_term", title=True)
        messages = terms.get("messages")
        for key in (list(messages) if isinstance(messages, dict) else []):
            if isinstance(messages[key], str):
                yield Slot(messages, key, f"terms.messages.{key}", "system_message")
        for group in SYSTEM_LISTS:
            values = data.get(group)
            for i in range(len(values) if isinstance(values, list) else 0):
                if isinstance(values[i], str):
                    yield Slot(values, i, f"{group}[{i}]", "system_term", title=True)
    elif name in DB_FIELDS and isinstance(data, list):
        stem = name[:-5].lower()
        for i, item in enumerate(data):
            if isinstance(item, dict):
                for key in DB_FIELDS[name]:
                    if isinstance(item.get(key), str):
                        yield Slot(item, key, f"[{i}].{key}", f"{stem}_{key}")


def reverse_map(translations: Dict[str, str]) -> Dict[str, str]:
    """{çeviri: özgün} — yalnızca tek bir özgüne ait çeviriler (geri alma kararı belirsiz olmasın)."""
    seen: Dict[str, Set[str]] = {}
    for original, translated in translations.items():
        if isinstance(translated, str) and translated and translated != original:
            seen.setdefault(translated, set()).add(original)
    return {t: next(iter(o)) for t, o in seen.items() if len(o) == 1}


def revert_stray(data: Any, kept: Set[Tuple[int, Any]], reverse: Dict[str, str]) -> int:
    """Eski sürümlerin metin olmayan yerlere (olay adı, editör adı, özel veri) yazdığı çevirileri özgününe döndürür."""
    count = 0

    def walk(obj: Any) -> None:
        nonlocal count
        if isinstance(obj, dict):
            if "volume" in obj and "pitch" in obj:
                return
            for key, value in obj.items():
                if isinstance(value, str):
                    if key in LEGACY_KEYS and (id(obj), key) not in kept and value in reverse:
                        obj[key] = reverse[value]
                        count += 1
                else:
                    walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)
    walk(data)
    return count


__all__ = ["Slot", "slots", "message_text", "is_data_file", "reverse_map", "revert_stray", "DB_FIELDS", "LEGACY_KEYS"]
