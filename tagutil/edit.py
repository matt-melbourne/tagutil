"""Add and delete modes: put a tag on, or take a tag off, every file in scope (SPEC FR-20).

Fixed transformations with the same apply(tags) interface as engine.RuleSet, so Updater
gives them backup, dry-run, logging, MP3 checks and read-back verification. They work on
logical tags and never touch a file. Neither can change ALBUM, ALBUMARTIST or the legacy
ALBUM ARTIST: those identify albums, and per-album editing belongs in a tag editor.
"""
from __future__ import annotations

import fnmatch

from .engine import Change

PROTECTED = ("ALBUM", "ALBUMARTIST", "ALBUM ARTIST")
WILDCARD_CHARS = "*?["


class EditError(Exception):
    pass


def parse_where(text: str) -> tuple[str, str | None]:
    """'TAG=value' -> (TAG, value), 'TAG' -> (TAG, None) meaning any value."""
    tag, eq, value = text.partition("=")
    tag = tag.strip().upper()
    if not tag or (eq and value == ""):
        raise EditError(f"--where needs TAG or TAG=value, not {text!r}")
    return tag, (value if eq else None)


def parse_tag_name(text: str, wildcards: bool) -> str:
    """Validate a --tag argument and return it upper-cased."""
    name = text.strip().upper()
    if not name or "=" in name:
        raise EditError(f"--tag needs a tag name, not {text!r}")
    if name.startswith("#"):
        raise EditError(f"special tag {name} is not supported")
    if any(c in name for c in WILDCARD_CHARS) and not wildcards:
        raise EditError("--tag cannot contain wildcards (* ? [) when adding")
    if name in PROTECTED:
        raise EditError(f"{name} cannot be changed by this command (use a tag editor, or update rules, for it)")
    return name


class _Scoped:
    def __init__(self, where: list[tuple[str, str | None]], ignore_case: bool):
        self.where = where
        self.ignore_case = ignore_case

    def same(self, a: str, b: str) -> bool:
        return a.casefold() == b.casefold() if self.ignore_case else a == b

    def in_scope(self, tags: dict[str, list[str]]) -> bool:
        """Every --where condition must hold; with none, every file is in scope."""
        for tag, value in self.where:
            values = tags.get(tag, ())
            if value is None:
                if not values:
                    return False
            elif not any(self.same(v, value) for v in values):
                return False
        return True


def _changes(tags: dict, result: dict) -> list[Change]:
    return [
        Change(name, list(tags.get(name, [])), result.get(name, []))
        for name in sorted(set(tags) | set(result))
        if tags.get(name, []) != result.get(name, [])
    ]


class Adder(_Scoped):
    """Give each file in scope the value: appended if not already there (ignoring case if
    ignore_case), or, with `replace`, as the tag's only value."""

    def __init__(self, tag: str, value: str, replace: bool = False, where=(), ignore_case: bool = False):
        super().__init__(list(where), ignore_case)
        self.tag, self.value, self.replace = tag, value, replace

    def apply(self, tags: dict[str, list[str]]) -> tuple[list[Change], dict[str, list[str]]]:
        result = {k: list(v) for k, v in tags.items()}
        if not self.in_scope(tags):
            return [], result
        current = result.get(self.tag, [])
        if self.replace:
            result[self.tag] = [self.value]
        elif not any(self.same(v, self.value) for v in current):  # exact unless ignore_case
            result[self.tag] = current + [self.value]
        return _changes(tags, result), result


class Deleter(_Scoped):
    """Remove the tag (all its values) from each file in scope, or only `value` if given.
    The tag name may be a wildcard pattern; protected tags are never matched by one."""

    def __init__(self, tag: str, value: str | None = None, where=(), ignore_case: bool = False):
        super().__init__(list(where), ignore_case)
        self.tag, self.value = tag, value

    def apply(self, tags: dict[str, list[str]]) -> tuple[list[Change], dict[str, list[str]]]:
        result = {k: list(v) for k, v in tags.items()}
        if not self.in_scope(tags):
            return [], result
        for name in tags:
            if name in PROTECTED or not fnmatch.fnmatchcase(name, self.tag):
                continue
            if self.value is None:
                del result[name]
            else:
                kept = [v for v in result[name] if not self.same(v, self.value)]
                if kept:
                    result[name] = kept
                else:
                    del result[name]
        return _changes(tags, result), result
