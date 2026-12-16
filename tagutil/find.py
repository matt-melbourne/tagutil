"""Find files by tag: which have TAG=value or any value of TAG, and which have no TAG (SPEC FR-19).

Read-only. Matching is exact and case-sensitive, as for rules, and a multi-valued tag
matches if any of its values is the one asked for. `ignore_case` makes the value comparison
case-insensitive (tag names always are).
"""
from __future__ import annotations

import csv
import json


class FindError(Exception):
    pass


def parse_has(text: str) -> tuple[str, str | None]:
    """'TAG=value' -> (TAG, value), 'TAG' -> (TAG, None) meaning any value.
    The tag is upper-cased; the value is exact."""
    tag, eq, value = text.partition("=")
    tag = tag.strip().upper()
    if not tag or (eq and value == ""):
        raise FindError(f"--has needs TAG or TAG=value, not {text!r}")
    return tag, (value if eq else None)


def parse_missing(text: str) -> str:
    tag = text.strip().upper()
    if not tag or "=" in tag:
        raise FindError(f"--missing needs a tag name, not {text!r}")
    return tag


class Finder:
    def __init__(self, has: list[tuple[str, str | None]], missing: list[str], ignore_case: bool = False):
        self.has = has
        self.missing = missing
        self.ignore_case = ignore_case

    def check(self, tags: dict[str, list[str]]) -> list[str]:
        """Which of the conditions this file meets, as labels: 'TAG=value', 'has TAG' or 'no TAG'."""
        found = []
        for tag, value in self.has:
            if value is None:
                if tags.get(tag):
                    found.append(f"has {tag}")
            elif self._has_value(tags.get(tag, ()), value):
                found.append(f"{tag}={value}")
        found += [f"no {tag}" for tag in self.missing if not tags.get(tag)]
        return found


    def _has_value(self, values, wanted: str) -> bool:
        if self.ignore_case:
            wanted = wanted.casefold()
            return any(v.casefold() == wanted for v in values)
        return wanted in values


class Results:
    """Writes each result as soon as it is found, so a large library is never held in memory."""

    def __init__(self, fmt: str, fh):
        self.fmt, self.fh = fmt, fh
        self.count = 0
        if fmt == "csv":
            self._csv = csv.writer(fh, lineterminator="\n")
            self._csv.writerow(["path", "matched"])
        elif fmt == "json":
            fh.write("[")

    def add(self, path: str, matched: list[str]) -> None:
        if self.fmt == "txt":
            self.fh.write(path + "\n")
        elif self.fmt == "csv":
            self._csv.writerow([path, " | ".join(matched)])
        else:
            self.fh.write(("," if self.count else "") + "\n  ")
            self.fh.write(json.dumps({"path": path, "matched": matched}, ensure_ascii=False))
        self.count += 1

    def close(self) -> None:
        if self.fmt == "json":
            self.fh.write("\n]\n" if self.count else "]\n")
