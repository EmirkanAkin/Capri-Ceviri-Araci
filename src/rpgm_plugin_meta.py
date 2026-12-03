"""
Capri — RPG Maker MV / MZ eklenti tanımları (parametre türleri)
==============================================================
Her eklenti, başındaki yorum bloğunda parametrelerini editöre tanıtır:

    /*:            (ya da /*:ja, /*:en …: dil başına bir blok)
     * @param triggerButton
     * @type combo[]
     * @option 右クリック
     * @option shift
     */
    /*~struct~Item:      → struct<Item> türünün alanları
     * @param label
     * @type string
     */
    MZ: @command ad → altındaki @arg'lar o eklenti komutunun argümanlarıdır.

Seçenekli türlerin (select / combo) değerleri eklenti kodunda karşılaştırılan anahtarlardır: çevrilirse eklenti değeri
tanımaz ve oyun çöker ya da ayar sessizce bozulur. Sayı, anahtar, dosya, veritabanı kimliği gibi türler zaten metin
değildir. Ayrıca eklenti kodunda karşılaştırılan, anahtar ya da dizin olarak kullanılan dizgeler (rpgm_scripts.plan)
hiçbir parametrede çevrilmez. Tür bilgisi olmayan parametreler için ad ve değer sezgisi (engine_rpgmaker) geçerlidir.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Set, Tuple

# Hiçbir zaman metin olmayan türler (dosya, sayı, açma/kapama, veritabanı kimlikleri, MZ renk / konum / simge)
NON_TEXT_TYPES = {"number", "boolean", "file", "animation", "actor", "class", "skill", "item", "weapon", "armor",
                  "enemy", "troop", "state", "tileset", "common_event", "switch", "variable", "icon", "color",
                  "location", "select"}
TEXT_TYPES = {"multiline_string", "note"}       # çok satırlı yazı: adı ne olursa olsun metin olabilir

_BLOCK = re.compile(r"/\*(:[\w-]*|~struct~\s*([\w$]+)\s*:[\w-]*)(.*?)\*/", re.S)
_TAG = re.compile(r"^\s*\*?\s*@(\w+)\s*(.*?)\s*$")
_STRUCT = re.compile(r"struct\s*<\s*([\w$]+)\s*>")


@dataclass
class ParamSpec:
    type: str = ""
    options: Set[str] = field(default_factory=set)

    @property
    def base(self) -> str:
        return re.sub(r"(\[\])+$", "", self.type).strip().lower()

    def element(self) -> "ParamSpec":
        return ParamSpec(self.type[:-2], self.options) if self.type.endswith("[]") else self

    @property
    def struct(self) -> Optional[str]:
        m = _STRUCT.search(self.type)
        return m.group(1) if m else None


@dataclass
class PluginMeta:
    params: Dict[str, ParamSpec] = field(default_factory=dict)
    structs: Dict[str, Dict[str, ParamSpec]] = field(default_factory=dict)
    commands: Dict[str, Dict[str, ParamSpec]] = field(default_factory=dict)


def parse(source: str) -> PluginMeta:
    """Eklenti kaynağının tanım bloklarından parametre, struct ve komut türleri (bütün dil blokları birleştirilir)."""
    meta = PluginMeta()
    for m in _BLOCK.finditer(source):
        struct_name = m.group(2)
        table = meta.structs.setdefault(struct_name, {}) if struct_name else meta.params
        current: Optional[ParamSpec] = None
        args: Optional[Dict[str, ParamSpec]] = None
        for line in m.group(3).splitlines():
            t = _TAG.match(line)
            if not t:
                continue
            tag, value = t.group(1).lower(), t.group(2)
            if tag == "command" and not struct_name:
                args = meta.commands.setdefault(value, {})
                current = None
            elif tag == "param":
                args = None
                current = table.setdefault(value, ParamSpec())
            elif tag == "arg" and args is not None:
                current = args.setdefault(value, ParamSpec())
            elif current is None:
                continue
            elif tag == "type":
                current.type = current.type or value
            elif tag in ("option", "value") and value:
                current.options.add(value)
    return meta


@dataclass
class Catalog:
    plugins: Dict[str, PluginMeta] = field(default_factory=dict)
    blocked: Set[str] = field(default_factory=set)       # eklenti kodunda anahtar / karşılaştırma olan dizgeler

    def param(self, plugin: str, name: str) -> Optional[ParamSpec]:
        meta = self.plugins.get(plugin)
        return meta.params.get(name) if meta else None

    def arg(self, plugin: str, command: str, name: str) -> Optional[ParamSpec]:
        meta = self.plugins.get(plugin)
        return meta.commands.get(command, {}).get(name) if meta else None

    def fields(self, plugin: str, spec: Optional[ParamSpec]) -> Dict[str, ParamSpec]:
        meta = self.plugins.get(plugin)
        name = spec.struct if spec else None
        return meta.structs.get(name, {}) if meta and name else {}

    def is_text(self, name: str, value: str, spec: Optional[ParamSpec], fallback: Callable[[str, str], bool]) -> bool:
        """Değer çevrilebilir mi: önce eklentinin bildirdiği tür, sonra ad / değer sezgisi (fallback)."""
        text = value.strip()
        if not text or text in self.blocked or value in self.blocked:
            return False
        if spec is not None:
            if text in spec.options or spec.base in NON_TEXT_TYPES or spec.struct:
                return False
            if spec.base in TEXT_TYPES:
                import text_discovery as td
                from engine_rpgmaker import PROTECTED_RPGM, _PLUGIN_CODE, _PLUGIN_FILE
                return (bool(re.search(r"[^\W\d_]", text)) and not _PLUGIN_CODE.search(text)
                        and not _PLUGIN_FILE.match(text) and td.sentence_score(text, td.DEFAULT_LANG, PROTECTED_RPGM) >= td.LABEL)
        return fallback(name, value)

    def walk(self, plugin: str, spec: Optional[ParamSpec], name: str, value: Any, visit) -> Any:
        """Parametre değerini türüyle birlikte dolaşır; yapraklarda visit(ad, metin, tür). İç içe yapılar (struct ve
        liste parametreleri JSON metni olarak saklanır) açılır ve aynı sıkışık biçimde geri paketlenir."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped[:1] in ("[", "{") and stripped[-1:] in ("]", "}"):
                try:
                    inner = json.loads(stripped)
                except ValueError:
                    inner = None
                if isinstance(inner, (list, dict)):
                    new = self.walk(plugin, spec, name, inner, visit)
                    return value if new == inner else json.dumps(new, ensure_ascii=False, separators=(",", ":"))
            return visit(name, value, spec)
        if isinstance(value, list):
            item_spec = spec.element() if spec else None
            return [self.walk(plugin, item_spec, name, item, visit) for item in value]
        if isinstance(value, dict):
            fields = self.fields(plugin, spec.element() if spec else None)
            return {k: self.walk(plugin, fields.get(str(k)), str(k), v, visit) for k, v in value.items()}
        return value


_CACHE: Dict[str, Tuple[tuple, Catalog]] = {}


def catalog(data_dir: Path) -> Catalog:
    """Etkin eklentilerin tanımları ve kodlarında anahtar olan dizgeler; dosyalar değişmedikçe yeniden okunmaz."""
    import rpgm_scripts as rs
    files = rs.enabled_plugins(data_dir)
    stamp = rs._stamp(files + [Path(data_dir).parent / "js" / "plugins.js"])
    held = _CACHE.get(str(data_dir))
    if held and held[0] == stamp:
        return held[1]
    out = Catalog(blocked=set(rs.plan(data_dir).blocked))
    for path in files:
        source = rs._read(path)
        if source is not None:
            out.plugins[path.stem] = parse(source)
    _CACHE.clear()
    _CACHE[str(data_dir)] = (stamp, out)
    return out


__all__ = ["ParamSpec", "PluginMeta", "Catalog", "parse", "catalog", "NON_TEXT_TYPES", "TEXT_TYPES"]
