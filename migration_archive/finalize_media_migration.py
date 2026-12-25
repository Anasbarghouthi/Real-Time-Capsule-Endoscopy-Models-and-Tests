"""Remove originals only after their configured destination copies are verified."""
from __future__ import annotations

import json
from pathlib import Path

if __package__:
    from .migrate_project_media import IMAGES, MANIFEST, VIDEOS, sha256
else:
    from migrate_project_media import IMAGES, MANIFEST, VIDEOS, sha256
from project_data_paths import DATA_ROOT, PATHS, PROJECT_ROOT

LEDGER = MANIFEST.with_name("media_migration_removed.jsonl")


def checked_paths(row: dict[str, str]) -> tuple[Path, Path]:
    relative = Path(row["source"])
    if relative.is_absolute() or ".." in relative.parts or relative.suffix.lower() not in IMAGES | VIDEOS:
        raise ValueError(f"Invalid source in migration manifest: {relative}")
    source = PROJECT_ROOT / relative
    category = PATHS["images"] if relative.suffix.lower() in IMAGES else PATHS["videos"]
    expected = DATA_ROOT / category / "project_files" / relative
    target = Path(row["destination"])
    if target != expected or not target.resolve().is_relative_to((DATA_ROOT / category).resolve()):
        raise ValueError(f"Invalid destination in migration manifest: {target}")
    if not source.resolve().is_relative_to(PROJECT_ROOT.resolve()):
        raise ValueError(f"Source escapes project root: {source}")
    if source.is_symlink() or target.is_symlink():
        raise ValueError(f"Refusing symbolic link: {source} or {target}")
    return source, target


def main() -> None:
    rows = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if not rows:
        raise ValueError("Empty manifest")
    seen = set()
    for index, row in enumerate(rows, 1):
        source, target = checked_paths(row)
        if source in seen:
            raise ValueError(f"Duplicate source: {source}")
        seen.add(source)
        if not target.is_file():
            raise FileNotFoundError(f"Missing destination: {target}")
        if sha256(target) != row["sha256"] or (source.exists() and (not source.is_file() or sha256(source) != row["sha256"])):
            raise ValueError(f"Content changed after copying: {source}")
        if index % 5000 == 0:
            print(f"Preflight verified {index}/{len(rows)}", flush=True)
    print("Preflight complete. Starting removal of verified originals.", flush=True)
    with LEDGER.open("a", encoding="utf-8", buffering=1) as log:
        for index, row in enumerate(rows, 1):
            source, target = checked_paths(row)
            if not source.exists():
                continue
            if sha256(source) != row["sha256"] or sha256(target) != row["sha256"]:
                raise ValueError(f"Content changed during finalization: {source}")
            source.unlink()
            log.write(json.dumps(row, ensure_ascii=False) + "\n")
            if index % 5000 == 0:
                print(f"Moved {index}/{len(rows)} originals", flush=True)
    print(f"Moved {len(rows)} media files. Recovery ledger: {LEDGER}", flush=True)


if __name__ == "__main__":
    main()
