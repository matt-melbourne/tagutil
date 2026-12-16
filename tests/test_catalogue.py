import csv
import io
import json

from tagutil.catalogue import Catalogue
from tagutil.cli import main


def test_albums_are_unique_sorted_and_aggregate_values():
    c = Catalogue(["ALBUMARTIST", "ALBUM", "GENRE", "DATE"])
    c.add({"ALBUM": ["b"], "ALBUMARTIST": ["Zed"], "GENRE": ["Rock"]})
    c.add({"ALBUM": ["b"], "ALBUMARTIST": ["Zed"], "GENRE": ["Pop", "Rock"]})
    c.add({"ALBUM": ["A"], "ALBUMARTIST": ["abba"], "DATE": ["1976"]})
    entries = c.entries()
    assert [e["ALBUMARTIST"] for e in entries] == ["abba", "Zed"]  # case-insensitive order
    assert entries[1]["GENRE"] == ["Pop", "Rock"]
    assert "GENRE" not in entries[0] and entries[0]["DATE"] == ["1976"]  # missing tags ignored


def test_missing_album_or_artist_is_rejected():
    c = Catalogue(["ALBUMARTIST", "ALBUM"])
    assert not c.add({"ALBUM": ["x"]})
    assert not c.add({"ALBUMARTIST": ["x"]})
    assert len(c) == 0


def test_album_artist_with_space_is_accepted_and_albumartist_wins():
    c = Catalogue(["ALBUMARTIST", "ALBUM"])
    assert c.add({"ALBUM": ["A"], "ALBUM ARTIST": ["Spaced"]})
    assert c.add({"ALBUM": ["B"], "ALBUMARTIST": ["Joined"], "ALBUM ARTIST": ["Spaced"]})
    assert c.add({"ALBUM": ["C"], "ALBUMARTIST": [], "ALBUM ARTIST": ["Spaced"]})
    assert [(e["ALBUM"], e["ALBUMARTIST"]) for e in c.entries()] == [
        ("B", "Joined"), ("A", "Spaced"), ("C", "Spaced")]


def test_csv_and_json_output():
    c = Catalogue(["ALBUMARTIST", "ALBUM", "GENRE"])
    c.add({"ALBUM": ["A"], "ALBUMARTIST": ["B"], "GENRE": ["x", "y"]})
    c.add({"ALBUM": ["C"], "ALBUMARTIST": ["D"]})
    buf = io.StringIO()
    c.write_csv(buf)
    rows = list(csv.reader(io.StringIO(buf.getvalue())))
    assert rows == [["ALBUMARTIST", "ALBUM", "GENRE"], ["B", "A", "x | y"], ["D", "C", ""]]
    buf = io.StringIO()
    c.write_json(buf)
    assert json.loads(buf.getvalue()) == [
        {"ALBUMARTIST": "B", "ALBUM": "A", "GENRE": ["x", "y"]},
        {"ALBUMARTIST": "D", "ALBUM": "C"},
    ]


def _library(tmp_path, make_flac, make_mp3):
    lib = tmp_path / "lib"
    make_flac(lib / "one" / "1.flac", ALBUM="Rumours", ALBUMARTIST="Fleetwood Mac", GENRE="Rock")
    make_flac(lib / "one" / "2.flac", ALBUM="Rumours", ALBUMARTIST="Fleetwood Mac", GENRE="Pop")
    make_mp3(lib / "two" / "3.mp3", album="Arrival", albumartist="ABBA")
    make_flac(lib / "two" / "untagged.flac", TITLE="no album")
    (lib / "two" / "bad.flac").write_bytes(b"garbage")
    return lib


def test_catalogue_command_end_to_end(tmp_path, make_flac, make_mp3):
    lib = _library(tmp_path, make_flac, make_mp3)
    (tmp_path / "elsewhere").mkdir()
    make_flac(tmp_path / "elsewhere" / "x.flac", ALBUM="Hidden", ALBUMARTIST="Nobody")
    (lib / "link").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    out, log = tmp_path / "cat.json", tmp_path / "run.log"
    code = main(["catalogue", str(lib), "--tags", "albumartist, album, genre, nosuch", "--format", "json",
                 "--output", str(out), "--log", str(log)])
    assert code == 1  # bad.flac could not be read
    assert json.loads(out.read_text()) == [
        {"ALBUM": "Arrival", "ALBUMARTIST": "ABBA"},
        {"ALBUM": "Rumours", "ALBUMARTIST": "Fleetwood Mac", "GENRE": ["Pop", "Rock"]},
    ]
    records = [json.loads(line) for line in log.read_text().splitlines()]
    kinds = [r["type"] for r in records]
    assert kinds[0] == "header" and records[0]["mode"] == "catalogue"
    assert sorted(kinds[1:]) == ["error", "missing-album-tags", "skipped-symlink"]


