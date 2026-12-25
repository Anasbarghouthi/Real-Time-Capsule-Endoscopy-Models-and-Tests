"""Copy and verify project media before any original files are removed."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parent
sys.path.insert(0, str(ARCHIVE.parent))
from project_data_paths import DATA_ROOT, PATHS, PROJECT_ROOT

IMAGES = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".svg", ".ico", ".dcm"}
VIDEOS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".mpeg", ".mpg"}
SKIP = {".git", ".venv", ".codex", ".agents", "__pycache__", "node_modules"}
MANIFEST = ARCHIVE / "media_migration_manifest.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    if MANIFEST.exists():
        raise FileExistsError(f"Migration manifest already exists: {MANIFEST}")
    rows = []
    for current, dirs, files in os.walk(PROJECT_ROOT, followlinks=False):
        dirs[:] = [name for name in dirs if name not in SKIP and Path(current) / name != ARCHIVE
                   and not (Path(current) / name).is_symlink()]
        for name in files:
            source = Path(current) / name
            if source.is_symlink() or source.suffix.lower() not in IMAGES | VIDEOS:
                continue
            relative = source.relative_to(PROJECT_ROOT)
            category = PATHS["images"] if source.suffix.lower() in IMAGES else PATHS["videos"]
            target = DATA_ROOT / category / "project_files" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            source_hash = sha256(source)
            if target.exists():
                if not target.is_file() or sha256(target) != source_hash:
                    raise FileExistsError(f"Destination differs from source: {target}")
            else:
                shutil.copy2(source, target)
                if sha256(target) != source_hash:
                    raise IOError(f"Copy verification failed: {target}")
            rows.append({"source": relative.as_posix(), "destination": str(target), "sha256": source_hash})
            if len(rows) % 2000 == 0:
                print(f"Verified {len(rows)} media files", flush=True)
    MANIFEST.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"Verified {len(rows)} media files. Manifest: {MANIFEST}", flush=True)


if __name__ == "__main__":
    main()
