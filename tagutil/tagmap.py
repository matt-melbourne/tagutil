"""Tag name to ID3 frame mapping, loaded from a CSV file (SPEC Appendix A)."""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_TAGMAP = Path(__file__).with_name("tagmap.csv")
COLUMNS = ["name", "id3v23", "id3v24", "handler"]
HANDLERS = {"", "date", "number", "total", "rating"}
FRAME_ID = re.compile(r"^[A-Z0-9]{4}$")


class TagMapError(Exception):
    pass


@dataclass
class TagMap:
    # tag name -> {"id3v23": [frames], "id3v24": [frames], "handler": str}
    rows: dict = field(default_factory=dict)
    # ID3v2.4 frame id -> [(tag name, handler)]
    by_frame_v24: dict = field(default_factory=dict)


def load_tagmap(path=None) -> TagMap:
    path = Path(path) if path else DEFAULT_TAGMAP
    try:
        fh = open(path, newline="", encoding="utf-8")
    except OSError as exc:
        raise TagMapError(f"cannot read tag map {path}: {exc.strerror}") from exc
    with fh:
        reader = csv.reader(fh)
        header = next(reader, None)
        if header != COLUMNS:
            raise TagMapError(f"{path}: header must be {','.join(COLUMNS)}")
        tm = TagMap()
        for lineno, row in enumerate(reader, start=2):
            if not row:
                continue
            if len(row) != len(COLUMNS):
                raise TagMapError(f"{path}:{lineno}: expected {len(COLUMNS)} columns")
            name, v23, v24, handler = (c.strip() for c in row)
            if not name or name != name.upper():
                raise TagMapError(f"{path}:{lineno}: tag name must be non-empty upper case")
            if name in tm.rows:
                raise TagMapError(f"{path}:{lineno}: duplicate tag name {name}")
            if handler not in HANDLERS:
                raise TagMapError(f"{path}:{lineno}: unknown handler {handler!r}")
            frames = {}
            for col, value in (("id3v23", v23), ("id3v24", v24)):
                ids = [f.strip() for f in value.split(",") if f.strip()]
                for fid in ids:
                    if not FRAME_ID.match(fid):
                        raise TagMapError(f"{path}:{lineno}: bad frame id {fid!r}")
                frames[col] = ids
            tm.rows[name] = {**frames, "handler": handler}
            for fid in frames["id3v24"]:
                tm.by_frame_v24.setdefault(fid, []).append((name, handler))
    return tm
