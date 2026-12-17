import csv
import io
import json

from tagutil.cli import main
from tagutil.extract import Extract


def test_counts_files_per_value_once_per_file():
    e = Extract(["GENRE", "DATE"])
    e.add({"GENRE": ["Rock", "Rock"], "DATE": ["1976"]})
    e.add({"GENRE": ["Rock", "Pop"]})
    e.add({"TITLE": ["x"]})
    assert e.entries() == {
        "GENRE": [{"value": "Pop", "count": 1}, {"value": "Rock", "count": 2}],
        "DATE": [{"value": "1976", "count": 1}],
    }
    assert len(e) == 3


def test_case_variants_stay_separate_and_sort_case_insensitively():
    e = Extract(["GENRE"])
    for g in ("rock", "Rock", "Blues"):
        e.add({"GENRE": [g]})
    assert [i["value"] for i in e.entries()["GENRE"]] == ["Blues", "Rock", "rock"]


def test_csv_and_json_output():
    e = Extract(["GENRE", "DATE"])
    e.add({"GENRE": ["Rock"]})
    e.add({"GENRE": ["Rock"], "DATE": ["1976"]})
    buf = io.StringIO()
    e.write_csv(buf)
    assert list(csv.reader(io.StringIO(buf.getvalue()))) == [
        ["TAG", "VALUE", "COUNT"], ["GENRE", "Rock", "2"], ["DATE", "1976", "1"]]
    buf = io.StringIO()
    e.write_json(buf)
    assert json.loads(buf.getvalue())["GENRE"] == [{"value": "Rock", "count": 2}]


def test_extract_command_end_to_end(tmp_path, make_flac, make_mp3):
    lib = tmp_path / "lib"
    make_flac(lib / "1.flac", GENRE=["Rock", "Pop"])
    make_flac(lib / "2.flac", GENRE="Rock")
    make_mp3(lib / "3.mp3", album="A", albumartist="B")
    (lib / "bad.flac").write_bytes(b"garbage")
    out = tmp_path / "x.json"
    code = main(["extract", str(lib), "--tags", "genre, album", "--format", "json",
                 "--output", str(out), "--log", str(tmp_path / "l.log")])
    assert code == 1
    assert json.loads(out.read_text()) == {
        "GENRE": [{"value": "Pop", "count": 1}, {"value": "Rock", "count": 2}],
        "ALBUM": [{"value": "A", "count": 1}],
    }


def test_extract_requires_tags(tmp_path, capsys):
    import pytest
    with pytest.raises(SystemExit) as exc:
        main(["extract", str(tmp_path)])
    assert exc.value.code == 2
    assert main(["extract", str(tmp_path), "--tags", " , ", "--log", str(tmp_path / "l.log")]) == 2


def test_txt_output_with_and_without_counts():
    e = Extract(["GENRE", "DATE"])
    e.add({"GENRE": ["Rock"]})
    e.add({"GENRE": ["Rock"], "DATE": ["1976=77"]})
    buf = io.StringIO()
    e.write_txt(buf)
    assert buf.getvalue() == "GENRE=Rock\nDATE=1976=77\n"
    buf = io.StringIO()
    e.write_txt(buf, counts=True)
    assert buf.getvalue() == "GENRE=Rock [2]\nDATE=1976=77 [1]\n"


def test_txt_count_needs_txt_format(tmp_path, make_flac):
    import pytest
    with pytest.raises(SystemExit) as exc:
        main(["extract", str(tmp_path), "--tags", "genre", "--txt-count"])
    assert exc.value.code == 2
    make_flac(tmp_path / "lib" / "1.flac", GENRE="Rock")
    out = tmp_path / "o.txt"
    assert main(["extract", str(tmp_path / "lib"), "--tags", "genre", "--format", "txt",
                 "--txt-count", "--output", str(out), "--log", str(tmp_path / "l.log")]) == 0
    assert out.read_text() == "GENRE=Rock [1]\n"


