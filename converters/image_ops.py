from __future__ import annotations

import shutil
from pathlib import Path

import pymupdf as fitz
from PIL import Image, ImageOps, ImageSequence

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except ImportError:
    pass

from .registry import normalize_ext_name
from .utils import unique_path

IMAGE_TARGET_FORMATS = {
    "png", "jpg", "webp", "avif", "heic", "tiff", "bmp", "gif", "ico", "tga", "svg", "pdf"
}


def ensure_rgb_on_white(img: Image.Image) -> Image.Image:
    if img.mode == "RGB":
        return img.copy()
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[3])
        rgba.close()
        return bg
    return img.convert("RGB")


def open_image_any(path: Path, dpi: int = 200) -> Image.Image:
    if path.suffix.lower() == ".svg":
        dpi_clamped = max(72, min(400, int(dpi)))
        with fitz.open(str(path)) as doc:
            if len(doc) == 0:
                raise ValueError(f"SVG dosyası boş: {path.name}")
            pix = doc[0].get_pixmap(dpi=dpi_clamped, alpha=True)
            return Image.frombytes("RGBA", [pix.width, pix.height], pix.samples)
    with Image.open(path) as im:
        im.load()
        return ImageOps.exif_transpose(im).copy()


def _save_as_svg(img: Image.Image, out_file: Path) -> None:
    import vtracer

    with img.convert("RGBA") as rgba:
        svg = vtracer.convert_pixels(rgba.tobytes(), rgba.width, rgba.height, vtracer.Config(filter_speckle=1))
    out_file.write_text(svg, encoding="utf-8")


def convert_image_file(
    src_path: Path,
    out_dir: Path,
    target_format: str,
    quality: int = 90,
    dpi: int = 200,
) -> Path:
    fmt = normalize_ext_name(target_format)
    if fmt not in IMAGE_TARGET_FORMATS:
        raise ValueError(f"Desteklenmeyen görsel hedef formatı: {target_format}")

    quality_clamped = max(10, min(100, int(quality)))
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = unique_path(out_dir, f"{src_path.stem}.{fmt}")

    if fmt == "svg" and src_path.suffix.lower() == ".svg":
        shutil.copy2(src_path, out_file)
        return out_file

    if fmt in {"gif", "webp", "tiff"} and src_path.suffix.lower() in {".gif", ".webp", ".tif", ".tiff"}:
        with Image.open(src_path) as source:
            if getattr(source, "n_frames", 1) > 1:
                frames, durations = [], []
                for frame in ImageSequence.Iterator(source):
                    frames.append(frame.convert("RGBA"))
                    durations.append(frame.info.get("duration", 100))
                try:
                    options = {"duration": durations, "loop": source.info.get("loop", 0)} if fmt != "tiff" else {}
                    frames[0].save(out_file, save_all=True, append_images=frames[1:], **options)
                finally:
                    for frame in frames:
                        frame.close()
                return out_file

    raw_img = open_image_any(src_path, dpi=dpi)
    try:
        if fmt == "svg":
            _save_as_svg(raw_img, out_file)
        elif fmt == "jpg":
            converted = ensure_rgb_on_white(raw_img)
            try:
                converted.save(out_file, format="JPEG", quality=quality_clamped, optimize=True)
            finally:
                converted.close()
        elif fmt == "bmp":
            converted = ensure_rgb_on_white(raw_img)
            try:
                converted.save(out_file, format="BMP")
            finally:
                converted.close()
        elif fmt == "pdf":
            converted = ensure_rgb_on_white(raw_img)
            try:
                converted.save(out_file, "PDF", resolution=100.0)
            finally:
                converted.close()
        elif fmt == "heic":
            converted = ensure_rgb_on_white(raw_img)
            try:
                converted.save(out_file, format="HEIF", quality=quality_clamped)
            finally:
                converted.close()
        elif fmt == "avif":
            img_save = raw_img if raw_img.mode in {"RGB", "RGBA"} else raw_img.convert("RGBA")
            try:
                img_save.save(out_file, format="AVIF", quality=quality_clamped)
            finally:
                if img_save is not raw_img:
                    img_save.close()
        elif fmt == "webp":
            img_save = raw_img if raw_img.mode in {"RGB", "RGBA"} else raw_img.convert("RGBA")
            try:
                img_save.save(out_file, format="WEBP", quality=quality_clamped, method=4)
            finally:
                if img_save is not raw_img:
                    img_save.close()
        elif fmt == "png":
            img_save = raw_img if raw_img.mode in {"RGB", "RGBA", "L", "LA", "P"} else raw_img.convert("RGBA")
            try:
                img_save.save(out_file, format="PNG", optimize=True)
            finally:
                if img_save is not raw_img:
                    img_save.close()
        elif fmt == "tiff":
            raw_img.save(out_file, format="TIFF")
        elif fmt == "gif":
            rgba = raw_img.convert("RGBA")
            try:
                pal = rgba.convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
                try:
                    pal.save(out_file, format="GIF")
                finally:
                    pal.close()
            finally:
                rgba.close()
        elif fmt == "tga":
            img_save = raw_img if raw_img.mode in {"RGB", "RGBA"} else raw_img.convert("RGBA")
            try:
                img_save.save(out_file, format="TGA")
            finally:
                if img_save is not raw_img:
                    img_save.close()
        elif fmt == "ico":
            rgba = raw_img.convert("RGBA")
            try:
                if max(rgba.size) > 256:
                    rgba.thumbnail((256, 256), Image.Resampling.LANCZOS)
                max_side = max(16, max(rgba.size))
                ico_sizes = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256) if s <= max_side]
                if not ico_sizes:
                    s = min(256, max(16, max_side))
                    ico_sizes = [(s, s)]
                with Image.new("RGBA", (max_side, max_side)) as square:
                    square.paste(rgba, ((max_side-rgba.width)//2, (max_side-rgba.height)//2))
                    square.save(out_file, format="ICO", sizes=ico_sizes)
            finally:
                rgba.close()
    finally:
        raw_img.close()

    return out_file


def images_to_single_pdf(src_paths: list[Path], out_path: Path, dpi: int = 200) -> Path:
    pdf_pages: list[Image.Image] = []
    try:
        for p in src_paths:
            raw = open_image_any(p, dpi=dpi)
            try:
                pdf_pages.append(ensure_rgb_on_white(raw))
            finally:
                raw.close()
        if not pdf_pages:
            raise ValueError("PDF'e dönüştürülecek görsel bulunamadı.")
        first, rest = pdf_pages[0], pdf_pages[1:]
        first.save(out_path, "PDF", resolution=100.0, save_all=True, append_images=rest)
    finally:
        for page_img in pdf_pages:
            page_img.close()
    return out_path
