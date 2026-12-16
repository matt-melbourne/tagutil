"""Album catalogue: one entry per unique ALBUM and ALBUMARTIST pair (SPEC section 6)."""
from __future__ import annotations

import csv
import json

JOIN = " | "  # separates several values in one CSV cell, and in the identity fields
IDENTITY = ("ALBUMARTIST", "ALBUM")  # column order, matching the sort order
# Some files spell the album artist tag with a space. Checked in this order; the first one
# with a value wins, so ALBUMARTIST takes priority when a file has both.
ALBUM_ARTIST_NAMES = ("ALBUMARTIST", "ALBUM ARTIST")


class Catalogue:
    def __init__(self, extra_tags: list[str]):
        self.extra_tags = extra_tags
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
        """Entries sorted by ALBUMARTIST then ALBUM, case-insensitively.
        Tags an album does not have are left out of its entry."""
        out = []
        for (album, artist), found in self._albums.items():
            entry = {"ALBUMARTIST": JOIN.join(artist), "ALBUM": JOIN.join(album)}
            for name in self.extra_tags:
                if name in found:
                    entry[name] = sorted(found[name], key=lambda v: (v.casefold(), v))
            out.append(entry)
        out.sort(
            key=lambda e: (
                e["ALBUMARTIST"].casefold(),
                e["ALBUM"].casefold(),
                e["ALBUMARTIST"],
                e["ALBUM"],
            )
        )
        return out

    def write_csv(self, fh) -> None:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(list(IDENTITY) + self.extra_tags)
        for e in self.entries():
            writer.writerow(
                [e["ALBUMARTIST"], e["ALBUM"]]
                + [JOIN.join(e.get(name, [])) for name in self.extra_tags]
            )

    def write_json(self, fh) -> None:
        json.dump(self.entries(), fh, ensure_ascii=False, indent=2)
        fh.write("\n")