def test_catalogue_exit_codes_and_no_file_changes(tmp_path, make_flac, make_mp3, capsys):
    lib = _library(tmp_path, make_flac, make_mp3)
    before = {p: p.read_bytes() for p in lib.rglob("*") if p.is_file()}
    (lib / "two" / "bad.flac").unlink()
    before.pop(lib / "two" / "bad.flac")
    assert main(["catalogue", str(lib), "--log", str(tmp_path / "l.log")]) == 0
    assert capsys.readouterr().out.startswith("ALBUMARTIST,ALBUM\n")
    assert {p: p.read_bytes() for p in lib.rglob("*") if p.is_file()} == before
    assert main(["catalogue", str(tmp_path / "missing"), "--log", str(tmp_path / "l.log")]) == 2


def test_symlinked_root_is_refused(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (tmp_path / "link").symlink_to(real, target_is_directory=True)
    assert main(["catalogue", str(tmp_path / "link"), "--log", str(tmp_path / "l.log")]) == 2


def test_update_rejects_backup_with_dry_run():
    import pytest
    with pytest.raises(SystemExit) as exc:
        main(["update", "x", "--rules", "r", "--backup", "--backup-dir", "b", "--dry-run"])
    assert exc.value.code == 2


def test_start_message_goes_to_stderr_not_into_the_catalogue(tmp_path, make_flac, capsys):
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", ALBUM="A", ALBUMARTIST="B")
    assert main(["catalogue", str(lib), "--no-log"]) == 0
    out, err = capsys.readouterr()
    assert out == "ALBUMARTIST,ALBUM\nB,A\n"
    assert err.startswith("Generating catalogue...")


def _rows(c):
    buf = io.StringIO()
    c.write_csv(buf)
    return list(csv.reader(io.StringIO(buf.getvalue())))


def _tracks(c):
    c.add({"ALBUM": ["Z"], "ALBUMARTIST": ["Adams"], "DATE": ["2001"], "GENRE": ["Rock"]})
    c.add({"ALBUM": ["a"], "ALBUMARTIST": ["Zed"], "DATE": ["1999"], "GENRE": ["Pop"]})
    c.add({"ALBUM": ["M"], "ALBUMARTIST": ["Adams"], "DATE": ["2001"], "GENRE": ["Jazz"]})


def test_rows_are_sorted_by_the_columns_in_the_order_given():
    c = Catalogue(["ALBUMARTIST", "ALBUM"])
    _tracks(c)
    assert [r[:2] for r in _rows(c)[1:]] == [["Adams", "M"], ["Adams", "Z"], ["Zed", "a"]]
    c = Catalogue(["ALBUM", "ALBUMARTIST"])
    _tracks(c)
    assert _rows(c) == [["ALBUM", "ALBUMARTIST"], ["a", "Zed"], ["M", "Adams"], ["Z", "Adams"]]
    c = Catalogue(["DATE", "GENRE", "ALBUM"])
    _tracks(c)
    assert _rows(c) == [["DATE", "GENRE", "ALBUM"], ["1999", "Pop", "a"], ["2001", "Jazz", "M"], ["2001", "Rock", "Z"]]


def test_columns_need_not_include_album_or_albumartist():
    c = Catalogue(["GENRE"])
    _tracks(c)
    assert c.add({"ALBUM": ["only album"]}) is False  # still needs both to count as an album
    assert _rows(c) == [["GENRE"], ["Jazz"], ["Pop"], ["Rock"]]  # one row per album, sorted by GENRE
    assert len(c) == 3


def test_tags_option_replaces_the_default_columns_and_orders_the_output(tmp_path, make_flac, make_mp3, capsys):
    lib = _library(tmp_path, make_flac, make_mp3)
    (lib / "two" / "bad.flac").unlink()
    assert main(["catalogue", str(lib), "--tags", "album,genre", "--log", str(tmp_path / "l.log")]) == 0
    assert capsys.readouterr().out == "ALBUM,GENRE\nArrival,\nRumours,Pop | Rock\n"
    assert main(["catalogue", str(lib), "--tags", " , ", "--log", str(tmp_path / "l.log")]) == 2


def test_help_describes_tags_as_columns_and_sort_order(capsys):
    import pytest
    with pytest.raises(SystemExit):
        main(["catalogue", "--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert "this order" in out and "sorted" in out and "ALBUMARTIST,ALBUM" in out
