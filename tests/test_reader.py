from mutagen.id3 import COMM, TCON, TPOS, TRCK, TXXX, TIT2

from tagutil.reader import TagReadError, read_tags
from tagutil.tagmap import load_tagmap

TM = load_tagmap()


def test_flac_tags_are_upper_cased_and_multivalued(tmp_path, make_flac):
    p = make_flac(tmp_path / "a.flac", Album="X", artist=["A", "B"])
    assert read_tags(str(p), TM) == {"ALBUM": ["X"], "ARTIST": ["A", "B"]}


def test_mp3_standard_frames_txxx_and_number_total(tmp_path, make_mp3):
    p = make_mp3(
        tmp_path / "a.mp3",
        album="X",
        albumartist="Y",
        extra=[
            TXXX(encoding=3, desc="Conductor", text=["C"]),
            TRCK(encoding=3, text=["3/12"]),
            TPOS(encoding=3, text=["1"]),
            COMM(encoding=3, lang="eng", desc="", text=["plain"]),
            COMM(encoding=3, lang="eng", desc="Custom", text=["ignored"]),
            TCON(encoding=3, text=["Rock"]),
        ],
    )
    tags = read_tags(str(p), TM)
    assert tags["ALBUM"] == ["X"] and tags["ALBUMARTIST"] == ["Y"]
    assert tags["CONDUCTOR"] == ["C"]
    assert tags["TRACKNUMBER"] == ["3"] and tags["TOTALTRACKS"] == ["12"]
    assert tags["DISCNUMBER"] == ["1"]
    assert "TOTALDISCS" not in tags
    assert tags["COMMENT"] == ["plain"]
    assert tags["GENRE"] == ["Rock"]


def test_mp3_v23_tag_is_read(tmp_path, make_mp3):
    p = make_mp3(tmp_path / "a.mp3", album="X", albumartist="Y", version=3)
    assert read_tags(str(p), TM)["ALBUM"] == ["X"]


def test_mp3_without_tags_is_empty(tmp_path):
    p = tmp_path / "a.mp3"
    p.write_bytes(b"\0" * 100)
    assert read_tags(str(p), TM) == {}


def test_corrupt_flac_raises(tmp_path):
    p = tmp_path / "a.flac"
    p.write_bytes(b"not a flac file")
    try:
        read_tags(str(p), TM)
    except TagReadError:
        return
    raise AssertionError("expected TagReadError")
