"""Capri — Capri'siz yama: çevirinin değiştirdiği / eklediği dosyaları, Capri kurulu olmayan birinin de tek tıkla
uygulayıp geri alabileceği bir zip'e koyar.

Zip içeriği (tek klasör): dosyalar/ (oyuna yazılacak dosyalar), liste.txt ("~ yol" değişen, "+ yol" yeni eklenen),
capri_yama.ps1 (uygulama ve geri alma), Yamayi_uygula.cmd, Geri_al.cmd, BENIOKU.txt. Klasör oyunun klasörüne
çıkarılır; betik önce değişecek orijinalleri yamanın içine (_orijinaller) yedekler, geri alırken onları koyar ve
yamanın eklediği dosyaları siler.
"""
from __future__ import annotations

import filecmp
import json
import re
import zipfile
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Tuple


LogFn = Callable[[str], None]
Entry = Tuple[str, str]          # ("~" değişen | "+" eklenen, oyuna göre göreli yol, "/" ile)
SKIP_DIRS = ("_capri_backups", "_omnitrans_backups", "_turkish_backups", "_capri_yama")


def _safe_rel(rel: str) -> bool:
    parts = rel.replace("\\", "/").split("/")
    return bool(rel) and not rel.startswith(("/", "\\")) and ":" not in rel and ".." not in parts \
        and parts[0] not in SKIP_DIRS


