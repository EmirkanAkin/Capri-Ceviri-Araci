"""
Capri — Ren'Py oyunları
=======================
Oyunun `game/` klasöründeki .rpy / .rpyc / .rpa dosyalarından Ren'Py'nin kendi çeviri şablonları (tl/<dil>) üretilir,
çevrilir ve oyunun Ren'Py'siyle derlenip denetlenir. Türkçe font yaması, dil düğmesi, karakter adları, bağlam (konuşan
karakter), ünlem tablosu ve yerel OPUS-MT / NLLB yolu da buradadır.
"""
from __future__ import annotations

import ast
import collections
import difflib
import hashlib
import io
import json
import os
import pickle
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import urllib.error
import urllib
import zipfile
import zlib

from engine_common import TranslationCancelled, interjection_only, localize_interjection
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable
from fileio import atomic_write_text
import cloud_providers
import translation_check


LogFn = Callable[[str], None]
ProgressFn = Callable[[int, int], None]

QUOTED_ANY = re.compile(r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')')
PROTECTED = re.compile(
    r"(\{[^{}\r\n]*\}|\[[\w\.\!]+\[[\w\.\!]+\][^\[\]\r\n]*\]|\[[^\[\]\r\n]+\]|"
    r"%\([^)]+\)[#0 +\-]?\d*(?:\.\d+)?[a-zA-Z]|%%|%[sdif]|"
    r"https?://[^\s]+|\\[nrt]|\r\n|\r|\n)"
)
MASK = re.compile(r"XPH(\d{3})X")

BUILTIN_GLOSSARY = {
    "Save": "Kaydet",
    "Load": "Yükle",
    "Settings": "Ayarlar",
    "Preferences": "Tercihler",
    "Gallery": "Galeri",
    "Replay": "Tekrar Oynat",
    "History": "Geçmiş",
    "Skip": "Atla",
    "Auto": "Otomatik",
    "Continue": "Devam Et",
    "Start": "Başla",
    "Main Menu": "Ana Menü",
    "Quit": "Çıkış",
    "Yes": "Evet",
    "No": "Hayır",
    "Return": "Geri Dön",
    "Back": "Geri",
    "About": "Hakkında",
    "Help": "Yardım",
    "Language": "Dil",
    "Select your Language": "Dilini Seç",
    "Tasks": "Görevler",
    "Task": "Görev",
    "Quest": "Görev",
    "Quests": "Görevler",
    "Objectives": "Hedefler",
    "Objective": "Hedef",
    "Notifications": "Bildirimler",
    "Notification": "Bildirim",
    "Messages": "Mesajlar",
    "Message": "Mesaj",
    "Contacts": "Kişiler",
    "Contact": "Kişi",
    "Inventory": "Envanter",
    "Map": "Harita",
    "Journal": "Günlük",
    "Hints": "İpuçları",
    "Hint": "İpucu",
    "Money": "Para",
    "Stats": "İstatistikler",
    "Status": "Durum",
    "Relationship": "İlişki",
    "Reputation": "İtibar",
    "Location": "Konum",
    "Morning": "Sabah",
    "Afternoon": "Öğleden sonra",
    "Evening": "Akşam",
    "Night": "Gece",
    "Day": "Gün",
    "Delete": "Sil",
    "Confirm": "Onayla",
    "Cancel": "İptal",
    "Close": "Kapat",
    "Next": "Sonraki",
    "Previous": "Önceki",
    "New Game": "Yeni Oyun",
    "Quick Save": "Hızlı Kaydet",
    "Quick Load": "Hızlı Yükle",
    "Fullscreen": "Tam Ekran",
    "Window": "Pencere",
    "Display": "Görüntü",
    "Music Volume": "Müzik Seviyesi",
    "Sound Volume": "Ses Efekti Seviyesi",
    "Voice Volume": "Konuşma Seviyesi",
    "Text Speed": "Metin Hızı",
    "Mute All": "Tümünü Sustur",
    "Landlady": "Ev Sahibi",
    "Landlord": "Ev Sahibi",
    "Tenant": "Kiracı",
    "Waiter": "Garson",
    "Dancer": "Dansçı",
    "Phone": "Telefon",
    "⬆": "⬆",
    "⬇": "⬇",
    "←": "←",
    "→": "→",
    "<": "<",
    ">": ">",
}

STAGE_DIRECTIONS = {
    "*Whimpering*": "*İnleyerek*",
    "*Whimpers*": "*İnler*",
    "*Whimper*": "*İnler*",
    "*Groaning*": "*İnleyerek*",
    "*Groans*": "*İnler*",
    "*Groan*": "*İnler*",
    "*Moaning*": "*İnleyerek*",
    "*Moan*": "*İnler*",
    "*Gasp!*": "*Nefesi kesilir!*",
    "*Gasp*": "*Nefesi kesilir*",
    "*Gasps*": "*Nefesi kesilir*",
    "*Sigh*": "*İç çeker*",
    "*Sighs*": "*İç çeker*",
    "*sigh*": "*İç çeker*",
    "*sighs*": "*İç çeker*",
    "*Yawn*": "*Esner*",
    "*Yawns*": "*Esner*",
    "*yawn*": "*Esner*",
    "*yawns*": "*Esner*",
    "*Chuckle*": "*Kıkırdar*",
    "*Chuckles*": "*Kıkırdar*",
    "*chuckle*": "*Kıkırdar*",
    "*chuckles*": "*Kıkırdar*",
    "*Giggle*": "*Kıkırdar*",
    "*Giggles*": "*Kıkırdar*",
    "*giggle*": "*Kıkırdar*",
    "*giggles*": "*Kıkırdar*",
    "*Laughs*": "*Güler*",
    "*Laugh*": "*Güler*",
    "*laughs*": "*Güler*",
    "*laugh*": "*Güler*",
    "*Smiles*": "*Gülümser*",
    "*Smile*": "*Gülümser*",
    "*smiles*": "*Gülümser*",
    "*smile*": "*Gülümser*",
    "*Grins*": "*Sırıtır*",
    "*Grin*": "*Sırıtır*",
    "*grins*": "*Sırıtır*",
    "*grin*": "*Sırıtır*",
    "*Winks*": "*Göz kırpar*",
    "*Wink*": "*Göz kırpar*",
    "*winks*": "*Göz kırpar*",
    "*wink*": "*Göz kırpar*",
    "*Nods*": "*Başını sallar*",
    "*Nod*": "*Başını sallar*",
    "*nods*": "*Başını sallar*",
    "*nod*": "*Başını sallar*",
    "*Panting*": "*Soluk soluğa*",
    "*panting*": "*Soluk soluğa*",
    "*Gulp*": "*Yutkunur*",
    "*Gulps*": "*Yutkunur*",
    "*gulp*": "*Yutkunur*",
    "*gulps*": "*Yutkunur*",
    "*Sniff*": "*Burnunu çeker*",
    "*Sniffs*": "*Burnunu çeker*",
    "*sniff*": "*Burnunu çeker*",
    "*sniffs*": "*Burnunu çeker*",
    "*Shiver*": "*Ürperir*",
    "*Shivers*": "*Ürperir*",
    "*shiver*": "*Ürperir*",
    "*shivers*": "*Ürperir*",
    "*Cry*": "*Ağlar*",
    "*Cries*": "*Ağlar*",
    "*cry*": "*Ağlar*",
    "*cries*": "*Ağlar*",
    "*Sobbing*": "*Hıçkırarak*",
    "*sobbing*": "*Hıçkırarak*",
    "*Sobs*": "*Hıçkırır*",
    "*sobs*": "*Hıçkırır*",
    "*Huff*": "*Nefesini verir*",
    "*huff*": "*Nefesini verir*",
}

UI_VISIBLE_CONTEXT = re.compile(
    r"(^|\s)(?:text|textbutton|label|tooltip|caption|title|message)\s+"
    r"|renpy\.notify\s*\(|notify\s*\(|_\s*\(",
    re.IGNORECASE,
)
UI_DATA_KEY = re.compile(
    r"""(?ix)
    ["'](?:title|name|text|label|description|desc|tooltip|message|notification|
          notify|task|quest|objective|hint|caption|content|summary)["']\s*:
    """
)
UI_TECHNICAL_WORDS = {
    "idle",
    "hover",
    "selected_idle",
    "selected_hover",
    "insensitive",
    "action",
    "xalign",
    "yalign",
    "xpos",
    "ypos",
    "xsize",
    "ysize",
    "style",
    "default",
    "true",
    "false",
    "none",
    "null",
}


class RestrictedUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        raise pickle.UnpicklingError(f"RPA dizininde sınıfa izin verilmiyor: {module}.{name}")


@dataclass
class ArchiveInfo:
    path: Path
    version: str
    entries: dict
    rpy_count: int
    rpyc_count: int


@dataclass
class GameInfo:
    root: Path
    game_dir: Path
    executable: Path
    loose_rpy: int
    loose_rpyc: int
    archives: list[ArchiveInfo]
    packed_rpy: int
    packed_rpyc: int
    existing_tl_files: int
    language: str = "Turkish"      # Ren'Py dil klasörü: game/tl/<language>

    @property
    def tl_dir(self) -> Path:
        return self.game_dir / "tl" / self.language

    @property
    def support_file(self) -> Path:
        name = "zz_turkish_autoload.rpy" if self.language == "Turkish" else f"zz_capri_{self.language.lower()}_autoload.rpy"
        return self.game_dir / name


def _is_support_script(name: str) -> bool:
    return name.lower().startswith(("zz_turkish_autoload.", "turkish_support.", "zz_capri_"))


def normalize_game_root(selected: str | Path) -> tuple[Path, Path]:
    path = Path(selected).expanduser().resolve()
    if path.is_file():
        path = path.parent
    # Some distributions name the actual game root "game" as well. Prefer a
    # child game directory when the selected folder also contains the launcher.
    if (path / "game").is_dir() and any(path.glob("*.exe")):
        root, game_dir = path, path / "game"
    elif path.name.lower() == "game" and path.is_dir():
        root, game_dir = path.parent, path
    elif (path / "game").is_dir():
        root, game_dir = path, path / "game"
    else:
        raise ValueError("Seçilen klasörde 'game' klasörü bulunamadı.")
    return root, game_dir


def find_executable(root: Path) -> Path:
    excluded = ("unins", "renpurge", "crash", "python", "updater")
    candidates = [
        path
        for path in root.glob("*.exe")
        if not path.name.lower().startswith(excluded)
    ]
    if not candidates:
        raise ValueError("Oyun ana klasöründe Ren'Py çalıştırılabilir dosyası bulunamadı.")
    with_py = [path for path in candidates if path.with_suffix(".py").exists()]
    return sorted(with_py or candidates, key=lambda p: (len(p.name), p.name.lower()))[0]


def read_rpa_index(path: Path) -> tuple[str, dict]:
    with path.open("rb") as handle:
        header = handle.readline()
        if header.startswith(b"RPA-3.0 "):
            parts = header.decode("ascii").split()
            offset, key = int(parts[1], 16), int(parts[2], 16)
            handle.seek(offset)
            raw = zlib.decompress(handle.read())
            index = RestrictedUnpickler(io.BytesIO(raw)).load()
            decoded = {}
            for name, chunks in index.items():
                fixed = []
                for chunk in chunks:
                    if len(chunk) == 2:
                        start, length = chunk
                        prefix = b""
                    else:
                        start, length, prefix = chunk
                        if isinstance(prefix, str):
                            prefix = prefix.encode("latin-1")
                    fixed.append((start ^ key, length ^ key, prefix or b""))
                decoded[str(name)] = fixed
            return "3.0", decoded
        if header.startswith(b"RPA-2.0 "):
            offset = int(header[8:].strip(), 16)
            handle.seek(offset)
            raw = zlib.decompress(handle.read())
            index = RestrictedUnpickler(io.BytesIO(raw)).load()
            decoded = {}
            for name, chunks in index.items():
                fixed = []
                for chunk in chunks:
                    if len(chunk) == 2:
                        start, length = chunk
                        prefix = b""
                    else:
                        start, length, prefix = chunk
                    fixed.append((start, length, prefix or b""))
                decoded[str(name)] = fixed
            return "2.0", decoded
    raise ValueError(f"Desteklenmeyen RPA biçimi: {path.name}")


def inspect_archive(path: Path) -> ArchiveInfo | None:
    try:
        version, entries = read_rpa_index(path)
    except (OSError, ValueError, zlib.error, pickle.UnpicklingError):
        return None
    names = [name.replace("\\", "/") for name in entries]
    return ArchiveInfo(
        path,
        version,
        entries,
        sum(name.endswith(".rpy") and not name.startswith("tl/") for name in names),
        sum(name.endswith(".rpyc") and not name.startswith("tl/") for name in names),
    )


def analyze_game(selected: str | Path, log: LogFn = print, language: str = "Turkish") -> GameInfo:
    root, game_dir = normalize_game_root(selected)
    executable = find_executable(root)
    archives = []
    for path in sorted(game_dir.glob("*.rpa")):
        info = inspect_archive(path)
        if info:
            archives.append(info)
            if info.rpy_count or info.rpyc_count:
                log(
                    f"Arşiv: {path.name} — {info.rpy_count} RPY, "
                    f"{info.rpyc_count} RPYC"
                )
    loose = [
        p for p in game_dir.rglob("*.rpy")
        if "tl" not in {part.lower() for part in p.relative_to(game_dir).parts}
        and not _is_support_script(p.name)
    ]
    loose_c = [
        p for p in game_dir.rglob("*.rpyc")
        if "tl" not in {part.lower() for part in p.relative_to(game_dir).parts}
        and not _is_support_script(p.name)
    ]
    tl_dir = game_dir / "tl" / language
    info = GameInfo(
        root=root,
        game_dir=game_dir,
        executable=executable,
        loose_rpy=len(loose),
        loose_rpyc=len(loose_c),
        archives=archives,
        packed_rpy=sum(a.rpy_count for a in archives),
        packed_rpyc=sum(a.rpyc_count for a in archives),
        existing_tl_files=len(list(tl_dir.rglob("*.rpy"))) if tl_dir.exists() else 0,
        language=language,
    )
    log(f"Oyun: {root}")
    log(f"Çalıştırıcı: {executable.name}")
    log(
        f"Açık kaynak: {info.loose_rpy} RPY | "
        f"Paketli kaynak: {info.packed_rpy} RPY"
    )
    return info


def safe_archive_member(name: str) -> PurePosixPath:
    member = PurePosixPath(name.replace("\\", "/"))
    if member.is_absolute() or ".." in member.parts:
        raise ValueError(f"Güvensiz arşiv yolu: {name}")
    return member


SCRIPT_SUFFIXES = (".rpy", ".rpyc")


def write_asset_archive(source: Path, entries: dict, target: Path) -> int:
    """Arşivdeki betik dışı dosyaları (resim, ses, Live2D modeli…) yeni bir RPA-3.0 arşivine kopyalar.

    Şablon üretimi sırasında betik arşivi gizlenir; aynı arşivdeki varlıklar da kaybolursa oyunun açılış kodu
    (ör. `Live2D("…model3.json")`) çöker. Bu arşiv gizlenen arşivin yerine konur, sonra orijinal geri gelir."""
    keep = {name: chunks for name, chunks in entries.items() if not name.lower().endswith(SCRIPT_SUFFIXES)}
    if not keep:
        return 0
    need = sum(length for chunks in keep.values() for _offset, length, _prefix in chunks)
    if shutil.disk_usage(target.parent).free < need + (200 << 20):
        raise RuntimeError(f"Diskte yer yok: {source.name} için geçici olarak {need >> 20} MB boş alan gerekiyor.")
    index = {}
    with source.open("rb") as handle, target.open("wb") as output:
        output.write(b" " * 51)                      # başlık sonda yazılır
        for name, chunks in keep.items():
            start = output.tell()
            for offset, length, prefix in chunks:
                output.write(prefix)
                handle.seek(offset)
                remaining = length - len(prefix)       # Ren'Py'de uzunluk ön eki de kapsar
                while remaining > 0:
                    block = handle.read(min(remaining, 1 << 20))
                    if not block:
                        raise RuntimeError(f"Arşiv okunamadı: {source.name} / {name}")
                    output.write(block)
                    remaining -= len(block)
            index[name] = [(start, output.tell() - start)]
        index_offset = output.tell()
        output.write(zlib.compress(pickle.dumps(index, protocol=2)))
        output.seek(0)
        output.write(f"RPA-3.0 {index_offset:016x} {0:08x}\n".encode("ascii"))
    return len(keep)


def extract_entry(archive: Path, chunks, target: Path):
    target.parent.mkdir(parents=True, exist_ok=True)
    with archive.open("rb") as handle, target.open("wb") as output:
        for offset, length, prefix in chunks:
            output.write(prefix)
            handle.seek(offset)
            output.write(handle.read(length))


def packed_language_entries(game_dir: Path, language: str) -> list[tuple[Path, str, object]]:
    """RPA arşivlerindeki tl/<language>/ dosyaları (.rpy varsa onu, yoksa .rpyc'yi): (arşiv, iç yol, parçalar)."""
    wanted = language.casefold()
    found: dict[str, tuple[Path, str, object]] = {}
    for archive in sorted(game_dir.glob("*.rpa")):
        try:
            _version, index = read_rpa_index(archive)
        except Exception:
            continue
        for raw_name, chunks in index.items():
            parts = raw_name.replace("\\", "/").split("/")
            if len(parts) < 3 or parts[0] != "tl" or parts[1].casefold() != wanted:
                continue
            relative = "/".join(parts[2:])
            stem, dot, suffix = relative.rpartition(".")
            if suffix not in ("rpy", "rpyc"):
                continue
            key = stem.casefold()
            if key in found and found[key][1].endswith(".rpy"):
                continue
            found[key] = (archive, raw_name, chunks)
    return list(found.values())


