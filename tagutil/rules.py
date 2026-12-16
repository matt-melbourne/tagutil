"""Parser for MinimServer tag update files (SPEC section 7).

Parsing only: the result is a list of Group objects. Applying them to a file's
tags is a separate step.

A file is a series of update groups. Each group starts with one or more `@`
match lines (alternatives for the same tag), followed either by update lines
(a simple group) or by filter sections, each made of `&` filter lines followed
by update lines (a filter group). A line starting with any other character,
including a blank line, ends the current group.
"""
from __future__ import annotations

from dataclasses import dataclass, field

INSTRUCTIONS = "@&=-+~"


class RulesError(Exception):
    """Raised with every problem found, as 'file:line: message' strings."""

    def __init__(self, errors: list[str]):
        super().__init__("\n".join(errors))
        self.errors = errors


@dataclass
class Update:
    kind: str  # "=" replace, "-" remove, "+" add, "~" set (tagutil extension)
    tag: str
    value: str | None  # None only for "-TAG" (remove every value of the tag)
    line: int


@dataclass
class Filter:
    tag: str
    value: str
    line: int


@dataclass
class Section:
    filters: list[Filter] = field(default_factory=list)
    updates: list[Update] = field(default_factory=list)


@dataclass
class Group:
    tag: str  # the tag named by the @ lines
    values: list[str]  # the alternative @ values
    line: int  # line of the first @
    is_filter: bool = False
    # A simple group has exactly one section with no filters. For a filter
    # group the sections are checked in order.
    sections: list[Section] = field(default_factory=list)


def parse_rules(path: str) -> list[Group]:
    try:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            text = fh.read()
    except OSError as exc:
        raise RulesError([f"{path}: cannot read rules file: {exc.strerror}"]) from exc
    except UnicodeDecodeError as exc:
        raise RulesError([f"{path}: rules file is not valid UTF-8"]) from exc
    return parse_rules_text(text, path)


def parse_rules_text(text: str, name: str = "<rules>") -> list[Group]:
    return _Parser(name).parse(text)


class _Parser:
    MATCH, FILTERS, UPDATES = "match", "filters", "updates"

    def __init__(self, name: str):
        self.name = name
        self.errors: list[str] = []
        self.groups: list[Group] = []
        self.seen_match: dict[tuple[str, str], int] = {}
        self.group: Group | None = None
        self.section: Section | None = None
        self.phase = self.MATCH
        self.bad = False  # the current group already has an error: stay quiet about it

    # -- helpers ---------------------------------------------------------

    def error(self, lineno: int, message: str) -> None:
        if not self.bad:
            self.errors.append(f"{self.name}:{lineno}: {message}")
        self.bad = True

    def parse(self, text: str) -> list[Group]:
        for lineno, raw in enumerate(text.splitlines(), start=1):
            if raw[:1] in tuple(INSTRUCTIONS):
                self.instruction(lineno, raw[0], raw[1:])
            else:
                self.finish_group(lineno)
        self.finish_group(len(text.splitlines()))
        if self.errors:
            raise RulesError(self.errors)
        return self.groups

    def split(self, lineno: int, kind: str, rest: str):
        """Return (TAG, value or None), or None if the line is malformed."""
        tag, eq, value = rest.partition("=")
        tag = tag.strip().upper()
        if not tag:
            self.error(lineno, f"'{kind}' line has no tag name")
            return None
        if tag.startswith("#"):
            self.error(lineno, f"special tag {tag} is not supported")
            return None
        if kind != "-" and (not eq or value == ""):
            self.error(lineno, f"'{kind}' line needs a value: {kind}TAG=value")
            return None
        if kind == "-" and eq and value == "":
            self.error(lineno, "'-' line has an empty value: use -TAG to remove every value")
            return None
        return tag, (value if eq else None)

    # -- state machine ---------------------------------------------------

    def instruction(self, lineno: int, kind: str, rest: str) -> None:
        if kind == "@":
            self.match_line(lineno, rest)
            return
        if self.group is None:
            self.errors.append(f"{self.name}:{lineno}: '{kind}' line without a preceding '@' line")
            return
        parsed = self.split(lineno, kind, rest)
        if parsed is None:
            return
        tag, value = parsed
        if kind == "&":
            self.filter_line(lineno, tag, value)
        else:
            self.update_line(lineno, kind, tag, value)

    def match_line(self, lineno: int, rest: str) -> None:
        if self.group is not None and self.phase != self.MATCH:
            self.finish_group(lineno)  # an @ after updates starts a new group
        parsed = self.split(lineno, "@", rest)
        if self.group is None:
            self.group = Group(tag=parsed[0] if parsed else "", values=[], line=lineno)
            self.phase = self.MATCH
            self.bad = parsed is None
            if parsed is None:
                return
        elif parsed is None:
            return
        tag, value = parsed
        if tag != self.group.tag:
            self.error(lineno, f"'@' lines in one group must use the same tag ({self.group.tag}), not {tag}")
            return
        key = (tag, value)
        if key in self.seen_match:
            self.error(lineno, f"duplicate '@{tag}={value}' (first on line {self.seen_match[key]})")
            return
        self.seen_match[key] = lineno
        self.group.values.append(value)

    def filter_line(self, lineno: int, tag: str, value: str) -> None:
        g = self.group
        if self.phase == self.MATCH:
            g.is_filter = True
            self.section = Section()
            g.sections.append(self.section)
            self.phase = self.FILTERS
        elif self.phase == self.UPDATES:
            if not g.is_filter:
                self.error(lineno, "'&' line after updates in a group that has no filters")
                return
            self.section = Section()
            g.sections.append(self.section)
            self.phase = self.FILTERS
        self.section.filters.append(Filter(tag, value, lineno))

    def update_line(self, lineno: int, kind: str, tag: str, value: str | None) -> None:
        g = self.group
        if self.phase == self.MATCH:
            self.section = Section()
            g.sections.append(self.section)
        self.phase = self.UPDATES
        updates = self.section.updates
        if kind in "=-":
            if updates:
                self.error(lineno, f"'{kind}' must be the first update of its group or section")
                return
            if tag != g.tag:
                self.error(lineno, f"'{kind}' can only change the tag named by '@' ({g.tag}), not {tag}")
                return
            if kind == "-" and value is not None and (len(g.values) != 1 or value != g.values[0]):
                self.error(lineno, "'-TAG=value' needs a single '@' line with that same value")
                return
        if kind == "~" and any(u.kind == "~" and u.tag == tag for u in updates):
            self.error(lineno, f"'~{tag}' appears twice in one group or section")
            return
        updates.append(Update(kind, tag, value, lineno))

    def finish_group(self, lineno: int) -> None:
        g = self.group
        if g is None:
            return
        if not self.bad:
            if not g.values:
                self.error(g.line, "'@' group has no valid match value")
            elif not g.sections:
                self.error(g.line, f"group '@{g.tag}' has no updates")
            else:
                for s in g.sections:
                    if not s.updates:
                        self.error(s.filters[0].line, "filter section has no updates")
                        break
        if not self.bad:
            self.groups.append(g)
        self.group = self.section = None
        self.phase = self.MATCH
        self.bad = False
