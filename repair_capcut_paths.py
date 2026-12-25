"""Relink the four videos in CapCut project 1211 using data_paths.json."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from project_data_paths import DATA_ROOT, PATHS, PROJECT_ROOT

PROJECT = Path.home() / "AppData/Local/CapCut/User Data/Projects/com.lveditor.draft/1211"
TIMELINE = Path("Timelines/8C159959-CDD7-4063-B3AE-5A163F4C92AF")
FILES = [Path("draft_content.json"), Path("draft_meta_info.json"), Path("template-2.tmp"),
         TIMELINE / "draft_content.json", TIMELINE / "template-2.tmp"]
NAMES = ("344e28c1-90cc-4f7f-afa9-165e1688840f.mp4",
         "42158aee-22ca-4e44-84df-4592f58fd43b.mp4", "endoscopy for GI track.mp4")
TEST = "GI illumination and motion trials.mp4"


def main() -> None:
    processes = subprocess.check_output(
        ["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/NH"], text=True
    )
    if "capcut.exe" in processes.lower():
        raise RuntimeError("Close CapCut before changing its project files.")
    targets = {name: (DATA_ROOT / PATHS["source_videos"] / name).as_posix() for name in NAMES}
    targets[TEST] = (DATA_ROOT / PATHS["experiment_videos"] / TEST).as_posix()
    for target in targets.values():
        if not Path(target).is_file():
            raise FileNotFoundError(f"Missing video: {target}")
    staged = {}
    for relative in FILES:
        file = PROJECT / relative
        raw = file.read_bytes()
        original = raw.decode("utf-8-sig")
        obj = json.loads(original)
        mapping = {}

        def collect_paths(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    if key in {"path", "file_Path"} and isinstance(item, str):
                        name = item.replace("\\", "/").rsplit("/", 1)[-1]
                        if name in targets:
                            mapping[item] = targets[name]
                    collect_paths(item)
            elif isinstance(value, list):
                for item in value:
                    collect_paths(item)

        collect_paths(obj)
        if set(mapping.values()) != set(targets.values()):
            raise ValueError(f"Expected four distinct video references in {file}")
        changed = original
        for old, new in mapping.items():
            encoded_old = json.dumps(old, ensure_ascii=False)[1:-1]
            encoded_new = json.dumps(new, ensure_ascii=False)[1:-1]
            changed = changed.replace(encoded_old, encoded_new)
        if changed == original:
            continue
        updated = json.loads(changed)
        def replace_values(value):
            if isinstance(value, dict):
                return {k: replace_values(v) for k, v in value.items()}
            if isinstance(value, list):
                return [replace_values(v) for v in value]
            if isinstance(value, str):
                return mapping.get(value, value)
            return value
        if updated != replace_values(obj):
            raise ValueError(f"Unexpected changes in {file}")
        staged[relative] = (raw, (b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b"") + changed.encode("utf-8"))
    if not staged:
        print("CapCut project paths already match data_paths.json.")
        return
    backup = PROJECT_ROOT / "migration_archive" / "capcut_backups" / (
        "CapCut project 1211 path backup " + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir(parents=True)
    for relative, (raw, _) in staged.items():
        saved = backup / relative
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_bytes(raw)
    changed_files = []
    try:
        for relative, (raw, replacement) in staged.items():
            file = PROJECT / relative
            if file.read_bytes() != raw:
                raise RuntimeError(f"Project file changed during repair: {file}")
            with tempfile.NamedTemporaryFile(dir=file.parent, delete=False) as temp:
                temp.write(replacement)
                temp_path = Path(temp.name)
            os.replace(temp_path, file)
            changed_files.append(relative)
        for relative in staged:
            if (PROJECT / relative).read_bytes() != staged[relative][1]:
                raise RuntimeError(f"Verification failed for {relative}")
    except Exception:
        for relative in changed_files:
            shutil.copy2(backup / relative, PROJECT / relative)
        raise
    print(f"Relinked {len(staged)} CapCut project files. Backup: {backup}")


if __name__ == "__main__":
    main()
