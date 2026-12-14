from pathlib import Path


def split_compound_ext(filename: str) -> tuple[str, str]:
    name = Path(filename).name
    for suffix in (".tar.gz", ".tar.bz2"):
        if name.lower().endswith(suffix):
            return name[:-len(suffix)], suffix
    return Path(name).stem, Path(name).suffix.lower()


def unique_path(directory: Path, filename: str) -> Path:
    stem, suffix = split_compound_ext(filename)
    path = directory / filename
    index = 1
    while path.exists():
        path = directory / f"{stem} ({index}){suffix}"
        index += 1
    return path
