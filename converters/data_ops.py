from __future__ import annotations

import json
import csv
import re
import shutil
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pandas as pd
import tomli_w
import xlwt
import yaml

from .registry import normalize_ext_name
from .utils import unique_path

DATA_TARGET_FORMATS = {"xlsx", "xls", "csv", "tsv", "json", "xml", "yaml", "toml", "parquet"}


def _json_obj_to_df(data: Any) -> pd.DataFrame:
    if isinstance(data, dict):
        values = list(data.values())
        if len(values) == 1 and isinstance(values[0], list):
            return _json_obj_to_df(values[0])
        if values and all(isinstance(v, list) for v in values):
            lengths = {len(v) for v in values}
            if len(lengths) == 1:
                return pd.DataFrame(data)
        return pd.json_normalize([data])
    if isinstance(data, list):
        if not data:
            return pd.DataFrame()
        if all(isinstance(item, dict) for item in data):
            return pd.json_normalize(data)
        return pd.DataFrame(data)
    return pd.DataFrame([{"deger": data}])


def read_data_as_df(path: Path) -> pd.DataFrame:
    ext = normalize_ext_name(path.suffix)
    if ext == "csv":
        for enc in ("utf-8-sig", "cp1254", "latin1"):
            try:
                with path.open(encoding=enc, newline="") as stream:
                    sample = stream.read(16384)
                try:
                    delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
                except csv.Error:
                    delimiter = ","
                return pd.read_csv(path, encoding=enc, sep=delimiter)
            except UnicodeDecodeError:
                continue
        raise ValueError("CSV dosyası okunamadı.")

    if ext == "tsv":
        for enc in ("utf-8-sig", "cp1254", "latin1"):
            try:
                return pd.read_csv(path, sep="\t", encoding=enc)
            except Exception:
                continue
        raise ValueError("TSV dosyası okunamadı.")

    if ext == "xlsx":
        return pd.read_excel(path, engine="openpyxl")

    if ext == "xls":
        return pd.read_excel(path, engine="xlrd")

    if ext == "json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return _json_obj_to_df(data)

    if ext == "yaml":
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
        return _json_obj_to_df(data)

    if ext == "toml":
        data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
        return _json_obj_to_df(data)

    if ext == "xml":
        try:
            return pd.read_xml(path, encoding="utf-8")
        except Exception:
            tree = ET.parse(path)
            root = tree.getroot()
            rows: list[dict[str, str]] = []
            for child in root:
                row = {sub.tag: (sub.text or "") for sub in child}
                if not row:
                    row = dict(child.attrib)
                if row:
                    rows.append(row)
            return pd.DataFrame(rows)

    if ext == "parquet":
        return pd.read_parquet(path, engine="pyarrow")

    raise ValueError(f"Desteklenmeyen veri uzantısı: {ext}")


def _to_native_scalar(val: Any) -> Any:
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
    except Exception:
        pass
    if hasattr(val, "item"):
        try:
            return val.item()
        except Exception:
            pass
    if isinstance(val, pd.Timestamp):
        return val.isoformat()
    return val


def _sanitize_xml_tag(name: str) -> str:
    tag = re.sub(r"[^A-Za-z0-9_-]", "_", str(name))
    if not tag or tag[0].isdigit() or tag.lower().startswith("xml"):
        tag = f"col_{tag}"
    return tag


def write_df_as_format(
    df: pd.DataFrame,
    out_path: Path,
    target_format: str,
    csv_delimiter: str = ",",
) -> Path:
    fmt = normalize_ext_name(target_format)
    if fmt not in DATA_TARGET_FORMATS:
        raise ValueError(f"Desteklenmeyen hedef veri formatı: {target_format}")

    delim = ";" if csv_delimiter == ";" else ","

    if fmt == "csv":
        df.to_csv(out_path, index=False, encoding="utf-8-sig", sep=delim)
    elif fmt == "tsv":
        df.to_csv(out_path, index=False, encoding="utf-8-sig", sep="\t")
    elif fmt == "xlsx":
        df.to_excel(out_path, index=False, engine="openpyxl")
    elif fmt == "xls":
        wb = xlwt.Workbook(encoding="utf-8")
        ws = wb.add_sheet("Veri")
        for c_idx, col_name in enumerate(df.columns):
            ws.write(0, c_idx, str(col_name))
        for r_idx, row in enumerate(df.itertuples(index=False, name=None), start=1):
            for c_idx, cell in enumerate(row):
                val = _to_native_scalar(cell)
                if val is None:
                    ws.write(r_idx, c_idx, "")
                elif isinstance(val, (bool, int, float, str)):
                    ws.write(r_idx, c_idx, val)
                else:
                    ws.write(r_idx, c_idx, str(val))
        wb.save(str(out_path))
    elif fmt == "json":
        df.to_json(out_path, orient="records", force_ascii=False, indent=2)
    elif fmt == "yaml":
        records = [
            {str(k): _to_native_scalar(v) for k, v in rec.items()}
            for rec in df.to_dict(orient="records")
        ]
        out_path.write_text(
            yaml.safe_dump(records, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
    elif fmt == "toml":
        records = []
        for rec in df.to_dict(orient="records"):
            clean_rec = {}
            for k, v in rec.items():
                nv = _to_native_scalar(v)
                clean_rec[str(k)] = "" if nv is None else nv
            records.append(clean_rec)
        out_path.write_text(tomli_w.dumps({"records": records}), encoding="utf-8")
    elif fmt == "xml":
        root = ET.Element("data")
        col_tags = [_sanitize_xml_tag(c) for c in df.columns]
        for row in df.itertuples(index=False, name=None):
            row_el = ET.SubElement(root, "row")
            for tag, cell in zip(col_tags, row):
                cell_el = ET.SubElement(row_el, tag)
                val = _to_native_scalar(cell)
                cell_el.text = "" if val is None else str(val)
        ET.indent(root, space="  ")
        xml_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        out_path.write_bytes(xml_bytes)
    elif fmt == "parquet":
        df_copy = df.copy()
        for col in df_copy.columns:
            if df_copy[col].dtype == object:
                df_copy[col] = df_copy[col].map(lambda x: None if x is None else str(x))
        df_copy.to_parquet(out_path, index=False, engine="pyarrow")

    return out_path


def convert_data_file(
    src_path: Path,
    out_dir: Path,
    target_format: str,
    csv_delimiter: str = ",",
) -> Path:
    fmt = normalize_ext_name(target_format)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = unique_path(out_dir, f"{src_path.stem}.{fmt}")

    if normalize_ext_name(src_path.suffix) == fmt:
        shutil.copy2(src_path, out_file)
        return out_file

    df = read_data_as_df(src_path)
    return write_df_as_format(df, out_file, fmt, csv_delimiter=csv_delimiter)