def english_language_name(game_dir: Path) -> str | None:
    """Oyunun hazır İngilizce çevirisinin Ren'Py dil adı ("english", "English"…): açık klasör ya da RPA içinde."""
    tl = game_dir / "tl"
    if tl.is_dir():
        for folder in tl.iterdir():
            if folder.is_dir() and folder.name.casefold() == "english" and any(folder.rglob("*.rpy*")):
                return folder.name
    for _archive, raw_name, _chunks in packed_language_entries(game_dir, "english"):
        return raw_name.replace("\\", "/").split("/")[1]
    return None


@contextmanager
def language_reference(game_dir: Path, language: str = "english", log: LogFn = print):
    """Oyunun hazır bir dil çevirisinin (çoğunlukla İngilizce) okunabilir klasörü: açıksa kendisi, RPA içindeyse
    geçici bir klasöre çıkarılmış kopyası, hiç yoksa None. Oyun klasörüne hiçbir şey yazılmaz."""
    loose = game_dir / "tl" / language
    if loose.is_dir() and any(loose.rglob("*.rpy*")):
        yield loose
        return
    entries = packed_language_entries(game_dir, language)
    if not entries:
        yield None
        return
    with tempfile.TemporaryDirectory(prefix="capri_lang_") as temporary:
        output = Path(temporary)
        for archive, raw_name, chunks in entries:
            member = safe_archive_member(raw_name)
            extract_entry(archive, chunks, output.joinpath(*member.parts[2:]))
        log(f"Paketli {language} çevirisi kaynak olarak kullanılıyor ({len(entries)} dosya)")
        yield output


def backup_translation(info: GameInfo, log: LogFn = print) -> Path | None:
    tl_dir = info.tl_dir
    support = info.support_file
    if not tl_dir.exists() and not support.exists():
        return None
    backup_dir = info.root / "_turkish_backups"
    backup_dir.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    target = backup_dir / f"turkish_backup_{stamp}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        if tl_dir.exists():
            for path in tl_dir.rglob("*"):
                if path.is_file():
                    archive.write(path, path.relative_to(info.root))
        if support.exists():
            archive.write(support, support.relative_to(info.root))
    log(f"Yedek oluşturuldu: {target}")
    return target


def protect_runtime_cache(game_dir: Path) -> tuple[Path, bool]:
    cache_dir = game_dir / "cache"
    hidden = game_dir / "cache.renptr_backup"
    if hidden.exists():
        if not cache_dir.exists():
            hidden.replace(cache_dir)
        else:
            raise RuntimeError(
                "Önceki işlemden kalan Ren'Py cache yedeği bulundu: "
                f"{hidden}"
            )
    existed = cache_dir.exists()
    if existed:
        cache_dir.replace(hidden)
    return hidden, existed


def restore_runtime_cache(game_dir: Path, hidden: Path, existed: bool):
    cache_dir = game_dir / "cache"
    if not existed:
        return
    if not hidden.exists():
        raise RuntimeError("Ren'Py çalışma cache yedeği kayboldu.")
    if cache_dir.exists():
        shutil.rmtree(cache_dir)
    hidden.replace(cache_dir)


def generate_templates(info: GameInfo, log: LogFn = print):
    script_archives = [archive for archive in info.archives if archive.rpy_count]
    if not script_archives and not info.loose_rpy:
        if info.packed_rpyc or info.loose_rpyc:
            existing = info.tl_dir
            if existing.exists() and list(existing.rglob("*.rpy")):
                log("Mevcut derlenmiş-oyun Türkçe şablonları kullanılacak.")
                return existing
            return generate_compiled_templates(info, log)
        raise RuntimeError("Çevrilebilir Ren'Py betiği bulunamadı.")

    created: list[Path] = []
    hidden: list[tuple[Path, Path]] = []
    cache_hidden, cache_existed = protect_runtime_cache(info.game_dir)
    try:
        for archive in script_archives:
            log(f"Kaynaklar hazırlanıyor: {archive.path.name}")
            for raw_name, chunks in archive.entries.items():
                name = raw_name.replace("\\", "/")
                if not name.endswith(".rpy") or name.startswith("tl/"):
                    continue
                member = safe_archive_member(name)
                target = info.game_dir.joinpath(*member.parts)
                if not target.exists():
                    extract_entry(archive.path, chunks, target)
                    created.append(target)
            hidden_path = archive.path.with_suffix(
                archive.path.suffix + ".renptr_backup"
            )
            if hidden_path.exists():
                raise RuntimeError(
                    f"Önceki işlemden kalan arşiv yedeği var: {hidden_path}"
                )
            archive.path.replace(hidden_path)
            hidden.append((archive.path, hidden_path))
            # Betikler gizlenir ama aynı arşivdeki resim/ses/Live2D dosyaları yerinde kalır
            kept = write_asset_archive(hidden_path, archive.entries, archive.path)
            if kept:
                log(f"{archive.path.name}: {kept} görsel/ses dosyası oyun açılabilsin diye yerinde bırakıldı")

        command = [
            str(info.executable),
            ".",
            "translate",
            info.language,
            "--empty",
        ]
        log("Ren'Py Türkçe şablonları üretiyor...")
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        result = subprocess.run(
            command,
            cwd=info.root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=flags,
            timeout=900,
        )
        if result.stdout.strip():
            log(result.stdout.strip())
        if result.stderr.strip():
            log(result.stderr.strip())
        if result.returncode:
            raise RuntimeError(f"Ren'Py translate komutu başarısız: {result.returncode}")
        if info.tl_dir.exists():
            added = add_marked_strings(info.tl_dir, info.language,
                                       (p for p in info.game_dir.rglob("*.rpyc") if "tl" not in p.relative_to(info.game_dir).parts[:1]))
            if added:
                log(f"Ekranlardaki işaretsiz metinlerden {added} tanesi eklendi")
    finally:
        for original, hidden_path in reversed(hidden):
            if hidden_path.exists():
                hidden_path.replace(original)
        for source in created:
            compiled = Path(str(source) + "c")
            source.unlink(missing_ok=True)
            compiled.unlink(missing_ok=True)
        restore_runtime_cache(info.game_dir, cache_hidden, cache_existed)

    tl_dir = info.tl_dir
    files = list(tl_dir.rglob("*.rpy")) if tl_dir.exists() else []
    if not files:
        raise RuntimeError("Ren'Py Türkçe çeviri şablonu üretmedi.")
    log(f"Şablon hazır: {len(files)} dosya")
    return tl_dir


def generate_compiled_templates(info: GameInfo, log: LogFn = print):
    """
    Extracts translation nodes directly from RPYC AST data. It does not
    decompile or replace the game's executable scripts.
    """
    try:
        import rpycdec  # noqa: F401
    except ImportError as error:
        raise RuntimeError(
            "Bu oyun yalnızca .rpyc içeriyor ve rpycdec destek paketi eksik "
            "(pip install -r requirements.txt)."
        ) from error

    tl_dir = info.tl_dir
    with tempfile.TemporaryDirectory(prefix="renptr_compiled_") as temporary_name:
        temporary = Path(temporary_name)
        source_dir = temporary / "rpyc"
        output_dir = temporary / "output"
        source_dir.mkdir()
        output_dir.mkdir()
        extracted = 0

        for archive in info.archives:
            if not archive.rpyc_count:
                continue
            log(f"Derlenmiş betikler okunuyor: {archive.path.name}")
            for raw_name, chunks in archive.entries.items():
                name = raw_name.replace("\\", "/")
                if not name.endswith(".rpyc") or name.startswith("tl/"):
                    continue
                member = safe_archive_member(name)
                target = source_dir.joinpath(*member.parts)
                extract_entry(archive.path, chunks, target)
                extracted += 1

        for source in info.game_dir.rglob("*.rpyc"):
            relative = source.relative_to(info.game_dir)
            if "tl" in {part.lower() for part in relative.parts}:
                continue
            if source.name.lower() in {
                "zz_turkish_autoload.rpyc",
                "turkish_support.rpyc",
                f"zz_capri_{info.language.lower()}_autoload.rpyc",
            }:
                continue
            target = source_dir / relative
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                extracted += 1

        if not extracted:
            raise RuntimeError("Çıkarılabilecek RPYC betiği bulunamadı.")

        log(f"{extracted} RPYC içinden çeviri kimlikleri çıkarılıyor...")
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        command = [
            sys.executable,
            "-m",
            "rpycdec",
            "extract-translate",
            str(source_dir),
            "--output",
            str(output_dir),
            "--language",
            info.language,
            "--empty",
        ]
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=flags,
            timeout=900,
        )
        if result.returncode:
            tail = "\n".join((result.stdout + "\n" + result.stderr).splitlines()[-30:])
            raise RuntimeError(f"RPYC çeviri çıkarımı başarısız:\n{tail}")
        generated = output_dir / "tl" / info.language
        files = list(generated.rglob("*.rpy")) if generated.exists() else []
        if not files:
            raise RuntimeError("RPYC ayrıştırıcısı çeviri şablonu üretmedi.")
        tl_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(generated, tl_dir, dirs_exist_ok=True)
        repair_say_prefixes(tl_dir, log)
        log(f"Derlenmiş oyun şablonu: {len(files)} dosya")
        added = add_marked_strings(tl_dir, info.language, source_dir.rglob("*.rpyc"))
        if added:
            log(f"Ekranlardaki metinlerden {added} tanesi şablonda yoktu; eklendi")

    # The RPYC extractor handles game dialogue and strings. Ren'Py itself can
    # still generate engine/common strings without source RPY files.
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    result = subprocess.run(
        [
            str(info.executable),
            ".",
            "translate",
            info.language,
            "--empty",
            "--strings-only",
        ],
        cwd=info.root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=flags,
        timeout=900,
    )
    if result.returncode:
        log("Uyarı: Ren'Py ortak arayüz metinleri üretilemedi.")
    files = list(tl_dir.rglob("*.rpy"))
    log(f"Şablon hazır: {len(files)} dosya")
    return tl_dir


# Derlenmiş betikte çevrilebilir olarak işaretlenmiş metin: _("…") — ekran (screen) kodu kaynak metniyle saklanır
_MARKED = re.compile(rb'(?<![\w.])_\(\s*"((?:[^"\\\n]|\\.)*)"\s*\)')
_OLD = re.compile(r'^\s*old\s+"((?:[^"\\]|\\.)*)"', re.M)
MARKED_FILE = "capri_screen_strings.rpy"


# Pickle içindeki dizge: BINUNICODE (X + 4 bayt uzunluk) ya da SHORT_BINUNICODE (\x8c + 1 bayt); tırnakla başlayanlar
_PICKLED_QUOTED = re.compile(rb'(?:X(.{4})|\x8c(.))(?=["\'])', re.S)
_INNER_LITERAL = re.compile(r'(?<![\w.])(?:"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\')')


def _rpyc_body(data: bytes) -> bytes:
    """RPC2: yuva tablosu, 1. yuva zlib'li AST; eski biçim: doğrudan zlib."""
    body = b""
    try:
        if data.startswith(b"RENPY RPC2"):
            pos = 10
            while pos + 12 <= len(data):
                slot, start, length = struct.unpack("<III", data[pos:pos + 12])
                pos += 12
                if slot == 0:
                    break
                if slot == 1:
                    body = zlib.decompress(data[start:start + length])
                    break
        else:
            body = zlib.decompress(data)
    except (zlib.error, struct.error):
        return b""
    return body


def _py_string(literal: str) -> str | None:
    try:
        value = ast.literal_eval(literal)
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return None
    return value if isinstance(value, str) else None


def _renpy_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def rpyc_screen_strings(data: bytes, lang: str | None = None) -> list[str]:
    """_() ile işaretlenmemiş ama ekranda gösterilen metinler (strings dosyasındaki yazılışıyla).

    Ren'Py, ekrandaki her Text'i gösterirken çeviri tablosundan geçirir; bu yüzden tabloya eklenen fazladan bir giriş
    oyunun mantığını değiştirmez, yalnızca o metin ekranda görünürse çevirir. İki kanal:
      - bütünü tek bir dizge olan ifade (text "…", textbutton "…", label "…", tooltip "…"): etiket eşiği,
        büyük harfle başlayan kısa etiketler ya da cümleler
      - kodun içindeki dizge (renpy.notify("…"), Character(…, what="…")): yalnızca cümle eşiği"""
    import text_discovery as td
    lang = lang or td.DEFAULT_LANG
    body = _rpyc_body(data)
    out: list[str] = []

    def take(value: str | None, threshold: float) -> None:
        if not value or not re.search(r"[^\W\d_]", value):
            return
        score = td.sentence_score(value, lang)
        label = score >= td.LABEL and value[:1].isupper() and len(value.split()) <= 4 and "_" not in value
        if score >= threshold or (threshold < td.TEXT and label):
            escaped = _renpy_escape(value)
            if escaped not in out:
                out.append(escaped)

    for m in _PICKLED_QUOTED.finditer(body):
        size = struct.unpack("<I", m.group(1))[0] if m.group(1) is not None else m.group(2)[0]
        raw = body[m.end():m.end() + size]
        if len(raw) != size or not 2 <= size <= 4000:
            continue
        try:
            source = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if source[0] == source[-1]:
            take(_py_string(source), td.LABEL)
    text = body.decode("utf-8", errors="ignore")
    for lit in _INNER_LITERAL.finditer(text):
        if not text[max(0, lit.start() - 2):lit.start()].endswith("_("):   # işaretliler: rpyc_marked_strings
            take(_py_string(lit.group(0)), td.TEXT)
    return out


def rpyc_marked_strings(data: bytes) -> list[str]:
    """Bir .rpyc içindeki _("…") metinleri (kaynaktaki yazılışıyla)."""
    body = _rpyc_body(data)
    out = []
    for raw in _MARKED.findall(body):
        text = raw.decode("utf-8", errors="ignore")
        if re.search(r"[^\W\d_]", text) and text not in out:
            out.append(text)
    return out


def add_marked_strings(tl_dir: Path, language: str, rpyc_files) -> int:
    """Şablonun atladığı ekran metinlerini — _() ile işaretli olanlar (yardım ekranları, label _(…)) ve işaretsiz
    gösterilenler (rpyc_screen_strings) — ayrı bir strings dosyasına ekler. Şablonda zaten olanlar yazılmaz: Ren'Py
    aynı metnin ikinci çevirisini hata sayar."""
    existing = set()
    for path in Path(tl_dir).rglob("*.rpy"):
        if path.name != MARKED_FILE:
            existing.update(_OLD.findall(path.read_text(encoding="utf-8-sig", errors="replace")))
    missing: list[str] = []
    for rpyc in rpyc_files:
        try:
            data = Path(rpyc).read_bytes()
        except OSError:
            continue
        found = rpyc_marked_strings(data) + rpyc_screen_strings(data)
        missing += [text for text in found if text not in existing and text not in missing]
    target = Path(tl_dir) / MARKED_FILE
    if not missing:
        target.unlink(missing_ok=True)
        return 0
    body = "".join(f'    old "{text}"\n    new ""\n\n' for text in missing)
    target.write_text(f"# Capri: derlenmiş ekranlardaki metinler\n\ntranslate {language} strings:\n\n{body}",
                      encoding="utf-8")
    return len(missing)


def repair_say_prefixes(tl_dir: Path, log: LogFn = print) -> dict[str, int]:
    """Kaynak yorumdaki say yapısını çeviri satırına birebir geri yükler."""
    checked = 0
    repaired = 0
    files_changed = 0

    for path in tl_dir.rglob("*.rpy"):
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            lines = handle.readlines()
        changed = False
        in_strings = False

        for index, line in enumerate(lines):
            stripped_line = line.strip()
            if stripped_line.startswith("translate ") and "strings:" in stripped_line:
                in_strings = True
                continue
            elif stripped_line.startswith("translate ") and ":" in stripped_line:
                in_strings = False

            if in_strings:
                continue

            if line.lstrip().startswith(("#", "old ", "new ", "translate ")):
                continue
            ending = (
                "\r\n"
                if line.endswith("\r\n")
                else "\n"
                if line.endswith("\n")
                else ""
            )
            body = line[: -len(ending)] if ending else line
            target_match = last_literal_match(body)
            if not target_match:
                continue

            previous = index - 1
            while previous >= 0 and not lines[previous].strip():
                previous -= 1
            if previous < 0:
                continue
            stripped = lines[previous].lstrip()
            if not stripped.startswith("#"):
                continue
            if stripped.startswith(("# renptr_", "# TODO", "# game/")) or "renptr_source" in stripped:
                continue
            statement = stripped[1:]
            if statement.startswith(" "):
                statement = statement[1:]
            statement = statement.rstrip("\r\n")
            source_match = last_literal_match(statement)
            if not source_match:
                continue

            prefix_candidate = statement[: source_match.start()].strip()
            if not prefix_candidate or prefix_candidate.startswith("renptr_"):
                continue

            checked += 1
            indentation = body[: len(body) - len(body.lstrip())]
            expected = (
                indentation
                + statement[: source_match.start()]
                + target_match.group(1)
                + body[target_match.end() :]
            )
            if body != expected:
                lines[index] = expected + ending
                repaired += 1
                changed = True

        if changed:
            atomic_write_text(path, "".join(lines))
            files_changed += 1

    log(
        "Say statement koruması: "
        f"{checked} satır kontrol, {repaired} onarım, "
        f"{files_changed} dosya"
    )
    return {
        "checked": checked,
        "repaired": repaired,
        "files_changed": files_changed,
    }


def decode_literal(value: str) -> str:
    return ast.literal_eval(value)