def from_backups(game_root: Path, backup_dirs: Iterable[Path]) -> List[Entry]:
    """Klasör yedeklerinden (eskiden yeniye): oyunun asıl hâline göre değişmiş dosyalar ve hâlâ duran eklenen dosyalar.
    Her dosya en eski yedekteki kopyasıyla bayt bayt karşılaştırılır (sonradan yeniden çevrilip aynı kalanlar da girer;
    boyutu aynı kalıp ortası değişen büyük dosyalar da kaçmaz)."""
    original: dict = {}
    created: dict = {}
    for backup_dir in backup_dirs:
        try:
            manifest = json.loads((Path(backup_dir) / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for item in manifest.get("files") or []:
            rel = item.get("rel_path", "")
            original.setdefault(rel, Path(backup_dir) / rel)
        for rel in manifest.get("created") or []:
            created.setdefault(rel, True)
    out: List[Entry] = []
    for rel, copy in original.items():
        path = game_root / rel
        if _safe_rel(rel) and rel not in created and path.is_file()                 and not (copy.is_file() and filecmp.cmp(path, copy, shallow=False)):
            out.append(("~", rel))
    out += [("+", rel) for rel in created if _safe_rel(rel) and (game_root / rel).is_file()]
    return out


def from_paths(game_root: Path, paths: Iterable[Path], originals: Iterable[str] = ()) -> List[Entry]:
    """Doğrudan verilen dosyalar (ör. Ren'Py'nin çeviri klasörü); originals: önceden oyunda olanlar ("~")."""
    known = set(originals)
    out: List[Entry] = []
    for path in paths:
        try:
            rel = str(Path(path).resolve().relative_to(game_root.resolve())).replace("\\", "/")
        except ValueError:
            continue
        if _safe_rel(rel) and Path(path).is_file():
            out.append(("~" if rel in known else "+", rel))
    return out


SCRIPT = r'''param([ValidateSet("apply", "restore")][string]$Mode = "apply", [switch]$NoPause)
$ErrorActionPreference = "Stop"
$patch = $PSScriptRoot
$game = Split-Path $patch -Parent
$saved = Join-Path $patch "_orijinaller"
$list = Get-Content (Join-Path $patch "liste.txt") -Encoding UTF8 | Where-Object { $_ -match "^[~+] " }
function Done { if (-not $NoPause) { Read-Host "Kapatmak icin Enter" | Out-Null } }
function Fail($msg) { Write-Host $msg -ForegroundColor Red; Done; exit 1 }
foreach ($line in $list) {
  $rel = $line.Substring(2)
  if ($rel -match "(^|[\\/])\.\.([\\/]|$)" -or [IO.Path]::IsPathRooted($rel)) { Fail "Gecersiz yol: $rel" }
}
$changed = @($list | Where-Object { $_.StartsWith("~ ") } | ForEach-Object { $_.Substring(2) })
if ($changed.Count -and -not ($changed | Where-Object { Test-Path -LiteralPath (Join-Path $game $_) })) {
  Fail "Bu klasor oyunun klasorune cikarilmali (oyun dosyalari bulunamadi): $game"
}
if ($Mode -eq "apply") {
  foreach ($line in $list) {
    $rel = $line.Substring(2); $dst = Join-Path $game $rel; $src = Join-Path (Join-Path $patch "dosyalar") $rel
    if ($line.StartsWith("~ ") -and (Test-Path -LiteralPath $dst)) {
      $bak = Join-Path $saved $rel
      if (-not (Test-Path -LiteralPath $bak)) { New-Item -ItemType Directory -Force (Split-Path $bak) | Out-Null; Copy-Item -LiteralPath $dst $bak }
    }
    New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
    Copy-Item -LiteralPath $src $dst -Force
  }
  Write-Host "Yama uygulandi. Geri almak icin Geri_al.cmd" -ForegroundColor Green
} else {
  foreach ($line in $list) {
    $rel = $line.Substring(2); $dst = Join-Path $game $rel; $bak = Join-Path $saved $rel
    if ($line.StartsWith("~ ")) { if (Test-Path -LiteralPath $bak) { Copy-Item -LiteralPath $bak $dst -Force } }
    elseif (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }
  }
  Write-Host "Oyun yamadan onceki haline dondu." -ForegroundColor Green
}
Done
'''

CMD = '@echo off\r\npowershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0capri_yama.ps1" -Mode {mode}\r\n'

README = """{title} — Capri çeviri yaması
================================
Capri kurulu olmasa da uygulanabilir.

1. Bu klasörü ({folder}) oyunun klasörüne çıkar (oyunun .exe dosyasının bulunduğu klasöre).
2. Klasörün içindeki Yamayi_uygula.cmd dosyasına çift tıkla.
   Değişecek orijinal dosyalar önce _orijinaller klasörüne yedeklenir.
3. Geri almak için Geri_al.cmd: oyun yamadan önceki hâline döner.

Windows 10/11 gerekir. Yama yalnızca listedeki dosyalara dokunur (liste.txt).
Hazırlayan: Capri {version}

English: extract this folder into the game folder and run Yamayi_uygula.cmd. Geri_al.cmd undoes it.
"""


def folder_name(title: str) -> str:
    safe = re.sub(r"[^\w\- ]+", "", title).strip() or "Oyun"
    return f"{safe} - Capri yamasi"


def build(game_root: Path, entries: List[Entry], target: Path, title: str, version: str = "",
          log: LogFn = print) -> Optional[Path]:
    """Zip'i yazar. Yazılacak dosya yoksa None."""
    entries = [(k, r) for k, r in dict.fromkeys(entries) if _safe_rel(r) and (game_root / r).is_file()]
    if not entries:
        return None
    folder = folder_name(title)
    tmp = target.with_suffix(target.suffix + ".part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for _kind, rel in entries:
            z.write(game_root / rel, f"{folder}/dosyalar/{rel}")
        z.writestr(f"{folder}/liste.txt", "".join(f"{kind} {rel}\n" for kind, rel in entries))
        z.writestr(f"{folder}/capri_yama.ps1", "﻿" + SCRIPT)          # PowerShell 5.1 UTF-8'i BOM'la tanır
        z.writestr(f"{folder}/Yamayi_uygula.cmd", CMD.format(mode="apply"))
        z.writestr(f"{folder}/Geri_al.cmd", CMD.format(mode="restore"))
        z.writestr(f"{folder}/BENIOKU.txt", README.format(title=title, folder=folder, version=version))
    tmp.replace(target)
    log(f"Capri'siz yama: {len(entries)} dosya → {target.name}")
    return target