def _clean_library(tmp_path, make_flac):
    lib = tmp_path / "lib"
    lib.mkdir()
    make_flac(lib / "a.flac", ALBUM="A", ALBUMARTIST="X", GENRE="Rock")
    return lib


def test_clean_run_writes_no_log_file(tmp_path, make_flac, capsys):
    lib = _clean_library(tmp_path, make_flac)
    for cmd in ("extract", "catalogue"):
        log = tmp_path / f"{cmd}.log"
        extra = ["--tags", "genre"]
        assert main([cmd, str(lib), *extra, "--log", str(log)]) == 0
        assert not log.exists()
        assert "Log: none (nothing to note)" in capsys.readouterr().err


def test_log_is_written_when_something_is_noted(tmp_path, make_flac):
    lib = _clean_library(tmp_path, make_flac)
    (lib / "bad.flac").write_bytes(b"not flac")
    log = tmp_path / "x.log"
    assert main(["extract", str(lib), "--tags", "genre", "--log", str(log)]) == 1
    kinds = [json.loads(line)["type"] for line in log.read_text().splitlines()]
    assert kinds == ["header", "error"]


def test_no_log_reports_on_stderr_and_writes_nothing(tmp_path, make_flac, capsys, monkeypatch):
    lib = _clean_library(tmp_path, make_flac)
    (lib / "bad.flac").write_bytes(b"not flac")
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    monkeypatch.chdir(run_dir)
    for cmd in ("extract", "catalogue"):
        assert main([cmd, str(lib), "--tags", "genre", "--no-log"]) == 1
        err = capsys.readouterr().err
        assert "error: " in err and "bad.flac" in err and "Log: none (--no-log)" in err
    assert list(run_dir.iterdir()) == []


def test_no_log_conflicts_with_log_and_is_not_offered_elsewhere(tmp_path, capsys):
    import pytest
    with pytest.raises(SystemExit) as e:
        main(["extract", str(tmp_path), "--tags", "genre", "--log", "a", "--no-log"])
    assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        main(["clean", str(tmp_path), "--patterns", "p", "--no-log"])
    assert e.value.code == 2


def test_unwritable_log_directory_stops_the_run(tmp_path, make_flac, capsys):
    lib = _clean_library(tmp_path, make_flac)
    assert main(["extract", str(lib), "--tags", "genre", "--log", str(tmp_path / "nodir" / "x.log")]) == 2


def test_overlapping_directory_is_logged_in_header(tmp_path, make_flac):
    lib = _clean_library(tmp_path, make_flac)
    (lib / "sub").mkdir()
    for cmd in ("extract", "catalogue"):
        log = tmp_path / f"{cmd}-o.log"
        assert main([cmd, str(lib), str(lib / "sub"), "--tags", "genre", "--log", str(log)]) == 0
        header = json.loads(log.read_text().splitlines()[0])
        assert header["overlapping_skipped"]


def test_show_source_in_every_format(tmp_path, make_flac, capsys):
    a, b = tmp_path / "a.flac", tmp_path / "b.flac"
    make_flac(a, GENRE=["Rock"])
    make_flac(b, GENRE=["Rock", "Pop"])
    base = ["extract", str(tmp_path), "--tags", "genre", "--show-source", "--no-log"]
    assert main(base + ["--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["GENRE"] == [
        {"value": "Pop", "count": 1, "files": [str(b)]},
        {"value": "Rock", "count": 2, "files": [str(a), str(b)]}]
    assert main(base) == 0
    rows = list(csv.reader(io.StringIO(capsys.readouterr().out)))
    assert rows[0] == ["TAG", "VALUE", "COUNT", "SOURCE"] and len(rows) == 4
    assert main(base + ["--format", "txt"]) == 0
    assert capsys.readouterr().out == f"GENRE=Pop\n {b}\nGENRE=Rock\n {a}\n {b}\n"
    assert main(base + ["--format", "txt", "--txt-count"]) == 0
    assert capsys.readouterr().out == f"GENRE=Pop [1]\n {b}\nGENRE=Rock [2]\n {a}\n {b}\n"
