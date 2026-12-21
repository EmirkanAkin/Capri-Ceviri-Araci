"""
Capri — Evrensel Yedekleme ve Geri Yükleme Yöneticisi
=========================================================
Ren'Py, RPG Maker, Unity ve Unreal Engine için standartlaştırılmış,
doğrulanabilir ve yüzde yüz güvenli yedekleme & geri alma sistemi.
"""
from __future__ import annotations

import errno
import hashlib
import os
import json
import shutil
import time
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, List, Tuple

from fileio import atomic_write_text, copy_durable

LogFn = Callable[[str], None]
FILES_IN_USE = "Oyun dosyaları kullanımda olduğu için geri yüklenmedi; oyuna dokunulmadı. Oyunu kapatıp yeniden dene."
SPARE_BYTES = 200 << 20     # yedekten sonra oyunun yeni dosyalarına kalacak en az yer
UNFINISHED = ".yarim"      # yedek tamamlanana kadar klasörde duran işaret


@dataclass
class BackupEntry:
    path: Path
    engine: str
    timestamp: str
    date_str: str
    file_count: int
    is_zip: bool
    size_bytes: int


def quick_hash(path: Path) -> str:
    """Hızlı dosya hash kontrolü (ilk ve son 64KB + boyut)."""
    try:
        size = path.stat().st_size
        h = hashlib.md5(f"{size}".encode())
        with open(path, "rb") as f:
            h.update(f.read(65536))
            if size > 65536:
                f.seek(max(0, size - 65536))
                h.update(f.read(65536))
        return h.hexdigest()
    except Exception:
        return ""


def create_game_backup(
    game_root: Path,
    engine: str,
    files_to_backup: List[Path],
    log: LogFn = print,
    created: Iterable[Path] = (),
) -> Path:
    """
    Belirtilen motor için dosyaları yedekler ve manifest oluşturur.
    created: Capri'nin oyuna yeni ekleyeceği dosyalar (ör. yama arşivi, override.cfg). Şu an yoksa manifestte
    "created" olarak not edilir; yedek geri yüklenince silinir, böylece oyun gerçekten orijinal hâline döner.
    """
    game_root = Path(game_root).resolve()
    backup_base = game_root / "_capri_backups"
    backup_base.mkdir(parents=True, exist_ok=True)

    timestamp = stamp = time.strftime("%Y%m%d_%H%M%S")
    count = 1
    while (backup_base / f"backup_{engine}_{timestamp}").exists():     # aynı saniyedeki yedeğin üzerine yazılmaz
        count += 1
        timestamp = f"{stamp}_{count}"
    date_str = time.strftime("%Y-%m-%d %H:%M:%S")
    backup_dir = backup_base / f"backup_{engine}_{timestamp}"
    for stale in backup_base.glob(f"*/{UNFINISHED}"):                   # önceki yedek alınırken bilgisayar kapanmış
        shutil.rmtree(stale.parent, ignore_errors=True)
    backup_dir.mkdir(parents=True, exist_ok=True)
    (backup_dir / UNFINISHED).touch()
    log(f"Yedekleme baslatildi [{engine.upper()}] -> {backup_dir.name}")
    try:
        _fill_backup(game_root, engine, files_to_backup, backup_dir, timestamp, date_str, log, created)
        (backup_dir / UNFINISHED).unlink()
        return backup_dir
    except BaseException:
        # Yarım kalan yedek (manifestsiz) listede "geri yüklenebilir" görünmesin
        shutil.rmtree(backup_dir, ignore_errors=True)
        raise


