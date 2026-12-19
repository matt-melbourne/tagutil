import json

import pytest
from mutagen.flac import FLAC
from mutagen.id3 import ID3, TCON, TXXX

from tagutil.cli import main
from tagutil.reader import read_tags
from tagutil.tagmap import load_tagmap
from tagutil.edit import Adder, Deleter, EditError, parse_source_tag, parse_tag_name, parse_where


def test_add_appends_and_is_idempotent():
    changes, result = Adder("MOOD", "Calm").apply({"GENRE": ["Rock"]})
    assert result == {"GENRE": ["Rock"], "MOOD": ["Calm"]}
    assert [(c.tag, c.old, c.new) for c in changes] == [("MOOD", [], ["Calm"])]
    assert Adder("MOOD", "Calm").apply(result)[0] == []


def test_add_keeps_existing_values_unless_set():
    assert Adder("GENRE", "Pop").apply({"GENRE": ["Rock"]})[1] == {"GENRE": ["Rock", "Pop"]}
    assert Adder("GENRE", "Pop", replace=True).apply({"GENRE": ["Rock", "Jazz"]})[1] == {"GENRE": ["Pop"]}
    assert Adder("GENRE", "Pop", replace=True).apply({"GENRE": ["Pop"]})[0] == []


def test_add_value_ignore_case_treats_a_case_variant_as_present():
    tags = {"GENRE": ["rock"]}
    assert Adder("GENRE", "Rock").apply(tags)[1] == {"GENRE": ["rock", "Rock"]}  # exact by default
    assert Adder("GENRE", "Rock", ignore_case=True).apply(tags)[0] == []
    # --set still normalises the case, as the value differs
    assert Adder("GENRE", "Rock", replace=True, ignore_case=True).apply(tags)[1] == {"GENRE": ["Rock"]}


def test_delete_whole_tag_removes_every_value():
    changes, result = Deleter("GENRE").apply({"GENRE": ["Rock", "Pop"], "TITLE": ["x"]})
    assert result == {"TITLE": ["x"]}
    assert [(c.tag, c.old, c.new) for c in changes] == [("GENRE", ["Rock", "Pop"], [])]


def test_delete_one_value_keeps_the_others_and_drops_an_emptied_tag():
    assert Deleter("GENRE", "Rock").apply({"GENRE": ["Rock", "Pop"]})[1] == {"GENRE": ["Pop"]}
    assert Deleter("GENRE", "Rock").apply({"GENRE": ["Rock"]})[1] == {}
    assert Deleter("GENRE", "Jazz").apply({"GENRE": ["Rock"]})[0] == []


def test_delete_value_is_case_sensitive_unless_ignore_case():
    assert Deleter("GENRE", "rock").apply({"GENRE": ["Rock"]})[0] == []
    assert Deleter("GENRE", "rock", ignore_case=True).apply({"GENRE": ["Rock"]})[1] == {}


def test_delete_wildcard_tag_name_never_matches_protected_tags():
    tags = {"REPLAYGAIN_TRACK_GAIN": ["1"], "REPLAYGAIN_ALBUM_GAIN": ["2"], "ALBUM": ["A"], "ALBUMARTIST": ["B"]}
    _, result = Deleter("REPLAYGAIN_*").apply(tags)
    assert result == {"ALBUM": ["A"], "ALBUMARTIST": ["B"]}
    assert Deleter("ALBUM*").apply(tags)[0] == []  # only protected tags match: nothing is touched


def test_where_needs_every_condition():
    d = Deleter("COMMENT", where=[("GENRE", "Rock"), ("DATE", None)])
    assert d.apply({"COMMENT": ["x"], "GENRE": ["Rock", "Pop"], "DATE": ["1999"]})[1] == {"GENRE": ["Rock", "Pop"], "DATE": ["1999"]}
    assert d.apply({"COMMENT": ["x"], "GENRE": ["Rock"]})[0] == []  # no DATE
    assert d.apply({"COMMENT": ["x"], "GENRE": ["Pop"], "DATE": ["1999"]})[0] == []  # wrong genre


