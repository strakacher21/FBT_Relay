# -*- mode: python ; coding: utf-8 -*-
from importlib.util import find_spec
from pathlib import Path
import re

root = Path(SPECPATH).resolve()

version_match = re.search(
    r'^__version__\s*=\s*["\']([^"\']+)["\']',
    (root / "fbt_relay" / "__init__.py").read_text(encoding="utf-8"),
    re.MULTILINE,
)
if version_match is None:
    raise RuntimeError("Could not read __version__ from fbt_relay/__init__.py")
app_version = version_match.group(1)
version_parts = [int(part) for part in re.findall(r"\d+", app_version)[:4]]
while len(version_parts) < 4:
    version_parts.append(0)
version_comma = ", ".join(str(part) for part in version_parts)
version_template = (root / "packaging" / "version_info.txt.in").read_text(encoding="utf-8")
version_info = (
    version_template.replace("@VERSION@", app_version).replace("@VERSION_COMMA@", version_comma)
)
generated_version_file = root / "build" / "generated" / "version_info.txt"
generated_version_file.parent.mkdir(parents=True, exist_ok=True)
generated_version_file.write_text(version_info, encoding="utf-8")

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
    version=str(generated_version_file),
)
