"""Remove unwanted files (thumbnails, indexes) named in a patterns file (SPEC section 6a)."""
from __future__ import annotations

from fnmatch import fnmatchcase

APPLEDOUBLE_PREFIX = "._"


class PatternsError(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("\n".join(errors))
        self.errors = errors


def load_patterns(path: str) -> list[str]:
    """One pattern per line. Blank lines and lines starting with # are ignored,
    and surrounding whitespace is stripped. Patterns match file names only."""
    try:
        with open(path, encoding="utf-8-sig") as fh:
            lines = fh.read().splitlines()
    except OSError as exc:
        raise PatternsError([f"{path}: cannot read patterns file: {exc.strerror}"]) from exc
    except UnicodeDecodeError as exc:
        raise PatternsError([f"{path}: patterns file is not valid UTF-8"]) from exc
    patterns, errors = [], []
    for number, line in enumerate(lines, 1):
        pattern = line.strip()
        if not pattern or pattern.startswith("#"):
            continue
        if "/" in pattern:
            errors.append(f"{path}:{number}: patterns match file names only, so cannot contain '/'")
        elif pattern not in patterns:
            patterns.append(pattern)
    if not errors and not patterns:
        errors.append(f"{path}: no patterns found")
    if errors:
        raise PatternsError(errors)
    return patterns


class Matcher:
    def __init__(self, patterns: list[str]):
        self._patterns = [p.casefold() for p in patterns]

    def matches(self, name: str) -> bool:
        """Case-insensitive wildcard match (* ? [seq]) of a file name."""
        folded = name.casefold()
        return any(fnmatchcase(folded, p) for p in self._patterns)


DEFAULT_PROTECTED = ["*.flac", "*.mp3"]


def is_protected(name: str, built_in: Matcher, extra: Matcher | None = None) -> bool:
    """Protection always wins over the delete patterns. Files matching the
    `extra` patterns (the user's --protect file) are always kept. The built-in
    `*.flac` and `*.mp3` have one exception: a name starting with `._`, the macOS
    AppleDouble files (e.g. ._01.mp3), which carry an audio extension but are not audio."""
    if extra is not None and extra.matches(name):
        return True
    return built_in.matches(name) and not name.startswith(APPLEDOUBLE_PREFIX)
