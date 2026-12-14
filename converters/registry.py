from .utils import split_compound_ext

DOCUMENT = "docx doc odt rtf txt md html epub".split()
IMAGE = "png jpg webp avif heic tiff bmp gif ico tga svg".split()
VIDEO = "mp4 mkv avi mov webm flv wmv gif".split()
AUDIO = "mp3 wav flac aac ogg m4a opus".split()
DATA = "xlsx csv tsv json xml yaml parquet xls toml".split()
ARCHIVE = "zip 7z tar tar.gz tar.bz2".split()
RASTER = "png jpg webp tiff bmp".split()
ALIASES = dict(jpeg="jpg", tif="tiff", yml="yaml", tgz="tar.gz", heif="heic", tbz2="tar.bz2",
               htm="html", markdown="md")
CATEGORIES = {"PDF": ["pdf"], "Belge": DOCUMENT, "Görsel": IMAGE,
              "Video": VIDEO, "Ses": AUDIO, "Tablo": DATA, "Arşiv": ARCHIVE}


def normalize_ext_name(value):
    ext = value.lower().lstrip(".")
    return ALIASES.get(ext, ext)


def detect_category(filename):
    ext = normalize_ext_name(split_compound_ext(filename)[1])
    for category, extensions in CATEGORIES.items():
        if ext in extensions:
            return category, ext
    raise ValueError(f"Bu dosya biçimi desteklenmiyor: {filename}")


def targets_for(filename):
    group, ext = detect_category(filename)
    options = {"PDF": [*DOCUMENT, *RASTER, "compress", "split"],
               "Belge": ["pdf", *DOCUMENT], "Görsel": [*IMAGE, "pdf"],
               "Video": [*VIDEO, *AUDIO], "Ses": [*AUDIO, *VIDEO],
               "Tablo": DATA, "Arşiv": ARCHIVE}[group]
    if ext == "gif":
        options = [*options, *VIDEO]
    return list(dict.fromkeys(option for option in options if option != ext))

