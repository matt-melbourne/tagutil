import json

import pytest
from mutagen.flac import FLAC
from mutagen.id3 import ID3, TXXX

from tagutil.cli import main
from tagutil.engine import Refused
from tagutil.standardise import Standardiser


def test_only_legacy_tag_is_moved():
    changes, result = Standardiser().apply({"ALBUM ARTIST": ["VA"], "GENRE": ["Rock"]})
    assert result == {"ALBUMARTIST": ["VA"], "GENRE": ["Rock"]}
    assert {(c.tag, tuple(c.old), tuple(c.new)) for c in changes} == {
        ("ALBUM ARTIST", ("VA",), ()), ("ALBUMARTIST", (), ("VA",))}


def test_multiple_values_are_kept():
    assert Standardiser().apply({"ALBUM ARTIST": ["A", "B"]})[1] == {"ALBUMARTIST": ["A", "B"]}


def test_both_with_same_values_drops_the_legacy_tag():
    changes, result = Standardiser().apply({"ALBUMARTIST": ["VA"], "ALBUM ARTIST": ["VA"]})
    assert result == {"ALBUMARTIST": ["VA"]}
    assert [c.tag for c in changes] == ["ALBUM ARTIST"]


def test_both_with_different_values_is_refused():
    with pytest.raises(Refused):
        Standardiser().apply({"ALBUMARTIST": ["VA"], "ALBUM ARTIST": ["Other"]})


def test_nothing_to_do_and_rerun_changes_nothing():
    assert Standardiser().apply({"ALBUMARTIST": ["VA"]})[0] == []
    assert Standardiser().apply({})[0] == []
    _, result = Standardiser().apply({"ALBUM ARTIST": ["VA"]})
    assert Standardiser().apply(result)[0] == []


def run(tmp_path, lib, *extra):
    log = tmp_path / "l.log"
    code = main(["standardise", str(lib), "--log", str(log), *extra])
    return code, [json.loads(line) for line in log.read_text().splitlines()]


def test_flac_files_on_disk(tmp_path, make_flac):
    lib = tmp_path / "lib"
    make_flac(lib / "only.flac", **{"ALBUM ARTIST": "A"})
    make_flac(lib / "same.flac", ALBUMARTIST="B", **{"ALBUM ARTIST": "B"})
    make_flac(lib / "differ.flac", ALBUMARTIST="C", **{"ALBUM ARTIST": "D"})
    make_flac(lib / "clean.flac", ALBUMARTIST="E")
    code, records = run(tmp_path, lib)
    assert code == 1  # the differing file is an error
    only, same, differ, clean = (FLAC(lib / f"{n}.flac") for n in ("only", "same", "differ", "clean"))
    assert only["ALBUMARTIST"] == ["A"] and "ALBUM ARTIST" not in only
    assert same["ALBUMARTIST"] == ["B"] and "ALBUM ARTIST" not in same
    assert differ["ALBUMARTIST"] == ["C"] and differ["ALBUM ARTIST"] == ["D"]  # untouched
    assert clean["ALBUMARTIST"] == ["E"]
    errors = [r for r in records if r["type"] == "error"]
    assert len(errors) == 1 and errors[0]["path"].endswith("differ.flac") and "differ" in errors[0]["message"]


def test_dry_run_changes_nothing_but_predicts(tmp_path, make_flac):
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", **{"ALBUM ARTIST": "A"})
    code, records = run(tmp_path, lib, "--dry-run")
    assert code == 0 and "ALBUM ARTIST" in FLAC(lib / "a.flac")
    assert {r["tag"] for r in records if r["type"] == "change"} == {"ALBUM ARTIST", "ALBUMARTIST"}


def test_mp3_files_on_disk(tmp_path, make_mp3):
    lib = tmp_path / "lib"
    make_mp3(lib / "only.mp3", extra=[TXXX(encoding=3, desc="ALBUM ARTIST", text=["A"])])
    make_mp3(lib / "same.mp3", albumartist="B", extra=[TXXX(encoding=3, desc="ALBUM ARTIST", text=["B"])])
    make_mp3(lib / "v23.mp3", version=3, extra=[TXXX(encoding=3, desc="ALBUM ARTIST", text=["C"])])
    code, _ = run(tmp_path, lib)
    assert code == 0
    for name, value in (("only", "A"), ("same", "B"), ("v23", "C")):
        frames = ID3(lib / f"{name}.mp3")
        assert frames["TPE2"].text == [value] and "TXXX:ALBUM ARTIST" not in frames
    assert ID3(lib / "v23.mp3").version == (2, 3, 0)  # version is not upgraded


def test_backup_is_taken_only_for_changed_files(tmp_path, make_flac):
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", **{"ALBUM ARTIST": "A"})
    make_flac(lib / "b.flac", ALBUMARTIST="B")
    code, _ = run(tmp_path, lib, "--backup", "--backup-dir", str(tmp_path / "bk"))
    assert code == 0
    assert len([p for p in (tmp_path / "bk").rglob("*.flac")]) == 1
