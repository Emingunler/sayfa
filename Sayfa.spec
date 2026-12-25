# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files, copy_metadata

ROOT = Path(SPECPATH)

datas = [
    (str(ROOT / "assets" / "app.ico"), "assets"),
    (str(ROOT / "assets" / "logo.png"), "assets"),
    (str(ROOT / "build" / "tools" / "writer.zip"), "."),
]
binaries = []
hiddenimports = [
    "PySide6.QtSvg",
    "pyarrow.parquet",
    "openpyxl",
    "xlrd",
    "lxml.etree",
    "lxml._elementpath",
    "docx",
    "PIL.AvifImagePlugin",
]

datas += collect_data_files("imageio_ffmpeg")
datas += collect_data_files("pypandoc")
datas += copy_metadata("py7zr")

tmp_ret = collect_all("pillow_heif")
datas += tmp_ret[0]
binaries += tmp_ret[1]
hiddenimports += tmp_ret[2]

EXCLUDES = [
    # Kullanilmayan Qt modulleri
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebChannel",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DExtras",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuickControls2",
    "PySide6.QtQml",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtCharts",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtNetwork",
    "PySide6.QtPrintSupport",
    "PySide6.QtDBus",
    "PySide6.QtPositioning",
    "PySide6.QtSensors",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtSerialPort",
    "PySide6.QtWebSockets",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtStateMachine",
    # Kullanilmayan agir Python kutuphaneleri
    "cv2",
    "torch",
    "torchvision",
    "torchaudio",
    "tensorflow",
    "jax",
    "sklearn",
    "scipy",
    "matplotlib",
    "numba",
    "IPython",
    "jupyter",
    "pytest",
    "tkinter",
    "PyQt5",
    "PyQt6",
    "PySide2",
    "pygame",
    "fastapi",
    "uvicorn",
    "webview",
    "flask",
    "django",
    "pymupdf.layout",
    "pymupdf_layout",
    "pymupdf4llm",
    "pdf2docx",
    "huggingface_hub",
    "sqlalchemy",
    "tables",
    "fsspec",
    "pyarrow.flight",
    "pyarrow.cuda",
    "pyarrow.substrait",
    "pyarrow.orc",
    "pyarrow.dataset",
    "pyarrow.acero",
    "pyspark",
    "boto3",
    "distributed",
    "dask",
    "sphinx",
    "transformers",
    "notebook",
    "setuptools",
    "pkg_resources",
    "fontTools",
    "jinja2",
    "requests",
    "urllib3",
    "certifi",
    "onnxruntime",
]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=0,
)

DROP_PREFIXES = (
    "pymupdf/layout/",
    "pymupdf/mupdf-devel/",
    "pyside6/plugins/tls/",
    "pyside6/plugins/networkinformation/",
    "pyarrow/include/",
    "pyarrow/arrow_flight",
    "pyarrow/_flight",
    "pyarrow/arrow_s3",
    "pyarrow/_s3fs",
    "pyarrow/arrow_substrait",
    "pyarrow/_substrait",
    "pyarrow/arrow_acero",
    "pyarrow/_acero",
    "pyarrow/arrow_dataset",
    "pyarrow/_dataset",
    "pyarrow/_orc",
    "pyarrow/_gcsfs",
    "pyarrow/_azurefs",
    "pyarrow/_hdfs",
    "pyarrow/_parquet_encryption",
)

DROP_EXACT = {
    "pyside6/opengl32sw.dll",
    "pyside6/qt6network.dll",
    "pyside6/qtnetwork.pyd",
    "pyside6/plugins/platforms/qdirect2d.dll",
}


def _keep_entry(dest_name: str) -> bool:
    norm = dest_name.replace("\\", "/").lower()
    if norm in DROP_EXACT:
        return False
    if any(norm.startswith(prefix) for prefix in DROP_PREFIXES):
        return False
    if norm.startswith("pyarrow/") and norm.endswith(".lib"):
        return False
    if norm.startswith("pyside6/translations/") and norm.endswith(".qm") and not norm.endswith("_tr.qm"):
        return False
    return True


a.binaries = [item for item in a.binaries if _keep_entry(item[0])]
a.datas = [item for item in a.datas if _keep_entry(item[0])]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Sayfa",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[str(ROOT / "assets" / "app.ico")],
)
