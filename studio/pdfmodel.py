"""PyMuPDF tabanlı PDF belge modeli: satır bazlı gerçek silme, düzenleme, beyaz kapatıcı ve vurgulama."""
from contextlib import contextmanager
import html as html_lib
import io
import math
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from uuid import uuid4

import numpy as np
from PIL import Image, ImageFont
import pymupdf as fitz


FONT_FAMILIES = ("Segoe UI", "Calibri", "Arial", "Times New Roman", "Consolas")

_FONT_MAP = {
    "Segoe UI": {
        (False, False): "segoeui.ttf",
        (True, False): "segoeuib.ttf",
        (False, True): "segoeuii.ttf",
        (True, True): "segoeuiz.ttf",
    },
    "Calibri": {
        (False, False): "calibri.ttf",
        (True, False): "calibrib.ttf",
        (False, True): "calibrii.ttf",
        (True, True): "calibriz.ttf",
    },
    "Arial": {
        (False, False): "arial.ttf",
        (True, False): "arialbd.ttf",
        (False, True): "ariali.ttf",
        (True, True): "arialbi.ttf",
    },
    "Times New Roman": {
        (False, False): "times.ttf",
        (True, False): "timesbd.ttf",
        (False, True): "timesi.ttf",
        (True, True): "timesbi.ttf",
    },
    "Consolas": {
        (False, False): "consola.ttf",
        (True, False): "consolab.ttf",
        (False, True): "consolai.ttf",
        (True, True): "consolaz.ttf",
    },
}

_BOLD_STEMS = ("arialbd", "timesbd", "calibrib", "segoeuib", "consolab", "courbd", "georgiab", "cambriab", "tahomabd", "verdanab", "trebucbd")
_ITALIC_STEMS = ("ariali", "arialbi", "timesi", "timesbi", "calibrii", "calibriz", "segoeuii", "segoeuiz", "consolai", "consolaz", "couri", "courbi", "georgiai", "georgiaz", "cambriai", "cambriaz", "verdanai", "verdanaz", "trebucit", "trebucbi")

_SYSTEM_FONTS_CACHE = {}
_FONT_OBJ_CACHE = {}

_STYLE_QUALIFIERS = (
    ("bold italic", (True, True)),
    ("bold oblique", (True, True)),
    ("bolditalic", (True, True)),
    ("boldoblique", (True, True)),
    ("bold", (True, False)),
    ("italic", (False, True)),
    ("oblique", (False, True)),
    ("regular", (False, False)),
    ("normal", (False, False)),
    ("roman", (False, False)),
)

_TRAILING_PDF_TOKENS = {
    "regular", "normal", "roman", "book", "medium", "semibold", "demibold", "demi",
    "bold", "extrabold", "heavy", "black", "italic", "oblique", "slanted",
    "bolditalic", "boldoblique", "boldmt", "italicmt", "bolditalicmt", "psmt", "mt", "ps",
}


def _strip_subset_prefix(font_name: str = "") -> str:
    raw = (font_name or "").strip()
    if "+" in raw:
        raw = raw.split("+", 1)[1]
    return raw


def _span_style_key(span: dict) -> tuple:
    return (
        _strip_subset_prefix(span.get("font", "")).lower(),
        int(span.get("flags", 0)),
        round(float(span.get("size", 0.0)), 1),
        int(span.get("color", 0)),
    )


def _get_system_fonts_index(fonts_dir: Path):
    key = str(fonts_dir)
    cached = _SYSTEM_FONTS_CACHE.get(key)
    if cached is not None:
        return cached
    by_family = {}
    by_stem = {}
    if fonts_dir.is_dir():
        for p in sorted(fonts_dir.iterdir(), key=lambda x: x.name.lower()):
            if p.suffix.lower() != ".ttf":
                continue
            try:
                fobj = fitz.Font(fontfile=str(p))
                internal_name = (fobj.name or "").strip()
            except Exception:
                continue
            if not internal_name:
                continue
            _FONT_OBJ_CACHE[str(p)] = fobj
            lower_name = internal_name.lower()
            is_bold = bool(fobj.flags["bold"])
            is_italic = bool(fobj.flags["italic"])
            display_family = internal_name
            for token, (b_flag, i_flag) in _STYLE_QUALIFIERS:
                suffix = " " + token
                if lower_name.endswith(suffix):
                    is_bold, is_italic = is_bold or b_flag, is_italic or i_flag
                    display_family = internal_name[: len(internal_name) - len(suffix)].strip()
                    break
            fam_key = re.sub(r"[^a-z0-9]", "", display_family.lower())
            if not fam_key:
                continue
            entry = by_family.setdefault(fam_key, {"display": display_family, "files": {}})
            if (is_bold, is_italic) not in entry["files"]:
                entry["files"][(is_bold, is_italic)] = p
            by_stem[p.stem.lower()] = (p, display_family, is_bold, is_italic)
    index = {"by_family": by_family, "by_stem": by_stem}
    _SYSTEM_FONTS_CACHE[key] = index
    return index


def _parse_pdf_font_family_key(font_name: str, by_stem: dict, by_family: dict) -> str:
    clean = _strip_subset_prefix(font_name)
    if clean.lower().endswith((".ttf", ".otf")):
        clean = Path(clean).stem
    stem_hit = by_stem.get(clean.lower())
    if stem_hit is not None:
        return re.sub(r"[^a-z0-9]", "", stem_hit[1].lower())

    direct_key = re.sub(r"[^a-z0-9]", "", clean.lower())
    if direct_key in by_family:
        return direct_key

    trimmed = re.sub(r"(?:psmt|mt|ps|std|pro)$", "", clean, flags=re.IGNORECASE)
    parts = [tok for tok in re.split(r"[-_, ]+", trimmed) if tok]
    while len(parts) > 1 and parts[-1].lower() in _TRAILING_PDF_TOKENS:
        parts.pop()
    fam_key = re.sub(r"[^a-z0-9]", "", "".join(parts).lower())

    aliases = {
        "times": "timesnewroman",
        "timesroman": "timesnewroman",
        "timesnewromanps": "timesnewroman",
        "courier": "couriernew",
        "couriernewps": "couriernew",
    }
    fam_key = aliases.get(fam_key, fam_key)
    return fam_key


def _font_supports_text(path: Path, text: str) -> bool:
    if not text:
        return True
    key = str(path)
    fobj = _FONT_OBJ_CACHE.get(key)
    if fobj is None:
        try:
            fobj = fitz.Font(fontfile=key)
            _FONT_OBJ_CACHE[key] = fobj
        except Exception:
            return False
    return all(fobj.has_glyph(ord(ch)) for ch in set(text) if not ch.isspace())


def resolve_exact_system_font(font_name: str = "", bold: bool = False, italic: bool = False, text: str = ""):
    """Sistemdeki C:\\Windows\\Fonts klasöründe birebir eşleşen TTF dosyasını ve aile adını döndürür."""
    if not font_name:
        return (None, None)
    fonts_dir = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    index = _get_system_fonts_index(fonts_dir)
    by_family = index["by_family"]
    by_stem = index["by_stem"]

    fam_key = _parse_pdf_font_family_key(font_name, by_stem, by_family)
    entry = by_family.get(fam_key)
    if entry is None:
        return (None, None)

    # Örneğin Tahoma Italic yoksa normal Tahoma'yı birebir eşleşme sayma.
    path = entry["files"].get((bool(bold), bool(italic)))
    if path is not None and path.is_file() and _font_supports_text(path, text):
        return (path, entry["display"])
    return (None, None)


def detect_font_style(font_name: str = "", flags: int = 0) -> dict:
    """PyMuPDF flags ve font adından Türkçe destekli aile, kalın ve italik bilgisini çıkarır."""
    clean = _strip_subset_prefix(font_name)
    lower = clean.lower()
    stem = Path(lower).stem

    bold = bool(flags & 16) or any(
        tok in lower for tok in ("bold", "black", "heavy", "demi", "semibold", "extrabold")
    ) or stem in _BOLD_STEMS or stem.endswith("bi") or stem.endswith("bd")

    italic = bool(flags & 2) or any(
        tok in lower for tok in ("italic", "oblique", "slanted")
    ) or stem in _ITALIC_STEMS or stem.endswith("bi") or stem in ("segoeuiz", "calibriz", "consolaz", "georgiaz", "cambriaz", "verdanaz", "trebucbi", "trebucit")

    is_mono = bool(flags & 8) or any(
        tok in lower for tok in ("consola", "courier", "cour", "mono", "code", "menlo", "fira")
    )
    is_serif = bool(flags & 4) or any(
        tok in lower for tok in ("times", "serif", "georgia", "cambria", "garamond", "palatino", "minion", "antiqua")
    )

    if is_mono:
        family = "Consolas"
    elif is_serif:
        family = "Times New Roman"
    elif "calibri" in lower:
        family = "Calibri"
    elif "arial" in lower or "helvetica" in lower:
        family = "Arial"
    else:
        family = "Segoe UI"

    exact_path, exact_family = resolve_exact_system_font(clean, bold=bold, italic=italic)
    return {
        "family": family,
        "bold": bold,
        "italic": italic,
        "exact_family": exact_family,
        "exact_path": str(exact_path) if exact_path else None,
    }


def _pick_font(flags=0, font_name="", family=None, bold=None, italic=None, text=""):
    detected = detect_font_style(font_name, flags)
    is_bold = detected["bold"] if bold is None else bool(bold)
    is_italic = detected["italic"] if italic is None else bool(italic)
    fonts_dir = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"

    if family:
        exact_path, _ = resolve_exact_system_font(family, bold=is_bold, italic=is_italic, text=text)
        if exact_path is not None:
            return exact_path
    elif font_name:
        exact_path, _ = resolve_exact_system_font(font_name, bold=is_bold, italic=is_italic, text=text)
        if exact_path is not None:
            return exact_path

    chosen_family = family if family in _FONT_MAP else detected["family"]
    family_files = _FONT_MAP.get(chosen_family, _FONT_MAP["Segoe UI"])
    # Eksik kalın/italik yüzü normal yazıya düşürmeden önce eşdeğer yüz ara.
    candidates = [
        family_files.get((is_bold, is_italic)),
        *(_FONT_MAP[name][is_bold, is_italic] for name in ("Arial", "Segoe UI", "Calibri")),
        family_files.get((is_bold, False)),
        family_files.get((False, is_italic)),
        family_files.get((False, False)),
        "segoeui.ttf",
        "arial.ttf",
        "calibri.ttf",
        "tahoma.ttf",
    ]
    for name in candidates:
        if not name:
            continue
        path = fonts_dir / name
        if path.is_file() and _font_supports_text(path, text):
            return path
    for name in candidates:
        if not name:
            continue
        path = fonts_dir / name
        if path.is_file():
            return path

    linux_fallbacks = (
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf" if chosen_family == "Consolas"
             else "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf" if chosen_family == "Times New Roman"
             else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    )
    for path in linux_fallbacks:
        if path.is_file():
            return path
    raise FileNotFoundError("Türkçe karakter destekli sistem yazı tipi bulunamadı.")


