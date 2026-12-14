"""Prepare the Writer runtime for lazy extraction by the one-file executable."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import sys


def package(root, target):
    root = root.resolve()
    program = root / "program"
    if not (program / "soffice.com").is_file():
        raise SystemExit("LibreOffice Writer bulunamadı.")
    # Writer uses the shared UNO service registries, fonts, locale and filter data.
    # Omit the development environment, help, gallery, language dictionaries and other UIs.
    skip_dirs = {"python-core", "gallery", "extensions", "help", "sdk", "wizard", "wizards",
                 "template", "autotext", "autocorr", "Scripts", "scriptforge"}
    files = []
    for directory in ("program", "share", "presets", "readmes"):
        for path in (root / directory).rglob("*"):
            parts = path.relative_to(root).parts
            if parts[:2] == ("program", "resource") and len(parts) > 3 and parts[2] not in {"tr", "en", "en-US"}:
                continue
            if path.suffix.lower() in {".js", ".css", ".htm", ".html"}:
                continue
            if path.is_file() and not any(s in skip_dirs or s.startswith("python-core-") for s in parts):
                files.append(path)
    for name in ("license.txt", "NOTICE", "CREDITS.fodt", "LICENSE.html", "LICENSE.fodt"):
        if (root / name).is_file():
            files.append(root/name)
    if target.is_file() and target.stat().st_mtime > max(p.stat().st_mtime for p in [*files, Path(__file__)]):
        with ZipFile(target) as old:
            if set(old.namelist()) == {p.relative_to(root).as_posix() for p in files}:
                return
    temp = target.with_suffix(".partial")
    with ZipFile(temp, "w", ZIP_DEFLATED, compresslevel=3) as archive:
        for path in files:
            archive.write(path, path.relative_to(root).as_posix())
    temp.replace(target)


if __name__ == "__main__":
    package(Path(sys.argv[1]), Path(sys.argv[2]))
