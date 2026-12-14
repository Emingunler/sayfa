from __future__ import annotations

import shutil
import tarfile
import tempfile
import zipfile
from pathlib import Path, PureWindowsPath

import py7zr

from .registry import normalize_ext_name
from .utils import split_compound_ext, unique_path

ARCHIVE_TARGET_FORMATS = {"zip", "7z", "tar", "tar.gz", "tar.bz2"}


def _ensure_safe_member(extract_dir: Path, member_name: str) -> Path:
    member = PureWindowsPath(member_name)
    if member.anchor or any(p == ".." or ":" in p or p.rstrip(" .") != p or
                            PureWindowsPath(p).is_reserved() for p in member.parts if p != "."):
        raise ValueError("Arşiv geçersiz bir dosya adı içeriyor.")
    base = extract_dir.resolve()
    target = (base / member_name).resolve()
    if not target.is_relative_to(base) and target != base:
        raise ValueError(f"Güvensiz arşiv yolu engellendi: '{member_name}'")
    return target


def safe_extract_archive(src_path: Path, extract_dir: Path) -> None:
    extract_dir.mkdir(parents=True, exist_ok=True)
    _, ext_dot = split_compound_ext(src_path.name)
    fmt = normalize_ext_name(ext_dot)

    if fmt == "zip":
        with zipfile.ZipFile(src_path, "r") as zf:
            for info in zf.infolist():
                _ensure_safe_member(extract_dir, info.filename)
            zf.extractall(extract_dir)
    elif fmt == "7z":
        with py7zr.SevenZipFile(src_path, mode="r") as szf:
            for member in szf.files:
                _ensure_safe_member(extract_dir, member.filename)
                if member.is_symlink or member.is_junction:
                    raise ValueError("Arşiv dosya sistemi bağlantıları içeriyor.")
            szf.extractall(path=extract_dir)
    elif fmt in {"tar", "tar.gz", "tar.bz2"}:
        mode = {"tar": "r:", "tar.gz": "r:gz", "tar.bz2": "r:bz2"}[fmt]
        with tarfile.open(src_path, mode=mode) as tf:
            for member in tf.getmembers():
                _ensure_safe_member(extract_dir, member.name)
                if not (member.isfile() or member.isdir()):
                    raise ValueError("Arşiv desteklenmeyen bir girdi içeriyor.")
            tf.extractall(extract_dir, filter="data")
    else:
        raise ValueError(f"Desteklenmeyen arşiv formatı: {src_path.name}")


def pack_directory_to_archive(src_dir: Path, out_path: Path, target_format: str) -> Path:
    fmt = normalize_ext_name(target_format)
    if fmt not in ARCHIVE_TARGET_FORMATS:
        raise ValueError(f"Desteklenmeyen arşiv hedef formatı: {target_format}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    items = sorted(src_dir.rglob("*"))

    if fmt == "zip":
        with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in items:
                zf.write(item, arcname=item.relative_to(src_dir).as_posix())
    elif fmt == "7z":
        with py7zr.SevenZipFile(out_path, mode="w") as szf:
            for item in items:
                szf.write(item, arcname=item.relative_to(src_dir).as_posix())
    elif fmt in {"tar", "tar.gz", "tar.bz2"}:
        mode = {"tar": "w", "tar.gz": "w:gz", "tar.bz2": "w:bz2"}[fmt]
        with tarfile.open(out_path, mode=mode) as tf:
            for item in items:
                tf.add(item, arcname=item.relative_to(src_dir).as_posix(), recursive=False)
    return out_path


def pack_files_to_archive(files: list[Path], out_path: Path, target_format: str) -> Path:
    fmt = normalize_ext_name(target_format)
    if fmt not in ARCHIVE_TARGET_FORMATS:
        raise ValueError(f"Desteklenmeyen arşiv hedef formatı: {target_format}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "zip":
        with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for f in files:
                zf.write(f, arcname=f.name)
    elif fmt == "7z":
        with py7zr.SevenZipFile(out_path, mode="w") as szf:
            for f in files:
                szf.write(f, arcname=f.name)
    elif fmt in {"tar", "tar.gz", "tar.bz2"}:
        mode = {"tar": "w", "tar.gz": "w:gz", "tar.bz2": "w:bz2"}[fmt]
        with tarfile.open(out_path, mode=mode) as tf:
            for f in files:
                tf.add(f, arcname=f.name)
    return out_path


def convert_archive_file(src_path: Path, out_dir: Path, target_format: str) -> Path:
    fmt = normalize_ext_name(target_format)
    if fmt not in ARCHIVE_TARGET_FORMATS:
        raise ValueError(f"Desteklenmeyen arşiv hedef formatı: {target_format}")

    stem, ext_dot = split_compound_ext(src_path.name)
    src_fmt = normalize_ext_name(ext_dot)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = unique_path(out_dir, f"{stem}.{fmt}")

    if src_fmt == fmt:
        shutil.copy2(src_path, out_file)
        return out_file

    with tempfile.TemporaryDirectory(dir=out_dir) as extract_tmp:
        extract_dir = Path(extract_tmp)
        safe_extract_archive(src_path, extract_dir)
        return pack_directory_to_archive(extract_dir, out_file, fmt)
