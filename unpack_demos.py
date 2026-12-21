#!/usr/bin/env python3
"""Unpack demo .zip archives and remove each .zip after successful extraction."""

import concurrent.futures
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

WORKERS = 2


def unpack_one(zip_path: Path):
    try:
        with zipfile.ZipFile(zip_path, "r") as archive:
            members = [
                info for info in archive.infolist()
                if not info.is_dir() and not info.filename.startswith("__MACOSX/")
            ]
            demos = [info for info in members if info.filename.lower().endswith(".dem")]
            if len(demos) != 1:
                return zip_path, False, "expected exactly one .dem file, found %d" % len(demos)

            entry = demos[0]
            relative = Path(entry.filename.replace("\\", "/"))
            if relative.is_absolute() or ".." in relative.parts:
                return zip_path, False, "unsafe path in archive: %s" % entry.filename

            target = zip_path.parent / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                return zip_path, False, "target already exists: %s" % target

            fd, temp_name = tempfile.mkstemp(
                prefix=target.name + ".", suffix=".tmp", dir=str(target.parent)
            )
            os.close(fd)
            temp_path = Path(temp_name)
            try:
                with archive.open(entry, "r") as source, temp_path.open("wb") as destination:
                    shutil.copyfileobj(source, destination, 1024 * 1024)
                if temp_path.stat().st_size != entry.file_size:
                    raise IOError("unpacked size mismatch")
                os.replace(temp_path, target)
            except Exception:
                try:
                    temp_path.unlink()
                except OSError:
                    pass
                raise

        zip_path.unlink()
        return zip_path, True, str(target)
    except Exception as exc:
        return zip_path, False, str(exc)


def find_zips(root: Path):
    for directory, _, filenames in os.walk(root):
        for name in filenames:
            if name.lower().endswith(".zip"):
                path = Path(directory) / name
                if path.is_file():
                    yield path


def main():
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent
    zips = sorted(find_zips(root))
    print("Found .zip files: %d" % len(zips))
    ok = 0
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for zip_path, success, message in pool.map(unpack_one, zips):
            try:
                shown = zip_path.relative_to(root)
            except ValueError:
                shown = zip_path
            if success:
                ok += 1
                print("[OK] %s -> %s" % (shown, Path(message).name))
            else:
                failed += 1
                print("[ERROR] %s: %s" % (shown, message), file=sys.stderr)
    print("Done: %d unpacked, %d errors" % (ok, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