def encode_literal(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def source_from_line(line: str) -> str | None:
    stripped = line.rstrip("\r\n")
    if stripped.lstrip().startswith("#"):
        position = stripped.index("#")
        stripped = stripped[:position] + stripped[position + 1 :]
    matches = list(QUOTED_ANY.finditer(stripped))
    if not matches:
        return None
    try:
        return decode_literal(matches[-1].group(1))
    except (SyntaxError, ValueError):
        return None


def last_literal_match(line: str):
    matches = list(QUOTED_ANY.finditer(line))
    return matches[-1] if matches else None


def can_skip_between_source_and_target(line: str) -> bool:
    stripped = line.strip()
    return (
        not stripped
        or stripped == "nvl clear"
        or stripped.startswith("nvl clear ")
        or stripped in {"window hide", "window show"}
        or stripped.startswith(("with ", "pause "))
    )


def find_source_before(lines: list[str], index: int) -> str | None:
    previous = index - 1
    while previous >= 0 and can_skip_between_source_and_target(lines[previous]):
        previous -= 1
    return source_from_line(lines[previous]) if previous >= 0 else None


TRANSLATE_HEADER = re.compile(r"^\s*translate\s+\S+\s+([^:]+):")


def restore_orphaned_translation_bytecode(
    game_dir: Path,
    log: LogFn = print,
) -> int:
    tl_root = game_dir / "tl"
    if not tl_root.exists():
        return 0
    restored = 0
    for backup in tl_root.rglob("*.rpyc.bak"):
        target = Path(str(backup)[:-4])
        if target.exists():
            continue
        backup.replace(target)
        restored += 1
    if restored:
        log(f"Hazır dil paketleri geri yüklendi: {restored} RPYC")
    return restored


def _decompile_language_sources(language_dir: Path, output_dir: Path):
    copied = set()
    for source in language_dir.rglob("*.rpy"):
        relative = source.relative_to(language_dir)
        target = output_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        copied.add(relative.as_posix().casefold())

    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    for compiled in language_dir.rglob("*.rpyc"):
        relative = compiled.relative_to(language_dir).with_suffix(".rpy")
        if relative.as_posix().casefold() in copied:
            continue
        destination = output_dir / relative.parent
        destination.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "rpycdec",
                "decompile",
                str(compiled),
                "--output",
                str(destination),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=flags,
            timeout=120,
        )
        if result.returncode:
            raise RuntimeError(
                f"İngilizce dil paketi okunamadı: {compiled.name}"
            )


def _translated_dialogue_map(source_dir: Path) -> dict[tuple[str, int], str]:
    mapped = {}
    for path in source_dir.rglob("*.rpy"):
        block = None
        ordinal = 0
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            lines = handle.readlines()
        for line in lines:
            header = TRANSLATE_HEADER.match(line)
            if header:
                block = header.group(1).strip()
                ordinal = 0
                continue
            if (
                not block
                or block == "strings"
                or line.lstrip().startswith(("#", "old ", "new "))
            ):
                continue
            match = last_literal_match(line.rstrip("\r\n"))
            if not match:
                continue
            try:
                mapped[(block, ordinal)] = decode_literal(match.group(1))
            except (SyntaxError, ValueError):
                pass
            ordinal += 1
    return mapped


def _translated_string_map(source_dir: Path) -> dict[str, str]:
    mapped = {}
    for path in source_dir.rglob("*.rpy"):
        block = None
        old = None
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            lines = handle.readlines()
        for line in lines:
            header = TRANSLATE_HEADER.match(line)
            if header:
                block = header.group(1).strip()
                old = None
                continue
            if block != "strings" or line.lstrip().startswith("#"):
                continue
            match = last_literal_match(line.rstrip("\r\n"))
            if not match:
                continue
            try:
                value = decode_literal(match.group(1))
            except (SyntaxError, ValueError):
                continue
            if line.lstrip().startswith("old "):
                old = value
            elif line.lstrip().startswith("new ") and old is not None:
                mapped[old] = value
                old = None
    return mapped


def overlay_english_dialogue_sources(
    tl_dir: Path,
    english_dir: Path,
    clear_targets: bool = False,
    log: LogFn = print,
    clear_dialogues: bool | None = None,
    clear_strings: bool | None = None,
) -> dict[str, int]:
    if not english_dir.exists():
        return {"matched": 0, "files": 0}
    if clear_dialogues is None:
        clear_dialogues = clear_targets
    if clear_strings is None:
        clear_strings = clear_targets
    with tempfile.TemporaryDirectory(prefix="renptr_english_") as temporary:
        extracted = Path(temporary)
        _decompile_language_sources(english_dir, extracted)
        english = _translated_dialogue_map(extracted)
        english_strings = _translated_string_map(extracted)

    matched = 0
    string_matched = 0
    changed_files = 0
    for path in tl_dir.rglob("*.rpy"):
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            lines = handle.readlines()
        block = None
        ordinal = 0
        changed = False
        for index, line in enumerate(lines):
            header = TRANSLATE_HEADER.match(line)
            if header:
                block = header.group(1).strip()
                ordinal = 0
                continue
            if (
                not block
                or block == "strings"
                or line.lstrip().startswith(("#", "old ", "new "))
            ):
                continue
            target = last_literal_match(line.rstrip("\r\n"))
            if not target:
                continue
            source = english.get((block, ordinal))
            ordinal += 1
            previous = index - 1
            while previous >= 0 and not lines[previous].strip():
                previous -= 1
            if previous < 0 or not lines[previous].lstrip().startswith("#"):
                continue
            if source is None:
                continue

            source_line = lines[previous]
            source_ending = (
                "\r\n"
                if source_line.endswith("\r\n")
                else "\n"
                if source_line.endswith("\n")
                else ""
            )
            source_body = (
                source_line[: -len(source_ending)] if source_ending else source_line
            )
            source_match = last_literal_match(source_body)
            if source_match:
                replacement = (
                    source_body[: source_match.start()]
                    + encode_literal(source)
                    + source_body[source_match.end():]
                    + source_ending
                )
                if replacement != source_line:
                    lines[previous] = replacement
                    changed = True

            if clear_dialogues:
                target_line = lines[index]
                target_ending = (
                    "\r\n"
                    if target_line.endswith("\r\n")
                    else "\n"
                    if target_line.endswith("\n")
                    else ""
                )
                target_body = (
                    target_line[: -len(target_ending)]
                    if target_ending
                    else target_line
                )
                target_match = last_literal_match(target_body)
                if target_match:
                    lines[index] = (
                        target_body[: target_match.start()]
                        + '""'
                        + target_body[target_match.end():]
                        + target_ending
                    )
                    changed = True
            matched += 1

        index = 0
        while index < len(lines):
            line = lines[index]
            if not line.lstrip().startswith("old "):
                index += 1
                continue
            old_match = last_literal_match(line.rstrip("\r\n"))
            if not old_match:
                index += 1
                continue
            try:
                old_value = decode_literal(old_match.group(1))
            except (SyntaxError, ValueError):
                index += 1
                continue
            english_value = english_strings.get(old_value)
            if english_value is None:
                index += 1
                continue
            new_index = index + 1
            while new_index < len(lines) and (
                not lines[new_index].strip()
                or lines[new_index].lstrip().startswith("#")
            ):
                new_index += 1
            if (
                new_index >= len(lines)
                or not lines[new_index].lstrip().startswith("new ")
            ):
                index += 1
                continue
            indentation = line[: len(line) - len(line.lstrip())]
            marker = indentation + "# renptr_source " + encode_literal(english_value) + "\n"
            marker_index = new_index - 1
            if (
                marker_index >= 0
                and lines[marker_index].lstrip().startswith("# renptr_source ")
            ):
                if lines[marker_index] != marker:
                    lines[marker_index] = marker
                    changed = True
            else:
                lines.insert(new_index, marker)
                new_index += 1
                changed = True

            if clear_strings:
                new_line = lines[new_index]
                ending = (
                    "\r\n"
                    if new_line.endswith("\r\n")
                    else "\n"
                    if new_line.endswith("\n")
                    else ""
                )
                body = new_line[: -len(ending)] if ending else new_line
                match = last_literal_match(body)
                if match:
                    replacement = (
                        body[: match.start()] + '""' + body[match.end():] + ending
                    )
                    if replacement != new_line:
                        lines[new_index] = replacement
                        changed = True
            string_matched += 1
            index = new_index + 1

        if changed:
            atomic_write_text(path, "".join(lines))
            changed_files += 1

    if matched:
        log(
            f"İngilizce dil paketi kaynak olarak eşleştirildi: "
            f"{matched} diyalog + {string_matched} arayüz metni / "
            f"{changed_files} dosya"
        )
    return {
        "matched": matched,
        "strings": string_matched,
        "files": changed_files,
    }


def _existing_string_olds(tl_dir: Path) -> set[str]:
    values = set()
    for path in tl_dir.rglob("*.rpy"):
        block = None
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            for line in handle:
                header = TRANSLATE_HEADER.match(line)
                if header:
                    block = header.group(1).strip()
                    continue
                if block != "strings" or not line.lstrip().startswith("old "):
                    continue
                match = last_literal_match(line.rstrip("\r\n"))
                if not match:
                    continue
                try:
                    values.add(decode_literal(match.group(1)))
                except (SyntaxError, ValueError):
                    pass
    return values


def _looks_translatable_ui_text(value: str) -> bool:
    text = value.strip()
    if text != value or len(text) < 2 or len(text) > 240:
        return False
    visible_text = PROTECTED.sub("", text).strip()
    if not visible_text:
        return False
    if not re.search(r"[^\W\d_]", text):
        return False
    if re.fullmatch(r"[A-Za-z0-9_./\\:-]+", text) and (
        "/" in text
        or "\\" in text
        or re.search(r"\.[A-Za-z0-9_]", text)      # dosya.uzantı, gui.button; "A-Alright." / "Aaah..." değil
        or text.casefold() in UI_TECHNICAL_WORDS
    ):
        return False
    if re.search(
        r"\.(?:png|jpe?g|webp|gif|bmp|rpyc?|rpymc?|ogg|mp3|wav|webm|mp4|ttf|otf|json)$",
        text,
        flags=re.IGNORECASE,
    ):
        return False
    lowered = text.casefold()
    if lowered in UI_TECHNICAL_WORDS:
        return False
    if lowered.startswith(("gui/", "images/", "audio/", "music/", "sfx/")):
        return False
    if re.fullmatch(r"[a-z_][a-z0-9_]*", text) and len(text) > 18:
        return False
    return True


def _string_literal_is_dict_key(line: str, match: re.Match) -> bool:
    tail = line[match.end():]
    return bool(re.match(r"\s*:", tail))


# Argüman olarak verilen metin (call show_line(..., text="…")): yalnızca adı ekran metni olanlar alınır;
# look="smile", bg="room" gibi görünüm/resim kodları çeviriye gönderilmez
_KEYWORD_BEFORE = re.compile(r"\b(\w+)\s*=\s*$")
_DISPLAY_KEYWORD = re.compile(
    r"text|title|message|msg|caption|tooltip|prompt|label|dialog|line|desc|hint|string|what|header|button|name|notify",
    re.IGNORECASE)


def _keyword_is_not_display(line: str, match: re.Match) -> bool:
    keyword = _KEYWORD_BEFORE.search(line[:match.start()])
    return bool(keyword) and not _DISPLAY_KEYWORD.search(keyword.group(1))


def _ui_literals_from_line(line: str) -> list[str]:
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return []
    visible_context = bool(UI_VISIBLE_CONTEXT.search(line) or UI_DATA_KEY.search(line))
    if not visible_context:
        return []
    values = []
    for match in QUOTED_ANY.finditer(line):
        if _string_literal_is_dict_key(line, match) or _keyword_is_not_display(line, match):
            continue
        try:
            value = decode_literal(match.group(1))
        except (SyntaxError, ValueError):
            continue
        if _looks_translatable_ui_text(value):
            values.append(value)
    return values


def _copy_source_scripts_for_ui_scan(info: GameInfo, output_dir: Path, log: LogFn):
    copied = 0
    compiled = 0

    for source in info.game_dir.rglob("*.rpy"):
        relative = source.relative_to(info.game_dir)
        if "tl" in {part.lower() for part in relative.parts}:
            continue
        target = output_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        copied += 1

    for archive in info.archives:
        for raw_name, chunks in archive.entries.items():
            name = raw_name.replace("\\", "/")
            if name.startswith("tl/"):
                continue
            if name.endswith(".rpy"):
                member = safe_archive_member(name)
                target = output_dir.joinpath(*member.parts)
                if not target.exists():
                    extract_entry(archive.path, chunks, target)
                    copied += 1
            elif name.endswith(".rpyc"):
                member = safe_archive_member(name)
                target = output_dir.joinpath(*member.parts)
                if not target.exists():
                    extract_entry(archive.path, chunks, target)
                    compiled += 1

    for source in info.game_dir.rglob("*.rpyc"):
        relative = source.relative_to(info.game_dir)
        if "tl" in {part.lower() for part in relative.parts}:
            continue
        if _is_support_script(source.name):
            continue
        target = output_dir / relative
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            compiled += 1

    if compiled:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        for path in list(output_dir.rglob("*.rpyc")):
            if path.with_suffix(".rpy").exists():
                continue
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "rpycdec",
                    "decompile",
                    str(path),
                    "--output",
                    str(path.parent),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=flags,
                timeout=120,
            )
            if result.returncode:
                continue
    log(f"Gelişmiş UI taraması kaynakları: {copied} RPY + {compiled} RPYC")


UI_STRING_LIMIT = 200_000   # eskiden 6000'di: diyaloğu argümanla veren oyunlarda satırların üçte ikisi dışarıda kalıyordu


def augment_ui_string_templates(
    info: GameInfo,
    tl_dir: Path,
    log: LogFn = print,
    limit: int = UI_STRING_LIMIT,
) -> dict[str, int]:
    """Screen/phone/task gibi arayüz metinleri için ek translate strings üretir. Bazı oyunlar diyaloğun tamamını
    bir yardımcıya argüman olarak verir (call show_line(..., text="…")): bunlar da burada toplanır, bu yüzden
    sınır diyalog sayısının çok üstündedir ve aşılırsa sessizce kesilmez, günlüğe yazılır."""
    target = tl_dir / "zz_renptr_ui_strings.rpy"
    target.unlink(missing_ok=True)
    existing = _existing_string_olds(tl_dir)
    found: collections.OrderedDict[str, str] = collections.OrderedDict()
    with tempfile.TemporaryDirectory(prefix="renptr_ui_scan_") as temporary:
        source_root = Path(temporary)
        _copy_source_scripts_for_ui_scan(info, source_root, log)
        for path in sorted(source_root.rglob("*.rpy")):
            try:
                with path.open("r", encoding="utf-8-sig", newline="") as handle:
                    lines = handle.readlines()
            except UnicodeDecodeError:
                continue
            for line_no, line in enumerate(lines, 1):
                for value in _ui_literals_from_line(line):
                    if value in existing or value in found:
                        continue
                    relative = path.relative_to(source_root).as_posix()
                    found[value] = f"{relative}:{line_no}"
                    if len(found) >= limit:
                        break
                if len(found) >= limit:
                    break
            if len(found) >= limit:
                break

    if not found:
        log("Gelişmiş UI taraması: eklenecek yeni arayüz metni bulunamadı.")
        return {"added": 0, "scanned": len(existing)}

    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Capri - ek arayüz/telefon/görev metinleri.\n",
        "# Bu dosya otomatik üretilir; oyun koduna dokunmadan strings çevirisi sağlar.\n",
        f"translate {tl_dir.name} strings:\n",
        "\n",
    ]
    for value, location in found.items():
        lines.append(f"    # renptr_ui_source {location}\n")
        lines.append(f"    old {encode_literal(value)}\n")
        lines.append('    new ""\n')
        lines.append("\n")
    atomic_write_text(target, "".join(lines))
    log(f"Gelişmiş UI taraması: {len(found)} ek arayüz metni şablona eklendi.")
    if len(found) >= limit:
        log(f"UYARI: Arayüz metni sınırına ({limit}) ulaşıldı; kalan metinler bu çeviriye girmedi.")
    return {"added": len(found), "scanned": len(existing), "truncated": len(found) >= limit}


PENDING_MARK = "  # capri:bekliyor"   # deneme çevirisinde henüz çevrilmeyen satır (sonraki çeviride çevrilir)


_LETTER = re.compile(r"[^\W\d_]")


def collect_empty_entries(root: Path, translated: dict | None = None):
    """(dosya, satır no, kaynak) listesi: boş ya da "bekliyor" işaretli çeviri satırları. translated (çeviri belleği)
    verilirse kaynağıyla birebir aynı yazılmış, en az üç sözcüklü ve bellekte hiç olmayan satırlar da alınır: eski
    sürümler çevrilemeyen satırı işaretsiz yazardı, dolu göründüğü için bir daha hiç denenmezdi. Modelin bilerek
    aynen bıraktığı satır bellektedir, yeniden sorulmaz."""
    entries = []
    unparsed = []
    for path in sorted(root.rglob("*.rpy")):
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            lines = handle.readlines()
        for index, line in enumerate(lines):
            if line.lstrip().startswith(("#", "old ")):
                continue
            body = line.rstrip("\r\n")
            pending = body.rstrip().endswith(PENDING_MARK.strip())
            if pending:
                body = body.rstrip()[: -len(PENDING_MARK.strip())].rstrip()
            target = last_literal_match(body)
            if not target:
                continue
            try:
                target_value = decode_literal(target.group(1))
            except (SyntaxError, ValueError):
                continue
            if target_value != "" and not pending:
                if translated is None or target_value.count(" ") < 2 or target_value in translated:
                    continue
                if find_source_before(lines, index) != target_value or not _LETTER.search(target_value):
                    continue
            source = find_source_before(lines, index)
            if source is None:
                unparsed.append((path, index + 1))
            else:
                entries.append((path, index, source))
    return entries, unparsed


