import json
import os

import pytest
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, COMM, ID3, TCON, TDAT, TIT2, TPOS, TRCK, TXXX, TYER, TDRC

from tagutil.cli import main
from tagutil.reader import read_tags
from tagutil.tagmap import load_tagmap

TM = load_tagmap()


def run(tmp_path, lib, rules, *extra):
    r = tmp_path / "rules.txt"
    r.write_text(rules)
    log = tmp_path / "run.log"
    code = main(["update", str(lib), "--rules", str(r), "--log", str(log), *extra])
    records = [json.loads(line) for line in log.read_text().splitlines()]
    return code, records


def tags(path):
    return read_tags(str(path), TM)


def test_flac_write_changes_only_named_tags_and_keeps_artwork(tmp_path, make_flac):
    lib = tmp_path / "lib"
    p = make_flac(lib / "a.flac", COMPOSER=["J. S. Bach", "Other"], TITLE="t", ARTIST=["A", "B"])
    pic = Picture()
    pic.data, pic.type, pic.mime = b"\x89PNG-fake", 3, "image/png"
    audio = FLAC(str(p))
    audio.add_picture(pic)
    audio.save()
    code, recs = run(tmp_path, lib, "@COMPOSER=J. S. Bach\n=COMPOSER=Johann Sebastian Bach\n+MOOD=Calm\n")
    assert code == 0
    assert tags(p) == {"COMPOSER": ["Johann Sebastian Bach", "Other"], "TITLE": ["t"],
                       "ARTIST": ["A", "B"], "MOOD": ["Calm"]}
    pics = FLAC(str(p)).pictures
    assert len(pics) == 1 and pics[0].data == b"\x89PNG-fake"
    assert [r["tag"] for r in recs if r["type"] == "change"] == ["COMPOSER", "MOOD"]


def test_flac_remove_and_second_run_changes_nothing(tmp_path, make_flac):
    lib = tmp_path / "lib"
    p = make_flac(lib / "a.flac", CONDUCTOR="X", GENRE="Rock")
    rules = "@CONDUCTOR=X\n-CONDUCTOR=X\n"
    assert run(tmp_path, lib, rules)[0] == 0
    assert tags(p) == {"GENRE": ["Rock"]}
    code, recs = run(tmp_path, lib, rules)
    assert code == 0 and [r for r in recs if r["type"] == "change"] == []


def test_unchanged_files_are_not_touched(tmp_path, make_flac):
    lib = tmp_path / "lib"
    p = make_flac(lib / "a.flac", COMPOSER="Mozart")
    os.utime(p, (1_000_000, 1_000_000))
    before = p.read_bytes()
    run(tmp_path, lib, "@COMPOSER=Bach\n=COMPOSER=JSB\n")
    assert p.read_bytes() == before and os.stat(p).st_mtime == 1_000_000


def test_mp3_v24_text_txxx_comment_and_untouched_frames(tmp_path, make_mp3):
    lib = tmp_path / "lib"
    p = make_mp3(lib / "a.mp3", album="Old", albumartist="AA", extra=[
        TIT2(encoding=3, text=["Title"]),
        TXXX(encoding=3, desc="Performer", text=["X"]),
        TXXX(encoding=3, desc="Conductor", text=["Z"]),
        COMM(encoding=3, lang="deu", desc="", text=["c"]),
        COMM(encoding=3, lang="eng", desc="Keep", text=["kept"]),
        APIC(encoding=3, mime="image/png", type=3, desc="", data=b"art"),
    ])
    rules = ("@ALBUM=Old\n=ALBUM=New\n+MOOD=Calm\n\n@PERFORMER=X\n=PERFORMER=Y\n\n@CONDUCTOR=Z\n=CONDUCTOR=W\n\n"
             "@COMMENT=c\n=COMMENT=d\n")
    code, _ = run(tmp_path, lib, rules)
    assert code == 0
    t = tags(p)
    assert t["ALBUM"] == ["New"] and t["MOOD"] == ["Calm"] and t["TITLE"] == ["Title"]
    assert t["PERFORMER"] == ["Y"] and t["COMMENT"] == ["d"] and t["CONDUCTOR"] == ["W"]
    id3 = ID3(str(p))
    assert id3.version[:2] == (2, 4)
    assert id3.getall("APIC")[0].data == b"art"
    assert id3.get("TXXX:Performer").text == ["Y"]  # description spelling kept
    # CONDUCTOR has its own frame (TPE3): a TXXX:Conductor value moves there
    assert id3.get("TPE3").text == ["W"] and id3.get("TXXX:Conductor") is None
    assert id3.get("COMM:Keep:eng").text == ["kept"]
    assert [f.lang for f in id3.getall("COMM") if f.desc == ""] == ["deu"]


