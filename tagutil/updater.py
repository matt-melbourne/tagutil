"""Update mode: apply rules (or another tag transformation) to files, optionally writing them (FR-3 to FR-8, FR-11, FR-14)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from .backup import Backup, BackupError
from .engine import Refused, mp3_problem
from .reader import TagReadError, id3_version, read_tags
from .runlog import RunLog
from .tagmap import TagMap
from .writer import write_flac, write_mp3


@dataclass
class Counts:
    files: int = 0
    changed: int = 0
    tag_changes: int = 0
    backups: int = 0
    bytes_changed: int = 0  # total size of the files that change: the space full backups need
    symlinks: int = 0
    errors: int = 0


@dataclass
class Updater:
    ruleset: object  # anything with apply(tags) -> (changes, result): a RuleSet or a Standardiser
    tagmap: TagMap
    log: RunLog
    dry_run: bool
    backup: Backup | None = None
    preserve_mtime: bool = False
    counts: Counts = field(default_factory=Counts)

    def error(self, path: str, message: str) -> None:
        self.counts.errors += 1
        self.log.write("error", path=path, message=message)

    def process(self, path: str) -> None:
        self.counts.files += 1
        is_mp3 = path.lower().endswith(".mp3")
        try:
            tags = read_tags(path, self.tagmap)
            changes, result = self.ruleset.apply(tags)
            if not changes:
                return
            version = id3_version(path) if is_mp3 else None
        except (TagReadError, Refused) as exc:
            return self.error(path, str(exc))
        if is_mp3:
            why = mp3_problem(version, changes, result)
            if why:
                return self.error(path, why)
        if not os.access(path, os.W_OK):
            if self.dry_run:
                # A real run would fail on this file. Still say which tags would have changed.
                self.error(path, "file is not writable; a real run would fail. The tag changes below are those that would be made if it were writable")
                for c in changes:
                    self.log.write("change", path=path, tag=c.tag, old=c.old, new=c.new, writable=False)
                return
            return self.error(path, "file is not writable")

        if not self.dry_run:
            if self.backup:
                try:
                    dest = self.backup.save(path, tags, "mp3" if is_mp3 else "flac", list(version) if version else None)
                except BackupError as exc:
                    return self.error(path, f"{exc}; file not modified")
                self.counts.backups += 1
                self.log.write("backup", path=path, backup=dest)
            stat = os.stat(path)
            try:
                if is_mp3:
                    write_mp3(path, self.tagmap, changes, result)
                else:
                    write_flac(path, changes)
            except Exception as exc:  # mutagen and OS errors, invalid tag names
                return self.error(path, f"write failed: {exc}")
            finally:
                if self.preserve_mtime:
                    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            problem = self.verify(path, changes, result)
            if problem:
                return self.error(path, problem)

        self.counts.changed += 1
        self.counts.bytes_changed += os.path.getsize(path)
        self.counts.tag_changes += len(changes)
        for c in changes:
            self.log.write("change", path=path, tag=c.tag, old=c.old, new=c.new)

    def verify(self, path, changes, result) -> str | None:
        """Re-read the file and confirm that every changed tag has the expected values."""
        try:
            found = read_tags(path, self.tagmap)
        except TagReadError as exc:
            return f"written file cannot be read back: {exc}"
        for c in changes:
            expected = result.get(c.tag, [])
            if found.get(c.tag, []) != expected:
                return f"verification failed for {c.tag}: expected {expected}, found {found.get(c.tag, [])}"
        return None
