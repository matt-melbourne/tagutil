"""Standardise mode: move the legacy `ALBUM ARTIST` tag to `ALBUMARTIST`.

A fixed transformation with the same interface as engine.RuleSet, so Updater gives it
backup, dry-run, logging and read-back verification. Works on logical tags.
"""
from __future__ import annotations

from .engine import Change, Refused

LEGACY = "ALBUM ARTIST"
STANDARD = "ALBUMARTIST"


class Standardiser:
    def apply(self, tags: dict[str, list[str]]) -> tuple[list[Change], dict[str, list[str]]]:
        """Return the changes, and the tags as they would be afterwards.

        - only ALBUM ARTIST: its values become ALBUMARTIST and ALBUM ARTIST is removed
        - both, with the same values: ALBUM ARTIST is removed
        - both, with different values: Refused, the file is left alone
        """
        legacy = tags.get(LEGACY)
        if not legacy:
            return [], dict(tags)
        standard = tags.get(STANDARD)
        result = {k: list(v) for k, v in tags.items() if k != LEGACY}
        changes = [Change(LEGACY, list(legacy), [])]
        if standard:
            if set(standard) != set(legacy):
                raise Refused(
                    f"{STANDARD} {standard} and {LEGACY} {legacy} differ; "
                    "resolve by hand (file not modified)"
                )
        else:
            result[STANDARD] = list(legacy)
            changes.append(Change(STANDARD, [], list(legacy)))
        return changes, result
