from tagutil.cli import main


def test_invalid_rules_stop_the_run_before_anything_happens(tmp_path, capsys):
    rules = tmp_path / "rules.txt"
    rules.write_text("@A=1\n")
    assert main(["update", str(tmp_path), "--rules", str(rules)]) == 2
    err = capsys.readouterr().err
    assert f"{rules}:1:" in err and "nothing was modified" in err


def test_missing_rules_file_exits_2(tmp_path):
    assert main(["update", str(tmp_path), "--rules", str(tmp_path / "none.txt")]) == 2


def test_dry_run_logs_every_change_and_modifies_nothing(tmp_path, make_flac, make_mp3):
    import json
    from mutagen.id3 import TPE1
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", ALBUM="Greatest Hits", ALBUMARTIST="Lenny Kravitz", COMPOSER="J. S. Bach")
    make_flac(lib / "b.flac", ALBUM="Other", ALBUMARTIST="X")
    make_mp3(lib / "c.mp3", album="Greatest Hits", albumartist="Robbie Williams", version=3)
    make_mp3(lib / "d.mp3", album="Greatest Hits", albumartist="Robbie Williams",
             extra=[TPE1(encoding=3, text=["P"])], version=3)
    rules = tmp_path / "rules.txt"
    rules.write_text(
        "@COMPOSER=J. S. Bach\n=COMPOSER=Johann Sebastian Bach\n\n"
        "@ALBUM=Greatest Hits\n&ALBUMARTIST=Lenny Kravitz\n=ALBUM=Greatest Hits - Lenny Kravitz\n"
        "&ALBUMARTIST=Robbie Williams\n=ALBUM=Greatest Hits - Robbie Williams\n\n"
        "@ARTIST=P\n+ARTIST=Q\n"
    )
    before = {p: p.read_bytes() for p in lib.iterdir()}
    log = tmp_path / "run.log"
    code = main(["update", str(lib), "--rules", str(rules), "--dry-run", "--log", str(log)])
    assert code == 1  # d.mp3 is ID3v2.3 and would get two ARTIST values
    assert {p: p.read_bytes() for p in lib.iterdir()} == before
    records = [json.loads(line) for line in log.read_text().splitlines()]
    assert records[0]["type"] == "header" and records[0]["dry_run"] is True
    changes = {(r["path"].split("/")[-1], r["tag"]): (r["old"], r["new"]) for r in records if r["type"] == "change"}
    assert changes == {
        ("a.flac", "COMPOSER"): (["J. S. Bach"], ["Johann Sebastian Bach"]),
        ("a.flac", "ALBUM"): (["Greatest Hits"], ["Greatest Hits - Lenny Kravitz"]),
        ("c.mp3", "ALBUM"): (["Greatest Hits"], ["Greatest Hits - Robbie Williams"]),
    }
    errors = [r for r in records if r["type"] == "error"]
    assert len(errors) == 1 and errors[0]["path"].endswith("d.mp3")
    assert "several values" in errors[0]["message"]


def test_dry_run_reports_the_space_full_backups_would_need(tmp_path, make_flac, capsys):
    import json
    lib = tmp_path / "lib"
    a = make_flac(lib / "a.flac", COMPOSER="x")
    make_flac(lib / "b.flac", COMPOSER="other")
    rules = tmp_path / "r.txt"
    rules.write_text("@COMPOSER=x\n=COMPOSER=y\n")
    log = tmp_path / "l.log"
    assert main(["update", str(lib), "--rules", str(rules), "--dry-run", "--log", str(log)]) == 0
    summary = [json.loads(l) for l in log.read_text().splitlines()][-1]
    assert summary["type"] == "summary" and summary["changed"] == 1
    assert summary["bytes_changed"] == a.stat().st_size
    assert "in those files" in capsys.readouterr().err


def test_several_directories_are_processed_in_both_modes(tmp_path, make_flac, capsys):
    import json
    a, b, skipped = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    make_flac(a / "x" / "1.flac", ALBUM="A1", ALBUMARTIST="P", COMPOSER="x")
    make_flac(b / "x" / "1.flac", ALBUM="B1", ALBUMARTIST="Q", COMPOSER="x")  # same relative path as in a
    make_flac(skipped / "1.flac", ALBUM="C1", ALBUMARTIST="R", COMPOSER="x")
    rules = tmp_path / "r.txt"
    rules.write_text("@COMPOSER=x\n=COMPOSER=y\n")
    assert main(["catalogue", str(a), str(b), "--log", str(tmp_path / "c.log")]) == 0
    assert capsys.readouterr().out == "ALBUM,ALBUMARTIST\nA1,P\nB1,Q\n"
    bk = tmp_path / "bk"
    assert main(["update", str(a), str(b), "--rules", str(rules), "--backup", "--backup-dir", str(bk),
                 "--log", str(tmp_path / "u.log")]) == 0
    assert len([p for p in bk.rglob("*.flac")]) == 2  # same relative path, no collision
    from mutagen.flac import FLAC
    assert FLAC(str(a / "x" / "1.flac"))["COMPOSER"] == ["y"]
    assert FLAC(str(b / "x" / "1.flac"))["COMPOSER"] == ["y"]
    assert FLAC(str(skipped / "1.flac"))["COMPOSER"] == ["x"]  # not named, so not touched


def test_overlapping_directories_are_scanned_once(tmp_path, make_flac, capsys):
    import json
    top = tmp_path / "music"
    make_flac(top / "jazz" / "1.flac", ALBUM="J", ALBUMARTIST="P", COMPOSER="x")
    make_flac(top / "rock" / "1.flac", ALBUM="R", ALBUMARTIST="Q", COMPOSER="x")
    rules = tmp_path / "r.txt"
    rules.write_text("@COMPOSER=x\n=COMPOSER=y\n")
    log = tmp_path / "u.log"
    dirs = [str(top / "jazz"), str(top), str(top / "rock" / ".."), str(top / "jazz")]
    assert main(["update", *dirs, "--rules", str(rules), "--dry-run", "--log", str(log)]) == 0
    records = [json.loads(line) for line in log.read_text().splitlines()]
    assert records[0]["directories"] == [str(top)]
    assert len(records[0]["overlapping_skipped"]) == 3
    assert records[-1]["files"] == 2 and records[-1]["changed"] == 2  # each file once
    assert "scanned once" in capsys.readouterr().err
    assert main(["catalogue", str(top), str(top / "rock"), "--log", str(tmp_path / "c.log")]) == 0
    assert capsys.readouterr().out == "ALBUM,ALBUMARTIST\nJ,P\nR,Q\n"


def test_overlap_is_judged_by_path_components_not_name_prefixes():
    from tagutil.cli import _drop_overlaps
    assert _drop_overlaps(["/m/jazz", "/m/jazz2", "/m"]) == (["/m"], ["/m/jazz", "/m/jazz2"])
    assert _drop_overlaps(["/m/jazz", "/m/jazz2"]) == (["/m/jazz", "/m/jazz2"], [])
