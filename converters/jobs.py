from pathlib import Path
from tempfile import TemporaryDirectory

from .registry import RASTER, VIDEO, detect_category, targets_for
from .utils import unique_path


def convert_one(path, folder, target):
    category, ext = detect_category(path.name)
    if target not in targets_for(path.name):
        raise ValueError(f"{ext.upper()} dosyası bu biçime dönüştürülemez.")
    if category == "PDF":
        from . import pdf_ops
        if target in RASTER or target == "split":
            return pdf_ops.export_pages(path, folder, target)
        if target == "compress":
            return [pdf_ops.compress(path, folder)]
    if category in ("PDF", "Belge"):
        from .document_ops import convert_document_file
        return [convert_document_file(path, folder, target)]
    if category in ("Video", "Ses") or (ext == "gif" and target in VIDEO):
        from .media_ops import convert_media_file
        return [convert_media_file(path, folder, target)]
    if category == "Görsel":
        from .image_ops import convert_image_file
        return [convert_image_file(path, folder, target)]
    if category == "Tablo":
        from .data_ops import convert_data_file
        return [convert_data_file(path, folder, target)]
    from .archive_ops import convert_archive_file
    return [convert_archive_file(path, folder, target)]


def convert_to_folder(source, directory, target):
    # Stage one input at a time. Windows rename never replaces an existing output.
    directory = Path(directory)
    with TemporaryDirectory(dir=directory) as scratch:
        outputs = convert_one(Path(source), Path(scratch), target)
        published = []
        try:
            for result in outputs:
                while True:
                    dest = unique_path(directory, result.name)
                    try:
                        result.rename(dest)
                        published.append(str(dest))
                        break
                    except FileExistsError:
                        continue
        except Exception:
            for path in published:
                Path(path).unlink(missing_ok=True)
            raise
        return published


def assemble(sources, destination):
    from .pdf_ops import open_pdf
    from .image_ops import images_to_single_pdf
    import pymupdf
    dest = Path(destination)
    with TemporaryDirectory(dir=dest.parent) as scratch:
        folder = Path(scratch)
        with pymupdf.open() as output:
            for index, name in enumerate(sources):
                path = Path(name)
                if path.suffix.lower() != ".pdf":
                    path = images_to_single_pdf([path], folder / f"{index}.pdf")
                with open_pdf(path) as doc:
                    output.insert_pdf(doc)
            if not len(output):
                raise ValueError("En az bir dosya ekleyin.")
            temp = folder / "sonuç.pdf"
            output.save(temp, garbage=4, deflate=True)
        temp.replace(dest)
    return [str(dest)]