def script_names(info: GameInfo) -> list[dict]:
    """Oyunun betik dosyaları (açık ve RPA içindeki; çeviri ve Capri dosyaları hariç): {name, size}. name uzantısız,
    game klasörüne göre göreli yoldur; Ren'Py çeviri şablonunu aynı adla (tl/<dil>/<name>.rpy) üretir. Kaynağı
    (.rpy) varsa onun boyutu, yoksa derlenmiş (.rpyc) dosyanınki verilir."""
    found: dict[str, tuple[int, int]] = {}            # ad → (öncelik: rpy 0 / rpyc 1, boyut)

    def add(rel: str, size: int) -> None:
        rel = rel.replace("\\", "/").lstrip("/")
        if rel.lower().startswith(("tl/", "renpy/")) or _is_support_script(rel.rsplit("/", 1)[-1]):
            return
        stem, _dot, ext = rel.rpartition(".")
        rank = 0 if ext.lower() == "rpy" else 1
        if stem and (stem not in found or rank < found[stem][0]):
            found[stem] = (rank, size)

    for ext in ("*.rpy", "*.rpyc"):
        for path in info.game_dir.rglob(ext):
            try:
                add(path.relative_to(info.game_dir).as_posix(), path.stat().st_size)
            except (OSError, ValueError):
                continue
    for archive in info.archives:
        for name, chunks in archive.entries.items():
            if str(name).lower().endswith((".rpy", ".rpyc")):
                try:
                    size = sum(int(chunk[1]) for chunk in chunks)
                except (TypeError, ValueError, IndexError):
                    size = 0
                add(str(name), size)
    return [{"name": name, "size": size} for name, (_rank, size) in sorted(found.items(), key=lambda x: x[0].lower())]


def sources_outside(entries, tl_dir: Path, chosen: set[str], known: set[str]) -> set[str]:
    """Seçilmeyen betik dosyalarının şablonlarında kalan kaynak satırlar (seçilen bir dosyada da geçenler hariç).
    Oyunun betiklerine karşılık gelmeyen şablonlar (Ren'Py'nin ortak arayüz metinleri gibi) hep çevrilir."""
    outside, inside = set(), set()
    for path, _index, source in entries:
        try:
            name = Path(path).relative_to(tl_dir).with_suffix("").as_posix()
        except ValueError:
            name = ""
        (outside if name in known and name not in chosen else inside).add(source)
    return outside - inside


_SAY_WHO = re.compile(r"^\s*([A-Za-z_]\w*)\b")
_NOT_SPEAKERS = {"old", "new", "voice", "extend", "nvl", "window", "show", "hide", "scene", "play", "stop", "queue",
                 "with", "pause", "call", "jump", "return", "if", "elif", "else", "python", "renpy", "translate"}


def entry_speakers(entries, character_names: dict[str, str] | None) -> dict[str, str]:
    """{kaynak satır: konuşan karakterin adı}. Hedef satırın başındaki değişken (e "...") tanımlı karakter adına
    çevrilir; anlatıcı satırları ve adı köşeli parantezli (değişken) karakterler atlanır. Aynı satırı farklı
    karakterler söylüyorsa ilk konuşan alınır."""
    if not character_names:
        return {}
    speakers: dict[str, str] = {}
    lines_of: dict = {}
    for path, index, source in entries:
        if source in speakers:
            continue
        lines = lines_of.get(path)
        if lines is None:
            try:
                lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
            except OSError:
                lines = []
            lines_of[path] = lines
        if index >= len(lines):
            continue
        match = _SAY_WHO.match(lines[index])
        if not match or match.group(1) in _NOT_SPEAKERS:
            continue
        name = character_names.get(match.group(1))
        if name and "[" not in name and "{" not in name and len(name) <= 40:
            speakers[source] = name
    return speakers


def mask_text(text: str):
    values = []

    def replace(match):
        values.append(match.group(0))
        return f"XPH{len(values) - 1:03d}X"

    return PROTECTED.sub(replace, text), values


def unmask_text(text: str, values: list[str]) -> str | None:
    found = [int(value) for value in MASK.findall(text)]
    if sorted(found) != list(range(len(values))) or len(found) != len(values):
        return None
    for index, value in enumerate(values):
        text = text.replace(f"XPH{index:03d}X", value)
    return text


_RAW_BREAKS = ("\r\n", "\r", "\n")


def protected_content_valid(source: str, target: str, ignore_breaks: bool = False) -> bool:
    """Etiketler, yer tutucular ve satır sonları aynen korunmuş mu. ignore_breaks: çıplak satır sonları sayılmaz
    (satırları yeniden kaydırılan kısaltma düzeltmeleri)."""
    if not isinstance(source, str):
        source = str(source) if source is not None else ""
    if not isinstance(target, str):
        target = str(target) if target is not None else ""

    def tokens(text: str) -> collections.Counter:
        return collections.Counter(t for t in PROTECTED.findall(text) if not (ignore_breaks and t in _RAW_BREAKS))

    return tokens(source) == tokens(target) and not re.search(r"XPH\d", target, flags=re.IGNORECASE)



OUTER_TAG_START = re.compile(r"^(\s*(?:\{[^{}\r\n]+\})+)(.*)$", re.DOTALL)
OUTER_TAG_END = re.compile(
    r"^(.*?)((\s*\{(?:/[^{}\r\n]+|nw|fast|w(?:\=[^}]*)?|p(?:\=[^}]*)?)\})+\s*)$",
    re.DOTALL,
)


def extract_outer_tags(text: str) -> tuple[str, str, str]:
    leading = ""
    trailing = ""
    m_start = OUTER_TAG_START.match(text)
    if m_start:
        leading = m_start.group(1)
        text = m_start.group(2)
    m_end = OUTER_TAG_END.match(text)
    if m_end:
        trailing = m_end.group(2)
        text = m_end.group(1)
    return leading, text, trailing


def _case_preserving_replace(match: re.Match, target: str) -> str:
    word = match.group(0)
    if word.isupper():
        return target.upper()
    if word[0].isupper():
        return target.capitalize()
    return target.lower()


BUILTIN_EN_PRE_REPLACEMENTS = [
    (re.compile(r"\bpussy\b", re.I), lambda m: _case_preserving_replace(m, "vagina")),
    (re.compile(r"\bcunt\b", re.I), lambda m: _case_preserving_replace(m, "vagina")),
    (re.compile(r"\bcock\b", re.I), lambda m: _case_preserving_replace(m, "penis")),
    (re.compile(r"\bdick\b", re.I), lambda m: _case_preserving_replace(m, "penis")),
    (re.compile(r"\bcum\s+(aunt|mom|sister|mother|stepmom|babe|girl|lady|bro|brother)\b", re.I), r"cum, \1"),
    (re.compile(r"\bmy cum\b", re.I), lambda m: _case_preserving_replace(m, "my semen")),
    (re.compile(r"\bwith my cum\b", re.I), lambda m: _case_preserving_replace(m, "with my semen")),
    (re.compile(r"\b(?:I'm|I am)\s+gonna\s+cum\b", re.I), "I am going to ejaculate"),
    (re.compile(r"\b(?:I will|I'll)\s+cum\b", re.I), "I will ejaculate"),
    (re.compile(r"\bgoing to cum\b", re.I), "going to ejaculate"),
    (re.compile(r"\bto cum\b", re.I), "to ejaculate"),
    (re.compile(r"\bwant to cum\b", re.I), "want to ejaculate"),
    (re.compile(r"\bgonna cum\b", re.I), "going to ejaculate"),
]

BUILTIN_TR_POST_REPLACEMENTS = [
    (re.compile(r"\beskisiyor\b", re.I), lambda m: _case_preserving_replace(m, "eskimiyor")),
    (re.compile(r"\beskisiyecek\b", re.I), lambda m: _case_preserving_replace(m, "eskiyecek")),
    (re.compile(r"\beskisidi\b", re.I), lambda m: _case_preserving_replace(m, "eskidi")),
    (re.compile(r"\b(?:vagina|vajina)s[ıi]na\s+siktir\b", re.I), lambda m: _case_preserving_replace(m, "amını sik")),
    (re.compile(r"\b(?:vagina|vajina)s[ıi]n[ıi]\s+kullan\b", re.I), lambda m: _case_preserving_replace(m, "amını kullan")),
    (re.compile(r"\b(?:vaginine|vajinine)\s+de\b", re.I), lambda m: _case_preserving_replace(m, "amına da")),
    (re.compile(r"\b(?:vaginim|vajinim|vaginam|vajinam)de\b", re.I), lambda m: _case_preserving_replace(m, "amımda")),
    (re.compile(r"\b(?:vaginim|vajinim|vaginam|vajinam)[ıi]\b", re.I), lambda m: _case_preserving_replace(m, "amımı")),
    (re.compile(r"\b(?:vaginim|vajinim|vaginam|vajinam)e\b", re.I), lambda m: _case_preserving_replace(m, "amıma")),
    (re.compile(r"\b(?:vaginim|vajinim|vaginam|vajinam)\b", re.I), lambda m: _case_preserving_replace(m, "amım")),
    (re.compile(r"\b(?:vagina|vajina)s[ıi]na\b", re.I), lambda m: _case_preserving_replace(m, "amına")),
    (re.compile(r"\b(?:vagina|vajina)s[ıi]n[ıi]\b", re.I), lambda m: _case_preserving_replace(m, "amını")),
    (re.compile(r"\b(?:vagina|vajina)s[ıi]nda\b", re.I), lambda m: _case_preserving_replace(m, "amında")),
    (re.compile(r"\b(?:vaginine|vajinine)\b", re.I), lambda m: _case_preserving_replace(m, "amına")),
    (re.compile(r"\b(?:vagina|vajina)\b", re.I), lambda m: _case_preserving_replace(m, "am")),
    (re.compile(r"\bpenisimi\b", re.I), lambda m: _case_preserving_replace(m, "sikimi")),
    (re.compile(r"\bpenisime\b", re.I), lambda m: _case_preserving_replace(m, "sikime")),
    (re.compile(r"\bpenisinde\b", re.I), lambda m: _case_preserving_replace(m, "sikinde")),
    (re.compile(r"\bpenisini\b", re.I), lambda m: _case_preserving_replace(m, "sikini")),
    (re.compile(r"\bpenisine\b", re.I), lambda m: _case_preserving_replace(m, "sikine")),
    (re.compile(r"\bpenisim\b", re.I), lambda m: _case_preserving_replace(m, "sikim")),
    (re.compile(r"\bpenis\b", re.I), lambda m: _case_preserving_replace(m, "sik")),
    (re.compile(r"\bspermimle kapataca[gğ][ıi]m\b", re.I), lambda m: _case_preserving_replace(m, "dölümle kaplayacağım")),
    (re.compile(r"^I\s+şimdi\b", re.I), "Şimdi"),
    (re.compile(r"^I\s+(artık|hemen|biraz|daha|şurada|burada)\b", re.I), r"\1"),
]