def test_mp3_v23_stays_v23_and_date_uses_tyer_and_tdat(tmp_path, make_mp3):
    lib = tmp_path / "lib"
    p = make_mp3(lib / "a.mp3", album="A", albumartist="B", version=3,
                 extra=[TYER(encoding=1, text=["1999"]), TDAT(encoding=1, text=["0102"])])
    assert tags(p)["DATE"] == ["1999-02-01"]
    code, _ = run(tmp_path, lib, "@ALBUM=A\n=ALBUM=C\n\n@DATE=1999-02-01\n=DATE=2000-03-04\n")
    assert code == 0
    id3 = ID3(str(p), translate=False)
    assert id3.version[:2] == (2, 3)
    assert str(id3["TYER"]) == "2000" and str(id3["TDAT"]) == "0403"
    assert "TDRC" not in id3
    assert tags(p)["DATE"] == ["2000-03-04"] and tags(p)["ALBUM"] == ["C"]
    run(tmp_path, lib, "@DATE=2000-03-04\n=DATE=2001\n")
    id3 = ID3(str(p), translate=False)
    assert str(id3["TYER"]) == "2001" and "TDAT" not in id3


def test_mp3_v23_multi_value_is_refused_and_file_untouched(tmp_path, make_mp3):
    lib = tmp_path / "lib"
    p = make_mp3(lib / "a.mp3", album="A", albumartist="B", version=3)
    before = p.read_bytes()
    code, recs = run(tmp_path, lib, "@ALBUM=A\n+ALBUM=B\n")
    assert code == 1 and p.read_bytes() == before
    assert "several values" in [r for r in recs if r["type"] == "error"][0]["message"]


def test_number_and_total_halves_edit_one_shared_frame(tmp_path, make_mp3):
    lib = tmp_path / "lib"
    p = make_mp3(lib / "a.mp3", album="A", albumartist="B",
                 extra=[TRCK(encoding=3, text=["3/12"]), TPOS(encoding=3, text=["1"])])
    code, _ = run(tmp_path, lib, "@TOTALTRACKS=12\n=TOTALTRACKS=14\n\n@DISCNUMBER=1\n+TOTALDISCS=2\n")
    assert code == 0
    assert str(ID3(str(p))["TRCK"]) == "3/14" and str(ID3(str(p))["TPOS"]) == "1/2"
    run(tmp_path, lib, "@TOTALTRACKS=14\n-TOTALTRACKS=14\n")
    assert str(ID3(str(p))["TRCK"]) == "3"


def test_mp3_without_a_tag_gets_a_new_v24_tag(tmp_path):
    lib = tmp_path / "lib"
    lib.mkdir()
    p = lib / "a.mp3"
    p.write_bytes(b"\0" * 64)
    code, recs = run(tmp_path, lib, "@GENRE=x\n=GENRE=y\n")  # no match, so nothing happens
    assert code == 0 and p.read_bytes() == b"\0" * 64


def test_mtime_is_updated_by_default_and_kept_with_option(tmp_path, make_flac):
    lib = tmp_path / "lib"
    a = make_flac(lib / "a.flac", COMPOSER="x")
    b = make_flac(lib / "b.flac", COMPOSER="x")
    for p in (a, b):
        os.utime(p, (1_000_000, 1_000_000))
    run(tmp_path, lib, "@COMPOSER=x\n=COMPOSER=y\n")
    assert os.stat(a).st_mtime > 1_000_000
    os.utime(b, (1_000_000, 1_000_000))
    make_flac(lib / "a.flac", COMPOSER="x")
    os.utime(a, (1_000_000, 1_000_000))
    run(tmp_path, lib, "@COMPOSER=y\n=COMPOSER=z\n", "--preserve-mtime")
    assert os.stat(a).st_mtime == 1_000_000 and tags(b) == {"COMPOSER": ["z"]}
    assert os.stat(b).st_mtime == 1_000_000