def _fill_backup(game_root: Path, engine: str, files_to_backup: List[Path], backup_dir: Path, timestamp: str,
                 date_str: str, log: LogFn, created: Iterable[Path] = ()) -> Path:
    new_files = []
    for path in created:
        path = Path(path)
        if path.exists():
            files_to_backup = list(files_to_backup) + [path]      # önceki çalıştırmadan kalmış: yedeklenir
            continue
        try:
            new_files.append(str(path.resolve().relative_to(game_root)).replace("\\", "/"))
        except ValueError:
            continue
    need = sum(p.stat().st_size for p in {Path(f) for f in files_to_backup} if p.is_file())
    if shutil.disk_usage(backup_dir).free < need + SPARE_BYTES:         # GB'larca kopyaladıktan sonra değil, baştan
        raise OSError(errno.ENOSPC, f"Yedek için {need / (1 << 20):,.0f} MB boş yer gerekiyor")
    manifest_files = []
    backed_count = 0
    total_bytes = 0
    for file_p in files_to_backup:
        file_p = Path(file_p)
        if not file_p.exists() or not file_p.is_file():
            continue

        try:
            rel_path = file_p.resolve().relative_to(game_root)
        except ValueError:
            rel_path = Path(file_p.name)

        dest = backup_dir / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        copy_durable(file_p, dest)        # oyun dosyası değişmeden önce yedek diske işlenmiş olur
        source_hash = quick_hash(file_p)
        if dest.stat().st_size != file_p.stat().st_size or quick_hash(dest) != source_hash:
            # disk doldu / kopya yarım kaldı: bozuk yedekle oyunu değiştirmeye başlamak yerine dur
            raise OSError(f"Yedek doğrulanamadı: {rel_path} kopyası kaynağıyla aynı değil (disk dolu olabilir).")

        size = file_p.stat().st_size
        total_bytes += size
        backed_count += 1
        manifest_files.append({
            "rel_path": str(rel_path).replace("\\", "/"),
            "size": size,
            "hash": source_hash,
        })
        log(f"  [YEDEK] {rel_path} ({size:,} bayt)")

    manifest = {
        "engine": engine,
        "timestamp": timestamp,
        "date": date_str,
        "file_count": backed_count,
        "total_bytes": total_bytes,
        "files": manifest_files,
        "created": new_files,
    }
    atomic_write_text(backup_dir / "manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))

    log(f"Yedekleme tamamlandi: {backed_count} dosya ({total_bytes / (1024*1024):.2f} MB)")
    return backup_dir


def list_game_backups(game_root: Path) -> List[BackupEntry]:
    """
    Oyun klasöründeki tüm yedekleri listeler.
    """
    game_root = Path(game_root).resolve()
    backups: List[BackupEntry] = []

    candidate_dirs = [game_root / "_capri_backups", game_root / "_omnitrans_backups", game_root / "_turkish_backups"]

    for b_base in candidate_dirs:
        if not b_base.exists() or not b_base.is_dir():
            continue

        for item in b_base.iterdir():
            if (item / UNFINISHED).exists():
                continue                       # yarım yedek geri yüklenebilir görünmesin
            if item.is_dir():
                manifest_p = item / "manifest.json"
                if manifest_p.exists():
                    try:
                        m = json.loads(manifest_p.read_text(encoding="utf-8"))
                        backups.append(BackupEntry(
                            path=item,
                            engine=m.get("engine", "bilinmiyor"),
                            timestamp=m.get("timestamp", item.name),
                            date_str=m.get("date", item.name),
                            file_count=m.get("file_count", len(list(item.rglob("*")))),
                            is_zip=False,
                            size_bytes=m.get("total_bytes", 0),
                        ))
                        continue
                    except Exception:
                        pass

                f_count = len([f for f in item.rglob("*") if f.is_file()])
                engine = "unity" if "unity" in item.name else ("unreal" if "unreal" in item.name else "genel")
                backups.append(BackupEntry(
                    path=item,
                    engine=engine,
                    timestamp=item.name,
                    date_str=item.name.replace("backup_", "").replace("_", " "),
                    file_count=f_count,
                    is_zip=False,
                    size_bytes=sum(f.stat().st_size for f in item.rglob("*") if f.is_file()),
                ))

            elif item.is_file() and item.suffix.lower() == ".zip":
                try:
                    with zipfile.ZipFile(item, "r") as zf:
                        f_count = len(zf.namelist())
                    engine = "rpgmaker" if "rpgm" in item.name else "genel"
                    backups.append(BackupEntry(
                        path=item,
                        engine=engine,
                        timestamp=item.stem,
                        date_str=item.stem,
                        file_count=f_count,
                        is_zip=True,
                        size_bytes=item.stat().st_size,
                    ))
                except Exception:
                    pass

    backups.sort(key=lambda b: b.path.stat().st_mtime if b.path.exists() else 0, reverse=True)
    return backups


def add_to_backup(backup: BackupEntry, game_root: Path, files: Iterable[Path], log: LogFn = print,
                  created: Iterable[Path] = ()) -> int:
    """
    Orijinal yedeğe, o yedek alınırken henüz değiştirilmeyen dosyaları ekler (ör. yeni sürümün çevirdiği eklenti
    dosyaları). Yedekte zaten olan dosyalara dokunulmaz: onlar asıl orijinaldir. Eklenen dosya sayısı döner.
    """
    if backup.is_zip or not (backup.path / "manifest.json").is_file():
        return 0
    game_root = Path(game_root).resolve()
    manifest_path = backup.path / "manifest.json"
    made = backup.path.stat()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    known = {f["rel_path"] for f in manifest.get("files", [])}
    known_created = set(manifest.get("created", []))
    added = 0
    for path in files:
        path = Path(path)
        try:
            rel = str(path.resolve().relative_to(game_root)).replace("\\", "/")
        except ValueError:
            continue
        if rel in known or rel in known_created or not path.is_file():
            continue
        dest = backup.path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        copy_durable(path, dest)
        digest = quick_hash(path)
        if quick_hash(dest) != digest:
            dest.unlink(missing_ok=True)
            raise OSError(f"Yedek doğrulanamadı: {rel} kopyası kaynağıyla aynı değil (disk dolu olabilir).")
        size = path.stat().st_size
        manifest.setdefault("files", []).append({"rel_path": rel, "size": size, "hash": digest})
        manifest["file_count"] = manifest.get("file_count", 0) + 1
        manifest["total_bytes"] = manifest.get("total_bytes", 0) + size
        known.add(rel)
        added += 1
        log(f"  [YEDEK] {rel} ({size:,} bayt) → {backup.path.name}")
    for path in created:
        path = Path(path)
        try:
            rel = str(path.resolve().relative_to(game_root)).replace("\\", "/")
        except ValueError:
            continue
        if not path.exists() and rel not in known_created and rel not in known:
            manifest.setdefault("created", []).append(rel)
    atomic_write_text(manifest_path, json.dumps(manifest, indent=2, ensure_ascii=False))
    os.utime(backup.path, ns=(made.st_atime_ns, made.st_mtime_ns))     # yedek sırası (en eski = orijinal) değişmesin
    return added


def written_state(backup: BackupEntry, game_root: Path) -> str:
    """Yedekteki dosyaların oyundaki şu anki hâlinin (boyut, değişme zamanı) parmak izi. Capri yazdıktan sonra
    kaydedilir: sonradan aynıysa dosyalara başka kimse (ör. mağaza güncellemesi) dokunmamıştır."""
    if backup.is_zip or not (backup.path / "manifest.json").is_file():
        return ""
    manifest = json.loads((backup.path / "manifest.json").read_text(encoding="utf-8"))
    digest = hashlib.sha1()
    for rel in sorted({item["rel_path"] for item in manifest.get("files", [])} | set(manifest.get("created", []))):
        if "BepInEx/" in rel or "AutoTranslator" in rel:       # XUnity bunları oyun açıkken kendisi de yazar
            continue
        try:
            st = (Path(game_root) / rel).stat()
            digest.update(f"{rel}|{st.st_size}|{st.st_mtime_ns}\n".encode("utf-8"))
        except OSError:
            digest.update(f"{rel}|-\n".encode("utf-8"))
    return digest.hexdigest()


def changed_only_between(backup: BackupEntry, game_root: Path, start: float, end: float) -> bool:
    """Oyunda yedekten farklı olan bütün dosyalar [start, end] arasında mı yazılmış? Yazma yarıda kesildiyse (elektrik,
    çökme) bunlar Capri'nin yarım işidir; sonradan gelen bir oyun güncellemesinin dosyaları daha yenidir."""
    if backup.is_zip or not (backup.path / "manifest.json").is_file():
        return False
    game_root = Path(game_root).resolve()
    manifest = json.loads((backup.path / "manifest.json").read_text(encoding="utf-8"))
    changed = [game_root / rel for rel in manifest.get("created", []) if (game_root / rel).exists()]
    changed += [game_root / item["rel_path"] for item in manifest.get("files", [])
                if quick_hash(game_root / item["rel_path"]) != item.get("hash")]
    try:
        return bool(changed) and all(start - 2 <= path.stat().st_mtime <= end for path in changed)
    except OSError:                            # dosya silinmiş: Capri silmez
        return False


def restore_written(backup: BackupEntry, game_root: Path, start: float, end: float, log: LogFn = print) -> int:
    """Oyun güncellendikten sonra: yalnızca Capri'nin [start, end] arasında yazdığı ve güncellemenin değiştirmediği
    dosyaları orijinaline döndürür, eklediklerini siler. Güncellemenin getirdiği dosyalara dokunulmaz."""
    if backup.is_zip or not start or not (backup.path / "manifest.json").is_file():
        return 0
    game_root = Path(game_root).resolve()
    manifest = json.loads((backup.path / "manifest.json").read_text(encoding="utf-8"))
    ours = lambda path: path.is_file() and start - 2 <= path.stat().st_mtime <= end
    count = 0
    for item in manifest.get("files", []):
        target, kept = game_root / item["rel_path"], backup.path / item["rel_path"]
        if ours(target) and quick_hash(target) != item.get("hash") and quick_hash(kept) == item.get("hash"):
            temp = target.with_name(target.name + ".capri_restore")
            copy_durable(kept, temp)
            os.replace(temp, target)
            count += 1
    for rel in manifest.get("created", []):
        target = (game_root / rel).resolve()
        if game_root in target.parents and ours(target):
            target.unlink()
            count += 1
    if count:
        log(f"Güncellemenin değiştirmediği {count} dosya orijinaline döndürüldü")
    return count


def capri_changed(backup: BackupEntry, game_root: Path) -> bool:
    """Oyun dosyaları bu (orijinal) yedekten farklı mı: Capri daha önce oyuna yazmış demektir."""
    if backup.is_zip or not (backup.path / "manifest.json").is_file():
        return False
    game_root = Path(game_root).resolve()
    manifest = json.loads((backup.path / "manifest.json").read_text(encoding="utf-8"))
    if any((game_root / rel).exists() for rel in manifest.get("created", [])):
        return True
    return any(quick_hash(game_root / item["rel_path"]) != item.get("hash") for item in manifest.get("files", []))


def verify_backup(backup: BackupEntry) -> List[str]:
    """Klasör yedeğini manifestle karşılaştırır; sorunlu dosyaların listesini döndürür (boş liste = sağlam).
    Manifesti olmayan eski yedekler ve zip yedekler doğrulanamaz; boş liste döner."""
    manifest_p = backup.path / "manifest.json"
    if backup.is_zip:
        try:
            with zipfile.ZipFile(backup.path, "r") as zf:
                bad = zf.testzip()
            return [bad] if bad else []
        except (OSError, zipfile.BadZipFile, zlib.error, EOFError) as error:
            return [f"{backup.path.name}: {error}"]
    if not manifest_p.exists():
        return []
    try:
        files = json.loads(manifest_p.read_text(encoding="utf-8")).get("files", [])
    except (OSError, ValueError):
        return ["manifest.json okunamadı"]
    problems = []
    for entry in files:
        rel = str(entry.get("rel_path", ""))
        path = backup.path / rel
        if not path.is_file():
            problems.append(f"{rel} (eksik)")
        elif path.stat().st_size != entry.get("size") or (entry.get("hash") and quick_hash(path) != entry["hash"]):
            problems.append(f"{rel} (bozuk)")
    return problems


def _remove_created(backup_dir: Path, game_root: Path, log: LogFn) -> int:
    """Yedek alınırken olmayan, Capri'nin eklediği dosyaları siler (yalnızca oyun klasörünün içindekiler)."""
    try:
        created = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8")).get("created") or []
    except (OSError, ValueError):
        return 0
    removed = 0
    for rel in created:
        target = (game_root / str(rel)).resolve()
        if game_root not in target.parents or not target.is_file():
            continue
        target.unlink()
        removed += 1
        log(f"  [SILINDI] {rel} (Capri eklemişti)")
    return removed


def _replaceable(path: Path) -> bool:
    """Dosya yerine yenisi konabiliyor mu (oyun açıkken Windows izin vermez)."""
    if not path.is_file():
        return True
    try:
        with open(path, "r+b"):
            pass
        os.rename(path, path)              # silme / yeniden adlandırma paylaşımı da açık olmalı
        return True
    except OSError:
        return False


def restore_game_backup(
    backup: BackupEntry,
    game_root: Path,
    log: LogFn = print,
) -> Tuple[bool, int, str]:
    """
    Seçilen yedeği kusursuz bir şekilde oyun klasörüne geri yükler ve doğrular.
    """
    game_root = Path(game_root).resolve()
    if not backup.path.exists():
        return False, 0, f"Yedek yolu bulunamadi: {backup.path}"

    log(f"Yedek geri yukleme baslatildi: {backup.path.name}")
    restored_count = 0
    problems = verify_backup(backup)
    if problems:
        for item in problems[:10]:
            log(f"  [BOZUK YEDEK] {item}")
        return False, 0, (f"Yedek doğrulanamadı: {len(problems)} dosya eksik ya da bozuk ({problems[0]}). "
                          "Oyuna dokunulmadı.")

    if not backup.is_zip:                  # yarısı eski yarısı yeni kalmasın: önce hepsi denetlenir
        busy = [f.relative_to(backup.path) for f in backup.path.rglob("*") if f.is_file() and f.name != "manifest.json"
                and not _replaceable(game_root / f.relative_to(backup.path))]
        if busy:
            log(f"  [KULLANIMDA] {', '.join(map(str, busy[:5]))}")
            return False, 0, FILES_IN_USE

    try:
        if backup.is_zip:
            with zipfile.ZipFile(backup.path, "r") as zf:
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    clean_name = member.filename.replace("\\", "/")
                    dest = (game_root / clean_name).resolve()
                    if game_root not in dest.parents:
                        log(f"  [ATLANDI] Güvensiz arşiv yolu: {clean_name}")
                        continue
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(member) as src, open(dest, "wb") as out:
                        shutil.copyfileobj(src, out)
                    restored_count += 1
                    log(f"  [GERI YUKLENDI] {clean_name}")
        else:
            for file_p in backup.path.rglob("*"):
                if file_p.is_file() and file_p.name != "manifest.json":
                    rel = file_p.relative_to(backup.path)
                    target = game_root / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    temp = target.with_name(target.name + ".capri_restore")
                    copy_durable(file_p, temp)          # önce yanına, sonra tek adımda yerine: yarım dosya kalmaz
                    os.replace(temp, target)
                    restored_count += 1
                    log(f"  [GERI YUKLENDI] {rel} ({target.stat().st_size:,} bayt)")

            restored_count += _remove_created(backup.path, game_root, log)

        log(f"Basariyla geri yuklendi: Toplam {restored_count} dosya.")
        return True, restored_count, f"{restored_count} dosya basariyla eski orijinal haline getirildi."

    except Exception as e:
        log(f"HATA: Geri yukleme sirasinda hata olustu: {e}")
        return False, restored_count, str(e)
