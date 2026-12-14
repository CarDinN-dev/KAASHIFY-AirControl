from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path("dist/KAASHIFY-AirControl")
with ZipFile("release/KAASHIFY-AirControl-Portable.zip", "w", ZIP_DEFLATED, compresslevel=5) as release:
    for path in sorted(root.rglob("*")):
        if path.is_file():
            release.write(path, path.relative_to(root.parent))
