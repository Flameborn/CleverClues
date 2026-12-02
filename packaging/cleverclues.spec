# PyInstaller spec for Clever Clues. Build with:  uv run pyinstaller packaging/cleverclues.spec
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).parent
PKG = ROOT / "src" / "cleverclues"

import prism as _prism

sys.path.insert(0, str(PKG.parent))
from cleverclues import __version__ as VERSION  # e.g. 1.3.6+u1

# macOS wants numbers only in CFBundleVersion: 1.3.6+u1 -> 1.3.6.1
BUNDLE_VERSION = VERSION.replace("+u", ".") if "+u" in VERSION else VERSION

prism_datas, prism_binaries, prism_hidden = collect_all("prism")
# Prism appends prism/_native to its package path at runtime and imports the
# cffi extension from there, so PyInstaller's analysis can't see it.
_native = Path(_prism.__file__).parent / "_native"
prism_binaries += [(str(f), "prism/_native") for f in _native.iterdir() if f.is_file()]

datas = [
    (str(PKG / "data"), "cleverclues/data"),
    (str(PKG / "assets"), "cleverclues/assets"),
] + prism_datas

icon = str(PKG / "assets" / "icon.png")

a = Analysis(
    [str(ROOT / "packaging" / "launch.py")],
    pathex=[str(ROOT / "src")],
    binaries=prism_binaries,
    datas=datas,
    hiddenimports=prism_hidden + ["_cffi_backend", "certifi"],
    excludes=["tkinter", "numpy"],
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Clever Clues",
    console=False,
    icon=icon,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Clever Clues", upx=False)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="Clever Clues.app",
        icon=icon,
        bundle_identifier="io.github.cleverclues.desktop",
        version=VERSION,
        info_plist={
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": BUNDLE_VERSION,
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.word-games",
        },
    )