def load_terms_rules(terms_path: Path | None = None) -> tuple[list, list]:
    en_pre = list(BUILTIN_EN_PRE_REPLACEMENTS)
    tr_post = list(BUILTIN_TR_POST_REPLACEMENTS)
    if terms_path is None:
        from paths import APP_DIR
        terms_path = APP_DIR / "data" / "terms.json"
    if terms_path.exists():
        try:
            data = json.loads(terms_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                custom_en = data.get("en_pre", {})
                if isinstance(custom_en, dict):
                    for k, v in custom_en.items():
                        en_pre.insert(0, (re.compile(rf"\b{re.escape(k)}\b", re.I), lambda m, t=v: _case_preserving_replace(m, t)))
                custom_tr = data.get("tr_post", {})
                if isinstance(custom_tr, dict):
                    for k, v in custom_tr.items():
                        tr_post.insert(0, (re.compile(rf"\b{re.escape(k)}\b", re.I), lambda m, t=v: _case_preserving_replace(m, t)))
        except (OSError, json.JSONDecodeError):
            pass
    return en_pre, tr_post


def preprocess_source_text(text: str, en_pre: list | None = None) -> str:
    rules = en_pre if en_pre is not None else BUILTIN_EN_PRE_REPLACEMENTS
    for pattern, repl in rules:
        text = pattern.sub(repl, text)
    return text


def postprocess_turkish_text(text: str, tr_post: list | None = None) -> str:
    rules = tr_post if tr_post is not None else BUILTIN_TR_POST_REPLACEMENTS
    for pattern, repl in rules:
        text = pattern.sub(repl, text)
    return text


def load_glossary(path: Path | None) -> dict[str, str]:
    glossary = dict(BUILTIN_GLOSSARY)
    if path and path.exists():
        custom = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(custom, dict):
            raise ValueError("glossary.json bir JSON nesnesi olmalı.")
        glossary.update({str(key): str(value) for key, value in custom.items()})
    return glossary


@dataclass
class QualityEntry:
    path: Path
    index: int
    source: str
    draft: str
    speaker: str
    previous: list[str]
    following: str


def collect_quality_entries(tl_dir: Path) -> list[QualityEntry]:
    entries = []
    for path in sorted(tl_dir.rglob("*.rpy")):
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            lines = handle.readlines()
        raw_entries = []
        for index, line in enumerate(lines):
            if line.lstrip().startswith(("#", "old ", "translate ")):
                continue
            target_match = last_literal_match(line.rstrip("\r\n"))
            if not target_match:
                continue
            previous = index - 1
            while previous >= 0 and not lines[previous].strip():
                previous -= 1
            if previous < 0 or not lines[previous].lstrip().startswith("#"):
                continue
            statement = lines[previous].lstrip()[1:].lstrip().rstrip("\r\n")
            source_match = last_literal_match(statement)
            if not source_match:
                continue
            try:
                source = decode_literal(source_match.group(1))
                draft = decode_literal(target_match.group(1))
            except (SyntaxError, ValueError):
                continue
            prefix = statement[: source_match.start()].strip()
            speaker = prefix.split()[0] if prefix else "Anlatıcı"
            raw_entries.append((index, source, draft, speaker))

        for position, (index, source, draft, speaker) in enumerate(raw_entries):
            if not source or not draft or not re.search(r"[^\W\d_]", source):
                continue
            previous_text = [
                value[1] for value in raw_entries[max(0, position - 3):position]
            ]
            following = (
                raw_entries[position + 1][1]
                if position + 1 < len(raw_entries)
                else ""
            )
            entries.append(
                QualityEntry(
                    path=path,
                    index=index,
                    source=source,
                    draft=draft,
                    speaker=speaker,
                    previous=previous_text,
                    following=following,
                )
            )
    return entries


def quality_cache_key(entry: QualityEntry, tl_dir: Path) -> str:
    payload = {
        "file": entry.path.relative_to(tl_dir).as_posix(),
        "source": entry.source,
        "speaker": entry.speaker,
        "previous": entry.previous,
        "following": entry.following,
        "editor": 2,
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def parse_editor_json(text: str) -> dict[int, str]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("[")
    end = text.rfind("]")
    payload = None
    if start >= 0 and end >= start:
        try:
            payload = json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass
    if payload is None:
        # Recover complete objects from an otherwise truncated response.
        payload = []
        decoder = json.JSONDecoder()
        cursor = 0
        while cursor < len(text):
            object_start = text.find("{", cursor)
            if object_start < 0:
                break
            try:
                item, consumed = decoder.raw_decode(text[object_start:])
            except json.JSONDecodeError:
                cursor = object_start + 1
                continue
            if isinstance(item, dict):
                payload.append(item)
            cursor = object_start + consumed
    result = {}
    if not isinstance(payload, list):
        return result
    for item in payload:
        if not isinstance(item, dict):
            continue
        identifier = item.get("id")
        translated = item.get("tr")
        if isinstance(identifier, int) and isinstance(translated, str):
            result[identifier] = translated.strip()
    return result


def english_residue_ratio(text: str) -> float:
    plain = PROTECTED.sub(" ", text)
    words = re.findall(r"[A-Za-z]{2,}", plain.lower())
    if not words:
        return 0.0
    common = {
        "the", "and", "you", "your", "this", "that", "what", "with",
        "have", "not", "are", "was", "were", "but", "for", "from",
        "she", "they", "them", "her", "his", "can", "could", "would",
        "should", "there", "here", "about", "know", "want", "like",
        "really", "then", "when", "where", "why", "how", "only",
        "still", "because", "been", "will", "into",
    }
    return sum(word in common for word in words) / len(words)


def editor_candidate_valid(
    source: str,
    draft: str,
    candidate: str,
    speaker: str = "",
    following: str = "",
    *,
    rewrite_ok: bool = False,
) -> bool:
    """rewrite_ok: belirli bir sorun (ör. kutuya sığmama) için istenen düzeltme; taslaktan belirgin biçimde kısalması
    ya da değişmesi beklenir, benzerlik/uzunluk oranı denetimi atlanır."""
    if not candidate or not protected_content_valid(source, candidate, ignore_breaks=rewrite_ok):
        return False
    lowered = candidate.lower()
    refusal_markers = (
        "yardımcı olamam",
        "bu içeriği çeviremem",
        "bu talebi yerine getiremem",
        "i can't assist",
        "i cannot assist",
    )
    if any(marker in lowered for marker in refusal_markers):
        return False
    source_plain = PROTECTED.sub("", source).strip()
    draft_plain = PROTECTED.sub("", draft).strip()
    candidate_plain = PROTECTED.sub("", candidate).strip()
    draft_residue = english_residue_ratio(draft)
    candidate_residue = english_residue_ratio(candidate)
    needs_retranslation = (
        source_plain.casefold() == draft_plain.casefold()
        or draft_residue >= 0.15
    )
    if source_plain:
        ratio = len(candidate_plain) / max(1, len(source_plain))
        if ratio < 0.22 or ratio > 3.2:
            return False
    if draft_plain:
        draft_ratio = len(candidate_plain) / max(1, len(draft_plain))
        similarity = difflib.SequenceMatcher(
            None,
            draft_plain.casefold(),
            candidate_plain.casefold(),
        ).ratio()
        if not needs_retranslation and not rewrite_ok and (
            draft_ratio < 0.65 or draft_ratio > 1.40 or similarity < 0.78
        ):
            return False
    if needs_retranslation and candidate_plain.casefold() != draft_plain.casefold():
        if candidate_residue >= draft_residue:
            return False
    speaker_marker = speaker.strip()
    if (
        speaker_marker
        and speaker_marker.casefold() not in {"anlatıcı", "narrator"}
        and re.match(
            rf"^\s*(?:\*{re.escape(speaker_marker)}\*|"
            rf"{re.escape(speaker_marker)}\s*:)",
            candidate,
            flags=re.IGNORECASE,
        )
        and not re.match(
            rf"^\s*(?:\*{re.escape(speaker_marker)}\*|"
            rf"{re.escape(speaker_marker)}\s*:)",
            draft,
            flags=re.IGNORECASE,
        )
    ):
        return False
    following_plain = PROTECTED.sub("", following).strip()
    if (
        following_plain
        and len(following_plain) <= 24
        and following_plain.casefold() in candidate_plain.casefold()
        and following_plain.casefold() not in draft_plain.casefold()
        and following_plain.casefold() not in source_plain.casefold()
    ):
        return False
    if candidate_residue > draft_residue + 0.15:
        return False
    return True


def quality_entry_needs_edit(entry: QualityEntry) -> bool:
    source = PROTECTED.sub("", entry.source).strip()
    draft = PROTECTED.sub("", entry.draft).strip()
    if not source or not draft:
        return False
    length_ratio = len(draft) / max(1, len(source))
    return (
        source.casefold() == draft.casefold()
        or english_residue_ratio(entry.draft) >= 0.15
        or length_ratio < 0.58
        or length_ratio > 1.70
    )


def write_quality_replacements(resolved: dict[tuple[Path, int], str]):
    by_file = collections.defaultdict(dict)
    for (path, index), value in resolved.items():
        by_file[path][index] = value
    for path, replacements in by_file.items():
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            lines = handle.readlines()
        changed_file = False
        for index, value in replacements.items():
            raw = lines[index]
            ending = "\r\n" if raw.endswith("\r\n") else "\n" if raw.endswith("\n") else ""
            body = raw[: -len(ending)] if ending else raw
            target = last_literal_match(body)
            if not target:
                continue
            replacement = (
                body[: target.start()]
                + encode_literal(value)
                + body[target.end():]
                + ending
            )
            if replacement != raw:
                lines[index] = replacement
                changed_file = True
        if changed_file:
            atomic_write_text(path, "".join(lines))


CACHE_FLUSH_INTERVAL = 5.0  # saniye; önbellek en fazla bu aralıkla diske yazılır


def _write_cache_file(cache: dict[str, str], cache_path: Path, skip: set[str] | None = None) -> None:
    """Önbelleği atomik olarak (geçici dosya + replace) diske yazar."""
    data = {k: v for k, v in cache.items() if k not in skip} if skip else cache
    atomic_write_text(cache_path, json.dumps(data, ensure_ascii=False))


QUALITY_SYSTEM_TR = (
    "Sen deneyimli bir video oyunu / görsel roman yerelleştirme editörüsün. Her öğede İngilizce kaynak ('en'), "
    "Türkçe taslak çeviri ('tr'), konuşan karakter ('speaker') ve önceki satırlar ('context') var.\n"
    "Görevin taslağı düzeltmek: anlam hataları, çevrilmeden kalan İngilizce, doğal olmayan veya robotik ifadeler, "
    "karakterin konuşma tarzına ve önceki satırlara uymayan hitap.\n"
    "Kurallar: {i}, [mc], {color=...} gibi etiketleri ve değişkenleri harfi harfine koru. İyi olan taslağı "
    "gereksiz yere değiştirme. Konuşmacı adını cümleye ekleme. Sansür yapma. Öğede 'issue' alanı varsa tam olarak o "
    "sorunu düzelt (ör. karakter sınırı verilmişse anlamı koruyarak o sınıra sığacak kadar kısalt).\n"
    "YALNIZCA şu biçimde geçerli JSON dizi döndür: [{\"id\": 0, \"tr\": \"düzeltilmiş çeviri\"}, ...]"
)


def quality_system(target_lang: str = "tr") -> str:
    """Kalite editörü talimatı; Türkçe dışındaki dillerde İngilizce yazılır (model dili daha iyi izler)."""
    if target_lang == "tr":
        return QUALITY_SYSTEM_TR
    from languages import SUPPORTED_LANGUAGES
    language = SUPPORTED_LANGUAGES.get(target_lang)
    name = language.name_en if language else target_lang
    return (
        "You are an experienced video game localization editor. Each item has the English source ('en'), a draft "
        f"{name} translation ('tr'), the speaking character ('speaker') and previous lines ('context').\n"
        f"Fix the draft: meaning errors, untranslated English, unnatural or robotic {name}, and tone that does not fit the "
        "character or the previous lines.\n"
        "Rules: keep tags and variables such as {i}, [mc], {color=...}, \\C[1] exactly. Do not change a draft that is "
        "already good. Do not add the speaker's name to the sentence. Do not censor. If an item has an 'issue' field, fix "
        "exactly that problem (e.g. when a character limit is given, shorten it to fit while keeping the meaning).\n"
        'Return ONLY a valid JSON array in this form: [{"id": 0, "tr": "corrected translation"}, ...]'
    )


def quality_edit_pairs(
    sources: list[str],
    translations: dict[str, str],
    complete: Callable[[str, str], str],
    target_lang: str = "tr",
    log: LogFn = print,
    progress: ProgressFn | None = None,
    extra_instruction: str = "",
    batch_size: int = 20,
    issues: dict[str, str] | None = None,
    order: list[str] | None = None,
) -> dict[str, str]:
    """
    Ren'Py dışındaki motorlar için kalite editörü: sorunlu taslaklar (çevrilmemiş, İngilizce kalıntılı, boyu tutarsız)
    oyundaki sıralarıyla, önceki iki satır bağlam olarak gönderilir. Yalnızca doğrulamadan geçen düzeltmeler döner.
    issues: {kaynak: sorun açıklaması} verilirse yalnızca bu satırlar, sorunlarıyla birlikte gönderilir (editördeki
    "incelenmeli" satırlar). order: bağlam için satırların oyundaki sırası (verilmezse sources).
    """
    system = quality_system(target_lang) + (f"\n\n{extra_instruction}" if extra_instruction else "")
    order = order if order is not None else sources
    position = {s: i for i, s in enumerate(order)}
    entries = []
    for index, source in enumerate(sources):
        draft = translations.get(source) or (source if issues and source in issues else None)
        if draft:
            at = position.get(source, index)
            entry = QualityEntry(Path("."), index, source, draft, "", order[max(0, at - 2):at], "")
            if (issues and source in issues) or (not issues and quality_entry_needs_edit(entry)):
                entries.append(entry)
    log(f"Kalite editörü: {len(sources)} satır · düzeltme adayı {len(entries)}")
    edits: dict[str, str] = {}
    for start in range(0, len(entries), batch_size):
        chunk = entries[start:start + batch_size]
        payload = [{"id": n, "speaker": "", "context": e.previous, "en": e.source, "tr": e.draft,
                    **({"issue": issues[e.source]} if issues and e.source in issues else {})} for n, e in enumerate(chunk)]
        try:
            parsed = parse_editor_json(complete(system, json.dumps(payload, ensure_ascii=False)))
        except Exception as exc:
            log(f"Kalite editörü uyarısı: {exc}")
            parsed = {}
        for n, entry in enumerate(chunk):
            candidate = parsed.get(n)
            if candidate and "\r\n" in entry.draft:          # model satır sonunu "\n" yazar; oyunun biçimi korunur
                candidate = re.sub(r"\r?\n", "\r\n", candidate)
            if candidate and candidate != entry.draft and editor_candidate_valid(
                    entry.source, entry.draft, candidate, "", "", rewrite_ok=bool(issues)):
                edits[entry.source] = candidate
        if progress:
            progress(min(start + batch_size, len(entries)), len(entries))
    log(f"Kalite editörü: {len(edits)} satır düzeltildi.")
    return edits


def quality_edit_with_llm(
    tl_dir: Path,
    cache_path: Path,
    complete: Callable[[str, str], str],
    log: LogFn = print,
    progress: ProgressFn | None = None,
    extra_instruction: str = "",
    batch_size: int = 20,
    only_flagged: bool = True,
    target_lang: str = "tr",
) -> dict[str, int]:
    """
    Kalite editörü: Türkçe taslakları bağlamıyla (konuşmacı + önceki satırlar) bir sohbet modeline
    gönderip düzeltir. `complete(system, user) -> str` herhangi bir sağlayıcı olabilir. Öneriler
    `editor_candidate_valid` ile doğrulanır; etiketi bozan veya taslaktan aşırı sapan öneri uygulanmaz.
    """
    entries = collect_quality_entries(tl_dir)
    candidates = [e for e in entries if quality_entry_needs_edit(e)] if only_flagged else entries
    quality_path = cache_path.with_name(cache_path.stem + "_quality.json")
    try:
        qcache: dict[str, str] = json.loads(quality_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        qcache = {}
    system = quality_system(target_lang) + (f"\n\n{extra_instruction}" if extra_instruction else "")
    resolved: dict[tuple[Path, int], str] = {}
    source_updates: dict[str, str] = {}
    pending = []
    for entry in candidates:
        key = quality_cache_key(entry, tl_dir)
        if key in qcache:
            value = qcache[key]
            if value != entry.draft and editor_candidate_valid(entry.source, entry.draft, value, entry.speaker, entry.following):
                resolved[(entry.path, entry.index)] = value
            continue
        pending.append((key, entry))
    log(f"Kalite editörü: {len(entries)} satır · düzeltme adayı {len(candidates)} · modele gidecek {len(pending)}")
    edited = rejected = 0

    def flush():
        atomic_write_text(quality_path, json.dumps(qcache, ensure_ascii=False))

    for start in range(0, len(pending), batch_size):
        chunk = pending[start:start + batch_size]
        payload = [{"id": n, "speaker": e.speaker, "context": e.previous[-2:], "en": e.source, "tr": e.draft}
                   for n, (_, e) in enumerate(chunk)]
        try:
            parsed = parse_editor_json(complete(system, json.dumps(payload, ensure_ascii=False)))
        except Exception as exc:
            log(f"Kalite editörü uyarısı: {exc}")
            parsed = {}
        for n, (key, entry) in enumerate(chunk):
            candidate = parsed.get(n)
            if candidate and candidate != entry.draft and editor_candidate_valid(
                    entry.source, entry.draft, candidate, entry.speaker, entry.following):
                resolved[(entry.path, entry.index)] = candidate
                source_updates[entry.source] = candidate
                qcache[key] = candidate
                edited += 1
            elif n in parsed:
                qcache[key] = entry.draft
                rejected += candidate is not None and candidate != entry.draft
        flush()
        if progress:
            progress(min(start + batch_size, len(pending)), len(pending))
    write_quality_replacements(resolved)
    if source_updates and cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
            cache.update(source_updates)
            _write_cache_file(cache, cache_path)
        except (OSError, ValueError):
            pass
    log(f"Kalite editörü: {edited} satır düzeltildi, {rejected} öneri doğrulamadan geçemedi, {len(resolved)} satır yazıldı.")
    return {"checked": len(entries), "candidates": len(candidates), "edited": edited,
            "rejected": rejected, "applied": len(resolved)}


def load_gemini_api_keys() -> list[str]:
    try:  # Güvenli depo (Windows Kimlik Bilgisi Yöneticisi) + ayar dosyası
        from providers import load_provider_config
        keys = [k for k in load_provider_config().gemini_keys if k.strip()]
        if keys:
            return keys
    except Exception:
        pass
    candidates = [
        Path("gemini_api_key.txt"),
        __import__("paths").APP_DIR / "gemini_api_key.txt",
        Path("c:/RenPyTurkce/gemini_api_key.txt"),
        Path("C:/TurkceCeviri/gemini_api_key.txt"),
    ]
    for p in candidates:
        if p.exists():
            try:
                raw = p.read_text(encoding="utf-8").strip()
                keys = [k.strip() for k in raw.replace(",", "\n").splitlines() if k.strip() and not k.strip().startswith("#")]
                if keys:
                    return keys
            except OSError:
                continue
    return []

def load_gemini_api_key() -> str:
    keys = load_gemini_api_keys()
    return keys[0] if keys else ""


def translate_with_gemini(
    missing: list[str],
    cache: dict[str, str],
    cache_path: Path,
    api_key: str,
    log: LogFn = print,
    progress: ProgressFn | None = None,
    target_lang: str = "tr",
    source_lang: str = "en",
    game_engine: str = "Ren'Py Visual Novel",
    failed_out: set[str] | None = None,
    max_workers: int | None = None,
    extra_instruction: str = "",
    protected: "re.Pattern | None" = None,
    speakers: dict[str, str] | None = None,
) -> int:
    """protected: oyun motorunun etiket kuralı. Verilmezse Ren'Py kuralı kullanılır (köşeli parantez = değişken);
    RPG Maker / Unity gibi motorlarda köşeli parantez sıradan metindir, kendi kurallarıyla denetlenmeleri gerekir.
    speakers: {kaynak satır: konuşan karakter}; partideki konuşmacılar talimata not olarak eklenir (liste değişmez)."""
    if not missing:
        return 0
    if protected is None:
        tags_ok = protected_content_valid
    else:
        from engine_common import protected_content_valid as _engine_tags_ok
        tags_ok = lambda source, target: _engine_tags_ok(source, target, protected)  # noqa: E731

    log(f"Yapay Zeka (Gemini Flash) ile {len(missing)} benzersiz satır çevriliyor... [Hedef: {target_lang}]")

    try:
        from languages import build_system_instruction
        system_instruction = build_system_instruction(target_lang, source_lang, game_engine)
        if extra_instruction:
            system_instruction += "\n\n" + extra_instruction
    except Exception:
        system_instruction = (
            "Sen profesyonel bir görsel roman (Ren'Py Visual Novel) İngilizce-Türkçe çevirmenisin.\n"
            "Görevin: Verilen JSON string listesini (list of strings) Türkçeye çevirmek.\n"
            "Kurallar:\n"
            "1. Tamamen doğal, akıcı günlük konuşma dili kullan. Deyimleri Türkçe konuşma diline uyarla.\n"
            "2. Sansür yapma, yetişkin/argo ifadeleri sahnenin doğallığına uygun çevir.\n"
            "3. Ren'Py etiketlerini ({i}, {b}, {color=...}, [mc], [nor], [ofr] vb.) ve değişkenlerini harfi harfine koru.\n"
            "4. Giriş listesindeki string sayısı ile çıkıştaki string sayısı BİREBİR AYNI olmalıdır.\n"
            "5. YALNIZCA geçerli bir JSON listesi (array of strings) döndür."
        )

    safety_settings = [
        {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
        {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
        {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
        {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
        {"category": "HARM_CATEGORY_CIVIC_INTEGRITY", "threshold": "BLOCK_NONE"},
    ]

    api_keys = load_gemini_api_keys() or ([api_key] if api_key else [])
    # API'den geçerli yanıt alınamayan satırlar: bellekte kaynak metinle
    # doldurulur ama diske yazılmaz, böylece sonraki çalıştırmada tekrar denenir.
    failed: set[str] = failed_out if failed_out is not None else set()
    try:
        from providers import gemini_model_order, load_provider_config
        preferred = load_provider_config().gemini_model
        model_order = fast_gemini_models(gemini_model_order(preferred, api_keys[0] if api_keys else ""), preferred)
    except Exception:
        preferred, model_order = "auto", fast_gemini_models([], "auto")
    log(f"Gemini modelleri: {', '.join(model_order)}")
    if preferred not in ("", "auto") and model_order and model_order[0] != preferred:
        log(f"Not: seçili model ({preferred}) Türkçe çeviride bozuk kelime ürettiği ya da sık hatalı yanıt verdiği "
            f"için önce {model_order[0]} kullanılıyor. Çeviri motorları sayfasında 'Otomatik' önerilir.")
    _logged_exhausted: set[str] = set()   # "kota doldu" her model için bir kez yazılır (iş parçacığı başına değil)
    dead_keys: set[int] = set()            # 401/403 veren anahtarlar: bu çeviride bir daha kullanılmaz (tüm işçiler)
    _logged_notes: set[str] = set()
    rechecked = [0]                        # denetimden geçemeyip başka modelle yeniden çevrilen satır
    repaired = [0, 0]                      # bozulmuş sözcük: [yeniden istenen, düzelen]
    reason_of: dict[str, str] = {}         # çevrilemeyen satır → neden (translation_check.failure_summary)
    vocabulary = translation_check.Vocabulary((v for v in cache.values() if isinstance(v, str)), target_lang)

    def _log_once(key: str, text: str) -> None:
        if key not in _logged_notes:
            _logged_notes.add(key)
            log(text)

    def _error_reason(body: str) -> str:
        try:
            err = json.loads(body)["error"]
            return f"{err.get('status', '')}: {err.get('message', '')}"[:140]
        except Exception:
            return body[:140]

    def _make_worker(start_key: int):
        """Her iş parçacığı kendi anahtarı, model sırası ve kota durumuyla çalışır."""
        # Model öncelik listesi (SADECE 0.7s - 1.3s arası roket gibi çalışanlar)
        all_models = list(model_order)  # her iş parçacığının kendi sırası (çalışan model öne alınır)
        active_key_idx = [start_key % max(1, len(api_keys))]
        # Sadece GERÇEK 24 saatlik günlük kotası dolan modeller
        quota_exhausted: set[str] = set()
        tried_keys: set[int] = set()
        # Geçici hata (dakikalık 15-RPM hız sınırı veya 503) — 15 sn sonra tekrar açılır
        temp_failed: dict[str, float] = {}
        last_failure = [""]                 # son geçersiz yanıtın nedeni (içerik filtresi / bozuk yanıt / bağlantı)

        def _usable_key() -> None:
            """Bu işçinin anahtarı reddedildiyse çalışan bir sonrakine geç; hiçbiri kalmadıysa çeviri durur."""
            alive = [i for i in range(len(api_keys)) if i not in dead_keys]
            if not alive:
                raise GeminiKeyRejected("Gemini API anahtarlarının hiçbiri kabul edilmedi (PERMISSION_DENIED / HTTP 403). "
                                        "Çeviri motorları sayfasından anahtarları kontrol et.")
            if active_key_idx[0] in dead_keys:
                active_key_idx[0] = alive[start_key % len(alive)]
                quota_exhausted.clear()
                temp_failed.clear()

        def _get_candidates(skip: frozenset = frozenset()) -> list[str]:
            """Kullanılabilir modeller; sık sorunlu çeviri döndüren model sona. skip: bu partide sorunlu yanıt veren
            model (başka model yoksa o da denenir)."""
            now = time.monotonic()
            usable = [
                m for m in all_models
                if m not in quota_exhausted
                and (m not in temp_failed or now - temp_failed[m] > 15)
            ]
            return translation_check.rank([m for m in usable if m not in skip] or usable)

        no_thinking_config: set[str] = set()

        def _body(items: list[str], model_name: str) -> bytes:
            config = {"temperature": 0.2, "responseMimeType": "application/json"}
            # 2.5 Flash varsayılan olarak "düşünür": çeviri için gereksiz ve yanıtı birkaç kat yavaşlatır
            if "2.5-flash" in model_name and "lite" not in model_name and model_name not in no_thinking_config:
                config["thinkingConfig"] = {"thinkingBudget": 0}
            from languages import speaker_note
            note = speaker_note(items, speakers, target_lang)
            payload = {
                "contents": [{"parts": [{"text": f"{system_instruction}{note}\n\nİşte çevrilecek liste:\n{json.dumps(items, ensure_ascii=False)}"}]}],
                "generationConfig": config,
                "safetySettings": safety_settings,
            }
            return json.dumps(payload).encode("utf-8")

        def _call_gemini_api(items: list[str], skip: frozenset = frozenset()) -> tuple[list[str], str] | None:
            """(çeviriler, yanıt veren model) ya da None."""
            if not items:
                return [], ""

            bad_answers = 0
            attempt = 0
            while attempt < 4:
                attempt += 1
                _usable_key()
                candidates = _get_candidates(skip)
                if not candidates:
                    # Tüm modeller geçici hız sınırında (RPM) — 5 sn nefes al ve tekrar dene
                    time.sleep(5)
                    candidates = _get_candidates(skip)
                    if not candidates:
                        # Hâlâ yoksa temp_failed temizle ve devam et
                        temp_failed.clear()
                        candidates = [m for m in all_models if m not in quota_exhausted]
                        if not candidates:
                            tried_keys.add(active_key_idx[0])
                            left = [i for i in range(len(api_keys)) if i not in tried_keys and i not in dead_keys]
                            if left:
                                active_key_idx[0] = left[0]
                                quota_exhausted.clear()
                                temp_failed.clear()
                                log(f"Bilgi: günlük kota doldu, {active_key_idx[0] + 1}. API anahtarına geçildi.")
                                candidates = list(all_models)
                            else:
                                raise GeminiQuotaExhausted("Gemini günlük kotası (RESOURCE_EXHAUSTED) tüm anahtarlarda doldu.")

                switched = False
                for model_name in candidates:
                    _check_cancel()
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
                    req = urllib.request.Request(
                        url,
                        data=_body(items, model_name),
                        headers={
                            "Content-Type": "application/json",
                            "x-goog-api-key": api_keys[active_key_idx[0]],
                        },
                    )
                    try:
                        with urllib.request.urlopen(req, timeout=GEMINI_TIMEOUT) as resp:
                            res_data = json.loads(resp.read().decode("utf-8"))
                        translated = gemini_answer(res_data, len(items))
                        if translated is not None:
                            # Sıra kaliteye göredir: yanıt veren yedek model öne alınmaz (geçici hatadaki model 15 sn
                            # sonra yeniden denenir); hız sınırı yüzünden kalitesi düşük modele kalıcı geçilmez.
                            return translated, model_name
                        # Yanıt geldi ama kullanılamıyor: içerik filtresine takılan satırı başka model de
                        # çevirmez. Parti ikiye bölünür, sorunlu satır ayrışır (eskiden 21 model × 4 tur denenirdi).
                        bad_answers += 1
                        blocked = gemini_blocked(res_data)
                        if blocked or bad_answers >= 2:
                            last_failure[0] = translation_check.BLOCKED if blocked else translation_check.BAD_ANSWER
                            return None
                        continue
                    except urllib.error.HTTPError as e:
                        body = ""
                        try:
                            body = e.read().decode("utf-8", errors="replace")
                        except Exception:
                            pass
                    
                        is_daily_limit = (
                            "generaterequestsperday" in body.lower()
                            or "per_day" in body.lower()
                            or "limit: 20" in body.lower()
                        )

                        if e.code in (401, 403) or "api_key_invalid" in body.lower():
                            # Anahtar reddedildi (ör. projede ücretsiz katman kapandı): model değiştirmek işe yaramaz.
                            # Eskiden her model × 4 tur denenip parti satır satır bölünüyordu (40 satır ≈ 8,5 dk boşa).
                            dead_keys.add(active_key_idx[0])
                            _log_once(f"key{active_key_idx[0]}", f"Uyarı: {active_key_idx[0] + 1}. Gemini API anahtarı reddedildi "
                                      f"(HTTP {e.code} {_error_reason(body)}). Bu çeviride diğer anahtarlarla devam ediliyor.")
                            _usable_key()
                            switched = True
                            break
                        if is_daily_limit:
                            quota_exhausted.add(model_name)
                            if model_name not in _logged_exhausted:
                                log(f"Bilgi: {model_name} günlük kotası doldu (24 saatlik limit). Diğer modele geçiliyor.")
                                _logged_exhausted.add(model_name)
                            continue
                        elif e.code == 429:
                            # Dakikalık hız sınırı: modeli kalıcı öldürme, kısa nefes aldır
                            temp_failed[model_name] = time.monotonic()
                            _log_once(f"429{model_name}", f"Bilgi: {model_name} dakikalık hız sınırına takıldı; kısa bekleyip devam ediyor.")
                            _notice("Gemini hız sınırına takıldı; birkaç saniye bekleyip devam ediyor.")
                            time.sleep(3)
                            continue
                        elif e.code in (503, 502, 500):
                            temp_failed[model_name] = time.monotonic()
                            time.sleep(2)
                            continue
                        elif e.code == 400 and "thinking" in body.lower() and model_name not in no_thinking_config:
                            no_thinking_config.add(model_name)   # bu model düşünme ayarını tanımıyor: ayarsız tekrar dene
                            candidates.insert(candidates.index(model_name) + 1, model_name)
                            continue
                        elif e.code in (400, 404):
                            # Model yok ya da bu isteği desteklemiyor → bu çalıştırmada bir daha deneme
                            quota_exhausted.add(model_name)
                            _log_once(f"{e.code}{model_name}", f"Uyarı: {model_name} kullanılamıyor (HTTP {e.code} {_error_reason(body)}).")
                            continue
                        else:
                            _log_once(f"{e.code}{model_name}", f"Uyarı: {model_name} HTTP {e.code} {_error_reason(body)}")
                            continue
                    except Exception as error:
                        temp_failed[model_name] = time.monotonic()
                        if "timed out" in str(error).lower():
                            _log_once(f"timeout{model_name}", f"Uyarı: {model_name} {GEMINI_TIMEOUT} sn içinde yanıt vermedi; başka modelle deneniyor.")
                            _notice("Gemini geç yanıt veriyor; başka bir modelle deneniyor.")
                        else:
                            _log_once(f"err{model_name}", f"Uyarı: {model_name} isteği başarısız: {error}")
                        continue
                if switched:
                    attempt -= 1          # anahtar değişimi deneme hakkı yemez
            last_failure[0] = translation_check.NETWORK
            return None

        def _second_opinion(items: list[str], first_model: str) -> dict[str, str]:
            """Denetimden geçemeyen satırlar başka bir modelle bir kez daha çevrilir; yine geçemeyen satır kaynak
            metinle kalır, önbelleğe yazılmaz (sonraki çeviride yeniden denenir)."""
            rechecked[0] += len(items)
            answer = _call_gemini_api(items, skip=frozenset({first_model}))
            out: dict[str, str] = {}
            if answer is not None:
                translation_check.record(answer[1], len(items),
                                         sum(bool(translation_check.problem(s, t, target_lang))
                                             for s, t in zip(items, answer[0])))
            for i, src in enumerate(items):
                tr = answer[0][i] if answer is not None else ""
                if tr and tags_ok(src, tr) and translation_check.acceptable_retry(src, tr, target_lang):
                    out[src] = tr
                else:
                    out[src] = src
                    failed.add(src)
                    reason_of[src] = (translation_check.CHECK if tr and tags_ok(src, tr) else translation_check.TAGS
                                      if tr else last_failure[0] or translation_check.BAD_ANSWER)
            return out

        def _repair_garbled(results: dict[str, str], first_model: str) -> None:
            """Bozulmuş sözcüklü satırlar ("yutiyor", "kötü mi", "Kerina") başka modelle bir kez daha çevrilir; daha
            az bozuk olan çeviri alınır. Satır hiçbir zaman kaynakta bırakılmaz."""
            odd = [s for s, t in results.items() if s not in failed and t != s
                   and translation_check.garbled(s, t, vocabulary, target_lang)]
            if odd:
                repaired[0] += len(odd)
                answer = _call_gemini_api(odd, skip=frozenset({first_model}))
                for i, src in enumerate(odd):
                    second = answer[0][i] if answer is not None else ""
                    if second and tags_ok(src, second):
                        best = translation_check.better_retry(src, results[src], second, vocabulary, target_lang)
                        repaired[1] += best != results[src]
                        results[src] = best
            for src, tr in results.items():
                if tr != src:
                    vocabulary.add(tr)

        def _translate_subchunk(items: list[str]) -> dict[str, str]:
            if not items:
                return {}
            try:
                answer = _call_gemini_api(items)
                if answer is not None:
                    translated, model_name = answer
                    results = {}
                    suspect: list[str] = []
                    for src, tr in zip(items, translated):
                        src_str = str(src) if src is not None else ""
                        tr_str = str(tr) if tr is not None else ""
                        if (not (tr_str and tags_ok(src_str, tr_str))
                                or translation_check.problem(src_str, tr_str, target_lang)):
                            suspect.append(src_str)       # boş, etiketi bozuk ya da başka dile kaymış: başka modelle
                        else:
                            results[src_str] = tr_str
                    translation_check.record(model_name, len(items), len(suspect))
                    if suspect:
                        results.update(_second_opinion(suspect, model_name))
                    _repair_garbled(results, model_name)
                    return results

                if len(items) > 1 and last_failure[0] == translation_check.NETWORK:
                    # Bağlantı / sunucu hatası: bölmek işe yaramaz, kesintide partiyi dakikalarca bekletirdi
                    # (40 satır → 79 istek). Satırlar sondaki küçük partili turda yeniden istenir.
                    failed.update(str(x) for x in items)
                    reason_of.update((str(x), translation_check.NETWORK) for x in items)
                    return {str(x): str(x) for x in items}
                if len(items) > 1:
                    mid = len(items) // 2
                    left = _translate_subchunk(items[:mid])
                    right = _translate_subchunk(items[mid:])
                    left.update(right)
                    return left
                else:
                    s0 = str(items[0]) if items[0] is not None else ""
                    failed.add(s0)
                    reason_of[s0] = last_failure[0] or translation_check.BAD_ANSWER
                    return {s0: s0}
            except (GeminiQuotaExhausted, GeminiKeyRejected, TranslationCancelled):
                raise
            except Exception as err:
                log(f"Uyarı: Parça çevirisinde hata ({err}), kaynak metin korundu.")
                failed.update(str(x) for x in items)
                reason_of.update((str(x), translation_check.NETWORK) for x in items)
                return {str(x): str(x) for x in items}

        return _translate_subchunk

    batch_size = GEMINI_BATCH
    done = 0
    total = len(missing)
    last_flush = time.monotonic()
    chunks = [missing[i : i + batch_size] for i in range(0, total, batch_size)]
    parallel = max(1, min(max_workers or (len(api_keys) or 1) * GEMINI_PER_KEY, 8))   # aynı anda en çok istek
    workers = min(parallel, len(chunks))
    if progress:
        progress(0, total)

    def _after_chunk(chunk: list[str], sub_results: dict[str, str]) -> None:
        nonlocal done, last_flush
        cache.update(sub_results)
        done += len(chunk)
        if done >= total or time.monotonic() - last_flush >= CACHE_FLUSH_INTERVAL:
            _write_cache_file(cache, cache_path, failed)
            last_flush = time.monotonic()
        log(f"Gemini Çevrildi: {done}/{total}")
        if progress:
            try:
                progress(done, total)
            except BaseException:
                _write_cache_file(cache, cache_path, failed)  # iptalde ilerleme kaybolmasın
                raise

    def _run_all(parts: list[list[str]], after: Callable[[list[str], dict[str, str]], None]) -> None:
        """Partileri çevirir: tek anahtarda sırayla; birden fazla anahtarda her işçi kendi anahtarı ve kota durumuyla
        çalışır, partileri ortak kuyruktan alır. Kota / anahtar hatası tüm işçileri durdurur ve çağırana iletilir."""
        count = max(1, min(parallel, len(parts)))
        if count == 1:
            translate_chunk = _make_worker(0)
            for number, chunk in enumerate(parts):
                after(chunk, translate_chunk(chunk))
                if number + 1 < len(parts):
                    time.sleep(0.8)
            return
        import queue
        import threading

        results: "queue.Queue[tuple[list[str], dict[str, str]] | None]" = queue.Queue()
        stop = threading.Event()
        errors: list[BaseException] = []
        todo: "queue.SimpleQueue[list[str]]" = queue.SimpleQueue()
        for chunk in parts:
            todo.put(chunk)

        def _worker(index: int) -> None:
            try:
                translate_chunk = _make_worker(index)
                while not stop.is_set():
                    try:
                        chunk = todo.get_nowait()   # ortak kuyruk: işi biten işçi yavaş kalanın payını da alır
                    except queue.Empty:
                        break
                    results.put((chunk, translate_chunk(chunk)))
                    time.sleep(0.8)
            except BaseException as error:   # kota doldu: tüm işçiler durur, hata çağırana iletilir
                errors.append(error)
                stop.set()
            finally:
                results.put(None)

        threads = [threading.Thread(target=_worker, args=(i,), daemon=True) for i in range(count)]
        for thread in threads:
            thread.start()
        finished = 0
        try:
            while finished < count:
                try:
                    item = results.get(timeout=0.25)
                except queue.Empty:
                    if CANCEL is not None and CANCEL.is_set():
                        _write_cache_file(cache, cache_path, failed)
                        _check_cancel()
                    continue
                if item is None:
                    finished += 1
                else:
                    after(*item)
        except BaseException:
            stop.set()
            raise
        if errors:
            raise errors[0]

    if workers > 1:
        log(f"Paralel mod: {workers} istek aynı anda ({len(api_keys)} API anahtarı).")
    try:
        _run_all(chunks, _after_chunk)
    except BaseException:
        _write_cache_file(cache, cache_path, failed)   # kota / iptal: çevrilen kısım kaybolmasın
        raise

    # İlk turda düşen satırlar (geçici ağ hatası, partiyi bozan tek satır) sonda küçük partilerle bir kez daha istenir.
    # Tek başına içerik filtresine takılan satır yine takılır: kotayı boşa harcamamak için yeniden istenmez.
    retry = [src for src in dict.fromkeys(missing)
             if src in failed and reason_of.get(src) != translation_check.BLOCKED][: translation_check.RETRY_LIMIT]
    if retry:
        log(f"{len(retry)} satır ilk denemede çevrilemedi; küçük partilerle bir kez daha deneniyor…")
        _notice(f"Çevrilemeyen {len(retry)} satır bir kez daha deneniyor…")   # ilerleme %100'de: donmuş görünmesin
        failed.difference_update(retry)
        handled: set[str] = set()

        def _after_retry(chunk: list[str], sub_results: dict[str, str]) -> None:
            cache.update(sub_results)
            handled.update(chunk)

        try:
            _run_all([retry[i : i + translation_check.RETRY_BATCH]
                      for i in range(0, len(retry), translation_check.RETRY_BATCH)], _after_retry)
        except (GeminiQuotaExhausted, GeminiKeyRejected) as err:   # çevrilen kısım önbellekte; kalanlar sonraki çalıştırmada
            log(f"Yeniden deneme durdu ({err}).")
        finally:
            failed.update(src for src in retry if src not in handled)
            _write_cache_file(cache, cache_path, failed)
        log(f"Yeniden deneme: {sum(1 for src in retry if src not in failed)}/{len(retry)} satır kurtarıldı.")

    translation_check.keep_reasons(failed, reason_of)
    if rechecked[0]:
        log(f"Denetim: başka dile ya da alfabeye kayan {rechecked[0]} satır başka bir modelle yeniden çevrildi.")
    if repaired[0]:
        log(f"Denetim: bozulmuş sözcük içeren {repaired[0]} satır yeniden istendi, {repaired[1]} tanesi düzeldi.")
    if failed:
        log(
            f"Uyarı: {len(failed)} satır Gemini'den geçerli yanıt alınamadığı için kaynak metinle bırakıldı "
            f"({translation_check.failure_summary(reason_of, failed)}); önbelleğe yazılmadı, "
            "bir sonraki çalıştırmada yeniden denenecek."
        )
    return done


def fast_gemini_models(order: list[str], preferred: str = "auto") -> list[str]:
    """Çeviride denenecek hızlı (lite) modeller, çeviri kalitesine göre sıralı (providers.gemini_quality_rank):
    hız sınırına takılınca yavaş "pro" ya da "düşünen" modellere kaymak bir partiyi dakikalarca bekletiyordu.
    Kullanıcı ayarlardan bir model seçtiyse o model başta kalır; sık bozuk çeviri döndüren model sona alınır."""
    from providers import GEMINI_TRANSLATION_DEFAULTS, gemini_quality_rank, gemini_poor_translator
    lite = [name for name in list(order) + GEMINI_TRANSLATION_DEFAULTS if name and "lite" in name.lower()]
    chosen = preferred and preferred != "auto" and not gemini_poor_translator(preferred)   # bozduğu ölçülen model başa geçmez
    picked = ([preferred] if chosen else []) + sorted(dict.fromkeys(lite + ([preferred] if preferred not in ("", "auto")
                                                                            else [])), key=gemini_quality_rank)
    return translation_check.rank(list(dict.fromkeys(picked)))[:GEMINI_FAST_MODELS]


def gemini_answer(res_data: dict, count: int) -> list[str] | None:
    """Yanıttaki JSON listesi; satır sayısı tutmuyorsa ya da biçim bozuksa None."""
    try:
        parts = res_data["candidates"][0]["content"]["parts"]
        parsed = json.loads(parts[0]["text"])
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    if not isinstance(parsed, list) or len(parsed) != count:
        return None
    return [str(x) if x is not None else "" for x in parsed]


def gemini_blocked(res_data: dict) -> bool:
    """İçerik filtresi yanıtı engellediyse True (aynı metni başka model de çevirmez)."""
    if (res_data.get("promptFeedback") or {}).get("blockReason"):
        return True
    candidates = res_data.get("candidates") or []
    return bool(candidates) and (candidates[0] or {}).get("finishReason") in {
        "SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"}


class GeminiQuotaExhausted(RuntimeError):
    """Tüm anahtarların tüm modelleri günlük kotada: devam etmenin anlamı yok, çeviri durdurulur."""


class GeminiKeyRejected(RuntimeError):
    """Hiçbir anahtar kabul edilmedi (401/403): beklemek düzeltmez, kullanıcı anahtarı değiştirmeli."""


# Uygulamanın ilerleme paneline kısa durum notu iletir (ör. "hız sınırı: kısa bekleme")
NOTICE: Callable[[str], None] | None = None
CANCEL: "threading.Event | None" = None   # uygulamanın "Durdur" bayrağı: Gemini istekleri arasında da bakılır


def _check_cancel() -> None:
    if CANCEL is not None and CANCEL.is_set():
        raise TranslationCancelled()
GEMINI_TIMEOUT = 60       # sn: hızlı modellerde 40 satırlık parti 2-10 sn sürer; 15 sn bazen bitmiş işi kesiyordu
GEMINI_FAST_MODELS = 4    # en fazla bu kadar hızlı model denenir (orijinal motor 3 model kullanıyordu)
GEMINI_BATCH = 40         # küçük parti: ilerleme sık güncellenir, tek hata az iş kaybettirir
GEMINI_PER_KEY = 2        # anahtar başına eşzamanlı istek (ücretsiz kotada dakikalık sınırın altında kalır)


def _notice(text: str) -> None:
    if NOTICE:
        try:
            NOTICE(text)
        except Exception:
            pass


def translate_with_transformers(
    missing: list[str],
    cache: dict[str, str],
    cache_path: Path,
    model_dir: Path,
    selected_model: str,
    log: LogFn = print,
    progress: ProgressFn | None = None,
    target_lang: str = "tr",
    source_lang: str = "en",
):
    # Model yükleme ve parti çevirisi ortak motordan: CTranslate2 (yeni indirmeler) ya da PyTorch (eski kurulumlar)
    from engine_common import TranslationEngine

    engine = TranslationEngine(model_dir, selected_model.casefold(), log=log, source_lang=source_lang,
                               target_lang=target_lang)
    engine.load_model()
    tokenizer = engine._tokenizer
    device = engine._device
    max_batch_size, token_budget = engine._max_batch, engine._token_budget

    en_pre, tr_post = load_terms_rules()
    masked = []
    lengths = []
    for source in missing:
        lead, inner, trail = extract_outer_tags(source)
        if inner and re.search(r"[^\W\d_]", inner):
            cleaned_inner = preprocess_source_text(inner, en_pre)
            prepared, values = mask_text(cleaned_inner)
        else:
            cleaned_inner = inner
            prepared, values = mask_text(inner)
        masked.append((source, prepared, values, lead, trail, cleaned_inner))
        lengths.append(len(tokenizer.encode(prepared, add_special_tokens=True)))
    order = sorted(range(len(masked)), key=lengths.__getitem__)

    def run_batch(values: list[str], beams: int = 2):
        return engine._run_batch(values, beams) if values else []

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    batches = []
    current = []
    current_max = 0
    for index in order:
        candidate_max = max(current_max, lengths[index])
        candidate_size = len(current) + 1
        if current and (
            candidate_size > max_batch_size
            or candidate_max * candidate_size > token_budget
        ):
            batches.append(current)
            current = []
            current_max = 0
        current.append(index)
        current_max = max(current_max, lengths[index])
    if current:
        batches.append(current)

    pending = collections.deque(batches)
    done = 0
    batch_number = 0
    last_flush = time.monotonic()
    while pending:
        indexes = pending.popleft()
        longest = max(lengths[index] for index in indexes)
        batch_beams = 1 if longest > 160 else 2
        log(
            f"Parti işleniyor: {done}/{len(order)} "
            f"(boyut {len(indexes)}, azami {longest} token)"
        )
        try:
            results = run_batch(
                [masked[index][1] for index in indexes],
                beams=batch_beams,
            )
        except RuntimeError as error:
            out_of_memory = "out of memory" in str(error).lower()
            if device == "cuda" and out_of_memory:
                if engine.backend == "torch":
                    import torch
                    torch.cuda.empty_cache()
                if len(indexes) > 1:
                    middle = len(indexes) // 2
                    pending.appendleft(indexes[middle:])
                    pending.appendleft(indexes[:middle])
                    log(
                        "GPU belleği doldu; parti otomatik olarak ikiye bölündü "
                        f"({len(indexes)} → {middle}+{len(indexes)-middle})."
                    )
                    continue
                log("Tek uzun metin düşük bellek modunda yeniden deneniyor.")
                results = run_batch([masked[indexes[0]][1]], beams=1)
            else:
                raise
        for index, result in zip(indexes, results):
            source, _, tokens, lead, trail, cleaned_inner = masked[index]
            restored = unmask_text(result, tokens)
            if restored is None:
                parts = PROTECTED.split(cleaned_inner)
                plain = [
                    part for part in parts
                    if part and not PROTECTED.fullmatch(part)
                ]
                if plain:
                    translated_plain = iter(run_batch(plain))
                    restored = "".join(
                        part
                        if PROTECTED.fullmatch(part)
                        else next(translated_plain)
                        for part in parts
                        if part
                    )
                else:
                    restored = cleaned_inner
            if restored is not None:
                if target_lang == "tr":
                    restored = postprocess_turkish_text(restored, tr_post)
                restored = f"{lead}{restored}{trail}"
            if not protected_content_valid(source, restored):
                parts = PROTECTED.split(source)
                plain = [
                    part for part in parts
                    if part and not PROTECTED.fullmatch(part)
                ]
                if plain:
                    translated_plain = iter(run_batch(plain, beams=1))
                    restored = "".join(
                        part
                        if PROTECTED.fullmatch(part)
                        else next(translated_plain)
                        for part in parts
                        if part
                    )
                else:
                    restored = source
            if not protected_content_valid(source, restored):
                restored = source
            for old, new in STAGE_DIRECTIONS.items():
                restored = restored.replace(old, new)
            if source and not restored:
                restored = source
            cache[source] = restored
        done += len(indexes)
        batch_number += 1
        if not pending or time.monotonic() - last_flush >= CACHE_FLUSH_INTERVAL:
            _write_cache_file(cache, cache_path)
            last_flush = time.monotonic()
        if progress:
            try:
                progress(done, len(order))
            except BaseException:
                _write_cache_file(cache, cache_path)  # iptalde ilerleme kaybolmasın
                raise
        log(
            f"Çevrildi: {done}/{len(order)} "
            f"(parti {batch_number}, boyut {len(indexes)}, azami {longest} token)"
        )
    engine.unload_model()


def translate_templates(
    tl_dir: Path,
    model_dir: Path,
    cache_path: Path,
    glossary_path: Path | None = None,
    log: LogFn = print,
    progress: ProgressFn | None = None,
    model_kind: str = "opus",
    ollama_model: str = "translategemma:4b",
    ollama_host: str = "http://127.0.0.1:11434",
    failed_out: set[str] | None = None,
    extra_instruction: str = "",
    target_lang: str = "tr",
    source_lang: str = "en",
    character_names: dict[str, str] | None = None,
):
    """character_names: {Ren'Py karakter değişkeni: görünen ad} (define e = Character("Elena")). Verilirse bulut
    modellerine her satırı kimin söylediği bildirilir (cinsiyet, hitap, üslup için)."""
    cache = {}
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            cache = {}
    cache = cache if isinstance(cache, dict) else {}
    entries, unparsed = collect_empty_entries(tl_dir, cache)
    failed: set[str] = failed_out if failed_out is not None else set()
    if unparsed:
        raise RuntimeError(f"{len(unparsed)} boş hedef ayrıştırılamadı.")
    if not entries:
        log("Yeni çevrilecek boş satır yok.")
        return 0

    glossary = load_glossary(glossary_path)
    # Önbellekte kaynak dilde kalmış (ya da başka alfabeye kaymış) eski çeviri yeniden çevrilir
    wanted = {source for _, _, source in entries}
    stale = [src for src in wanted if isinstance(cache.get(src), str)
             and translation_check.problem(src, cache[src], target_lang)]
    for src in stale:
        del cache[src]
    if stale:
        log(f"Önbellekteki {len(stale)} bozuk ya da çevrilmemiş satır yeniden çevrilecek")
    cache.update(glossary)
    if target_lang == "tr":     # sahne yönergeleri tablosu Türkçedir
        cache.update(STAGE_DIRECTIONS)

    # Diyalog sırası korunur: aynı partide ardışık konuşmalar birlikte gider (model bağlamı görür)
    unique = list(dict.fromkeys(source for _, _, source in entries))
    for source in unique:
        if not PROTECTED.sub("", source).strip():
            cache[source] = source
        elif interjection_only(source):     # "Oh...", "Hmm", "*Smnch*": modele gitmez, eski (yanlış) çeviri de ezilir
            cache[source] = localize_interjection(source, target_lang)
        elif not re.search(r"[^\W\d_]", source):
            cache[source] = source
        elif source not in cache and re.fullmatch(
            r"[A-Z][A-Za-zÀ-ž'’-]{1,24}", source
        ):
            cache[source] = source
    missing = [source for source in unique if source not in cache]
    log(
        f"Çeviri satırı: {len(entries)} | Benzersiz: {len(unique)} | "
        f"Model bekleyen: {len(missing)}"
    )
    import translation_plan
    missing = translation_plan.prepare(missing, unique, cache, cache_path, log)

    if missing:
        selected_model = model_kind.casefold()
        speakers = entry_speakers(entries, character_names)
        speaker_kw = {"speakers": speakers} if speakers else {}
        if selected_model == "gemini":
            api_key = load_gemini_api_key()
            if not api_key:
                raise RuntimeError(
                    "Gemini API Anahtarı bulunamadı! Lütfen gemini_api_key.txt dosyasına geçerli bir anahtar kaydedin."
                )
            translate_with_gemini(
                missing=missing,
                cache=cache,
                cache_path=cache_path,
                api_key=api_key,
                log=log,
                progress=progress,
                failed_out=failed,
                extra_instruction=extra_instruction,
                target_lang=target_lang,
                source_lang=source_lang,
                **speaker_kw,
            )
        elif selected_model in cloud_providers.TRANSLATE_IDS:
            from providers import translate_with_cloud

            translate_with_cloud(
                selected_model, missing, cache, cache_path, log=log, progress=progress,
                game_engine="Ren'Py Visual Novel", failed_out=failed, extra_instruction=extra_instruction,
                target_lang=target_lang, source_lang=source_lang, **speaker_kw,
            )
        elif selected_model in ("ollama", "local"):
            from engine_common import TranslationCache, make_llm_engine

            engine = make_llm_engine(selected_model, ollama_model, ollama_host, TranslationCache(cache_path, cache),
                                     PROTECTED, log, target_lang, source_lang)
            results = engine.translate_batch(missing, progress=progress)
            cache.update(results)
            # Yerel model hata verdiğinde satırı kaynağıyla döndürür: cümleler "bekliyor" işaretiyle yazılır
            failed.update(src for src, tr in results.items() if tr == src and src.count(" ") >= 2)
        else:
            translate_with_transformers(
                missing=missing,
                cache=cache,
                cache_path=cache_path,
                model_dir=model_dir,
                selected_model=selected_model,
                log=log,
                progress=progress,
                target_lang=target_lang,
                source_lang=source_lang,
            )

    by_file = {}
    for path, index, source in entries:
        by_file.setdefault(path, []).append((index, source))
    written = 0
    for path, file_entries in by_file.items():
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            lines = handle.readlines()
        for index, source in file_entries:
            raw = lines[index]
            ending = "\r\n" if raw.endswith("\r\n") else "\n" if raw.endswith("\n") else ""
            body = raw[: -len(ending)] if ending else raw
            if body.rstrip().endswith(PENDING_MARK.strip()):
                body = body.rstrip()[: -len(PENDING_MARK.strip())].rstrip()
            target = last_literal_match(body)
            if not target:
                continue
            # Deneme çevirisinde sıra gelmeyen ya da çevrilemeyen satır: oyunda boş görünmesin diye kaynağı yazılır,
            # sonraki çeviri bulsun diye işaretlenir (collect_empty_entries bekleyen sayar). İşaretsiz yazılan satır
            # dolu göründüğü için bir daha hiç denenmiyordu.
            done = source in cache and source not in failed
            value, mark = (cache[source], "") if done else (source, PENDING_MARK)
            lines[index] = (
                body[: target.start()]
                + encode_literal(value)
                + body[target.end() :]
                + mark
                + ending
            )
            written += 1
        atomic_write_text(path, "".join(lines))
    log(f"Dosyalara yazıldı: {written} satır")
    return written


def enable_turkish(info: GameInfo, force: bool, log: LogFn = print, fallback_font: Path | None = None):
    """Çeviriyi oyunun varsayılan dili yapar (ad tarihsel: info.language hangi dilse o)."""
    from languages import NO_FONT_FALLBACK, SUPPORTED_LANGUAGES, code_for_renpy_name
    language = info.language
    code = code_for_renpy_name(language)
    native = SUPPORTED_LANGUAGES[code].name_native
    support = info.support_file
    if not force:
        support.unlink(missing_ok=True)
        return
    # Başka bir dilin desteği kalırsa iki dil birbirini ezer; çeviri klasörleri silinmez
    for other in info.game_dir.glob("zz_*_autoload.rpy*"):
        if other.stem != support.stem and _is_support_script(other.name):
            other.unlink(missing_ok=True)

    # Hedef dilin karakterleri eksik olan fontları tespit et
    bad_font_names = []
    try:
        fonts = scan_game_fonts(info)
        for f in fonts:
            if f.get("missing_chars"):
                fname = Path(f["path"]).name
                if fname not in bad_font_names:
                    bad_font_names.append(fname)
    except Exception:
        pass

    dejavu_src = info.root / "renpy" / "common" / "DejaVuSans.ttf"
    dejavu_bold_src = info.root / "renpy" / "common" / "DejaVuSans-Bold.ttf"
    tl_turkish = info.tl_dir
    if code in NO_FONT_FALLBACK and not (fallback_font and Path(fallback_font).exists()):
        if bad_font_names:   # DejaVu bu yazıyı içermez: yanlış fonta geçmek metni bozar
            log(f"Uyarı: oyunun fontları {native} karakterlerini içermiyor; bu dil için font elle eklenmeli.")
        bad_font_names = []
    elif fallback_font and Path(fallback_font).exists() and bad_font_names:
        dejavu_src = dejavu_bold_src = Path(fallback_font)
    if tl_turkish.exists() and dejavu_src.exists():
        for bad_name in bad_font_names:
            target = tl_turkish / bad_name
            if not target.exists():
                try:
                    src = dejavu_bold_src if "bold" in bad_name.lower() and dejavu_bold_src.exists() else dejavu_src
                    shutil.copy2(src, target)
                    log(f"Font otomatik yamandı: {bad_name} -> DejaVuSans")
                except Exception:
                    pass

    font_block = ""
    regular = Path(fallback_font).name if fallback_font and code in NO_FONT_FALLBACK else "DejaVuSans.ttf"
    if regular != "DejaVuSans.ttf" and bad_font_names:   # Ren'Py yazı tipini oyun klasöründe arar
        shutil.copy2(fallback_font, info.game_dir / regular)
    bold = regular if regular != "DejaVuSans.ttf" else "DejaVuSans-Bold.ttf"
    if bad_font_names:
        bad_fonts_repr = repr(bad_font_names)
        font_block = (
            "\n"
            f"translate {language} python:\n"
            f"    gui.text_font = \"{regular}\"\n"
            f"    gui.name_text_font = \"{regular}\"\n"
            f"    gui.interface_text_font = \"{regular}\"\n"
            f"    gui.button_text_font = \"{regular}\"\n"
            f"    gui.choice_button_text_font = \"{regular}\"\n"
            "\n"
            "init 1503 python:\n"
            f"    for _orig in {bad_fonts_repr}:\n"
            f"        config.font_replacement_map[_orig, False, False] = (\"{regular}\", False, False)\n"
            f"        config.font_replacement_map[_orig, True, False] = (\"{bold}\", False, False)\n"
            f"        config.font_replacement_map[_orig, False, True] = (\"{regular}\", False, True)\n"
            f"        config.font_replacement_map[_orig, True, True] = (\"{bold}\", False, True)\n"
        )

    script = (
        "# Capri tarafından oluşturuldu.\n"
        "init 1499 python:\n"
        "    config.default_language = \"Turkish\"\n"
        "\n"
        "init 1501 python:\n"
        "    # Oyuncu Capri'nin dil düğmesiyle başka bir dil seçmediyse oyun hep çeviri dilinde açılır; oyunun\n"
        "    # kendi dil seçim ekranı bunu ezemez (eskiden yalnızca ilk açılışta bir kez ayarlanıyordu).\n"
        "    def _renptr_start_in_turkish():\n"
        "        if persistent._capri_language in (None, \"Turkish\") and preferences.language != \"Turkish\":\n"
        "            renpy.change_language(\"Turkish\", force=True)\n"
        "    if _renptr_start_in_turkish not in config.start_interact_callbacks:\n"
        "        config.start_interact_callbacks.append(_renptr_start_in_turkish)\n"
        "    try:\n"
        "        if isinstance(available_langs, dict):\n"
        "            available_langs[\"Turkish\"] = [\"tr\", \"Türkçe\"]\n"
        "    except Exception:\n"
        "        pass\n"
        "\n"
        "screen renptr_language_switcher():\n"
        "    if renpy.get_screen(\"preferences\"):\n"
        "        frame:\n"
        "            xalign 0.98\n"
        "            yalign 0.98\n"
        "            hbox:\n"
        "                spacing 12\n"
        "                textbutton \"English\" action [SetField(persistent, \"_capri_language\", \"__source__\"), "
        "Language(__SOURCE_LANGUAGE__)]\n"
        "                textbutton \"Türkçe\" action [SetField(persistent, \"_capri_language\", \"Turkish\"), "
        "Language(\"Turkish\")]\n"
        "\n"
        "init 999 python:\n"
        "    if \"renptr_language_switcher\" not in config.overlay_screens:\n"
        "        config.overlay_screens.append(\"renptr_language_switcher\")\n"
        "\n"
    )
    # Akrabalık adları tablosu yalnızca Türkçe için
    names_block = (
        "init 1502 python:\n"
        "    _renptr_orig_names = {}\n"
        "    _renptr_char_map = {\n"
        "        'Mom': 'Anne', 'mom': 'anne', 'Dad': 'Baba', 'dad': 'baba',\n"
        "        'Sister': 'Kardeşim', 'sister': 'kardeşim', 'Brother': 'Kardeşim', 'brother': 'kardeşim',\n"
        "        'Stepmom': 'Üvey Anne', 'stepmom': 'üvey anne', 'Stepdad': 'Üvey Baba', 'stepdad': 'üvey baba',\n"
        "        'Stepsister': 'Üvey Kardeş', 'stepsister': 'üvey kardeş', 'Stepbrother': 'Üvey Kardeş', 'stepbrother': 'üvey kardeş',\n"
        "        'Aunt': 'Teyze', 'aunt': 'teyze', 'Uncle': 'Amca', 'uncle': 'amca',\n"
        "        'Cousin': 'Kuzen', 'cousin': 'kuzen', 'Grandma': 'Büyükanne', 'grandma': 'büyükanne',\n"
        "        'Grandpa': 'Büyükbaba', 'grandpa': 'büyükbaba', 'Landlady': 'Ev Sahibi', 'landlady': 'ev sahibi',\n"
        "        'Landlord': 'Ev Sahibi', 'landlord': 'ev sahibi', 'Maid': 'Hizmetçi', 'maid': 'hizmetçi',\n"
        "        'Boss': 'Patron', 'boss': 'patron', 'Tenant': 'Kiracı', 'tenant': 'kiracı',\n"
        "        'Friend': 'Arkadaş', 'friend': 'arkadaş'\n"
        "    }\n"
        "    def _renptr_fix_characters():\n"
        "        try:\n"
        "            is_tr = (getattr(renpy.game.preferences, 'language', None) == 'Turkish')\n"
        "            for var_name in dir(store):\n"
        "                if var_name.startswith('_'):\n"
        "                    continue\n"
        "                ch = getattr(store, var_name, None)\n"
        "                if ch is not None and hasattr(ch, 'name') and isinstance(getattr(ch, 'name', None), str):\n"
        "                    cname = ch.name\n"
        "                    if is_tr and cname in _renptr_char_map:\n"
        "                        if var_name not in _renptr_orig_names:\n"
        "                            _renptr_orig_names[var_name] = cname\n"
        "                        ch.name = _renptr_char_map[cname]\n"
        "                    elif not is_tr and var_name in _renptr_orig_names:\n"
        "                        ch.name = _renptr_orig_names[var_name]\n"
        "        except Exception:\n"
        "            pass\n"
        "    if _renptr_fix_characters not in config.start_interact_callbacks:\n"
        "        config.start_interact_callbacks.append(_renptr_fix_characters)\n"
    )
    script = script.replace('"Turkish"', f'"{language}"').replace('"tr", "Türkçe"', f'"{code}", "{native}"') \
        .replace('"Türkçe"', f'"{native}"')
    # "English" düğmesi: oyunun hazır İngilizcesi varsa ona (ör. Rusça yazılmış oyunlar), yoksa orijinal dile döner
    english = english_language_name(info.game_dir)
    script = script.replace("__SOURCE_LANGUAGE__", f'"{english}"' if english else "None")
    if code == "tr":
        script += names_block
    # Latin alfabeli dillerde (Türkçe dahil) orijinal motor gibi yalnızca tl/<dil>/ içine aynı adla DejaVu konur:
    # Ren'Py onu sadece o dil seçiliyken kullanır, oyunun diğer fontları ve görünümü bozulmaz. Arayüzün tamamını
    # yeni fonta zorlayan blok yalnızca Çince/Japonca/Korece'de gerekir (oyunun fontunda o alfabe hiç yoktur).
    if code in NO_FONT_FALLBACK:
        script += font_block
    support.write_text(script, encoding="utf-8")
    log(f"{native} varsayılan dil olarak etkinleştirildi.")


def repair_safe_issues(tl_dir: Path, log: LogFn = print) -> int:
    repaired = 0
    for path in tl_dir.rglob("*.rpy"):
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            lines = handle.readlines()
        changed = False
        for index, line in enumerate(lines):
            if line.lstrip().startswith("renptr_source "):
                indentation = line[: len(line) - len(line.lstrip())]
                rest = line.lstrip()[len("renptr_source "):]
                lines[index] = indentation + "new " + rest
                changed = True
                repaired += 1
                line = lines[index]
            if line.lstrip().startswith(("#", "old ")):
                continue
            ending = "\r\n" if line.endswith("\r\n") else "\n" if line.endswith("\n") else ""
            body = line[: -len(ending)] if ending else line
            match = last_literal_match(body)
            if not match:
                continue
            source = find_source_before(lines, index)
            if source is None:
                continue
            target = decode_literal(match.group(1))
            sanitized = re.sub(r"}X(?=\{|\n)", "}", target)
            if sanitized != target:
                target = sanitized
                lines[index] = (
                    body[: match.start()]
                    + encode_literal(target)
                    + body[match.end():]
                    + ending
                )
                body = lines[index].rstrip("\r\n")
                match = last_literal_match(body)
                changed = True
                repaired += 1
            source_tokens = collections.Counter(PROTECTED.findall(source))
            target_tokens = collections.Counter(PROTECTED.findall(target))
            safe_identity = not re.search(r"[A-Za-zÀ-ž]", source)
            unsafe_tokens = (
                source_tokens != target_tokens
                or re.search(r"XPH\d", target, flags=re.IGNORECASE)
            )
            if (
                (source and not target)
                or (safe_identity and source_tokens != target_tokens)
                or unsafe_tokens
            ):
                lines[index] = (
                    body[: match.start()]
                    + encode_literal(source)
                    + body[match.end() :]
                    + ending
                )
                changed = True
                repaired += 1
        if changed:
            atomic_write_text(path, "".join(lines))
    if repaired:
        log(f"Güvenli QA onarımı: {repaired} satır")
    return repaired



# ── Derleme denetimi ─────────────────────────────────────────────────────────
# Çeviri yazıldıktan sonra oyunun kendi Ren'Py'si "compile" komutuyla çalıştırılır: sözdizimi hatası olan bir çeviri
# satırı oyuncudan önce yakalanır. Hata Capri'nin yazdığı bir satırdaysa satır yorumdaki orijinaline döndürülür ve
# yeniden derlenir. Ren'Py hata dosyasını editörde açmak isterse boş bir editör tanımı verilir (pencere açılmaz).
_COMPILE_ERROR = re.compile(r'^File "([^"]+)", line (\d+):\s*(.*)$')
_NOOP_EDITOR = '''import renpy.editor


class Editor(renpy.editor.Editor):
    """Capri derleme denetimi: hata dosyası hiçbir editörde açılmaz."""

    def begin(self, new_window=False, **kwargs):
        pass

    def open(self, filename, line=None, **kwargs):
        pass

    def end(self, **kwargs):
        pass
'''


def parse_compile_errors(text: str) -> list[dict]:
    """errors.txt → [{"file": "game/tl/Turkish/x.rpy", "line": 7, "message": "…"}]"""
    found = []
    for raw in text.splitlines():
        match = _COMPILE_ERROR.match(raw.strip().lstrip("﻿"))
        if match:
            found.append({"file": match.group(1).replace("\\", "/"), "line": int(match.group(2)),
                          "message": match.group(3).strip()})
    return found


def _run_renpy_compile(info: GameInfo, timeout: float = 300) -> tuple[int, str]:
    """Oyunun Ren'Py'sini "compile" komutuyla çalıştırır; (çıkış kodu, errors.txt içeriği) döndürür."""
    errors_file = info.root / "errors.txt"
    traceback_file = info.root / "traceback.txt"
    before = {p: (p.stat().st_mtime if p.exists() else None) for p in (errors_file, traceback_file)}
    with tempfile.TemporaryDirectory(prefix="capri_renpy_") as tmp:
        editor = Path(tmp) / "capri_noop.edit.py"
        editor.write_text(_NOOP_EDITOR, encoding="utf-8")
        env = dict(os.environ, RENPY_EDIT_PY=str(editor))
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        result = subprocess.run([str(info.executable), ".", "compile"], cwd=info.root, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", creationflags=flags, timeout=timeout, env=env)
    text = ""
    if errors_file.exists() and errors_file.stat().st_mtime != before[errors_file]:
        text = errors_file.read_text(encoding="utf-8-sig", errors="replace")
    # Denetimin bıraktığı hata dosyaları silinir; oyunda zaten olanlara dokunulmaz
    for path, mtime in before.items():
        if mtime is None and path.exists():
            path.unlink(missing_ok=True)
    if result.returncode and not text:
        text = (result.stdout or "") + "\n" + (result.stderr or "")
    return result.returncode, text


def revert_translation_line(path: Path, line_no: int) -> bool:
    """Hatalı çeviri satırını kaynağına döndürür: `new` → üstteki `old` metni, diyalog → üstteki yorum satırı."""
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    except OSError:
        return False
    index = line_no - 1
    if not 0 <= index < len(lines):
        return False
    line = lines[index]
    stripped = line.strip()
    if not stripped or stripped.startswith(("#", "old ", "translate ")):
        return False
    indent = line[: len(line) - len(line.lstrip())]
    newline = "\r\n" if line.endswith("\r\n") else "\n"
    previous = index - 1
    while previous >= 0 and can_skip_between_source_and_target(lines[previous]):
        previous -= 1
    if previous < 0:
        return False
    source = lines[previous].strip()
    if stripped.startswith("new ") and source.startswith("old "):
        replacement = indent + "new " + source[4:].strip()
    elif source.startswith("#") and source[1:].strip():
        replacement = indent + source[1:].strip()
    else:
        return False
    if replacement.rstrip() == line.rstrip():
        return False
    lines[index] = replacement + newline
    path.write_text("".join(lines), encoding="utf-8")
    return source_from_line(lines[previous]) or True     # kaynak metin: editörde "incelenmeli" işaretlenir


def compile_check(info: GameInfo, tl_dir: Path, log: LogFn = print, rounds: int = 3,
                  runner: Callable[[GameInfo], tuple[int, str]] | None = None) -> dict:
    """Ren'Py derleme denetimi. Döner: {"ran", "ok", "reverted", "errors", "game_errors"}."""
    report = {"ran": False, "ok": False, "reverted": 0, "errors": [], "game_errors": [], "reverted_sources": []}
    if runner is None:
        if os.name != "nt" or not info.executable or not Path(info.executable).is_file():
            log("Derleme denetimi atlandı: oyunun Ren'Py çalıştırıcısı bulunamadı.")
            return report
        runner = _run_renpy_compile
    tl_dir = Path(tl_dir).resolve()
    for _round in range(rounds + 1):
        try:
            code, text = runner(info)
        except subprocess.TimeoutExpired:
            log("Derleme denetimi zaman aşımına uğradı; atlandı.")
            return report
        except OSError as error:
            log(f"Derleme denetimi çalıştırılamadı: {error}")
            return report
        report["ran"] = True
        errors = parse_compile_errors(text)
        if not code and not errors:
            report["ok"] = True
            report["errors"] = []
            break
        ours = [e for e in errors if _inside(info.root / e["file"], tl_dir)]
        report["errors"] = ours
        report["game_errors"] = [e for e in errors if e not in ours]
        if not ours:
            if code and not errors:
                log(f"Ren'Py derleme denetimi hata koduyla bitti ({code}); ayrıntı alınamadı.")
            break
        if _round == rounds:
            break
        fixed = 0
        for error in ours:
            reverted = revert_translation_line(info.root / error["file"], error["line"])
            if reverted:
                fixed += 1
                if isinstance(reverted, str):
                    report["reverted_sources"].append(reverted)
                log(f"Derleme hatası: {error['file']}:{error['line']} → satır orijinal metne döndürüldü")
        report["reverted"] += fixed
        if not fixed:
            break
    if report["ok"]:
        log("Ren'Py derleme denetimi: hata yok" + (f" ({report['reverted']} satır orijinaline döndürüldü)"
                                                    if report["reverted"] else "") + ".")
    for error in report["errors"]:
        log(f"UYARI: çeviri dosyasında derleme hatası kaldı: {error['file']}:{error['line']} {error['message']}")
    for error in report["game_errors"][:5]:
        log(f"Not: oyunun kendi betiğinde derleme hatası: {error['file']}:{error['line']} {error['message']}")
    return report


def _inside(path: Path, folder: Path) -> bool:
    try:
        Path(path).resolve().relative_to(folder)
        return True
    except ValueError:
        return False


# Oyun çalışırken çeviri satırından doğan hatalar (ör. bozulmuş [değişken] → NameError). Ren'Py bunları oyun
# klasöründeki traceback.txt / errors.txt'ye yazar; Capri yalnızca okur, dosyalara dokunmaz.
_TRACE_FILE = re.compile(r'File "(game/tl/[^"]+\.rpy)", line (\d+)')
_TRACE_ERROR = re.compile(r"^\s*([A-Za-z_][\w.]*(?:Error|Exception))\b:?\s*(.*)$")


def runtime_translation_errors(root: Path, language: str, since: float = 0) -> list[dict]:
    """since'ten sonra yazılmış Ren'Py hata kayıtlarında çeviri klasörüne (game/tl/<dil>) işaret eden satırlar."""
    found: list[dict] = []
    seen: set = set()
    for name in ("traceback.txt", "errors.txt"):
        path = Path(root) / name
        try:
            if not path.is_file() or path.stat().st_mtime <= since:
                continue
            text = path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        message = ""
        for raw in reversed(text.splitlines()):
            match = _TRACE_ERROR.match(raw)
            if match:
                message = (match.group(1) + (": " + match.group(2) if match.group(2) else "")).strip()
                break
        for match in _TRACE_FILE.finditer(text):
            rel, line = match.group(1).replace("\\", "/"), int(match.group(2))
            if not rel.startswith(f"game/tl/{language}/") or (rel, line) in seen:
                continue
            seen.add((rel, line))
            found.append({"file": rel, "line": line, "message": message, "log": name})
    return found


def qa_translation(tl_dir: Path) -> dict[str, int]:
    token_errors = 0
    empty_errors = 0
    artifacts = 0
    checked = 0
    for path in tl_dir.rglob("*.rpy"):
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            lines = handle.readlines()
        for index, line in enumerate(lines):
            if line.lstrip().startswith(("#", "old ")):
                continue
            match = last_literal_match(line.rstrip("\r\n"))
            if not match:
                continue
            source = find_source_before(lines, index)
            if source is None:
                continue
            target = decode_literal(match.group(1))
            checked += 1
            if collections.Counter(PROTECTED.findall(source)) != collections.Counter(
                PROTECTED.findall(target)
            ):
                token_errors += 1
            if source and not target:
                empty_errors += 1
            if "XPH" in target or re.search(r"}X(?=\{|\n)", target):
                artifacts += 1
    return {
        "checked": checked,
        "token_errors": token_errors,
        "empty_errors": empty_errors,
        "artifacts": artifacts,
    }


def cache_file_for(root: Path, app_data: Path) -> Path:
    identity = hashlib.sha1(str(root).lower().encode("utf-8")).hexdigest()[:12]
    return app_data / "cache" / f"{identity}.json"


def scan_game_fonts(info: GameInfo) -> list[dict]:
    """Oyun fontlarını tarayarak Türkçe karakter desteğini kontrol eder."""
    font_dirs = []
    gui_dir = info.game_dir / "gui"
    if gui_dir.exists():
        font_dirs.append(gui_dir)
    font_dirs.append(info.game_dir)
    font_dirs.append(info.root)

    from languages import LANGUAGE_CHARS, code_for_renpy_name
    chars = LANGUAGE_CHARS.get(code_for_renpy_name(info.language))
    results: list[dict] = []
    seen: set[Path] = set()
    for directory in font_dirs:
        for path in directory.rglob("*"):
            if path.suffix.lower() in (".ttf", ".otf", ".woff") and path.is_file():
                resolved = path.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    try:
                        from engine_common import FontChecker
                        results.append(FontChecker.check_turkish_support(path, chars))
                    except Exception:
                        pass
    return results

