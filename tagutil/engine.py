"""Apply parsed tag update groups to one file's tags (SPEC section 7).

Works on logical tags, {TAG NAME: [values]}, and never touches a file. Rules
are matched against the tags as they were read, so one group cannot match a
value that an earlier group produced; changes are then applied in file order
to a working copy. Re-running the same rules over the result changes nothing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .rules import Group

# (number tag, total tag) pairs that share one ID3 frame
NUMBER_TOTAL = (
    ("DISCNUMBER", "TOTALDISCS"),
    ("TRACKNUMBER", "TOTALTRACKS"),
    ("MOVEMENTNUMBER", "MOVEMENTTOTAL"),
)
# tags whose ID3 frames cannot be written correctly yet
UNSUPPORTED_MP3 = {"RATING", "LYRICS"}
V23_DATE = re.compile(r"^\d{4}(-\d{2}-\d{2})?$")


class Refused(Exception):
    """A file that must be left untouched, with the reason (logged as an error)."""


@dataclass
class Change:
    tag: str
    old: list[str]
    new: list[str]


class RuleSet:
    """Groups indexed by the tag they match, so a file only looks at relevant rules."""

    def __init__(self, groups: list[Group]):
        self.by_tag: dict[str, list[tuple[int, Group]]] = {}
        for index, group in enumerate(groups):
            self.by_tag.setdefault(group.tag, []).append((index, group))

    def apply(self, tags: dict[str, list[str]]) -> tuple[list[Change], dict[str, list[str]]]:
        """Return the changes, and the tags as they would be afterwards."""
        applicable = sorted(
            (pair for tag in tags for pair in self.by_tag.get(tag, ())), key=lambda p: p[0]
        )
        working = {name: list(values) for name, values in tags.items()}
        for _, group in applicable:
            _apply_group(group, tags, working)
        changes = [
            Change(name, list(tags.get(name, [])), working.get(name, []))
            for name in sorted(set(tags) | set(working))
            if tags.get(name, []) != working.get(name, [])
        ]
        return changes, working


def _apply_group(group: Group, original: dict, working: dict) -> None:
    matched = [v for v in original.get(group.tag, ()) if v in group.values]
    if not matched:
        return
    for section in group.sections:
        if all(f.value in original.get(f.tag, ()) for f in section.filters):
            break
    else:
        return  # no filter section matched this file
    for update in section.updates:
        values = working.setdefault(update.tag, [])
        if update.kind == "=":
            replaced = [update.value if v in matched else v for v in values]
            values[:] = list(dict.fromkeys(replaced))  # drop duplicates, keep first
        elif update.kind == "-":
            values[:] = [] if update.value is None else [v for v in values if v != update.value]
        elif update.kind == "~":  # tagutil extension: set the tag to exactly this value
            values[:] = [update.value]
        elif update.value not in values:  # "+"
            values.append(update.value)
        if not values:
            del working[update.tag]


def mp3_problem(id3_version: tuple, changes: list[Change], result: dict[str, list[str]]):
    """Why these changes cannot be written to an MP3 file, or None if they can.

    A file that cannot be changed correctly is left alone (SPEC Appendix A)."""
    if id3_version[:2] == (2, 2):
        return "ID3v2.2 not supported"
    shared = {tag for pair in NUMBER_TOTAL for tag in pair}
    for c in changes:
        if c.tag in UNSUPPORTED_MP3:
            return f"{c.tag} is not supported for MP3 files"
        if c.tag in shared and len(c.new) > 1:
            return f"{c.tag} cannot hold several values in an MP3 file"
    if id3_version[:2] == (2, 3):
        for c in changes:
            if len(c.new) > 1:
                return f"ID3v2.3 cannot hold several values for {c.tag}"
            if c.tag == "DATE" and c.new and not V23_DATE.match(c.new[0]):
                return f"DATE {c.new[0]!r} is not YYYY or YYYY-MM-DD, the only forms written to ID3v2.3"
            if c.tag == "ORIGINALDATE" and c.new and not re.match(r"^\d{4}$", c.new[0]):
                return f"ORIGINALDATE {c.new[0]!r} is not YYYY, the only form ID3v2.3 can hold"
    changed = {c.tag for c in changes}
    for number, total in NUMBER_TOTAL:
        if total in changed and result.get(total) and not result.get(number):
            return f"cannot set {total} without {number}"
    return None