def _hex_to_rgb(color):
    value = (color or "#3B82F6").lstrip("#")
    if len(value) != 6:
        return (0.23, 0.51, 0.96)
    return tuple(int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def resolve_font_file_for_html(font_name="", family=None, bold=False, italic=False, flags=0, text=""):
    """PDF span/aile bilgisini C:\\Windows\\Fonts altındaki gerçek .ttf dosyası ve @font-face takma adına eşler."""
    ttf_path = _pick_font(flags=flags, font_name=font_name, family=family, bold=bold, italic=italic, text=text)
    alias = "SayfaFont_" + re.sub(r"[^A-Za-z0-9]", "_", ttf_path.stem)
    return ttf_path, alias


def _fragment_font(frag, embedded):
    key = (frag.get("font"), bool(frag.get("bold")), bool(frag.get("italic")))
    text = frag["text"]
    for path, font in embedded.get(key, ()):
        if all(font.has_glyph(ord(ch)) for ch in set(text) if not ch.isspace()):
            return path
    return _pick_font(flags=frag.get("flags", 0), font_name=key[0] or "",
                      family=None if key[0] else frag.get("family"),
                      bold=key[1], italic=key[2], text=text)


def build_html_and_css(rich_paragraphs, default_line_height=1.22, embedded=None):
    """Zengin metin paragraf listesini PyMuPDF insert_htmlbox için temiz HTML, CSS ve Archive font dizinine çevirir."""
    fonts_dir = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    face_rules = {}
    para_htmls = []

    for fragments in rich_paragraphs:
        span_htmls = []
        for frag in fragments:
            frag_text = (frag.get("text") or "").replace("\xa0", " ")
            if not frag_text:
                continue
            pt_size = max(4.0, float(frag.get("size", 11.0)))
            color_hex = frag.get("color") or "#000000"
            if not color_hex.startswith("#"):
                color_hex = "#000000"
            is_bold = bool(frag.get("bold", False))
            is_italic = bool(frag.get("italic", False))
            ttf_path = _fragment_font(frag, embedded or {})
            alias = "SayfaFont_" + re.sub(r"[^A-Za-z0-9]", "_", ttf_path.stem)
            rule_key = (alias, ttf_path.name, is_bold, is_italic)
            if rule_key not in face_rules:
                weight_css = "bold" if is_bold else "normal"
                style_css = "italic" if is_italic else "normal"
                face_rules[rule_key] = (
                    f"@font-face {{ font-family: '{alias}'; src: url('{ttf_path.name}'); "
                    f"font-weight: {weight_css}; font-style: {style_css}; }}"
                )

            escaped = html_lib.escape(frag_text).replace("  ", " &nbsp;")
            weight_css = "bold" if is_bold else "normal"
            style_css = "italic" if is_italic else "normal"
            span_htmls.append(
                f"<span style=\"font-family:'{alias}'; font-size:{pt_size:.2f}pt; "
                f"font-weight:{weight_css}; font-style:{style_css}; color:{color_hex};\">"
                f"{escaped}</span>"
            )

        if span_htmls:
            para_htmls.append(f"<p>{''.join(span_htmls)}</p>")
        else:
            para_htmls.append("<p>&nbsp;</p>")

    css = (
        "\n".join(face_rules.values())
        + f"\nbody, p {{ margin: 0; padding: 0; line-height: {default_line_height}; }}\n"
        + "p { margin-bottom: 1pt; }\n"
    )
    return "".join(para_htmls), css, fonts_dir


class PdfModel:
    def __init__(self, filename):
        self.path = Path(filename)
        self.work = TemporaryDirectory(prefix="Sayfa-belge-")
        initial = Path(self.work.name) / "ilk.pdf"
        shutil.copyfile(self.path, initial)
        self.versions = [initial]
        self.position = 0
        self.doc = fitz.open(initial)
        if self.doc.needs_pass or not len(self.doc):
            self.doc.close()
            raise ValueError("Düzenlemek için kilidi açık ve en az bir sayfası olan bir PDF seçin.")
        self.saved = initial

    @property
    def dirty(self):
        return self.versions[self.position] != self.saved

    def close(self):
        self.doc.close()
        self.work.cleanup()

    def restore(self, position):
        new_doc = fitz.open(self.versions[position])
        self.doc.close()
        self.doc = new_doc
        self.position = position

    @contextmanager
    def edit(self, title):
        new = Path(self.work.name) / (uuid4().hex + ".pdf")
        try:
            yield
            self.doc.save(new, deflate=True)
        except Exception:
            self.restore(self.position)
            new.unlink(missing_ok=True)
            raise
        for future in self.versions[self.position + 1:]:
            future.unlink(missing_ok=True)
        self.versions[self.position + 1:] = [new]
        self.restore(self.position + 1)
        if len(self.versions) > 16:
            self.versions.pop(0).unlink(missing_ok=True)
            self.position -= 1

    def style_runs(self, index):
        """Satırdaki span'ları yalnızca font, stil bayrağı, punto ve renk birebir aynıysa birleştirerek Style Run kutuları çıkarır."""
        page = self.doc[index]
        flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
        blocks = page.get_text("dict", flags=flags).get("blocks", [])
        result = []
        for block_no, block in enumerate(blocks):
            if block.get("type") != 0:
                continue
            for line_no, line in enumerate(block.get("lines", [])):
                direction = tuple(line.get("dir", (1.0, 0.0)))
                horizontal = abs(direction[0] - 1.0) < 0.05 and abs(direction[1]) < 0.05
                raw_spans = [s for s in line.get("spans", []) if s.get("text", "")]
                if not raw_spans:
                    continue

                runs = []
                cur_run = None
                for raw in raw_spans:
                    style_key = _span_style_key(raw)
                    s_rect = fitz.Rect(raw["bbox"]).normalize()
                    span_entry = {
                        "kind": "span",
                        "text": raw["text"],
                        "bbox": (s_rect.x0, s_rect.y0, s_rect.x1, s_rect.y1),
                        "origin": tuple(raw.get("origin", (s_rect.x0, s_rect.y1))),
                        "size": float(raw["size"]),
                        "color": int(raw["color"]),
                        "flags": int(raw.get("flags", 0)),
                        "font": raw.get("font", ""),
                        "direction": direction,
                        "block_no": block_no,
                        "line_no": line_no,
                    }

                    can_merge = False
                    if cur_run is not None and cur_run["style_key"] == style_key:
                        r_rect = cur_run["bbox_rect"]
                        r_size = cur_run["size"]
                        if horizontal:
                            gap = s_rect.x0 - r_rect.x1
                            if -r_size * 0.5 <= gap <= max(r_size * 1.2, 12.0):
                                can_merge = True
                        else:
                            if s_rect.intersects(r_rect + (-r_size, -r_size, r_size, r_size)):
                                can_merge = True

                    if can_merge:
                        cur_run["text"] += span_entry["text"]
                        cur_run["bbox_rect"] |= s_rect
                        cur_run["spans"].append(span_entry)
                    else:
                        if cur_run is not None:
                            runs.append(cur_run)
                        cur_run = {
                            "style_key": style_key,
                            "text": span_entry["text"],
                            "bbox_rect": s_rect,
                            "origin": span_entry["origin"],
                            "size": span_entry["size"],
                            "color": span_entry["color"],
                            "flags": span_entry["flags"],
                            "font": span_entry["font"],
                            "spans": [span_entry],
                        }
                if cur_run is not None:
                    runs.append(cur_run)

                run_idx = 0
                for run in runs:
                    if not run["text"].strip():
                        continue
                    rb = run["bbox_rect"].normalize()
                    result.append({
                        "kind": "span",
                        "text": run["text"],
                        "bbox": (rb.x0, rb.y0, rb.x1, rb.y1),
                        "origin": run["origin"],
                        "size": run["size"],
                        "color": run["color"],
                        "flags": run["flags"],
                        "font": run["font"],
                        "direction": direction,
                        "block_no": block_no,
                        "line_no": line_no,
                        "span_no": run_idx,
                        "line_bbox": tuple(line["bbox"]),
                        "block_bbox": tuple(block["bbox"]),
                        "spans": run["spans"],
                    })
                    run_idx += 1
        return result

    def lines(self, index):
        """Return unrotated Style Run descriptors extracted via page.get_text('dict')."""
        return self.style_runs(index)

    def spans(self, index):
        return self.style_runs(index)

    def text_spans(self, index):
        """Return unrotated Style Run descriptors extracted via page.get_text('dict')."""
        return self.style_runs(index)

    def text_blocks(self, index):
        """Return unrotated multi-line/multi-span text blocks extracted via page.get_text('dict')."""
        page = self.doc[index]
        flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
        blocks = page.get_text("dict", flags=flags).get("blocks", [])
        result = []
        for block_no, block in enumerate(blocks):
            if block.get("type") != 0:
                continue
            block_lines = []
            for line_no, line in enumerate(block.get("lines", [])):
                spans = [s for s in line.get("spans", []) if s.get("text", "")]
                if not any(s["text"].strip() for s in spans):
                    continue
                direction = tuple(line.get("dir", (1.0, 0.0)))
                block_lines.append({
                    "line_no": line_no,
                    "bbox": tuple(line["bbox"]),
                    "direction": direction,
                    "spans": [
                        {
                            "kind": "span",
                            "text": s["text"],
                            "bbox": tuple(s["bbox"]),
                            "origin": tuple(s.get("origin", (s["bbox"][0], s["bbox"][3]))),
                            "size": float(s["size"]),
                            "color": int(s["color"]),
                            "flags": int(s.get("flags", 0)),
                            "font": s.get("font", ""),
                            "direction": direction,
                            "block_no": block_no,
                            "line_no": line_no,
                            "span_no": span_no,
                        }
                        for span_no, s in enumerate(spans)
                    ],
                })
            if block_lines:
                result.append({
                    "kind": "block",
                    "block_no": block_no,
                    "bbox": tuple(block["bbox"]),
                    "lines": block_lines,
                })
        return result

    def is_scanned_page(self, index) -> bool:
        page = self.doc[index]
        bounds = (page.rect * page.derotation_matrix).normalize()
        page_area = max(1.0, bounds.get_area())
        for info in page.get_image_info():
            rect = (fitz.Rect(info["bbox"]).normalize() & bounds).normalize()
            if not rect.is_empty and rect.get_area() / page_area >= 0.85:
                return True
        return False

    def paragraph_blocks(self, index):
        """page.get_text('dict') hiyerarşisinden paragraf/sütun bloklarını satır ve span stilleriyle çıkarır."""
        page = self.doc[index]
        flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
        blocks = page.get_text("dict", flags=flags).get("blocks", [])
        scanned = self.is_scanned_page(index)
        result = []
        uid = 0

        for src_block_no, block in enumerate(blocks):
            if block.get("type") != 0:
                continue
            raw_lines = []
            for src_line_no, line in enumerate(block.get("lines", [])):
                spans = [s for s in line.get("spans", []) if s.get("text", "")]
                if not any(s["text"].strip() for s in spans):
                    continue
                direction = tuple(line.get("dir", (1.0, 0.0)))
                horizontal = abs(direction[0] - 1.0) < 0.05 and abs(direction[1]) < 0.05

                # Aynı satırda geniş yatay boşlukla ayrılan ayrı sütunları böl
                if horizontal and len(spans) > 1:
                    groups = []
                    cur_group = [spans[0]]
                    cur_rect = fitz.Rect(spans[0]["bbox"]).normalize()
                    for sp in spans[1:]:
                        sp_rect = fitz.Rect(sp["bbox"]).normalize()
                        gap = sp_rect.x0 - cur_rect.x1
                        max_sz = max(float(cur_group[-1].get("size", 11.0)), float(sp.get("size", 11.0)))
                        if gap > max(max_sz * 2.0, 24.0):
                            groups.append(cur_group)
                            cur_group = [sp]
                            cur_rect = sp_rect
                        else:
                            cur_group.append(sp)
                            cur_rect |= sp_rect
                    groups.append(cur_group)
                else:
                    groups = [spans]

                for g_spans in groups:
                    if not any(s["text"].strip() for s in g_spans):
                        continue
                    g_rect = fitz.Rect(g_spans[0]["bbox"]).normalize()
                    for gs in g_spans[1:]:
                        g_rect |= fitz.Rect(gs["bbox"]).normalize()
                    raw_lines.append({
                        "line_no": src_line_no,
                        "bbox": (g_rect.x0, g_rect.y0, g_rect.x1, g_rect.y1),
                        "direction": direction,
                        "spans": [
                            {
                                "kind": "span",
                                "text": s["text"],
                                "bbox": tuple(s["bbox"]),
                                "origin": tuple(s.get("origin", (s["bbox"][0], s["bbox"][3]))),
                                "size": float(s["size"]),
                                "color": int(s["color"]),
                                "flags": int(s.get("flags", 0)),
                                "font": s.get("font", ""),
                                "direction": direction,
                                "block_no": src_block_no,
                                "line_no": src_line_no,
                                "span_no": span_no,
                                "hidden": s.get("alpha", 255) == 0,
                            }
                            for span_no, s in enumerate(g_spans)
                        ],
                    })

            if not raw_lines:
                continue

            if scanned:
                line_groups = [[ln] for ln in raw_lines]
            else:
                # Yatay örtüşmesi olmayan ayrı sütun gruplarını ayır; aynı taban çizgisindeki karışık puntolu yakın parçaları aynı satırda birleştir
                line_groups = []
                for ln in raw_lines:
                    lrect = fitz.Rect(ln["bbox"]).normalize()
                    placed = False
                    for grp in line_groups:
                        grect = fitz.Rect(grp[0]["bbox"]).normalize()
                        for gl in grp[1:]:
                            grect |= fitz.Rect(gl["bbox"]).normalize()
                        horiz_ov = min(grect.x1, lrect.x1) - max(grect.x0, lrect.x0)
                        same_row_line = None
                        for gl in grp:
                            gl_rect = fitz.Rect(gl["bbox"]).normalize()
                            vert_ov = min(gl_rect.y1, lrect.y1) - max(gl_rect.y0, lrect.y0)
                            if vert_ov > min(gl_rect.height, lrect.height) * 0.4:
                                gap = max(lrect.x0 - gl_rect.x1, gl_rect.x0 - lrect.x1)
                                max_sz = max(
                                    float(gl["spans"][-1]["size"]) if gl.get("spans") else 11.0,
                                    float(ln["spans"][0]["size"]) if ln.get("spans") else 11.0,
                                )
                                if gap <= max(max_sz * 1.6, 24.0):
                                    same_row_line = gl
                                    break
                        if same_row_line is not None:
                            if lrect.x0 >= fitz.Rect(same_row_line["bbox"]).x0:
                                same_row_line["spans"].extend(ln["spans"])
                            else:
                                same_row_line["spans"] = ln["spans"] + same_row_line["spans"]
                            merged_rect = fitz.Rect(same_row_line["bbox"]).normalize() | lrect
                            same_row_line["bbox"] = (merged_rect.x0, merged_rect.y0, merged_rect.x1, merged_rect.y1)
                            placed = True
                            break
                        if horiz_ov > 2.0 or abs(lrect.x0 - grect.x0) < 28.0:
                            # Başlık ve gövde aynı PDF bloğunda olsa bile ayrı düzenlenir.
                            prev = max(grp[-1]["spans"], key=lambda sp: len(sp["text"].strip()))
                            cur = max(ln["spans"], key=lambda sp: len(sp["text"].strip()))
                            if max(prev["size"], cur["size"]) > min(prev["size"], cur["size"]) * 1.18:
                                continue
                            grp.append(ln)
                            placed = True
                            break
                    if not placed:
                        line_groups.append([ln])

            for grp in line_groups:
                b_rect = fitz.Rect(grp[0]["bbox"]).normalize()
                for gl in grp[1:]:
                    b_rect |= fitz.Rect(gl["bbox"]).normalize()
                all_grp_spans = [sp for gl in grp for sp in gl["spans"] if sp.get("text", "").strip()]
                dominant = max(all_grp_spans, key=lambda s: len(s["text"].strip())) if all_grp_spans else grp[0]["spans"][0]
                joined_text = "\n".join("".join(s["text"] for s in gl["spans"]) for gl in grp)
                result.append({
                    "kind": "block",
                    "block_no": uid,
                    "src_block_no": src_block_no,
                    "bbox": (b_rect.x0, b_rect.y0, b_rect.x1, b_rect.y1),
                    "direction": grp[0]["direction"],
                    "is_scanned": scanned,
                    "lines": grp,
                    "text": joined_text,
                    "size": float(dominant["size"]),
                    "color": int(dominant["color"]),
                    "flags": int(dominant.get("flags", 0)),
                    "font": dominant.get("font", ""),
                    "origin": tuple(dominant.get("origin", (b_rect.x0, b_rect.y1))),
                })
                uid += 1

        return self._scan_paragraphs(result) if scanned else result

    @staticmethod
    def _scan_paragraphs(rows):
        """OCR'nin yapay blok sınırlarından bağımsız olarak aynı sütundaki satırları birleştir."""
        def follows(group, current):
            prev = group["lines"][-1]
            a, b = fitz.Rect(prev["bbox"]), fitz.Rect(current["bbox"])
            em = group["size"]
            if current["direction"] != (1.0, 0.0) or group["direction"] != current["direction"]:
                return False
            if not (0.82 * em < current["size"] < 1.2 * em and 0.8 * em < b.y0 - a.y0 < 1.52 * em):
                return False
            # İlk satır girintisi sola dönebilir. Yeni bir sağ girinti yeni paragraftır.
            indent = b.x0 - group["bbox"][0]
            if not -2.8 * em <= indent <= 0.65 * em or (len(group["lines"]) > 1 and indent < -0.65 * em):
                return False
            text = "".join(sp["text"] for sp in prev["spans"]).strip()
            following = current["text"].strip()
            if (not text or not following or text.isupper() or following.isupper()
                    or re.match(r"^(?:[•▪●]|\d+[.)]\s)", following)):
                return False
            column_right = max(group["bbox"][2], b.x1)
            if a.width < 9 * em or a.x1 < column_right - max(3 * em, a.width * 0.22):
                return False
            if text.endswith((".", "!", "?")) and following[0].isupper():
                if (abs(a.x1 - b.x1) > max(3 * em, a.width * 0.22)
                        or current["src_block_no"] != prev["spans"][0]["block_no"]):
                    return False
            return True

        groups = []
        for row in sorted(rows, key=lambda r: (r["bbox"][1], r["bbox"][0])):
            match = next((g for g in reversed(groups) if follows(g, row)), None)
            if match is None:
                groups.append(row)
            else:
                match["lines"].extend(row["lines"])
                match["bbox"] = tuple(fitz.Rect(match["bbox"]) | fitz.Rect(row["bbox"]))

        for group in groups:
            lines = group["lines"]
            if len(lines) == 1:
                continue
            spans = [sp for line in lines for sp in line["spans"]]
            group["size"] = float(np.median([sp["size"] for sp in spans]))
            # OCR bazen tek başına duran bir veya iki harfi kalın diye etiketler.
            # Yalnızca gizli katmandaki, iki normal parça arasındaki bu sapmayı düzelt.
            for prev, sp, nxt in zip(spans, spans[1:], spans[2:]):
                if (sp["hidden"] and sp["flags"] & 16 and len(sp["text"].strip()) <= 2
                        and prev["hidden"] and nxt["hidden"] and prev["font"] == nxt["font"]
                        and not prev["flags"] & 18 and sp["font"].split("-")[0] == prev["font"].split("-")[0]):
                    sp["font"] = prev["font"]
                    sp["flags"] &= ~16
            parts = []
            for i, line in enumerate(lines):
                chunks = [sp["text"].replace("\xa0", " ").replace("\xad", "-").replace("\u2010", "-")
                          for sp in line["spans"]]
                if i + 1 < len(lines):
                    # Baskıdaki satır sonu hecesi, düzenleme sırasında kelimenin parçasıdır.
                    tail = chunks[-1].rstrip()
                    following = lines[i + 1]["spans"][0]["text"].lstrip()
                    if tail.endswith("-") and following[:1].islower():
                        chunks[-1] = tail[:-1]
                    else:
                        chunks[-1] = tail + " "
                line["flow_chunks"] = chunks
                parts.append("".join(chunks))
            group["text"] = "".join(parts)
        return groups

    def block_for_span(self, index, span_item):
        if span_item is None:
            return None
        blocks = self.paragraph_blocks(index)
        target_rect = fitz.Rect(span_item["bbox"]).normalize()
        hits = [blk for blk in blocks if fitz.Rect(blk["bbox"]).intersects(target_rect)]
        if hits:
            return min(hits, key=lambda b: fitz.Rect(b["bbox"]).get_area())
        target_block_no = span_item.get("block_no")
        for blk in blocks:
            if blk.get("src_block_no") == target_block_no or blk["block_no"] == target_block_no:
                return blk
        return None

    def span_at(self, index, point, line=None):
        """Verilen PDF koordinatındaki span stil, punto ve renk bilgilerini döndürür."""
        pt = fitz.Point(point)
        if line is not None and line.get("kind") == "span":
            chosen = line
        else:
            if line is None:
                all_spans = self.text_spans(index)
                hits = [item for item in all_spans if pt in fitz.Rect(item["bbox"])]
                if not hits:
                    return None
                chosen = min(hits, key=lambda s: fitz.Rect(s["bbox"]).get_area())
            else:
                spans = line.get("spans") or []
                hit_spans = [s for s in spans if pt in fitz.Rect(s["bbox"]) and s.get("text", "").strip()]
                chosen = (
                    min(hit_spans, key=lambda s: fitz.Rect(s["bbox"]).get_area())
                    if hit_spans
                    else line
                )
        style = detect_font_style(chosen.get("font", ""), int(chosen.get("flags", 0)))
        color_int = int(chosen.get("color", 0))
        return {
            "text": chosen["text"],
            "bbox": tuple(chosen["bbox"]),
            "origin": tuple(chosen.get("origin", (chosen["bbox"][0], chosen["bbox"][3]))),
            "size": float(chosen["size"]),
            "color": color_int,
            "color_hex": f"#{color_int & 0xffffff:06x}",
            "flags": int(chosen.get("flags", 0)),
            "font": chosen.get("font", ""),
            "family": style["family"],
            "exact_family": style["exact_family"],
            "bold": style["bold"],
            "italic": style["italic"],
        }

    def recommended_font_size(self, index):
        """Sayfa boyutuna orantılı başlangıç puntosunu (A4 için ~12 pt) hesaplar."""
        page = self.doc[index]
        bounds = (page.rect * page.derotation_matrix).normalize()
        diag = math.hypot(bounds.width, bounds.height)
        raw = 12.0 * (diag / 1031.0)
        clamped = max(8.0, min(48.0, raw))
        return round(clamped * 2.0) / 2.0

    @contextmanager
    def _preserve_annots(self, index):
        xref = self.doc[index].xref
        annotation_type, annotations = self.doc.xref_get_key(xref, "Annots")
        has_annots = annotation_type != "null" and annotations.strip() != "[]"
        if has_annots:
            self.doc.xref_set_key(xref, "Annots", "[]")
        try:
            yield self.doc[index]
        finally:
            if has_annots:
                self.doc.xref_set_key(xref, "Annots", annotations)

    @staticmethod
    def _tighten_span_bounds(rect, all_spans, bounds):
        rect = fitz.Rect(rect).normalize()
        x0, y0, x1, y1 = rect.x0, rect.y0, rect.x1, rect.y1
        prev_y1 = None
        next_y0 = None
        left_x1 = None
        right_x0 = None
        cy_rect = (rect.y0 + rect.y1) * 0.5
        cx_rect = (rect.x0 + rect.x1) * 0.5

        for other in all_spans:
            o = fitz.Rect(other["bbox"]).normalize()
            inter = rect & o
            if (
                not inter.is_empty
                and rect.get_area() > 0
                and o.get_area() > 0
                and inter.get_area() / rect.get_area() > 0.75
                and inter.get_area() / o.get_area() > 0.75
            ):
                continue

            vert_overlap = min(rect.y1, o.y1) - max(rect.y0, o.y0)
            horiz_overlap = min(rect.x1, o.x1) - max(rect.x0, o.x0)

            # Yatay komşular (aynı satır üzerindeki diğer span'lar)
            if vert_overlap > 2.0:
                cx_other = (o.x0 + o.x1) * 0.5
                if cx_other < cx_rect and o.x1 <= rect.x0 + 2.5:
                    if left_x1 is None or o.x1 > left_x1:
                        left_x1 = o.x1
                elif cx_other > cx_rect and o.x0 >= rect.x1 - 2.5:
                    if right_x0 is None or o.x0 < right_x0:
                        right_x0 = o.x0

            # Dikey komşular (üst ve alt satırlar)
            if horiz_overlap > 0.5 and vert_overlap <= min(rect.height, o.height) * 0.45:
                cy_other = (o.y0 + o.y1) * 0.5
                if cy_other < cy_rect:
                    if prev_y1 is None or o.y1 > prev_y1:
                        prev_y1 = o.y1
                elif cy_other > cy_rect:
                    if next_y0 is None or o.y0 < next_y0:
                        next_y0 = o.y0

        if prev_y1 is not None and rect.y0 - prev_y1 < 2.0:
            mid_top = (prev_y1 + rect.y0) * 0.5
            y0 = max(rect.y0, mid_top, prev_y1 + 0.8)
        if next_y0 is not None and next_y0 - rect.y1 < 2.0:
            mid_bot = (rect.y1 + next_y0) * 0.5
            y1 = min(rect.y1, mid_bot, next_y0 - 0.8)
        if y1 <= y0 + 1.0:
            y0, y1 = cy_rect - 0.5, cy_rect + 0.5

        if left_x1 is not None and rect.x0 - left_x1 < 2.0:
            x0 = min(rect.x1 - 0.8, max(rect.x0 + 0.25, left_x1 + 0.35))
        if right_x0 is not None and right_x0 - rect.x1 < 2.0:
            x1 = max(x0 + 0.8, min(rect.x1 - 0.25, right_x0 - 0.35))
        if x1 <= x0 + 0.8:
            x0, x1 = cx_rect - 0.4, cx_rect + 0.4

        return (fitz.Rect(x0, y0, x1, y1) & bounds).normalize()

    @staticmethod
    def _estimate_pure_background(arr, iy0, iy1, ix0, ix1):
        h, w, _ = arr.shape
        ring_mask = np.ones((h, w), dtype=bool)
        ring_mask[iy0:iy1, ix0:ix1] = False
        ring = arr[ring_mask]
        if len(ring) == 0:
            return np.array([255.0, 255.0, 255.0], dtype=np.float32), 0.0
        q = ring.astype(np.int32) >> 2
        keys = (q[:, 0] << 12) | (q[:, 1] << 6) | q[:, 2]
        vals, counts = np.unique(keys, return_counts=True)
        mode_key = vals[int(np.argmax(counts))]
        c0 = np.median(ring[keys == mode_key], axis=0)
        ring_dist = np.max(np.abs(ring.astype(np.float32) - c0), axis=1)
        pure = ring[ring_dist <= 24.0]
        if len(pure) < max(8, len(ring) // 6):
            pure = ring[ring_dist <= 45.0]
        if len(pure) == 0:
            pure = ring
        exact_keys = (
            (pure[:, 0].astype(np.int32) << 16)
            | (pure[:, 1].astype(np.int32) << 8)
            | pure[:, 2].astype(np.int32)
        )
        e_vals, e_counts = np.unique(exact_keys, return_counts=True)
        top_idx = int(np.argmax(e_counts))
        if e_counts[top_idx] * 4 >= len(pure):
            packed = int(e_vals[top_idx])
            bg_rgb = np.array([(packed >> 16) & 255, (packed >> 8) & 255, packed & 255], dtype=np.float32)
        else:
            bg_rgb = np.median(pure, axis=0).astype(np.float32)
        noise = float(np.percentile(np.max(np.abs(pure.astype(np.float32) - bg_rgb), axis=1), 95))
        return bg_rgb, noise

    @classmethod
    def _sample_background(cls, page, unrot_rect):
        rot_rect = (fitz.Rect(unrot_rect) * page.rotation_matrix).normalize()
        outer = (rot_rect + (-3, -3, 3, 3)) & page.rect
        if outer.is_empty or outer.width < 2 or outer.height < 2:
            return (1.0, 1.0, 1.0)
        pix = page.get_pixmap(clip=outer, colorspace=fitz.csRGB, alpha=False)
        if pix.width < 1 or pix.height < 1:
            return (1.0, 1.0, 1.0)
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
        ix0 = max(0, int(round(rot_rect.x0 - outer.x0)))
        iy0 = max(0, int(round(rot_rect.y0 - outer.y0)))
        ix1 = min(pix.width, int(round(rot_rect.x1 - outer.x0)))
        iy1 = min(pix.height, int(round(rot_rect.y1 - outer.y0)))
        bg_rgb, _ = cls._estimate_pure_background(arr, iy0, iy1, ix0, ix1)
        return (float(bg_rgb[0]) / 255.0, float(bg_rgb[1]) / 255.0, float(bg_rgb[2]) / 255.0)

    @staticmethod
    def _find_valley_y(row_ink, start_idx, end_idx, prefer_side):
        start_idx = max(0, min(len(row_ink) - 1, start_idx))
        end_idx = max(start_idx, min(len(row_ink) - 1, end_idx))
        sub = row_ink[start_idx:end_idx + 1]
        if len(sub) == 0:
            return start_idx
        min_val = int(sub.min())
        valley = sub <= min_val
        runs = []
        i = 0
        while i < len(valley):
            if valley[i]:
                j = i
                while j + 1 < len(valley) and valley[j + 1]:
                    j += 1
                runs.append((i, j))
                i = j + 1
            else:
                i += 1
        best = max(runs, key=lambda r: (r[1] - r[0], -abs((r[0] + r[1]) * 0.5 - len(sub) * 0.5)))
        r0, r1 = best
        if prefer_side == "top" and r0 == 0 and r1 < len(sub) - 1:
            return start_idx + max(0, r1 - 2)
        if prefer_side == "bottom" and r1 == len(sub) - 1 and r0 > 0:
            return start_idx + min(len(sub) - 1, r0 + 2)
        return start_idx + (r0 + r1) // 2

    def _wipe_scanned_line(self, index, rect, all_lines, bounds, cuts=(None, None), row_height=None):
        page = self.doc[index]
        rect = fitz.Rect(rect).normalize()
        prev_rect = None
        next_rect = None
        left_x1 = None
        right_x0 = None
        cy_rect = (rect.y0 + rect.y1) * 0.5

        for other in all_lines:
            o = fitz.Rect(other["bbox"]).normalize()
            inter = rect & o
            if not inter.is_empty and rect.get_area() > 0 and inter.get_area() / rect.get_area() > 0.75:
                continue
            if o.x1 > rect.x0 - 2.0 and o.x0 < rect.x1 + 2.0:
                cy_other = (o.y0 + o.y1) * 0.5
                if cy_other < cy_rect:
                    if prev_rect is None or o.y1 > prev_rect.y1:
                        prev_rect = o
                elif cy_other > cy_rect:
                    if next_rect is None or o.y0 < next_rect.y0:
                        next_rect = o
            elif min(rect.y1, o.y1) - max(rect.y0, o.y0) > 2.0:
                if o.x1 <= rect.x0 + 1.0 and (left_x1 is None or o.x1 > left_x1):
                    left_x1 = o.x1
                if o.x0 >= rect.x1 - 1.0 and (right_x0 is None or o.x0 < right_x0):
                    right_x0 = o.x0

        x0 = max(bounds.x0, rect.x0 - 6.0)
        x1 = min(bounds.x1, rect.x1 + max(12.0, rect.width * 0.12))
        if left_x1 is not None:
            x0 = max(x0, left_x1 + 0.8)
        if right_x0 is not None:
            x1 = min(x1, right_x0 - 0.8)
        if x1 <= x0 + 2.0:
            x0, x1 = rect.x0, rect.x1

        search_top = max(bounds.y0, rect.y0 - 8.0)
        if prev_rect is not None:
            search_top = max(search_top, (prev_rect.y0 + prev_rect.y1) * 0.5 + prev_rect.height * 0.2)
        search_bot = min(bounds.y1, rect.y1 + 8.0)
        if next_rect is not None:
            search_bot = min(search_bot, (next_rect.y0 + next_rect.y1) * 0.5 - next_rect.height * 0.2)
        if search_bot <= search_top + 2.0:
            return

        scale = 3.0
        unrot_band = (fitz.Rect(x0, search_top, x1, search_bot) & bounds).normalize()
        rot_band = (unrot_band * page.rotation_matrix).normalize()
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=rot_band, colorspace=fitz.csRGB, alpha=False)
        if pix.width < 2 or pix.height < 2:
            return
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
        if page.rotation:
            arr = np.rot90(arr, k=(page.rotation % 360) // 90)
        h_px, w_px, _ = arr.shape

        bg_rgb, noise = self._estimate_pure_background(arr, h_px, h_px, 0, 0)
        gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
        bg_gray = float(0.299 * bg_rgb[0] + 0.587 * bg_rgb[1] + 0.114 * bg_rgb[2])
        thresh_g = max(16.0, noise * 2.0 + 7.0)
        ink_map = (np.abs(gray - bg_gray) > thresh_g) | (
            np.max(np.abs(arr.astype(np.float32) - bg_rgb), axis=2) > thresh_g + 4.0
        )
        if int(ink_map.sum()) < 4:
            return

        row_ink = ink_map.sum(axis=1)
        ocr_y0_px = max(0, min(h_px - 1, int(round((rect.y0 - search_top) * scale))))
        ocr_y1_px = max(ocr_y0_px + 1, min(h_px - 1, int(round((rect.y1 - search_top) * scale))))
        ocr_h_px = max(1, round(row_height * scale) if row_height else ocr_y1_px - ocr_y0_px)

        top_px = self._find_valley_y(row_ink, 0, min(h_px - 1, ocr_y0_px + int(ocr_h_px * 0.22)), "top")
        bot_px = self._find_valley_y(row_ink, max(0, ocr_y1_px - int(ocr_h_px * 0.22)), h_px - 1, "bottom")
        y_top = search_top + top_px / scale
        y_bot = search_top + bot_px / scale

        if y_bot <= y_top + 2.0:
            fallback = self._tighten_span_bounds(rect, all_lines, bounds)
            y_top, y_bot = fallback.y0, fallback.y1
            top_px = max(0, min(h_px - 1, int(round((y_top - search_top) * scale))))
            bot_px = max(top_px + 1, min(h_px - 1, int(round((y_bot - search_top) * scale))))

        # Refine horizontal bounds using column ink projection so slightly shifted OCR edges never leave last/first glyph slices.
        col_ink = ink_map[top_px:max(top_px + 1, bot_px), :].sum(axis=0)
        ocr_x0_px = max(0, min(w_px - 1, int(round((rect.x0 - unrot_band.x0) * scale))))
        ocr_x1_px = max(ocr_x0_px + 1, min(w_px - 1, int(round((rect.x1 - unrot_band.x0) * scale))))

        x0_px = max(0, ocr_x0_px - int(round(2.0 * scale)))
        if x0_px < ocr_x0_px and col_ink[x0_px:ocr_x0_px + 3].any():
            zero_run = 0
            pos = ocr_x0_px
            while pos >= 0:
                if col_ink[pos] == 0:
                    zero_run += 1
                    if zero_run >= 10:
                        x0_px = min(ocr_x0_px, pos + 7)
                        break
                else:
                    zero_run = 0
                pos -= 1
            else:
                x0_px = 0

        x1_px = min(w_px - 1, ocr_x1_px + int(round(2.0 * scale)))
        scan_start = max(0, ocr_x1_px - 4)
        if col_ink[scan_start:].any():
            zero_run = 0
            pos = scan_start
            while pos < w_px:
                if col_ink[pos] == 0:
                    zero_run += 1
                    if zero_run >= 10:
                        x1_px = max(x1_px, pos - 7)
                        break
                else:
                    zero_run = 0
                pos += 1
            else:
                x1_px = w_px - 1

        # OCR kutuları harf kenarlarını tam izlemiyor. Kesimi en yakın beyaz aralığa taşı.
        def gutter(x):
            pos = round((x - unrot_band.x0) * scale)
            runs = np.flatnonzero(np.diff(np.r_[0, col_ink == 0, 0])).reshape(-1, 2)
            centers = [(a + b) // 2 for a, b in runs if b - a >= 3 and a - 6 <= pos <= b + 6]
            return min(centers, key=lambda c: abs(c - pos), default=None)

        left, right = cuts
        if left is not None:
            x0_px = gutter(left)
        if right is not None:
            x1_px = gutter(right)
        if x0_px is None or x1_px is None or x0_px >= x1_px:
            return None
        clean_x0 = unrot_band.x0 + x0_px / scale
        clean_x1 = unrot_band.x0 + x1_px / scale
        clean_rect = (fitz.Rect(clean_x0, y_top, clean_x1, y_bot) & bounds).normalize()
        if clean_rect.is_empty or clean_rect.width < 1.0 or clean_rect.height < 1.0:
            return

        # Compute pure background from clean valley rows (zero ink pixels).
        top_clean = arr[top_px, x0_px:x1_px + 1][~ink_map[top_px, x0_px:x1_px + 1]] if (~ink_map[top_px, x0_px:x1_px + 1]).any() else arr[top_px, x0_px:x1_px + 1]
        bot_clean = arr[bot_px, x0_px:x1_px + 1][~ink_map[bot_px, x0_px:x1_px + 1]] if (~ink_map[bot_px, x0_px:x1_px + 1]).any() else arr[bot_px, x0_px:x1_px + 1]
        valley_pixels = np.concatenate([top_clean, bot_clean], axis=0)
        exact_keys = (
            (valley_pixels[:, 0].astype(np.int32) << 16)
            | (valley_pixels[:, 1].astype(np.int32) << 8)
            | valley_pixels[:, 2].astype(np.int32)
        )
        e_vals, e_counts = np.unique(exact_keys, return_counts=True)
        top_idx = int(np.argmax(e_counts))
        if e_counts[top_idx] * 4 >= len(valley_pixels):
            packed = int(e_vals[top_idx])
            fill_rgb = np.array([(packed >> 16) & 255, (packed >> 8) & 255, packed & 255], dtype=np.float32)
        else:
            fill_rgb = np.median(valley_pixels, axis=0).astype(np.float32)
        spread = float(np.percentile(np.max(np.abs(valley_pixels.astype(np.float32) - fill_rgb), axis=1), 90))

        del page
        with self._preserve_annots(index) as clean_page:
            bg_float = (float(fill_rgb[0]) / 255.0, float(fill_rgb[1]) / 255.0, float(fill_rgb[2]) / 255.0)
            clean_page.add_redact_annot(clean_rect, fill=bg_float, cross_out=False)
            clean_page.apply_redactions(
                images=fitz.PDF_REDACT_IMAGE_PIXELS,
                text=fitz.PDF_REDACT_TEXT_NONE,
                graphics=fitz.PDF_REDACT_LINE_ART_NONE,
            )

        if spread > 4.0 and bot_px > top_px and x1_px > x0_px:
            # Gradient/textured scanned background: fill entire clean_rect seamlessly from top/bottom valley columns.
            patch_w = x1_px - x0_px + 1
            col_top = np.broadcast_to(np.median(top_clean, axis=0), (patch_w, 3)).astype(np.float32).copy()
            col_bot = np.broadcast_to(np.median(bot_clean, axis=0), (patch_w, 3)).astype(np.float32).copy()
            top_band_lo = max(0, top_px - 1)
            top_band_hi = min(h_px, top_px + 2)
            bot_band_lo = max(0, bot_px - 1)
            bot_band_hi = min(h_px, bot_px + 2)
            for idx_x, x in enumerate(range(x0_px, x1_px + 1)):
                t_valid = ~ink_map[top_band_lo:top_band_hi, x]
                if t_valid.any():
                    col_top[idx_x] = np.median(arr[top_band_lo:top_band_hi, x][t_valid], axis=0)
                b_valid = ~ink_map[bot_band_lo:bot_band_hi, x]
                if b_valid.any():
                    col_bot[idx_x] = np.median(arr[bot_band_lo:bot_band_hi, x][b_valid], axis=0)
            if patch_w > 2:
                for col_arr in (col_top, col_bot):
                    for _ in range(3):
                        col_arr[1:-1] = 0.25 * col_arr[:-2] + 0.5 * col_arr[1:-1] + 0.25 * col_arr[2:]
            ys = np.linspace(0.0, 1.0, bot_px - top_px)[:, None, None]
            full_patch = np.clip(np.rint((1.0 - ys) * col_top[None, :, :] + ys * col_bot[None, :, :]), 0, 255).astype(np.uint8)
            buf = io.BytesIO()
            Image.fromarray(full_patch, "RGB").save(buf, format="PNG")
            self.doc[index].insert_image(clean_rect, stream=buf.getvalue(), keep_proportion=False)
        return clean_rect

    def change_text(
        self,
        index,
        item,
        value,
        size,
        color,
        origin=None,
        direction=(1.0, 0.0),
        font_family=None,
        bold=None,
        italic=None,
        auto_fit=True,
    ):
        all_spans = self.text_spans(index)
        page = self.doc[index]
        rect = None
        tight_rect = None
        bounds = (page.rect * page.derotation_matrix).normalize()
        has_image = False
        if item is not None:
            rect = fitz.Rect(item["bbox"]).normalize()
            origin = fitz.Point(item["origin"])
            direction = item.get("direction", (1.0, 0.0))
            tight_rect = self._tighten_span_bounds(rect, all_spans, bounds)
            has_image = any(fitz.Rect(info["bbox"]).intersects(tight_rect) for info in page.get_image_info())
        elif origin is None:
            raise ValueError("Metnin konumunu sayfa üzerinde seçin.")
        else:
            origin = fitz.Point(origin)

        flags = int(item.get("flags", 0)) if item else 0
        font_name = item.get("font", "") if item else ""
        fontfile = _pick_font(flags, font_name, family=font_family, bold=bold, italic=italic, text=value)
        text_lines = value.splitlines() if value else []
        if value and not text_lines:
            text_lines = [value]

        applied_size = float(size)

        with self.edit("Metin düzenleme"):
            del page
            if item is not None:
                with self._preserve_annots(index) as clean_page:
                    clean_page.add_redact_annot(tight_rect, fill=None, cross_out=False)
                    clean_page.apply_redactions(
                        images=fitz.PDF_REDACT_IMAGE_NONE,
                        graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                    )
                if has_image and not tight_rect.is_empty:
                    self._wipe_scanned_line(index, rect, all_spans, bounds)
            page = self.doc[index]

            if value:
                rgb = _hex_to_rgb(color)
                resource = f"Sayfa_{fontfile.stem}"
                horizontal = abs(direction[0] - 1.0) < 0.05 and abs(direction[1]) < 0.05
                if horizontal:
                    font = fitz.Font(fontfile=str(fontfile))
                    bounds = (page.rect * page.derotation_matrix).normalize()
                    if tight_rect is not None and len(text_lines) == 1:
                        right_limit = bounds.x1 - 4.0
                        for other in all_spans:
                            o = fitz.Rect(other["bbox"]).normalize()
                            inter = rect & o
                            if not inter.is_empty and rect.get_area() > 0 and inter.get_area() / rect.get_area() > 0.75:
                                continue
                            if o.x0 >= rect.x1 - 2.0 and min(rect.y1, o.y1) - max(rect.y0, o.y0) > 2.0:
                                right_limit = min(right_limit, o.x0 - 3.0)
                        right_limit = max(origin.x + 12.0, right_limit)
                        avail_w = max(12.0, right_limit - origin.x)

                        fit_size = float(size)
                        if auto_fit:
                            while fit_size > 6.0:
                                w_req = font.text_length(value, fontsize=fit_size)
                                if w_req <= avail_w:
                                    break
                                fit_size = max(6.0, fit_size - 0.25)

                        page.insert_text(
                            origin,
                            value,
                            fontsize=fit_size,
                            fontname=resource,
                            fontfile=str(fontfile),
                            color=rgb,
                        )
                        applied_size = fit_size
                    elif tight_rect is not None:
                        x0 = max(bounds.x0 + 2.0, min(origin.x, bounds.x1 - 24.0))
                        y0 = max(bounds.y0 + 2.0, min(tight_rect.y0 - 0.5, bounds.y1 - float(size) * 1.2))

                        right_limit = bounds.x1 - 4.0
                        for other in all_spans:
                            o = fitz.Rect(other["bbox"]).normalize()
                            inter = rect & o
                            if not inter.is_empty and rect.get_area() > 0 and inter.get_area() / rect.get_area() > 0.75:
                                continue
                            if o.x0 > tight_rect.x1 - 2.0 and min(tight_rect.y1, o.y1) - max(tight_rect.y0, o.y0) > 2.0:
                                right_limit = min(right_limit, o.x0 - 3.0)
                        right_limit = max(x0 + 24.0, right_limit)

                        target_w = min(right_limit - x0, max(tight_rect.width + 6.0, 24.0))
                        fit_size = float(size)
                        if auto_fit:
                            while fit_size > 6.0:
                                w_req = max(font.text_length(line, fontsize=fit_size) for line in text_lines) + 4.0
                                if w_req <= target_w:
                                    break
                                fit_size = max(6.0, fit_size - 0.5)

                        needed_w = max(font.text_length(line, fontsize=fit_size) for line in text_lines) + 8.0
                        needed_h = max(1, len(text_lines)) * fit_size * 1.35 + 6.0
                        x1 = min(right_limit, max(x0 + target_w, x0 + needed_w))
                        y1 = min(bounds.y1 - 4.0, max(tight_rect.y1 + 4.0, y0 + needed_h))

                        box = fitz.Rect(x0, y0, x1, y1)
                        rc = page.insert_textbox(
                            box,
                            value,
                            fontsize=fit_size,
                            fontname=resource,
                            fontfile=str(fontfile),
                            color=rgb,
                            lineheight=1.25,
                        )
                        while rc < 0 and auto_fit and fit_size > 6.0:
                            fit_size = max(6.0, fit_size - 0.5)
                            needed_h = max(1, len(text_lines)) * fit_size * 1.35 + 6.0
                            box = fitz.Rect(x0, y0, x1, min(bounds.y1 - 4.0, max(y1, y0 + needed_h)))
                            rc = page.insert_textbox(
                                box,
                                value,
                                fontsize=fit_size,
                                fontname=resource,
                                fontfile=str(fontfile),
                                color=rgb,
                                lineheight=1.25,
                            )
                        if rc < 0:
                            expanded = fitz.Rect(x0, y0, right_limit, bounds.y1 - 4.0)
                            rc = page.insert_textbox(
                                expanded,
                                value,
                                fontsize=fit_size,
                                fontname=resource,
                                fontfile=str(fontfile),
                                color=rgb,
                                lineheight=1.25,
                            )
                        if rc < 0:
                            raise ValueError("Metin sayfaya sığmıyor. Yazı boyutunu küçültün veya yeni satır ekleyin.")
                        applied_size = fit_size
                    else:
                        right_margin = max(16.0, min(40.0, bounds.width * 0.04))
                        x0 = max(bounds.x0 + 2.0, min(origin.x, bounds.x1 - 28.0))
                        y0 = max(bounds.y0 + 2.0, min(origin.y - float(size) * 0.9, bounds.y1 - float(size) * 1.2))
                        x1 = max(x0 + 24.0, bounds.x1 - right_margin)
                        fit_size = float(size)
                        needed_h = max(1, len(text_lines)) * fit_size * 1.35 + 18.0
                        y1 = min(bounds.y1 - 4.0, y0 + needed_h)
                        box = fitz.Rect(x0, y0, x1, y1)
                        rc = page.insert_textbox(
                            box,
                            value,
                            fontsize=fit_size,
                            fontname=resource,
                            fontfile=str(fontfile),
                            color=rgb,
                            lineheight=1.25,
                        )
                        while rc < 0 and auto_fit and fit_size > 6.0:
                            fit_size = max(6.0, fit_size - 0.5)
                            needed_h = max(1, len(text_lines)) * fit_size * 1.35 + 18.0
                            y1 = min(bounds.y1 - 4.0, max(y1, y0 + needed_h))
                            box = fitz.Rect(x0, y0, x1, y1)
                            rc = page.insert_textbox(
                                box,
                                value,
                                fontsize=fit_size,
                                fontname=resource,
                                fontfile=str(fontfile),
                                color=rgb,
                                lineheight=1.25,
                            )
                        if rc < 0:
                            expanded = fitz.Rect(x0, y0, x1, bounds.y1 - 4.0)
                            rc = page.insert_textbox(
                                expanded,
                                value,
                                fontsize=fit_size,
                                fontname=resource,
                                fontfile=str(fontfile),
                                color=rgb,
                                lineheight=1.25,
                            )
                        if rc < 0:
                            raise ValueError("Metin sayfaya sığmıyor. Yazı boyutunu küçültün veya yeni satır ekleyin.")
                        applied_size = fit_size
                else:
                    angle = math.degrees(math.atan2(-direction[1], direction[0]))
                    page.insert_text(
                        origin,
                        value,
                        fontsize=size,
                        fontname=resource,
                        fontfile=str(fontfile),
                        color=rgb,
                        lineheight=1.25,
                        morph=(origin, fitz.Matrix(angle)),
                    )
        return applied_size

    def _embedded_fonts(self, page, rows):
        """Yüklü olmayan yazı tiplerinde PDF'in kullanılabilir TrueType yüzlerini ara."""
        def key(name):
            name = re.sub(r"[^a-z0-9]", "", _strip_subset_prefix(name).lower())
            return re.sub(r"(?:psmt|mt|regular)$", "", name)

        needed = {}
        for row in rows:
            for frag in row:
                name = frag.get("font")
                if not name:
                    continue
                bold, italic = bool(frag.get("bold")), bool(frag.get("italic"))
                if not resolve_exact_system_font(name, bold, italic, frag["text"])[0]:
                    needed[key(name)] = name
        result = {}
        if not needed:
            return result
        for xref, ext, _, base, *_ in page.get_fonts():
            name = needed.get(key(base))
            if not name or ext != "ttf" or not xref:
                continue
            try:
                data = self.doc.extract_font(xref)[3]
                if not data:
                    continue
                font = fitz.Font(fontbuffer=data)
            except (ValueError, RuntimeError):
                continue
            path = Path(self.work.name) / f"face_{xref}.ttf"
            path.write_bytes(data)
            style = (name, bool(font.flags["bold"]), bool(font.flags["italic"]))
            result.setdefault(style, []).append((path, font))
        return result

    def _edit_line_ends(self, index, block, before, after, others, bounds, embedded):
        """Sığan düzenlemelerde değişmeyen satırları ve satır başlarını PDF'te bırak."""
        lines = block["lines"]
        if (block.get("is_scanned") or len(before) != len(after) or len(lines) != len(after)
                or any(tuple(line["direction"]) != (1.0, 0.0) for line in lines)):
            return False

        targets = []
        writes = []
        for line, original, edited in zip(lines, before, after):
            if original == edited:
                continue
            spans = line["spans"]
            if len(spans) != len(original):
                return False
            start = 0
            while start < min(len(original), len(edited)) and original[start] == edited[start]:
                start += 1
            if start == len(spans):
                return False

            first = spans[start]
            x, y = first["origin"]
            if any(abs(sp["origin"][1] - y) > 0.5 for sp in spans[start:]):
                return False
            rect = fitz.Rect(first["bbox"])
            for sp in spans[start + 1:]:
                rect |= fitz.Rect(sp["bbox"])
            neighbors = others + [ln for ln in lines if ln is not line] + spans[:start]
            target = self._tighten_span_bounds(rect, neighbors, bounds)
            if target.is_empty or any(target.intersects(fitz.Rect(sp["bbox"])) for sp in neighbors):
                return False
            targets.append(target)

            limit = bounds.x1 - 4
            for other in others:
                box = fitz.Rect(other["bbox"])
                if box.x0 >= rect.x1 - 2 and box.y0 < y < box.y1:
                    limit = min(limit, box.x0 - 3)
            max_size = max(sp["size"] for sp in spans)
            for frag in edited[start:]:
                text, size = frag["text"], frag["size"]
                # Karmaşık yazılarda glif şekillendirmeyi HTML motoruna bırak.
                if size > max_size + 0.1 or not text.isprintable() or re.search(r"[\u0590-\u1cff]", text):
                    return False
                path = _fragment_font(frag, embedded)
                font = _FONT_OBJ_CACHE.get(str(path)) or fitz.Font(fontfile=str(path))
                if not all(font.has_glyph(ord(ch)) for ch in set(text) if not ch.isspace()):
                    return False
                writes.append(((x, y), text, path, size, frag["color"]))
                x += font.text_length(text, fontsize=size)
                if x > limit:
                    return False

        if not targets:
            return False
        with self.edit("Metin düzenleme"):
            with self._preserve_annots(index) as page:
                for rect in targets:
                    page.add_redact_annot(rect, fill=False)
                page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
            page = self.doc[index]
            for pos, text, path, size, color in writes:
                written = page.insert_text(pos, text, fontfile=str(path), fontname=f"Sayfa_{path.stem}",
                                           fontsize=size, color=_hex_to_rgb(color))
                if not written and text.strip():
                    raise ValueError("Metin sayfaya sığmıyor. Yazı boyutunu küçültün.")
        return True

    @staticmethod
    def _scan_text_runs(paragraphs, embedded):
        """Aynı biçimli OCR parçalarını birleştirip açık paragraf sonlarını ayır."""
        result = []
        for row in paragraphs:
            runs = []
            for frag in row:
                path = _fragment_font(frag, embedded)
                style = (path, frag["size"], frag["color"])
                if runs and runs[-1][0] == style:
                    runs[-1] = (style, runs[-1][1] + frag["text"])
                else:
                    runs.append((style, frag["text"]))
            result.append(runs)
        return result

    @staticmethod
    def _scan_wrap(rows, width, indent, scale, fonts):
        """Kelimeleri sütuna sığdır, tek başına taşan uzun kelimeyi harften böl."""
        output = []
        for row in rows:
            line, pending = [], []
            used = 0.0
            available = width - indent if not output else width
            for style, text in row:
                path, size, _ = style
                font = fonts[path]
                for token in re.findall(r"\s+|\S+", text):
                    advance = font.text_length(token, fontsize=size * scale)
                    if token.isspace():
                        if line:
                            pending.append((style, token, advance))
                        continue
                    spaces = sum(part[2] for part in pending)
                    if line and used + spaces + advance > available:
                        output.append(line)
                        line, pending = [], []
                        used, spaces, available = 0.0, 0.0, width
                    line.extend(pending)
                    used += spaces
                    pending = []
                    if advance <= available:
                        line.append((style, token, advance))
                        used += advance
                    else:
                        for char in token:
                            cw = font.text_length(char, fontsize=size * scale)
                            if line and used + cw > available:
                                output.append(line)
                                line, used, available = [], 0.0, width
                            line.append((style, char, cw))
                            used += cw
            output.append(line)
        return output

    def _replace_scan_paragraph(self, index, block, original, paragraphs, others, bounds, embedded, auto_fit):
        lines = block["lines"]
        rect = fitz.Rect(block["bbox"])
        em = block["size"]
        rows = self._scan_text_runs(paragraphs, embedded)
        before = self._scan_text_runs(original or [], embedded)
        fonts = {path: fitz.Font(fontfile=str(path)) for path in {s[0] for row in rows for s, _ in row}}
        baselines = [float(np.median([sp["origin"][1] for sp in ln["spans"]])) for ln in lines]
        step = float(np.median(np.diff(baselines))) if len(lines) > 1 else em * 1.2
        neighbors = [line for other in others for line in other["lines"]]
        bottom = bounds.y1 - 3
        for line in neighbors:
            box = fitz.Rect(line["bbox"])
            if box.x0 < rect.x1 and box.x1 > rect.x0 and box.y0 > baselines[-1] - em * 0.3:
                next_base = min(sp["origin"][1] for sp in line["spans"])
                next_size = max(sp["size"] for sp in line["spans"])
                bottom = min(bottom, max(box.y0, next_base - next_size * 0.88) - 0.4)

        # İlk değişikliğin üstündeki satırları hem taramada hem metin katmanında bırak.
        first = offset = 0
        if rows and before and len(lines) > 1:
            old = [(style, c) for style, text in before[0] for c in text]
            new = [(style, c) for style, text in rows[0] for c in text]
            common = next((i for i, pair in enumerate(zip(old, new)) if pair[0] != pair[1]),
                          min(len(old), len(new)))
            for line in lines[:-1]:
                length = sum(map(len, line["flow_chunks"]))
                if offset + length > common:
                    break
                offset += length
                first += 1
            # Önceki satırın sonundaki yarım kelimeyi de birlikte kaydır.
            while first and not old[offset - 1][1].isspace():
                first -= 1
                offset -= sum(map(len, lines[first]["flow_chunks"]))
            tail = []
            for style, text in rows[0]:
                if offset < len(text):
                    tail.append((style, text[offset:]))
                offset = max(0, offset - len(text))
            # Son satıra ekleme yapıldığında sadece o satırı küçültme. Gerekirse
            # paragrafın tamamındaki satır aralıklarını birlikte ayarla.
            if first:
                count = len(self._scan_wrap([tail, *rows[1:]], rect.width, 0, 1, fonts))
                if baselines[first] + (count - 1) * 1.02 * em + em * 0.24 > bottom:
                    first = 0
            if first:
                rows[0] = tail

        neighbors.extend(lines[:first])
        target = fitz.Rect(lines[first]["bbox"])
        for line in lines[first + 1:]:
            target |= fitz.Rect(line["bbox"])
        clean = self._tighten_span_bounds(target, neighbors, bounds)
        if clean.is_empty:
            raise ValueError("Paragraf sınırları ayırt edilemedi.")
        with self._preserve_annots(index) as page:
            page.add_redact_annot(clean, fill=False)
            page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)

        # Görünür PDF yazısı önceki düzenlemede tarama piksellerinin yerini almış olabilir.
        hidden = [ln for ln in lines[first:] if any(sp["hidden"] for sp in ln["spans"])]
        if hidden:
            ink = fitz.Rect(hidden[0]["bbox"])
            for line in hidden[1:]:
                ink |= fitz.Rect(line["bbox"])
            band = self._wipe_scanned_line(index, ink, neighbors, bounds, row_height=step)
            if band is None:
                raise ValueError("Taramada paragraf sınırları ayırt edilemedi.")
        if not any(text.strip() for row in rows for _, text in row):
            return 1.0

        indent = max(0, lines[0]["bbox"][0] - rect.x0) if not first else 0
        # Önce doğal puntoda sar. Boşluk biterse önce satır aralığını daralt.
        top = baselines[first] - 0.82 * em
        for percent in range(100, 59 if auto_fit else 99, -1):
            scale = percent / 100
            wrapped = self._scan_wrap(rows, rect.width, indent, scale, fonts)
            sizes = [max((style[1] for style, _, _ in row), default=em) * scale for row in wrapped]
            heights = [max(a, b) for a, b in zip(sizes, sizes[1:])]
            space = bottom - top - sizes[0] * 0.82 - sizes[-1] * 0.24
            if space >= sum(heights) * 1.02:
                break
        else:
            raise ValueError("Paragraf alttaki içeriğe taşıyor. Metni kısaltın veya puntoyu küçültün.")

        leading = min(max(1.02, step / em), space / sum(heights)) if heights else 1
        baseline = top + sizes[0] * 0.82
        page = self.doc[index]
        for i, row in enumerate(wrapped):
            x = rect.x0 + (indent if i == 0 else 0)
            if i:
                baseline += heights[i - 1] * leading
            # Aynı stili taşıyan sözcükleri tek PDF metin işlemiyle yaz.
            runs = []
            for style, text, advance in row:
                if runs and runs[-1][0] == style:
                    runs[-1][1] += text
                else:
                    runs.append([style, text, x])
                x += advance
            for (path, size, color), text, start in runs:
                if not page.insert_text((start, baseline), text, fontsize=size * scale,
                                        fontname=f"Sayfa_{path.stem}", fontfile=str(path),
                                        color=_hex_to_rgb(color), render_mode=0):
                    raise ValueError("Metin sayfaya sığmıyor.")
        return scale

    def _replace_scan_row(self, index, block, original, row, others, bounds, embedded, auto_fit):
        """Tarama görselini ve üzerindeki aranabilir yazıyı aynı taban çizgisinde düzenle."""
        spans = block["lines"][0]["spans"]
        rect = fitz.Rect(block["bbox"])
        start, end, new_end = 0, len(spans), len(row)
        if original and len(original) == len(spans):
            while start < min(end, new_end) and original[start] == row[start]:
                start += 1
            # Satır sonu silinirken kalan son sözcüğün boşluğu da silinmiş olabilir.
            if start + 1 == new_end and new_end < end:
                last = original[start]
                if dict(last, text=last["text"].rstrip()) == row[start]:
                    start += 1
            while end > start and new_end > start and original[end - 1] == row[new_end - 1]:
                end -= 1
                new_end -= 1
        # Yeni bir parça araya giriyorsa onu izleyen kelimeleri de yeniden yerleştir.
        if start == end or (start == new_end and end < len(spans)):
            start = min(start, len(spans) - 1)
            end, new_end = len(spans), len(row)

        fonts = {}

        def measure(frag):
            path = _fragment_font(frag, embedded)
            if path not in fonts:
                fonts[path] = fitz.Font(fontfile=str(path))
            return path, fonts[path].text_length(frag["text"], fontsize=frag["size"])

        metrics = [measure(frag) for frag in row]
        if end < len(spans):
            gap = spans[end]["origin"][0] - spans[start]["origin"][0]
            width = sum(w for _, w in metrics[start:new_end])
            if gap <= 0 or width > gap * 1.08 or width < gap * 0.85:
                end, new_end = len(spans), len(row)

        left = spans[start]["origin"][0] - 1 if start else None
        right = spans[end]["origin"][0] - 1 if end < len(spans) else None
        # Önceki düzenlemede görünür PDF metnine dönüşmüş satırın altında mürekkep kalmaz.
        has_ocr = any(sp["hidden"] for sp in spans)
        band = self._wipe_scanned_line(index, rect, others, bounds, (left, right)) if has_ocr else None
        if has_ocr and band is None and (left is not None or right is not None):
            # Dar boşlukta bir harfi kesme riski varsa satırın tamamını yerleştir.
            start, end, new_end = 0, len(spans), len(row)
            band = self._wipe_scanned_line(index, rect, others, bounds)

        x = spans[start]["origin"][0]
        baseline = float(np.median([sp["origin"][1] for sp in spans[start:end]]))
        limit = spans[end]["origin"][0] if end < len(spans) else rect.x1
        if end == len(spans):
            # Kısa son satırları, aynı sütundaki diğer satırların kenarına kadar uzat.
            for other in others:
                box = fitz.Rect(other["bbox"])
                if abs(box.x0 - rect.x0) < 12 and abs(box.y0 - rect.y0) < 3 * rect.height:
                    limit = max(limit, box.x1)
            for other in others:
                box = fitz.Rect(other["bbox"])
                if box.x0 >= rect.x1 - 1 and box.y0 < baseline < box.y1:
                    limit = min(limit, box.x0 - 2)

        # Gizli OCR kutusunun yüksekliği komşu satırlarla örtüşebilir.
        # Görseldeki boşlukları ve gerçek glif ölçülerini kullan.
        if band is None:
            if has_ocr:
                raise ValueError("Taramada satır sınırları ayırt edilemedi. Değişiklik uygulanmadı.")
            band = self._tighten_span_bounds(rect, others, bounds)
        width = sum(w for _, w in metrics[start:new_end])
        ascent = descent = 0
        for frag, (path, _) in zip(row[start:new_end], metrics[start:new_end]):
            bbox = ImageFont.truetype(str(path), 128).getbbox(frag["text"], anchor="ls")
            ascent = max(ascent, -bbox[1] * frag["size"] / 128)
            descent = max(descent, bbox[3] * frag["size"] / 128)
        # Sözcük değiştirilince iki taraftaki özgün sözcük aralıklarını koru.
        stretch_word = (limit - x) / width if end < len(spans) and width else 1.0
        fit = min(1.0, (limit - x) / max(0.01, width * stretch_word),
                  (band.height - 0.4) / max(0.01, ascent + descent))
        if width and (fit < 0.45 or (not auto_fit and fit < 0.99)):
            raise ValueError("Metin taramadaki satıra sığmıyor. Metni kısaltın veya puntoyu küçültün.")
        baseline = max(band.y0 + 0.2 + ascent * fit, min(baseline, band.y1 - 0.2 - descent * fit))

        page = self.doc[index]
        for i, (frag, (path, advance)) in enumerate(zip(row, metrics)):
            keep = i < start or i >= new_end
            if keep:
                old_i = i if i < start else end + i - new_end
                sp = spans[old_i]
                pos = fitz.Point(sp["origin"])
                size = frag["size"]
                invisible = sp["hidden"]
                span_width = fitz.Rect(sp["bbox"]).width
                if sp["text"].endswith(" ") and not frag["text"].endswith(" "):
                    span_width = fonts[path].text_length(frag["text"], fontsize=size)
                if frag["text"].endswith(" ") and old_i + 1 < len(spans):
                    span_width = max(span_width, spans[old_i + 1]["origin"][0] - pos.x)
                stretch = span_width / max(advance, 0.01)
            else:
                pos = fitz.Point(x, baseline)
                size = frag["size"] * fit
                invisible = False
                stretch = stretch_word
                x += advance * fit * stretch
            # Değişmeyen tarama pikselleri üzerinde yalnızca aranabilir OCR yazısı kalsın.
            written = page.insert_text(
                pos, frag["text"], fontname=f"Sayfa_{path.stem}", fontfile=str(path),
                fontsize=size, color=_hex_to_rgb(frag["color"]),
                render_mode=3 if invisible else 0,
                morph=(pos, fitz.Matrix(stretch, 1)) if stretch != 1 and advance else None,
            )
            if not written and frag["text"].strip():
                raise ValueError("Metin taramadaki satıra sığmıyor.")
        return fit

    def replace_block_html(self, index, block_item, rich_paragraphs, origin=None, auto_fit=True, original=None):
        """Önce satırda yerinde düzenlemeyi dener, taşmada zengin metni yeniden yerleştirir."""
        if block_item is None and origin is None:
            raise ValueError("Metnin konumunu sayfa üzerinde seçin.")

        all_blocks = self.paragraph_blocks(index)
        page = self.doc[index]
        bounds = (page.rect * page.derotation_matrix).normalize()
        block_rect = None
        tight_rect = None
        other_blocks = all_blocks
        scan_band = None
        embedded = self._embedded_fonts(page, rich_paragraphs)
        has_image = False

        if block_item is not None:
            block_rect = fitz.Rect(block_item["bbox"]).normalize()
            other_blocks = [
                b for b in all_blocks
                if b.get("block_no") != block_item.get("block_no")
                and not (
                    fitz.Rect(b["bbox"]).intersects(block_rect)
                    and block_rect.get_area() > 0
                    and (fitz.Rect(b["bbox"]) & block_rect).get_area() / block_rect.get_area() > 0.75
                )
            ]
            if original and rich_paragraphs and self._edit_line_ends(
                index, block_item, original, rich_paragraphs, other_blocks, bounds, embedded
            ):
                return 1.0
            tight_rect = self._tighten_span_bounds(block_rect, other_blocks, bounds)
            has_image = any(fitz.Rect(info["bbox"]).intersects(tight_rect) for info in page.get_image_info())

        has_content = any(
            (frag.get("text") or "").strip()
            for p_frags in rich_paragraphs
            for frag in p_frags
        )
        applied_scale = 1.0

        with self.edit("Metin düzenleme"):
            del page
            if block_item is not None:
                if block_item.get("is_scanned") and tuple(block_item["direction"]) == (1.0, 0.0):
                    flow = len(block_item["lines"]) > 1
                    if not flow and has_content and len(rich_paragraphs) == 1:
                        # Tek satırlık bir paragraf da yazı uzayınca aşağı doğru büyüyebilir.
                        runs = self._scan_text_runs(rich_paragraphs, embedded)[0]
                        width = sum(fitz.Font(fontfile=str(path)).text_length(text, fontsize=size)
                                    for (path, size, _), text in runs)
                        flow = width > block_rect.width * 1.04
                    if flow:
                        return self._replace_scan_paragraph(
                            index, block_item, original, rich_paragraphs, other_blocks, bounds, embedded, auto_fit
                        )
                with self._preserve_annots(index) as clean_page:
                    clean_page.add_redact_annot(tight_rect, fill=False)
                    clean_page.apply_redactions(
                        images=fitz.PDF_REDACT_IMAGE_NONE,
                        graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                    )
                if has_image and block_item.get("is_scanned") and not tight_rect.is_empty:
                    if has_content and len(rich_paragraphs) == 1 and tuple(block_item["direction"]) == (1.0, 0.0):
                        return self._replace_scan_row(
                            index, block_item, original[0] if original else None, rich_paragraphs[0],
                            other_blocks, bounds, embedded, auto_fit,
                        )
                    scan_band = self._wipe_scanned_line(index, block_rect, other_blocks, bounds)

            page = self.doc[index]
            if has_content:
                bounds = (page.rect * page.derotation_matrix).normalize()
                html, css, fonts_dir = build_html_and_css(rich_paragraphs, embedded=embedded)
                archive = fitz.Archive(str(fonts_dir))
                for faces in embedded.values():
                    for path, font in faces:
                        archive.add((font.buffer, path.name))

                if block_item is not None:
                    direction = block_item.get("direction", (1.0, 0.0))
                    horizontal = abs(direction[0] - 1.0) < 0.05 and abs(direction[1]) < 0.05
                    if horizontal:
                        right_limit = bounds.x1 - 4.0
                        has_right_sibling = False
                        for other in other_blocks:
                            o = fitz.Rect(other["bbox"]).normalize()
                            if o.x0 >= block_rect.x1 - 2.0 and min(block_rect.y1, o.y1) - max(block_rect.y0, o.y0) > 2.0:
                                has_right_sibling = True
                                right_limit = min(right_limit, o.x0 - 3.0)

                        x0 = max(bounds.x0 + 1.0, min(block_rect.x0, bounds.x1 - 24.0))
                        y0 = max(bounds.y0 + 1.0, block_rect.y0 - 2.0)
                        if has_right_sibling:
                            x1 = max(x0 + 24.0, right_limit)
                        else:
                            default_right = bounds.x1 - max(18.0, bounds.width * 0.04)
                            x1 = min(right_limit, max(block_rect.x1 + 10.0, default_right))

                        next_block_y0 = bounds.y1 - 4.0
                        for other in other_blocks:
                            o = fitz.Rect(other["bbox"]).normalize()
                            if o.x1 > x0 + 1.0 and o.x0 < x1 - 1.0 and o.y0 >= block_rect.y1 - 1.5:
                                next_block_y0 = min(next_block_y0, o.y0 - 2.0)

                        dom_size = max(
                            (float(f.get("size", 11.0)) for p_frags in rich_paragraphs for f in p_frags),
                            default=11.0,
                        )
                        if has_right_sibling:
                            safe_max_y1 = min(next_block_y0, block_rect.y1 + max(4.0, dom_size * 0.35))
                        else:
                            expand_allow = max(block_rect.height * 1.5, dom_size * 4.0, 24.0)
                            safe_max_y1 = min(next_block_y0, block_rect.y1 + expand_allow)
                        safe_max_y1 = min(bounds.y1 - 2.0, max(y0 + dom_size * 1.45, safe_max_y1))

                        if scan_band is not None:
                            # Çok satırlı yapıştırma, alttaki basılı satıra taşmamalı.
                            y0 = scan_band.y0
                            bottom = min((b["bbox"][1] for b in other_blocks
                                          if b["bbox"][1] > y0 and b["bbox"][0] < x1
                                          and b["bbox"][2] > x0), default=bounds.y1)
                            safe_max_y1 = max(scan_band.y1, min(safe_max_y1, bottom - 1))
                            if safe_max_y1 - y0 < dom_size * len(rich_paragraphs) * 0.9:
                                raise ValueError("Taramada yeni satır için yeterli boşluk yok.")
                        target_rect = fitz.Rect(x0, y0, x1, safe_max_y1)
                        spare, scale = page.insert_htmlbox(
                            target_rect,
                            html,
                            css=css,
                            archive=archive,
                            scale_low=1,
                        )
                        if spare < 0:
                            if auto_fit:
                                spare, scale = page.insert_htmlbox(
                                    target_rect,
                                    html,
                                    css=css,
                                    archive=archive,
                                    scale_low=0,
                                )
                            elif scan_band is None:
                                fallback_rect = fitz.Rect(x0, y0, x1, min(bounds.y1 - 2.0, next_block_y0))
                                spare, scale = page.insert_htmlbox(
                                    fallback_rect,
                                    html,
                                    css=css,
                                    archive=archive,
                                    scale_low=1,
                                )
                                if spare < 0:
                                    spare, scale = page.insert_htmlbox(
                                        fallback_rect,
                                        html,
                                        css=css,
                                        archive=archive,
                                        scale_low=0,
                                    )
                        if spare < 0:
                            raise ValueError("Metin sayfaya sığmıyor. Yazı boyutunu küçültün veya yeni satır ekleyin.")
                        applied_scale = float(scale)
                    else:
                        # Dönük metinlerde de her parça kendi yazı tipiyle çizilir.
                        angle = math.degrees(math.atan2(-direction[1], direction[0]))
                        matrix = fitz.Matrix(angle)
                        original_lines = block_item["lines"]
                        for i, row in enumerate(rich_paragraphs):
                            if i < len(original_lines):
                                pos = fitz.Point(original_lines[i]["spans"][0]["origin"])
                            else:
                                pos = baseline + fitz.Point(-direction[1], direction[0]) * height
                            baseline = fitz.Point(pos)
                            height = max((f["size"] for f in row), default=12.0) * 1.25
                            for frag in row:
                                text = frag["text"]
                                path = _fragment_font(frag, embedded)
                                font = fitz.Font(fontfile=str(path))
                                page.insert_text(
                                    pos, text, fontsize=frag["size"], fontname=f"Sayfa_{path.stem}",
                                    fontfile=str(path), color=_hex_to_rgb(frag["color"]), morph=(pos, matrix),
                                )
                                pos += fitz.Point(direction) * font.text_length(text, fontsize=frag["size"])
                else:
                    pt = fitz.Point(origin)
                    dom_size = max(
                        (float(f.get("size", 12.0)) for p_frags in rich_paragraphs for f in p_frags),
                        default=12.0,
                    )
                    right_margin = max(16.0, min(40.0, bounds.width * 0.04))
                    x0 = max(bounds.x0 + 2.0, min(pt.x, bounds.x1 - 28.0))
                    y0 = max(bounds.y0 + 2.0, min(pt.y - dom_size * 0.9, bounds.y1 - dom_size * 1.4))
                    x1 = max(x0 + 24.0, bounds.x1 - right_margin)
                    y1 = bounds.y1 - 4.0
                    box = fitz.Rect(x0, y0, x1, y1)
                    spare, scale = page.insert_htmlbox(
                        box,
                        html,
                        css=css,
                        archive=archive,
                        scale_low=1,
                    )
                    if spare < 0:
                        spare, scale = page.insert_htmlbox(
                            box,
                            html,
                            css=css,
                            archive=archive,
                            scale_low=0,
                        )
                    if spare < 0:
                        raise ValueError("Metin sayfaya sığmıyor. Yazı boyutunu küçültün veya yeni satır ekleyin.")
                    applied_scale = float(scale)

        return applied_scale

    def change_rich_block(self, index, block_item, rich_lines):
        """Çoklu stile sahip bir bloğu her parçasının rengi, fontu ve puntosunu koruyarak PDF'e yazar."""
        if block_item is None:
            return
        all_spans = self.text_spans(index)
        other_spans = [s for s in all_spans if s.get("block_no") != block_item.get("block_no")]
        page = self.doc[index]
        bounds = (page.rect * page.derotation_matrix).normalize()
        orig_lines = block_item.get("lines", [])
        redact_targets = []
        for ol in orig_lines:
            lrect = fitz.Rect(ol["bbox"]).normalize()
            t_rect = self._tighten_span_bounds(lrect, other_spans, bounds)
            has_img = any(fitz.Rect(info["bbox"]).intersects(t_rect) for info in page.get_image_info())
            redact_targets.append((lrect, t_rect, has_img))

        with self.edit("Blok metin düzenleme"):
            del page
            if redact_targets:
                with self._preserve_annots(index) as clean_page:
                    for _, t_rect, _ in redact_targets:
                        if not t_rect.is_empty:
                            clean_page.add_redact_annot(t_rect, fill=None, cross_out=False)
                    clean_page.apply_redactions(
                        images=fitz.PDF_REDACT_IMAGE_NONE,
                        graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                    )
                for lrect, t_rect, has_img in redact_targets:
                    if has_img and not t_rect.is_empty:
                        self._wipe_scanned_line(index, lrect, other_spans, bounds)

            page = self.doc[index]
            last_x = float(block_item["bbox"][0])
            last_y = float(block_item["bbox"][1]) + 12.0

            for line_idx, fragments in enumerate(rich_lines):
                if line_idx < len(orig_lines) and orig_lines[line_idx].get("spans"):
                    first_span = next(
                        (s for s in orig_lines[line_idx]["spans"] if s.get("text", "").strip()),
                        orig_lines[line_idx]["spans"][0],
                    )
                    x_start, y_baseline = first_span.get("origin", (orig_lines[line_idx]["bbox"][0], orig_lines[line_idx]["bbox"][3]))
                else:
                    max_sz = max((float(f.get("size", 12.0)) for f in fragments), default=12.0)
                    x_start = last_x
                    y_baseline = last_y + max_sz * 1.3
                last_x, last_y = float(x_start), float(y_baseline)
                cursor_x = float(x_start)

                for frag in fragments:
                    frag_text = frag.get("text", "")
                    if not frag_text:
                        continue
                    frag_size = max(4.0, float(frag.get("size", 12.0)))
                    frag_color = frag.get("color", "#000000")
                    frag_family = frag.get("family")
                    frag_font = frag.get("font", "")
                    frag_bold = bool(frag.get("bold", False))
                    frag_italic = bool(frag.get("italic", False))
                    fontfile = _pick_font(
                        0,
                        font_name=frag_font,
                        family=frag_family,
                        bold=frag_bold,
                        italic=frag_italic,
                        text=frag_text,
                    )
                    font = fitz.Font(fontfile=str(fontfile))
                    adv = font.text_length(frag_text, fontsize=frag_size)
                    if frag_text.strip():
                        page.insert_text(
                            fitz.Point(cursor_x, float(y_baseline)),
                            frag_text,
                            fontsize=frag_size,
                            fontname=f"Sayfa_{fontfile.stem}",
                            fontfile=str(fontfile),
                            color=_hex_to_rgb(frag_color),
                        )
                    cursor_x += adv

    def whiteout(self, index, rect):
        rect = fitz.Rect(rect).normalize()
        if rect.width < 2 or rect.height < 2:
            return
        with self.edit("Beyaz kapatıcı"):
            with self._preserve_annots(index) as clean_page:
                clean_page.add_redact_annot(rect, fill=(1, 1, 1), cross_out=False)
                clean_page.apply_redactions(
                    images=fitz.PDF_REDACT_IMAGE_PIXELS,
                    graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                )
            self.doc[index].draw_rect(rect, color=None, fill=(1, 1, 1), overlay=True)

    def highlight(self, index, rect):
        rect = fitz.Rect(rect).normalize()
        if rect.width < 2 or rect.height < 2:
            return
        with self.edit("Vurgula"):
            self.doc[index].draw_rect(rect, color=None, fill=(1.0, 0.90, 0.25), fill_opacity=0.38, overlay=True)

    def signature(self, index, point, path):
        page = self.doc[index]
        bounds = (page.rect * page.derotation_matrix).normalize()
        rect = fitz.Rect(point.x, point.y, min(point.x + 135, bounds.x1), min(point.y + 64, bounds.y1))
        if min(rect.width, rect.height) < 4:
            raise ValueError("İmzayı sayfanın içine yerleştirin.")
        with self.edit("İmza"):
            page.insert_image(rect, filename=str(path), keep_proportion=True)

    def watermark(self, index, text):
        page = self.doc[index]
        fontfile = str(_pick_font(0))
        font = fitz.Font(fontfile=fontfile)
        rect = (page.rect * page.derotation_matrix).normalize()
        size = min(54, rect.width * 0.8 / max(1, font.text_length(text, fontsize=1)))
        center = (rect.tl + rect.br) / 2
        start = center - fitz.Point(font.text_length(text, fontsize=size) / 2, -size * 0.32)
        with self.edit("Filigran"):
            page.insert_text(
                start,
                text,
                fontfile=fontfile,
                fontname="SayfaWatermark",
                fontsize=size,
                color=(0.35, 0.37, 0.45),
                fill_opacity=0.23,
                morph=(center, fitz.Matrix(32)),
            )

    def images(self, index):
        """Return unrotated embedded image descriptors on page `index`."""
        page = self.doc[index]
        bounds = (page.rect * page.derotation_matrix).normalize()
        page_area = max(1.0, bounds.get_area())
        has_text = bool(self.lines(index))
        result = []
        seen_xrefs = set()
        for info in page.get_images(full=True):
            xref = int(info[0])
            img_w, img_h = int(info[2]), int(info[3])
            if img_w <= 1 and img_h <= 1:
                continue
            if xref in seen_xrefs:
                continue
            seen_xrefs.add(xref)
            rects = page.get_image_rects(xref)
            for raw in rects:
                rect = (fitz.Rect(raw).normalize() & bounds).normalize()
                if rect.is_empty or rect.width < 2.0 or rect.height < 2.0:
                    continue
                if has_text and rect.get_area() / page_area > 0.92:
                    continue
                result.append({
                    "kind": "image",
                    "xref": xref,
                    "bbox": (rect.x0, rect.y0, rect.x1, rect.y1),
                    "count": len(rects),
                })
        return result

    def drawings(self, index):
        """Return unrotated vector drawing descriptors on page `index`."""
        page = self.doc[index]
        bounds = (page.rect * page.derotation_matrix).normalize()
        page_area = max(1.0, bounds.get_area())
        result = []
        for idx, drawing in enumerate(page.get_drawings()):
            raw = fitz.Rect(drawing["rect"]).normalize()
            if raw.width < 0.5 and raw.height < 0.5:
                continue
            x0 = max(bounds.x0, min(bounds.x1, raw.x0))
            y0 = max(bounds.y0, min(bounds.y1, raw.y0))
            x1 = max(bounds.x0, min(bounds.x1, raw.x1))
            y1 = max(bounds.y0, min(bounds.y1, raw.y1))
            rect = fitz.Rect(x0, y0, x1, y1).normalize()
            if rect.width < 0.5 and rect.height < 0.5:
                continue
            if drawing.get("fill") is not None and rect.get_area() / page_area > 0.90:
                continue
            result.append({
                "kind": "drawing",
                "id": idx,
                "bbox": (rect.x0, rect.y0, rect.x1, rect.y1),
                "width": float(drawing.get("width") or 1.0),
                "has_fill": drawing.get("fill") is not None,
            })
        return result

    def delete_image(self, index, xref, rect=None):
        page = self.doc[index]
        rects = page.get_image_rects(xref)
        target = fitz.Rect(rect).normalize() if rect is not None else (fitz.Rect(rects[0]).normalize() if rects else None)
        del page
        with self.edit("Görsel silme"):
            if target is not None and not target.is_empty:
                with self._preserve_annots(index) as clean_page:
                    clean_page.add_redact_annot(target, fill=None, cross_out=False)
                    clean_page.apply_redactions(
                        images=fitz.PDF_REDACT_IMAGE_REMOVE,
                        text=fitz.PDF_REDACT_TEXT_NONE,
                        graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                    )
            else:
                self.doc[index].delete_image(xref)

    def delete_drawing(self, index, rect, stroke_width=1.0):
        r = fitz.Rect(rect).normalize()
        pad = max(2.0, float(stroke_width) * 0.75 + 1.0)
        target = fitz.Rect(r.x0 - pad, r.y0 - pad, r.x1 + pad, r.y1 + pad)
        probe = fitz.Rect(r.x0 - 0.5, r.y0 - 0.5, r.x1 + 0.5, r.y1 + 0.5)
        before = sum(
            1
            for d in self.drawings(index)
            if fitz.Rect(d["bbox"][0] - 0.5, d["bbox"][1] - 0.5, d["bbox"][2] + 0.5, d["bbox"][3] + 0.5).intersects(probe)
        )
        with self.edit("Çizim silme"):
            with self._preserve_annots(index) as clean_page:
                clean_page.add_redact_annot(target, fill=None, cross_out=False)
                clean_page.apply_redactions(
                    images=fitz.PDF_REDACT_IMAGE_NONE,
                    text=fitz.PDF_REDACT_TEXT_NONE,
                    graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                )
            after = sum(
                1
                for d in self.drawings(index)
                if fitz.Rect(d["bbox"][0] - 0.5, d["bbox"][1] - 0.5, d["bbox"][2] + 0.5, d["bbox"][3] + 0.5).intersects(probe)
            )
            if before > 0 and after >= before:
                tight = fitz.Rect(r.x0 - 1.0, r.y0 - 1.0, r.x1 + 1.0, r.y1 + 1.0)
                with self._preserve_annots(index) as clean_page:
                    clean_page.add_redact_annot(tight, fill=None, cross_out=False)
                    clean_page.apply_redactions(
                        images=fitz.PDF_REDACT_IMAGE_NONE,
                        text=fitz.PDF_REDACT_TEXT_NONE,
                        graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
                    )

    def clean_region(self, index, rect):
        rect = fitz.Rect(rect).normalize()
        if rect.width < 2 or rect.height < 2:
            return
        bg = self._sample_background(self.doc[index], rect)
        with self.edit("Bölge temizle"):
            with self._preserve_annots(index) as clean_page:
                clean_page.add_redact_annot(rect, fill=bg, cross_out=False)
                clean_page.apply_redactions(
                    images=fitz.PDF_REDACT_IMAGE_PIXELS,
                    text=fitz.PDF_REDACT_TEXT_NONE,
                    graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
                )
            self.doc[index].draw_rect(rect, color=None, fill=bg, overlay=True)

    def insert_image(self, index, rect, image_path):
        page = self.doc[index]
        bounds = (page.rect * page.derotation_matrix).normalize()
        target = (fitz.Rect(rect).normalize() & bounds).normalize()
        if min(target.width, target.height) < 4:
            raise ValueError("Görseli sayfanın içine yerleştirin.")
        src = Path(image_path)
        stream = None
        if src.suffix.lower() in (".webp", ".bmp", ".tif", ".tiff"):
            buf = io.BytesIO()
            with Image.open(src) as img:
                mode = "RGBA" if img.mode in ("RGBA", "LA", "PA") else "RGB"
                img.convert(mode).save(buf, format="PNG")
            stream = buf.getvalue()
        del page
        with self.edit("Görsel ekleme"):
            if stream is not None:
                self.doc[index].insert_image(target, stream=stream, keep_proportion=False, overlay=True)
            else:
                self.doc[index].insert_image(target, filename=str(src), keep_proportion=False, overlay=True)

    @staticmethod
    def _dash_spec(width, dashed):
        if not dashed:
            return None
        dash = max(3, round(float(width) * 3))
        gap = max(2, round(float(width) * 2))
        return f"[{dash} {gap}] 0"

    def draw_line(self, index, p1, p2, color="#3B82F6", width=2.0, dashed=False):
        pt1 = fitz.Point(p1)
        pt2 = fitz.Point(p2)
        if math.hypot(pt2.x - pt1.x, pt2.y - pt1.y) < 2.0:
            return
        rgb = _hex_to_rgb(color)
        dashes = self._dash_spec(width, dashed)
        with self.edit("Çizgi ekleme"):
            self.doc[index].draw_line(
                pt1,
                pt2,
                color=rgb,
                width=float(width),
                dashes=dashes,
                lineCap=1,
                overlay=True,
            )

    def draw_rect(self, index, rect, color="#3B82F6", width=2.0, dashed=False, fill_color=None):
        target = fitz.Rect(rect).normalize()
        if target.width < 2.0 or target.height < 2.0:
            return
        rgb = _hex_to_rgb(color)
        fill_rgb = _hex_to_rgb(fill_color) if fill_color else None
        dashes = self._dash_spec(width, dashed)
        with self.edit("Dikdörtgen ekleme"):
            self.doc[index].draw_rect(
                target,
                color=rgb,
                fill=fill_rgb,
                width=float(width),
                dashes=dashes,
                overlay=True,
            )

    def draw_arrow(self, index, p1, p2, color="#3B82F6", width=2.0, dashed=False):
        pt1 = fitz.Point(p1)
        pt2 = fitz.Point(p2)
        dx = pt2.x - pt1.x
        dy = pt2.y - pt1.y
        length = math.hypot(dx, dy)
        if length < 4.0:
            return
        ux, uy = dx / length, dy / length
        head_len = min(length * 0.45, max(10.0, float(width) * 4.5))
        head_half_w = head_len * 0.45
        base = fitz.Point(pt2.x - ux * head_len, pt2.y - uy * head_len)
        left = fitz.Point(base.x - uy * head_half_w, base.y + ux * head_half_w)
        right = fitz.Point(base.x + uy * head_half_w, base.y - ux * head_half_w)
        rgb = _hex_to_rgb(color)
        dashes = self._dash_spec(width, dashed)
        with self.edit("Ok ekleme"):
            page = self.doc[index]
            page.draw_line(
                pt1,
                base,
                color=rgb,
                width=float(width),
                dashes=dashes,
                lineCap=1,
                overlay=True,
            )
            shape = page.new_shape()
            shape.draw_polyline([pt2, left, right])
            shape.finish(color=rgb, fill=rgb, closePath=True, width=0.5)
            shape.commit(overlay=True)

    def save(self, destination):
        path = Path(destination)
        with TemporaryDirectory(dir=path.parent) as work:
            temp = Path(work) / "belge.pdf"
            self.doc.save(temp, garbage=4, deflate=True, use_objstms=1)
            temp.replace(path)
        self.path = path
        self.saved = self.versions[self.position]
