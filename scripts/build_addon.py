"""Build the installable Blender extension zip.

    python scripts/build_addon.py            -> dist/i_field_good-<version>.zip
    python scripts/build_addon.py --dir      -> build/i_field_good/ (unzipped, for tests)

The zip holds ``blender_addon/i_field_good/`` with the core package
``src/i_field_good/`` copied in as the subpackage ``core``. In Blender:
Edit > Preferences > Get Extensions > (drop-down, top right) Install from Disk.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ADDON = ROOT / "blender_addon" / "i_field_good"
CORE = ROOT / "src" / "i_field_good"
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")


def stage(dest: Path) -> Path:
    """Copy add-on + core into ``dest`` (replaced if it exists)."""
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(ADDON, dest, ignore=IGNORE)
    if (dest / "core").exists():
        raise SystemExit("blender_addon/i_field_good/core must not exist; it is generated")
    shutil.copytree(CORE, dest / "core", ignore=IGNORE)
    return dest


def version() -> str:
    with (ADDON / "blender_manifest.toml").open("rb") as fh:
        return tomllib.load(fh)["version"]


def build_zip() -> Path:
    staged = stage(ROOT / "build" / "i_field_good")
    out = ROOT / "dist" / f"i_field_good-{version()}.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(staged.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(staged).as_posix())
    return out


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", action="store_true", help="only stage into build/i_field_good/")
    args = ap.parse_args(argv)
    if args.dir:
        print(stage(ROOT / "build" / "i_field_good"))
    else:
        print(build_zip())


if __name__ == "__main__":
    main(sys.argv[1:])
