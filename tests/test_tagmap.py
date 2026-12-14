import pytest

from tagutil.tagmap import TagMapError, load_tagmap


def test_default_tagmap_loads():
    tm = load_tagmap()
    assert tm.rows["DATE"]["id3v23"] == ["TYER", "TDAT"]
    assert tm.rows["DATE"]["id3v24"] == ["TDRC"]
    assert ("TOTALTRACKS", "total") in tm.by_frame_v24["TRCK"]
    assert tm.rows["WORK"]["id3v24"] == []


@pytest.mark.parametrize(
    "content",
    [
        "wrong,header\n",
        "name,id3v23,id3v24,handler\nalbum,TALB,TALB,\n",
        "name,id3v23,id3v24,handler\nALBUM,TALB,TALB,\nALBUM,TALB,TALB,\n",
        "name,id3v23,id3v24,handler\nALBUM,TALB,TALB,bogus\n",
        "name,id3v23,id3v24,handler\nALBUM,TAL,TALB,\n",
    ],
)
def test_malformed_tagmap_is_rejected(tmp_path, content):
    f = tmp_path / "map.csv"
    f.write_text(content)
    with pytest.raises(TagMapError):
        load_tagmap(f)
