import html
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from . import pdf_ops
from .registry import normalize_ext_name
from .utils import unique_path


def run_tool(args, cwd=None):
    result = subprocess.run([str(arg) for arg in args], cwd=cwd, stdin=subprocess.DEVNULL,
                            capture_output=True, encoding="utf-8", errors="replace",
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise ValueError((result.stderr or result.stdout or "Belge dönüştürülemedi.").strip()[-1200:])


def writer_executable():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    bundle = base / "writer.zip"
    installed = base / "writer" / "program" / "soffice.com"
    if bundle.is_file() and not installed.is_file():
        with tempfile.TemporaryDirectory(dir=base) as scratch:
            staged = Path(scratch) / "writer"
            with ZipFile(bundle) as archive:
                archive.extractall(staged)
            try:
                staged.rename(base / "writer")
            except FileExistsError:
                if not installed.is_file():
                    raise
    candidates = [installed,
                  Path(os.getenv("ProgramFiles", "C:/Program Files")) / "LibreOffice/program/soffice.com"]
    if os.getenv("SAYFA_WRITER") or os.getenv("STUDIOPDF_WRITER"):
        candidates.append(Path(os.getenv("SAYFA_WRITER") or os.getenv("STUDIOPDF_WRITER")) / "program/soffice.com")
    if not getattr(sys, "frozen", False):
        candidates.append(Path(tempfile.gettempdir()) / "StudioPDF-Writer-25.2.7/program/soffice.com")
    for path in candidates:
        if path.is_file():
            return path
    raise ValueError("Belge dönüştürme motoru bulunamadı.")


def writer_convert(source, output, scratch):
    folder = Path(tempfile.mkdtemp(dir=scratch))
    filters = {"doc": "doc:MS Word 97", "docx": "docx:Office Open XML Text", "pdf": "pdf:writer_pdf_Export"}
    profile = (scratch / "profil").resolve().as_uri()
    run_tool([writer_executable(), f"-env:UserInstallation={profile}", "--headless", "--nologo",
              "--nodefault", "--norestore", "--convert-to", filters[output.suffix[1:]], "--outdir", folder, source])
    result = folder / (source.stem + output.suffix)
    if not result.is_file() or not result.stat().st_size:
        raise ValueError(f"Belge açılamadı veya dönüştürülemedi: {source.name}")
    result.replace(output)
    return output


def as_unicode(path):
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    for encoding in ("utf-8-sig", "cp1254", "latin1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue


def pandoc(source, source_fmt, dest, target_fmt):
    import pypandoc
    executable = Path(pypandoc.__file__).parent / "files" / "pandoc.exe"
    formats = {"md": "markdown", "txt": "plain"}
    cmd = [executable, "-f", formats.get(source_fmt, source_fmt), "-t", formats.get(target_fmt, target_fmt),
           "--metadata", f"title={source.stem}", "-o", dest]
    if target_fmt in ("html", "rtf", "epub"):
        cmd += ["--standalone"]
    if target_fmt == "html":
        cmd += ["--embed-resources"]
    run_tool([*cmd, source], cwd=source.parent)
    return dest


def convert_document_file(source, out_dir, target):
    source = source.resolve()
    ext = normalize_ext_name(source.suffix)
    dest = unique_path(out_dir, f"{source.stem}.{target}").resolve()
    with tempfile.TemporaryDirectory(dir=out_dir) as work:
        scratch = Path(work).resolve()
        if ext == "pdf":
            exports = {"txt": pdf_ops.pdf_to_text, "md": pdf_ops.pdf_to_markdown,
                       "docx": pdf_ops.pdf_to_docx, "html": pdf_ops.pdf_to_html}
            if target in exports:
                return exports[target](source, dest)
            source = pdf_ops.pdf_to_docx(source, scratch / "belge.docx")
            ext = "docx"
        if ext == "doc":
            if target in ("docx", "pdf"):
                return writer_convert(source, dest, scratch)
            source = writer_convert(source, scratch / "belge.docx", scratch)
            ext = "docx"
        if ext == "txt":
            content = as_unicode(source)
            source = scratch / "metin.html"
            source.write_text('<meta charset="utf-8"><p>' + html.escape(content).replace("\n", "<br>") + "</p>",
                              encoding="utf-8")
            ext = "html"
        if target in ("doc", "pdf"):
            if ext not in ("docx", "odt", "rtf"):
                source = pandoc(source, ext, scratch / "ara.docx", "docx")
            return writer_convert(source, dest, scratch)
        return pandoc(source, ext, dest, target)
