"""Suggest splitting values that hold several names, e.g. ARTIST=Elton John / Kiki Dee (SPEC FR-22).

Read-only. The result is a rules file for `update`: one group per distinct value, live
for the confident proposals and fully commented out for the doubtful ones, so a person
decides. Nothing here writes to an audio file or to the keep file.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

STRONG = [" / ", ";", " feat. ", " feat ", " ft. ", " featuring ", " vs. ", " vs "]
WEAK = ["/", " & ", " and ", " with ", " + ", ","]

LEVELS = {"low": 0, "medium": 1, "high": 2}


class SuggestError(Exception):
    pass


def load_keep(paths: list[str]) -> set[str]:
    """Values never to propose: one per line, compared exactly. Blank lines are ignored and
    a line starting with `#` is a comment."""
    keep: set[str] = set()
    for path in paths:
        try:
            with open(path, encoding="utf-8-sig", newline="") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError) as exc:
            reason = exc.strerror if isinstance(exc, OSError) and exc.strerror else str(exc)
            raise SuggestError(f"cannot read keep file {path}: {reason}") from exc
        for line in text.splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            keep.add(line)
    return keep


def check_delimiters(strong: list[str], weak: list[str]) -> None:
    for d in strong + weak:
        if not d.strip():
            raise SuggestError(f"a delimiter cannot be empty or only spaces: {d!r}")
    both = set(strong) & set(weak)
    if both:
        raise SuggestError(f"delimiter {sorted(both)[0]!r} is given as both --strong and --weak")


def _pattern(delimiters: list[str]) -> re.Pattern:
    """Longest delimiters first; those made of letters match case-insensitively."""
    parts = []
    for d in sorted(delimiters, key=len, reverse=True):
        body = re.escape(d)
        parts.append(f"(?i:{body})" if any(c.isalpha() for c in d) else body)
    return re.compile("|".join(parts))


@dataclass
class Proposal:
    value: str
    parts: list[str]
    delimiter: str  # "strong" or "weak"
    confidence: str  # "high", "medium" or "low"
    attested: int  # how many parts exist elsewhere as whole values
    flac: int
    mp3: int


class Suggester:
    def __init__(self, tag: str, strong=None, weak=None, keep=()):
        self.tag = tag
        self.strong = list(STRONG if strong is None else strong)
        self.weak = list(WEAK if weak is None else weak)
        check_delimiters(self.strong, self.weak)
        self.keep = set(keep)
        self._strong_re = _pattern(self.strong) if self.strong else None
        self._weak_re = _pattern(self.weak) if self.weak else None
        # value -> [FLAC files, MP3 files]. Only distinct values are held, never per-file data.
        self._counts: dict[str, list[int]] = {}

    def add(self, tags: dict[str, list[str]], is_flac: bool) -> None:
        """Add one file's tags. A value is counted once per file."""
        for value in set(tags.get(self.tag, ())):
            self._counts.setdefault(value, [0, 0])[0 if is_flac else 1] += 1

    def __len__(self) -> int:
        return len(self._counts)

    def _split(self, value: str):
        """(class, parts) if the value holds a delimiter, else None. A strong delimiter wins:
        only strong delimiters then split, so 'Simon & Garfunkel / Foo' keeps the duo whole."""
        for kind, pattern in (("strong", self._strong_re), ("weak", self._weak_re)):
            if pattern is not None and pattern.search(value):
                return kind, [p.strip() for p in pattern.split(value)]
        return None

    def run(self):
        """Judge every distinct value once. Returns (proposals, skipped, stats): proposals
        sorted by confidence (high first) then value; skipped is a list of (value, reason);
        stats counts what was left out."""
        proposals: list[Proposal] = []
        skipped: list[tuple[str, str]] = []
        stats = {"kept": 0, "mp3_only": 0, "candidates": 0}
        for value, (flac, mp3) in self._counts.items():
            found = self._split(value)
            if found is None:
                continue
            stats["candidates"] += 1
            if value in self.keep:
                stats["kept"] += 1
                continue
            if flac == 0:
                stats["mp3_only"] += 1
                continue
            kind, parts = found
            if value != value.strip():
                skipped.append((value, "leading or trailing spaces; not proposed"))
                continue
            if "\n" in value or "\r" in value:
                skipped.append((value, "contains a line break, which a rules file cannot hold"))
                continue
            if any(p == "" for p in parts):
                skipped.append((value, "has an empty part"))
                continue
            distinct = list(dict.fromkeys(parts))
            if len(distinct) < 2:
                skipped.append((value, "has fewer than two distinct parts"))
                continue
            attested = sum(1 for p in distinct if p in self._counts)
            everything = attested == len(distinct)
            if kind == "strong":
                confidence = "high" if everything else "medium"
            else:
                confidence = "medium" if everything else "low"
            proposals.append(Proposal(value, distinct, kind, confidence, attested, flac, mp3))
        proposals.sort(key=lambda p: (-LEVELS[p.confidence], p.value.casefold(), p.value))
        skipped.sort()
        return proposals, skipped, stats


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def write_rules(fh, tag: str, proposals: list[Proposal], skipped, stats, min_confidence: str,
                strong: list[str], weak: list[str], keep_files: list[str]) -> None:
    """Write the proposals as a rules file. Those below min_confidence are commented out,
    every line, so that removing the `#` from all of a group's lines accepts it."""
    threshold = LEVELS[min_confidence]
    by_level = {level: sum(1 for p in proposals if p.confidence == level) for level in LEVELS}
    out = [
        f"# tagutil suggest-splits: proposed splits of {tag}",
        f"# strong delimiters: {strong!r}",
        f"# weak delimiters: {weak!r}",
        f"# keep files: {keep_files!r}" if keep_files else "# keep files: none",
        f"# proposals: {by_level['high']} high, {by_level['medium']} medium, {by_level['low']} low;"
        f" groups below {min_confidence} are commented out",
        f"# left out: {stats['kept']} listed in the keep file, {stats['mp3_only']} found only on MP3 files,"
        f" {len(skipped)} skipped",
        "# Review, then apply to FLAC files only: tagutil update DIR --rules THIS_FILE --only flac --dry-run",
        "# To accept a commented-out group, remove the # from every one of its lines.",
    ]
    for p in proposals:
        live = LEVELS[p.confidence] >= threshold
        mark = "" if live else "#"
        out.append("")
        out.append(f"# {p.confidence}: {_plural(p.flac, 'FLAC file')}, {p.mp3} MP3 not changed;"
                   f" {p.delimiter} delimiter; {p.attested} of {len(p.parts)} parts found elsewhere")
        out.append(f"{mark}@{tag}={p.value}")
        out.append(f"{mark}={tag}={p.parts[0]}")
        out.extend(f"{mark}+{tag}={part}" for part in p.parts[1:])
    fh.write("\n".join(out) + "\n")