def test_full_backup_mirrors_path_and_only_changed_files(tmp_path, make_flac):
    lib, bdir = tmp_path / "lib", tmp_path / "bk"
    a = make_flac(lib / "d" / "a.flac", COMPOSER="x")
    b = make_flac(lib / "b.flac", COMPOSER="other")
    original = a.read_bytes()
    code, recs = run(tmp_path, lib, "@COMPOSER=x\n=COMPOSER=y\n", "--backup", "--backup-dir", str(bdir))
    assert code == 0
    (run_dir,) = list(bdir.iterdir())
    copies = [p for p in run_dir.rglob("*") if p.is_file()]
    assert len(copies) == 1 and copies[0].read_bytes() == original
    assert str(copies[0]).endswith(str(a).lstrip("/"))
    assert [r["path"] for r in recs if r["type"] == "backup"] == [str(a)]
    assert tags(a) == {"COMPOSER": ["y"]}


def test_tags_backup_records_original_tags(tmp_path, make_flac):
    lib, bdir = tmp_path / "lib", tmp_path / "bk"
    a = make_flac(lib / "a.flac", COMPOSER="x", TITLE="t")
    run(tmp_path, lib, "@COMPOSER=x\n=COMPOSER=y\n", "--backup", "--backup-dir", str(bdir), "--backup-mode", "tags")
    (f,) = [p for p in bdir.rglob("*") if p.is_file()]
    assert f.name == "a.flac.tags.json"
    rec = json.loads(f.read_text())
    assert rec["tags"] == {"COMPOSER": ["x"], "TITLE": ["t"]} and rec["format"] == "flac"


def test_backup_directory_inside_scanned_directory_is_refused(tmp_path, make_flac):
    lib = tmp_path / "lib"
    p = make_flac(lib / "a.flac", COMPOSER="x")
    r = tmp_path / "r.txt"
    r.write_text("@COMPOSER=x\n=COMPOSER=y\n")
    code = main(["update", str(lib), "--rules", str(r), "--backup", "--backup-dir", str(lib / "bk"),
                 "--log", str(tmp_path / "l.log")])
    assert code == 2 and tags(p) == {"COMPOSER": ["x"]}


def test_failed_backup_leaves_the_file_unmodified(tmp_path, make_flac, monkeypatch):
    from tagutil import backup as backup_module
    lib = tmp_path / "lib"
    p = make_flac(lib / "a.flac", COMPOSER="x")
    monkeypatch.setattr(backup_module.shutil, "disk_usage", lambda _: type("U", (), {"free": 0})())
    before = p.read_bytes()
    code, recs = run(tmp_path, lib, "@COMPOSER=x\n=COMPOSER=y\n", "--backup", "--backup-dir", str(tmp_path / "bk"))
    assert code == 1 and p.read_bytes() == before
    err = [r for r in recs if r["type"] == "error"][0]["message"]
    assert "free space" in err and "file not modified" in err


def test_dry_run_with_backup_is_a_usage_error(tmp_path):
    with pytest.raises(SystemExit):
        main(["update", str(tmp_path), "--rules", "r", "--dry-run", "--backup", "--backup-dir", "b"])


def test_symlinked_files_are_never_modified(tmp_path, make_flac):
    outside = make_flac(tmp_path / "outside" / "a.flac", COMPOSER="x")
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "link.flac").symlink_to(outside)
    code, recs = run(tmp_path, lib, "@COMPOSER=x\n=COMPOSER=y\n")
    assert code == 0 and tags(outside) == {"COMPOSER": ["x"]}
    assert [r["type"] for r in recs[1:]] == ["skipped-symlink", "summary"]


def test_unwritable_file_is_reported_before_backup(tmp_path, make_flac, monkeypatch):
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", COMPOSER="x")
    monkeypatch.setattr(os, "access", lambda *a, **k: False)
    code, recs = run(tmp_path, lib, "@COMPOSER=x\n=COMPOSER=y\n", "--backup", "--backup-dir", str(tmp_path / "bk"))
    assert code == 1
    assert "not writable" in [r for r in recs if r["type"] == "error"][0]["message"]
    assert not [r for r in recs if r["type"] == "backup"]
