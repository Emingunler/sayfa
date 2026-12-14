import html
import shutil
from pathlib import Path

import pymupdf as fitz
from PIL import Image


def open_pdf(path):
    doc = fitz.open(path)
    if not doc.is_pdf or doc.needs_pass or len(doc) == 0:
        doc.close()
        raise ValueError("Açık ve en az bir sayfası olan bir PDF seçin. Şifreli belgelerin önce kilidini kaldırın.")
    return doc


def export_pages(path, folder, fmt):
    files = []
    with open_pdf(path) as doc:
        for number, page in enumerate(doc, 1):
            suffix = "pdf" if fmt == "split" else fmt
            output = folder / f"{path.stem} - {number:03d}.{suffix}"
            if fmt == "split":
                with fitz.open() as part:
                    part.insert_pdf(doc, from_page=number - 1, to_page=number - 1)
                    part.save(output, garbage=4, deflate=True)
            else:
                pix = page.get_pixmap(dpi=180, colorspace=fitz.csRGB, alpha=False)
                with Image.frombytes("RGB", (pix.width, pix.height), pix.samples) as img:
                    img.save(output)
            files.append(output)
    return files


def compress(path, folder):
    output = folder / f"{path.stem} - sıkıştırılmış.pdf"
    with open_pdf(path) as doc:
        if hasattr(doc, "rewrite_images"):
            doc.rewrite_images(dpi_threshold=200, dpi_target=150, quality=82)
        doc.save(output, garbage=4, deflate=True, use_objstms=1)
    if output.stat().st_size > path.stat().st_size:
        shutil.copyfile(path, output)
    return output


def pdf_to_text(source, dest):
    with open_pdf(source) as doc:
        pages = [page.get_text(sort=True).strip() for page in doc]
    dest.write_text("\n\n".join(pages), encoding="utf-8")
    return dest


def pdf_to_markdown(source, dest):
    with open_pdf(source) as doc:
        pages = [f"## Sayfa {i}\n\n{page.get_text(sort=True).strip()}" for i, page in enumerate(doc, 1)]
    dest.write_text("\n\n".join(pages), encoding="utf-8")
    return dest


def pdf_to_html(source, dest):
    with open_pdf(source) as doc:
        body = "\n".join(page.get_text("html") for page in doc)
    dest.write_text(f'<!doctype html><meta charset="utf-8"><title>{html.escape(source.stem)}</title>{body}',
                    encoding="utf-8")
    return dest


def pdf_to_docx(source, dest):
    from docx import Document
    from docx.shared import Inches
    from io import BytesIO

    output = Document()
    with open_pdf(source) as doc:
        for index, page in enumerate(doc):
            if index:
                output.add_page_break()
            for block in page.get_text("dict", sort=True)["blocks"]:
                if block["type"] == 1:
                    with Image.open(BytesIO(block["image"])) as image:
                        data = BytesIO()
                        image.convert("RGBA").save(data, format="PNG")
                        data.seek(0)
                        output.add_picture(data, width=Inches(min(6, (block["bbox"][2]-block["bbox"][0])/72)))
                elif block["type"] == 0:
                    lines = ["".join(span["text"] for span in line["spans"]) for line in block["lines"]]
                    output.add_paragraph("\n".join(lines))
    output.save(dest)
    return dest