def test_where_ignore_case():
    a = Adder("MOOD", "Calm", where=[("GENRE", "rock")], ignore_case=True)
    assert a.apply({"GENRE": ["Rock"]})[1]["MOOD"] == ["Calm"]
    assert Adder("MOOD", "Calm", where=[("GENRE", "rock")]).apply({"GENRE": ["Rock"]})[0] == []


def test_parsing():
    assert parse_where("genre=Rock") == ("GENRE", "Rock")
    assert parse_where("genre") == ("GENRE", None)
    with pytest.raises(EditError):
        parse_where("genre=")
    for protected in ("album", "AlbumArtist", "album artist"):
        with pytest.raises(EditError):
            parse_tag_name(protected, wildcards=True)
    with pytest.raises(EditError):
        parse_tag_name("MOOD*", wildcards=False)
    assert parse_tag_name("mood*", wildcards=True) == "MOOD*"


def run(tmp_path, *args):
    log = tmp_path / "l.log"
    code = main([*args, "--log", str(log)])
    return code, [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def test_add_flac_on_disk_with_dry_run_first(tmp_path, make_flac):
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", ALBUM="X", GENRE="Rock")
    make_flac(lib / "b.flac", ALBUM="X", GENRE="Pop")
    code, _ = run(tmp_path, "add", str(lib), "--tag", "mood", "--value", "Calm", "--where", "GENRE=Rock", "--dry-run")
    assert code == 0 and "MOOD" not in FLAC(lib / "a.flac")
    code, records = run(tmp_path, "add", str(lib), "--tag", "mood", "--value", "Calm", "--where", "GENRE=Rock")
    assert code == 0
    assert FLAC(lib / "a.flac")["MOOD"] == ["Calm"] and "MOOD" not in FLAC(lib / "b.flac")
    assert [r["path"] for r in records if r["type"] == "change"] == [str(lib / "a.flac")]


def test_delete_flac_on_disk(tmp_path, make_flac):
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", ALBUM="X", ALBUMARTIST="Y", COMMENT="c", REPLAYGAIN_TRACK_GAIN="1", GENRE=["Rock", "Pop"])
    code, _ = run(tmp_path, "delete", str(lib), "--tag", "REPLAYGAIN_*")
    code2, _ = run(tmp_path, "delete", str(lib), "--tag", "genre", "--value", "Rock")
    code3, _ = run(tmp_path, "delete", str(lib), "--tag", "comment")
    f = FLAC(lib / "a.flac")
    assert (code, code2, code3) == (0, 0, 0)
    assert f["GENRE"] == ["Pop"] and "COMMENT" not in f and "REPLAYGAIN_TRACK_GAIN" not in f
    assert f["ALBUM"] == ["X"] and f["ALBUMARTIST"] == ["Y"]


@pytest.mark.parametrize("command", ["add", "delete"])
@pytest.mark.parametrize("tag", ["ALBUM", "albumartist", "Album Artist"])
def test_protected_tags_stop_the_run_before_anything_is_touched(tmp_path, make_flac, command, tag):
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", ALBUM="X")
    extra = ["--value", "v"] if command == "add" else []
    code, _ = run(tmp_path, command, str(lib), "--tag", tag, *extra)
    assert code == 2 and FLAC(lib / "a.flac")["ALBUM"] == ["X"]


def test_add_and_delete_mp3(tmp_path, make_mp3):
    lib = tmp_path / "lib"
    make_mp3(lib / "a.mp3", album="X", albumartist="Y", extra=[TCON(encoding=3, text=["Rock"])])
    assert run(tmp_path, "add", str(lib), "--tag", "mood", "--value", "Calm")[0] == 0
    assert read_tags(str(lib / "a.mp3"), load_tagmap(None))["MOOD"] == ["Calm"]
    assert run(tmp_path, "delete", str(lib), "--tag", "mood")[0] == 0
    tags = ID3(lib / "a.mp3")
    assert "MOOD" not in read_tags(str(lib / "a.mp3"), load_tagmap(None)) and tags["TCON"].text == ["Rock"]


def test_add_to_id3v23_second_value_is_refused(tmp_path, make_mp3):
    lib = tmp_path / "lib"
    make_mp3(lib / "a.mp3", album="X", albumartist="Y", extra=[TCON(encoding=1, text=["Rock"])], version=3)
    code, records = run(tmp_path, "add", str(lib), "--tag", "genre", "--value", "Pop")
    assert code == 1 and any(r["type"] == "error" for r in records)
    assert ID3(lib / "a.mp3")["TCON"].text == ["Rock"]


def test_rerun_changes_nothing(tmp_path, make_flac):
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", ALBUM="X")
    run(tmp_path, "add", str(lib), "--tag", "mood", "--value", "Calm")
    _, records = run(tmp_path, "add", str(lib), "--tag", "mood", "--value", "Calm")
    assert not [r for r in records if r["type"] == "change"]


# -- FR-21: --unless and --from-tag ------------------------------------------------

def test_unless_skips_files_that_meet_any_condition():
    a = Adder("COMPILATION", "1", unless=[("COMPILATION", None)])
    assert a.apply({"TITLE": ["x"]})[1]["COMPILATION"] == ["1"]
    assert a.apply({"COMPILATION": ["0"]})[0] == []  # bare TAG: any value excludes
    d = Deleter("COMMENT", unless=[("GENRE", "Rock"), ("DATE", "1999")])
    assert d.apply({"COMMENT": ["c"], "GENRE": ["Pop"]})[1] == {"GENRE": ["Pop"]}
    assert d.apply({"COMMENT": ["c"], "GENRE": ["Rock", "Pop"]})[0] == []
    assert d.apply({"COMMENT": ["c"], "DATE": ["1999"]})[0] == []


def test_unless_combines_with_where_and_ignore_case():
    a = Adder("MOOD", "Calm", where=[("GENRE", "Ambient")], unless=[("MOOD", None)])
    assert a.apply({"GENRE": ["Ambient"]})[1]["MOOD"] == ["Calm"]
    assert a.apply({"GENRE": ["Ambient"], "MOOD": ["Dark"]})[0] == []
    assert a.apply({"GENRE": ["Rock"]})[0] == []
    d = Deleter("COMMENT", unless=[("GENRE", "rock")], ignore_case=True)
    assert d.apply({"COMMENT": ["c"], "GENRE": ["Rock"]})[0] == []


def test_unless_may_name_protected_tags():
    a = Adder("COMPILATION", "1", unless=[("ALBUMARTIST", "Someone")])
    assert a.apply({"ALBUMARTIST": ["Someone"]})[0] == []


def test_from_tag_copies_all_values_in_order_and_is_idempotent():
    a = Adder("ARTISTSORT", from_tag="ARTIST")
    changes, result = a.apply({"ARTIST": ["B", "A"]})
    assert result["ARTISTSORT"] == ["B", "A"]
    assert [(c.tag, c.old, c.new) for c in changes] == [("ARTISTSORT", [], ["B", "A"])]
    assert a.apply(result)[0] == []


def test_from_tag_appends_only_missing_values_or_replaces_with_set():
    tags = {"ARTIST": ["A", "B"], "ARTISTSORT": ["B", "Z"]}
    assert Adder("ARTISTSORT", from_tag="ARTIST").apply(tags)[1]["ARTISTSORT"] == ["B", "Z", "A"]
    assert Adder("ARTISTSORT", from_tag="ARTIST", replace=True).apply(tags)[1]["ARTISTSORT"] == ["A", "B"]


def test_from_tag_with_missing_or_empty_source_changes_nothing():
    for replace in (False, True):
        a = Adder("ARTISTSORT", from_tag="ARTIST", replace=replace)
        assert a.apply({"ARTISTSORT": ["Z"]})[0] == []  # a missing source never clears the target
        assert a.apply({"ARTIST": [], "ARTISTSORT": ["Z"]})[0] == []


def test_from_tag_source_may_be_protected_but_target_may_not():
    assert Adder("ALBUMSORT", from_tag="ALBUM").apply({"ALBUM": ["X"]})[1]["ALBUMSORT"] == ["X"]
    with pytest.raises(EditError):
        parse_tag_name("ALBUMARTIST", wildcards=False)


def test_parse_source_tag():
    assert parse_source_tag("artist", "ARTISTSORT") == "ARTIST"
    assert parse_source_tag("album", "ALBUMSORT") == "ALBUM"
    for bad in ("", "AR*", "A=B", "#X", "ARTISTSORT"):
        with pytest.raises(EditError):
            parse_source_tag(bad, "ARTISTSORT")
    with pytest.raises(EditError):
        parse_where("GENRE=", "--unless")


def test_cli_unless_and_from_tag_on_disk(tmp_path, make_flac):
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", ALBUM="X", ARTIST="Foo")
    make_flac(lib / "b.flac", ALBUM="X", ARTIST="Bar", ARTISTSORT="Keep")
    make_flac(lib / "c.flac", ALBUM="X")  # no source: left alone
    code, records = run(tmp_path, "add", str(lib), "--tag", "artistsort", "--from-tag", "artist", "--unless", "ARTISTSORT")
    assert code == 0
    assert FLAC(lib / "a.flac")["ARTISTSORT"] == ["Foo"]
    assert FLAC(lib / "b.flac")["ARTISTSORT"] == ["Keep"]
    assert "ARTISTSORT" not in FLAC(lib / "c.flac")
    assert [r["path"] for r in records if r["type"] == "change"] == [str(lib / "a.flac")]
    header = records[0]
    assert header["from_tag"] == "ARTIST" and header["unless"] == ["ARTISTSORT"]
    # re-running changes nothing
    _, records = run(tmp_path, "add", str(lib), "--tag", "artistsort", "--from-tag", "artist")
    assert not [r for r in records if r["type"] == "change" and r["path"] != str(lib / "b.flac")]


def test_cli_delete_unless(tmp_path, make_flac):
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", ALBUM="X", COMMENT="c", GENRE="Rock")
    make_flac(lib / "b.flac", ALBUM="X", COMMENT="c", GENRE="Pop")
    assert run(tmp_path, "delete", str(lib), "--tag", "comment", "--unless", "GENRE=Rock")[0] == 0
    assert "COMMENT" in FLAC(lib / "a.flac") and "COMMENT" not in FLAC(lib / "b.flac")


@pytest.mark.parametrize("extra", [["--from-tag", "ARTIST", "--value", "v"], []])
def test_cli_add_needs_exactly_one_of_value_and_from_tag(tmp_path, make_flac, extra):
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", ALBUM="X")
    with pytest.raises(SystemExit) as exc:
        main(["add", str(lib), "--tag", "MOOD", *extra, "--log", str(tmp_path / "l.log")])
    assert exc.value.code == 2


def test_cli_from_tag_same_as_tag_is_a_usage_error(tmp_path, make_flac):
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", ALBUM="X", ARTIST="A")
    code, _ = run(tmp_path, "add", str(lib), "--tag", "artist", "--from-tag", "ARTIST")
    assert code == 2


def test_cli_from_tag_protected_target_is_refused_but_protected_source_is_fine(tmp_path, make_flac):
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", ALBUM="X", ALBUMARTIST="Y", ARTIST="A")
    assert run(tmp_path, "add", str(lib), "--tag", "albumartist", "--from-tag", "artist", "--set")[0] == 2
    assert FLAC(lib / "a.flac")["ALBUMARTIST"] == ["Y"]
    assert run(tmp_path, "add", str(lib), "--tag", "albumsort", "--from-tag", "album")[0] == 0
    assert FLAC(lib / "a.flac")["ALBUMSORT"] == ["X"]


def test_from_tag_that_would_leave_two_values_on_id3v23_is_refused(tmp_path, make_mp3):
    lib = tmp_path / "lib"
    make_mp3(lib / "a.mp3", album="X", albumartist="Y",
             extra=[TXXX(encoding=1, desc="MOOD", text=["Calm"]), TXXX(encoding=1, desc="SRC", text=["Dark"])], version=3)
    code, records = run(tmp_path, "add", str(lib), "--tag", "mood", "--from-tag", "src")
    assert code == 1 and any(r["type"] == "error" for r in records)
    assert read_tags(str(lib / "a.mp3"), load_tagmap(None))["MOOD"] == ["Calm"]
    # --set leaves a single value, so that one is fine
    assert run(tmp_path, "add", str(lib), "--tag", "mood", "--from-tag", "src", "--set")[0] == 0
    assert read_tags(str(lib / "a.mp3"), load_tagmap(None))["MOOD"] == ["Dark"]
