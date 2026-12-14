"""Backups taken before a file is modified (SPEC section 9)."""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime


class BackupError(Exception):
    pass


def _inside(path: str, parent: str) -> bool:
    path, parent = os.path.realpath(path), os.path.realpath(parent)
    return os.path.commonpath([path, parent]) == parent


class Backup:
    """Writes backups into a new timestamped folder under backup_dir.

    The original absolute path is mirrored inside that folder, so two scanned
    directories can never collide. mode "full" copies the whole file; mode
    "tags" stores the original tags as JSON, which is much smaller."""

    def __init__(self, backup_dir: str, mode: str, scanned: list[str]):
        for root in scanned:
            if _inside(backup_dir, root):
                raise BackupError(
                    f"backup directory {backup_dir} is inside the scanned directory {root}"
                )
        self.mode = mode
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        try:
            os.makedirs(backup_dir, exist_ok=True)
            for n in range(1000):
                self.run_dir = os.path.join(backup_dir, stamp + (f"-{n}" if n else ""))
                try:
                    os.mkdir(self.run_dir)
                    break
                except FileExistsError:
                    continue
            else:
                raise BackupError("cannot create a backup folder for this run")
        except OSError as exc:
            raise BackupError(f"cannot create backup folder in {backup_dir}: {exc.strerror}") from exc

    def save(self, path: str, tags: dict, fmt: str, id3_version) -> str:
        """Back up one file before it is modified. Returns the backup's path."""
        source = os.path.abspath(path)
        dest = os.path.join(self.run_dir, source.lstrip(os.sep))
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if self.mode == "full":
                size = os.path.getsize(source)
                if shutil.disk_usage(self.run_dir).free < size:
                    raise BackupError(f"not enough free space in the backup location for {size} bytes")
                shutil.copy2(source, dest)
                if os.path.getsize(dest) != size:
                    raise BackupError("backup copy has the wrong size")
            else:
                dest += ".tags.json"
                record = {"path": source, "format": fmt, "id3_version": id3_version, "tags": tags}
                with open(dest, "w", encoding="utf-8") as fh:
                    json.dump(record, fh, ensure_ascii=False, indent=1)
        except OSError as exc:
            raise BackupError(f"backup failed: {exc.strerror or exc}") from exc
        return dest
