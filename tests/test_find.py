import csv
import io
import json

import pytest

from tagutil.cli import main
from tagutil.find import FindError, Finder, parse_has, parse_missing


def test_check_reports_each_condition_met():
    f = Finder([("GENRE", "Rock")], ["COMPOSER"])
    assert f.check({"GENRE": ["Pop", "Rock"]}) == ["GENRE=Rock", "no COMPOSER"]
    assert f.check({"GENRE": ["rock"], "COMPOSER": ["Bach"]}) == []  # case-sensitive
    assert f.check({"COMPOSER": ["Bach"], "GENRE": ["Rock"]}) == ["GENRE=Rock"]
    assert f.check({"COMPOSER": []}) == ["no COMPOSER"]
    any_ = Finder([("COMPOSER", None)], [])
    assert any_.check({"COMPOSER": ["Bach"]}) == ["has COMPOSER"]
    assert any_.check({"GENRE": ["Rock"]}) == [] and any_.check({"COMPOSER": []}) == []


def test_ignore_case_applies_to_the_value_only():
    t = {"ALBUM": ["Fly Away"]}
    assert Finder([("ALBUM", "fly away")], []).check(t) == []
    assert Finder([("ALBUM", "fly away")], [], ignore_case=True).check(t) == ["ALBUM=fly away"]
    assert Finder([("ALBUM", "FLY AWAY")], [], ignore_case=True).check({"ALBUM": ["x", "Fly Away"]})
    assert Finder([("ALBUM", "fly away")], [], ignore_case=True).check({"ALBUM": ["Fly Away!"]}) == []  # not a substring match
    assert Finder([], ["ALBUM"], ignore_case=True).check(t) == []  # --missing and --has TAG unaffected
    assert Finder([("ALBUM", None)], [], ignore_case=True).check(t) == ["has ALBUM"]


def test_parsing():
    assert parse_has("genre=Rock=Roll") == ("GENRE", "Rock=Roll")
    assert parse_has("genre") == ("GENRE", None)
    assert parse_missing(" composer ") == "COMPOSER"
    for bad in ("GENRE=", "=x", ""):
        with pytest.raises(FindError):
            parse_has(bad)
    for bad in ("", "A=b"):
        with pytest.raises(FindError):
            parse_missing(bad)


@pytest.fixture
def lib(tmp_path, make_flac, make_mp3):
    from mutagen.id3 import TCOM
    lib = tmp_path / "lib"
    make_flac(lib / "rock.flac", GENRE="Rock", COMPOSER="X")
    make_flac(lib / "pop_nocomposer.flac", GENRE="Pop")
    make_flac(lib / "rock_nocomposer.flac", GENRE="Rock")
    make_mp3(lib / "mp3_composer.mp3", extra=[TCOM(encoding=3, text=["Bach"])])
    make_mp3(lib / "mp3_none.mp3", album="A")
    (lib / "bad.flac").write_bytes(b"garbage")
    (lib / "notes.txt").write_text("not audio")
    return lib


def run(tmp_path, lib, capsys, *args):
    code = main(["find", str(lib), *args, "--log", str(tmp_path / "l.log")])
    return code, capsys.readouterr().out.splitlines()


def names(lines):
    return sorted(line.split("/")[-1] for line in lines)


def test_has_lists_files_with_that_value(tmp_path, lib, capsys):
    code, out = run(tmp_path, lib, capsys, "--has", "genre=Rock")
    assert names(out) == ["rock.flac", "rock_nocomposer.flac"]
    assert code == 1  # bad.flac could not be read


def test_has_without_a_value_lists_files_with_any_value_and_is_the_opposite_of_missing(tmp_path, lib, capsys):
    _, has = run(tmp_path, lib, capsys, "--has", "composer")
    _, missing = run(tmp_path, lib, capsys, "--missing", "composer")
    assert names(has) == ["mp3_composer.mp3", "rock.flac"]
    assert not set(has) & set(missing)
    assert len(has) + len(missing) == 5  # every readable file is in exactly one list
    _, out = run(tmp_path, lib, capsys, "--has", "composer", "--format", "csv")
    assert [r[1] for r in list(csv.reader(io.StringIO("\n".join(out))))[1:]] == ["has COMPOSER"] * 2


def test_missing_lists_files_without_the_tag_for_flac_and_mp3(tmp_path, lib, capsys):
    _, out = run(tmp_path, lib, capsys, "--missing", "composer")
    assert names(out) == ["mp3_none.mp3", "pop_nocomposer.flac", "rock_nocomposer.flac"]


def test_has_and_missing_together_list_a_file_once_with_both_reasons(tmp_path, lib, capsys):
    _, out = run(tmp_path, lib, capsys, "--has", "genre=Rock", "--missing", "composer", "--format", "csv")
    rows = list(csv.reader(io.StringIO("\n".join(out))))
    assert rows[0] == ["path", "matched"]
    found = {r[0].split("/")[-1]: r[1] for r in rows[1:]}
    assert found == {
        "rock.flac": "GENRE=Rock",
        "rock_nocomposer.flac": "GENRE=Rock | no COMPOSER",
        "pop_nocomposer.flac": "no COMPOSER",
        "mp3_none.mp3": "no COMPOSER",
    }


def test_json_output_and_empty_result_are_valid_json(tmp_path, lib, capsys):
    _, out = run(tmp_path, lib, capsys, "--has", "genre=Rock", "--format", "json")
    data = json.loads("\n".join(out))
    assert sorted(d["path"].split("/")[-1] for d in data) == ["rock.flac", "rock_nocomposer.flac"]
    assert data[0]["matched"] == ["GENRE=Rock"]
    _, out = run(tmp_path, lib, capsys, "--has", "genre=Jazz", "--format", "json")
    assert json.loads("\n".join(out)) == []


def test_output_file_start_line_and_no_files_changed(tmp_path, lib, capsys):
    before = {p: p.read_bytes() for p in lib.rglob("*") if p.is_file()}
    out = tmp_path / "found.txt"
    main(["find", str(lib), "--has", "genre=Pop", "--output", str(out), "--log", str(tmp_path / "l.log")])
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.startswith("Searching...")
    assert names(out.read_text().splitlines()) == ["pop_nocomposer.flac"]
    assert {p: p.read_bytes() for p in lib.rglob("*") if p.is_file()} == before


def test_usage_errors(tmp_path, lib, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["find", str(lib)])
    assert exc.value.code == 2
    assert main(["find", str(lib), "--has", "genre="]) == 2
    assert main(["find", str(tmp_path / "nope"), "--missing", "x"]) == 2


def test_ignore_case_option_on_the_command_line(tmp_path, lib, capsys):
    _, out = run(tmp_path, lib, capsys, "--has", "genre=rock")
    assert out == []
    _, out = run(tmp_path, lib, capsys, "--has", "genre=rock", "--ignore-case")
    assert names(out) == ["rock.flac", "rock_nocomposer.flac"]
