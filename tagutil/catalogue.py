"""Album catalogue: one entry per unique ALBUM and ALBUMARTIST pair (SPEC section 6)."""
from __future__ import annotations

import csv
import json

JOIN = " | "  # separates several values in one CSV cell, and in the identity fields
IDENTITY = ("ALBUMARTIST", "ALBUM")  # column order, matching the sort order
# Some files spell the album artist tag with a space. Checked in this order; the first one
# with a value wins, so ALBUMARTIST takes priority when a file has both.
ALBUM_ARTIST_NAMES = ("ALBUMARTIST", "ALBUM ARTIST")


DEFAULT_COLUMNS = ["ALBUMARTIST", "ALBUM"]


class Catalogue:
    """One entry per unique album (ALBUM and ALBUMARTIST pair), however the columns are chosen.

    `columns` are the tags to output, in order. They are also the sort keys, in the same
    order. They need not include ALBUM or ALBUMARTIST: those still decide which tracks
    make up an album, and files without them are left out.
    """

    def __init__(self, columns: list[str]):
        self.columns = columns
        self.extra_tags = [c for c in columns if c not in IDENTITY]
        # (ALBUM values, ALBUMARTIST values) -> {tag: set of values}
        # Only per-album aggregates are kept, never per-track data.
        self._albums: dict[tuple, dict[str, set]] = {}

    def add(self, tags: dict[str, list[str]]) -> bool:
        """Add one file's tags. Returns False if ALBUM or ALBUMARTIST is missing."""
        album = tuple(tags.get("ALBUM", ()))
        artist = next((tuple(tags[n]) for n in ALBUM_ARTIST_NAMES if tags.get(n)), ())
        if not album or not artist:
            return False
        entry = self._albums.setdefault((album, artist), {})
        for name in self.extra_tags:
            if name in tags:
                entry.setdefault(name, set()).update(tags[name])
        return True

    def __len__(self) -> int:
        return len(self._albums)

    def entries(self) -> list[dict]:
        """Entries sorted by the columns in order, case-insensitively.
        Keys follow the column order. Tags an album does not have are left out of its entry."""
        keyed = []
        for (album, artist), found in self._albums.items():
            identity = {"ALBUM": JOIN.join(album), "ALBUMARTIST": JOIN.join(artist)}
            entry = {}
            for name in self.columns:
                if name in identity:
                    entry[name] = identity[name]
                elif name in found:
                    entry[name] = sorted(found[name], key=lambda v: (v.casefold(), v))
            keyed.append((self._sort_key(entry, identity), entry))
        keyed.sort(key=lambda pair: pair[0])
        return [entry for _, entry in keyed]

    def _sort_key(self, entry: dict, identity: dict) -> tuple:
        """The one place the sort is decided: the columns in order, then the album itself
        so that the order is always the same."""
        values = [_text(entry.get(name, "")) for name in self.columns]
        values += [identity["ALBUMARTIST"], identity["ALBUM"]]
        return tuple(v.casefold() for v in values) + tuple(values)

    def write_csv(self, fh) -> None:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(self.columns)
        for e in self.entries():
            writer.writerow([_text(e.get(name, "")) for name in self.columns])

    def write_json(self, fh) -> None:
        json.dump(self.entries(), fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def _text(value) -> str:
    return value if isinstance(value, str) else JOIN.join(value)
