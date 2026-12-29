#!/usr/bin/env python3
"""pack.py DLL TARGETFOLDER: builds the release ZIP (same input = same file) and prints its SHA-256"""
import hashlib, os, sys, zipfile
dll, out = sys.argv[1:3]
name, version = 'GKken-RaidHostOptimizer', '0.9.1'
src = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'src', name)
path = os.path.join(out, f'{name}-{version}.zip')
with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
    for p in (dll, f'{src}/LICENSE', f'{src}/README.md'):
        i = zipfile.ZipInfo(f'BepInEx/plugins/{name}/{os.path.basename(p)}', (2026, 12, 29, 12, 0, 0))
        i.compress_type, i.external_attr = zipfile.ZIP_DEFLATED, 0o100644 << 16
        z.writestr(i, open(p, 'rb').read())
print(hashlib.sha256(open(path, 'rb').read()).hexdigest(), path)
