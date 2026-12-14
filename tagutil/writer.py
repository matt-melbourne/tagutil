"""Write changed tags back to FLAC and MP3 files.

Only the tags named in the changes are touched. Everything else, including
embedded artwork, unknown frames and the ID3 version, is left as it was.
"""
from __future__ import annotations

from mutagen.flac import FLAC
from mutagen.id3 import COMM, ID3, ID3NoHeaderError, TXXX, Frames

from .engine import NUMBER_TOTAL, Change
from .tagmap import TagMap


def write_flac(path: str, changes: list[Change]) -> None:
    audio = FLAC(path)
    if audio.tags is None:
        audio.add_tags()
    for c in changes:
        if c.new:
            audio.tags[c.tag] = list(c.new)
        elif c.tag in audio.tags:
            del audio.tags[c.tag]
    audio.save()


def write_mp3(path: str, tagmap: TagMap, changes: list[Change], result: dict[str, list[str]]) -> None:
    """Write changes to an ID3v2.3 or v2.4 tag, keeping the file's ID3 version.

    A file with no ID3v2 tag gets a new v2.4 tag."""
    try:
        id3 = ID3(path, translate=False)  # keep v2.3 frames as v2.3 frames
        version = 3 if id3.version[1] == 3 else 4
    except ID3NoHeaderError:
        id3, version = ID3(), 4
    changed = {c.tag for c in changes}
    done: set[str] = set()
    for number, total in NUMBER_TOTAL:
        if number in changed or total in changed:
            _drop_txxx(id3, number)
            _drop_txxx(id3, total)
            _write_number_total(id3, tagmap, version, number, total, result)
            done |= {number, total}
    for c in changes:
        if c.tag not in done:
            _write_tag(id3, tagmap, version, c.tag, c.new)
    id3.save(path, v2_version=version)


def _drop_txxx(id3: ID3, tag: str) -> str | None:
    """Remove user text frames that the reader would have merged into this tag.
    Returns the description's original spelling, if there was one."""
    spelling = None
    for key, frame in list(id3.items()):
        if frame.FrameID == "TXXX" and frame.desc.upper() == tag:
            spelling = spelling or frame.desc
            del id3[key]
    return spelling


def _write_number_total(id3, tagmap, version, number, total, result) -> None:
    fid = tagmap.rows[number]["id3v24"][0]  # TPOS, TRCK or MVIN: the same in v2.3
    n = (result.get(number) or [""])[0]
    t = (result.get(total) or [""])[0]
    text = n + (f"/{t}" if t else "")
    id3.delall(fid)
    if text:
        id3.add(Frames[fid](encoding=_encoding(version), text=[text]))


def _write_tag(id3: ID3, tagmap: TagMap, version: int, tag: str, values: list[str]) -> None:
    row = tagmap.rows.get(tag)
    frames = row["id3v23" if version == 3 else "id3v24"] if row else []
    spelling = _drop_txxx(id3, tag)
    enc = _encoding(version)
    if tag == "COMMENT":
        lang = "eng"
        for key, frame in list(id3.items()):
            if frame.FrameID == "COMM" and frame.desc == "":
                lang = frame.lang
                del id3[key]
        if values:
            id3.add(COMM(encoding=enc, lang=lang, desc="", text=values))
    elif version == 3 and row and row["handler"] == "date":
        for fid in ("TYER", "TDAT", "TIME"):
            id3.delall(fid)
        if values:
            year, *rest = values[0].split("-")  # YYYY or YYYY-MM-DD, checked earlier
            id3.add(Frames["TYER"](encoding=enc, text=[year]))
            if rest:
                month, day = rest
                id3.add(Frames["TDAT"](encoding=enc, text=[day + month]))
    elif len(frames) == 1:
        id3.delall(frames[0])
        if values:
            id3.add(Frames[frames[0]](encoding=enc, text=values))
    else:  # no frame in this ID3 version: use a user text frame
        if values:
            id3.add(TXXX(encoding=enc, desc=spelling or tag, text=values))


def _encoding(version: int) -> int:
    return 1 if version == 3 else 3  # UTF-16 for ID3v2.3, UTF-8 for ID3v2.4
