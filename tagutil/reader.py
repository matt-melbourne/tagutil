"""Read tags from FLAC and MP3 files into {TAG NAME: [values]}."""
from __future__ import annotations

from mutagen import MutagenError
from mutagen.flac import FLAC
from mutagen.id3 import ID3, ID3NoHeaderError

from .tagmap import TagMap


class TagReadError(Exception):
    pass


def read_tags(path: str, tagmap: TagMap) -> dict[str, list[str]]:
    """Return the tags of one file. Tag names are upper case; values keep file order."""
    try:
        if path.lower().endswith(".flac"):
            return _read_flac(path)
        return _read_mp3(path, tagmap)
    except (MutagenError, OSError) as exc:
        raise TagReadError(str(exc)) from exc


def id3_version(path: str) -> tuple:
    """The ID3v2 version of an MP3 file, e.g. (2, 3, 0), or (0,) if it has no ID3v2 tag."""
    try:
        return tuple(ID3(path).version)
    except ID3NoHeaderError:
        return (0,)
    except (MutagenError, OSError) as exc:
        raise TagReadError(str(exc)) from exc


def _read_flac(path: str) -> dict[str, list[str]]:
    tags: dict[str, list[str]] = {}
    audio = FLAC(path)
    for key, value in audio.tags or []:
        tags.setdefault(key.upper(), []).append(value)
    return tags


def _read_mp3(path: str, tagmap: TagMap) -> dict[str, list[str]]:
    """Read ID3 tags. mutagen converts ID3v2.2 and v2.3 frames to their v2.4
    equivalents on load, so the id3v24 column of the tag map is always used."""
    try:
        id3 = ID3(path)  # reads the tag only, never the audio data
    except ID3NoHeaderError:
        return {}
    tags: dict[str, list[str]] = {}

    def add(name: str, values) -> None:
        for v in values:
            if v != "":
                tags.setdefault(name, []).append(v)

    for frame in id3.values():
        fid = frame.FrameID
        if fid == "TXXX":
            add(frame.desc.upper(), _text(frame))
        elif fid == "COMM":
            if frame.desc == "":  # only the undescribed comment is addressable
                add("COMMENT", _text(frame))
        elif fid in tagmap.by_frame_v24:
            for name, handler in tagmap.by_frame_v24[fid]:
                if handler == "rating":
                    continue  # RATING is not supported for MP3 files (SPEC Appendix A)
                values = _text(frame)
                if handler in ("number", "total"):
                    values = [_split_number_total(v, handler) for v in values]
                add(name, values)
    return tags


def _text(frame) -> list[str]:
    if frame.FrameID == "TCON":
        return list(frame.genres)
    text = frame.text
    return [str(t) for t in text] if isinstance(text, list) else [str(text)]


def _split_number_total(value: str, part: str) -> str:
    number, _, total = value.partition("/")
    return (number if part == "number" else total).strip()
