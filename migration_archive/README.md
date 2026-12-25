# Media migration records

The media move to the sibling `Data` folder is complete. The active project
uses [data_paths.json](../data_paths.json) and [project_data_paths.py](../project_data_paths.py).
Training, inference and camera capture do not use the archived scripts.

| Item | Purpose |
| --- | --- |
| `media_migration_manifest.json` | Original paths, destinations and SHA-256 hashes at migration time |
| `media_migration_removed.jsonl` | Log of original files removed after verification |
| `migrate_project_media.py` | Historical copy and verification script |
| `finalize_media_migration.py` | Historical cleanup script that removes verified originals |
| `capcut_backups/` | Previous CapCut project files saved before video links changed |

Keep these records for reference. They include paths to retired datasets
and describe the original migration. **Do not rerun the cleanup script as
a health check.** To locate current files, see [Data locations](../DATA_LOCATIONS.md).
