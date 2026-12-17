# -*- mode: python ; coding: utf-8 -*-
from importlib.util import find_spec
from pathlib import Path

root = Path(SPECPATH).resolve()

openvr_spec = find_spec("openvr")
if openvr_spec is None or not openvr_spec.submodule_search_locations:
    raise RuntimeError("openvr is not installed")
openvr_dir = Path(next(iter(openvr_spec.submodule_search_locations)))

datas = [
    (str(root / "fbt_relay" / "default_body_proportions.json"), "fbt_relay"),
    (str(root / "fbt_relay" / "assets"), "fbt_relay/assets"),
    (str(openvr_dir / "libopenvr_api_64.dll"), "openvr"),
]

a = Analysis(
    [str(root / "FBT_Relay.py")],
    pathex=[str(root)],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["numpy", "pandas", "matplotlib", "scipy", "cv2", "openvino"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="FBT_Relay",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    hide_console="hide-early",
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(root / "fbt_relay" / "assets" / "fbt_relay.ico"),
    version=str(root / "packaging" / "version_info.txt"),
)
