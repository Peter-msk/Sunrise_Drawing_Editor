# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 6.x: use the same dependency scope as BUILD_ONEFILE.cmd.
import argparse
import json
import os
from pathlib import Path
import sys

root = Path(SPECPATH).resolve().parent
sys.path.insert(0, str(root / 'build'))
from lightweight_policy import PROFILES, filter_toc
from lean_policy import LEAN_EXCLUDES, prune_qt
from pyz_policy import PYZ_EXCLUDES
from pe_version import write_version_resource

parser = argparse.ArgumentParser()
parser.add_argument('--profile', choices=PROFILES, required=True)
parser.add_argument('--plan', type=Path, required=True)
args = parser.parse_args()

native_binaries = []
if os.environ.get('BUILD_DRAWING_RUST') == '1':
    rust_dll = root / 'native' / 'drawing_raster' / 'target' / 'release' / 'sunrise_drawing_raster.dll'
    if not rust_dll.is_file():
        raise FileNotFoundError(f'Rust raster DLL missing: {rust_dll}')
    native_binaries.append((str(rust_dll), 'drawing_editor'))

a = Analysis(
    [str(root / 'main.py')], pathex=[str(root)], binaries=native_binaries,
    datas=[(str(root / 'assets'), 'assets')],
    hiddenimports=['ezdxf.addons.drawing.pymupdf',
                   'ezdxf.addons.drawing.recorder', 'ezdxf.addons.odafc'],
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['PyQt5', 'PyQt6', 'PySide2', 'matplotlib',
              'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets',
              'PySide6.QtWebEngineQuick', 'PySide6.QtPdf', 'PySide6.QtPdfWidgets']
             + (list(LEAN_EXCLUDES) if args.profile in ('lean', 'pyz') else [])
             + (list(PYZ_EXCLUDES) if args.profile == 'pyz' else []),
    noarchive=False, optimize=0,
)
a.binaries, removed_binaries = filter_toc(a.binaries, args.profile)
a.datas, removed_datas = filter_toc(a.datas, args.profile)
blocked_qt = []
if args.profile in ('lean', 'pyz'):
    a.binaries, extra_removed, blocked_qt = prune_qt(a.binaries)
    removed_binaries += extra_removed
with args.plan.open('x', encoding='utf-8') as report:
    json.dump({'profile': args.profile, 'rust_raster_requested': bool(native_binaries), 'removed': removed_binaries + removed_datas,
               'graph_excludes': (list(LEAN_EXCLUDES) if args.profile in ('lean', 'pyz') else [])
                                 + (list(PYZ_EXCLUDES) if args.profile == 'pyz' else []),
               'pure_module_names': sorted(entry[0] for entry in a.pure),
               'dependency_blocked_qt': blocked_qt,
               'note': 'Source bytes are not compressed EXE savings; native import checks do not establish runtime compatibility.'}, report, indent=2)
    report.write('\n')
version_path = args.plan.parent / 'VERSIONINFO.txt'
write_version_resource(version_path, root=root)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [],
          name='Sunrise Drawing Editor', debug=False, bootloader_ignore_signals=False,
          strip=False, upx=False, console=False,
          icon=str(root / 'assets' / 'app.ico'), version=str(version_path))
