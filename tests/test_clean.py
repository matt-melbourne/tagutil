import json

import pytest

from tagutil.cli import main
from tagutil.clean import DEFAULT_PROTECTED, Matcher, PatternsError, is_protected, load_patterns


def test_patterns_file_parsing(tmp_path):
    f = tmp_path / "p.txt"
    f.write_text("# indexes\n\n  Thumbs.db  \n*.ini\nThumbs.db\n", encoding="utf-8")
    assert load_patterns(str(f)) == ["Thumbs.db", "*.ini"]


@pytest.mark.parametrize("text", ["", "# only a comment\n", "sub/thumbs.db\n"])
def test_bad_patterns_files(tmp_path, text):
    f = tmp_path / "p.txt"
    f.write_text(text)
    with pytest.raises(PatternsError):
        load_patterns(str(f))
    with pytest.raises(PatternsError):
        load_patterns(str(tmp_path / "missing.txt"))


def test_matching_is_case_insensitive_wildcard_on_names():
    m = Matcher(["thumbs.db", "._*", "Folder.*"])
    assert m.matches("Thumbs.DB") and m.matches("._x.mp3") and m.matches("folder.jpg")
    assert not m.matches("cover.jpg") and not m.matches("my thumbs.db")


def test_protection():
    built_in = Matcher(DEFAULT_PROTECTED)
    assert is_protected("a.mp3", built_in) and is_protected("B.FLAC", built_in)
    assert not is_protected("._a.mp3", built_in) and not is_protected("Thumbs.db", built_in)
    extra = Matcher(["*.jpg"])
    assert is_protected("cover.JPG", built_in, extra) and not is_protected("Thumbs.db", built_in, extra)
    # the ._ exception covers only the built-in list: the user's own lines always win
    assert is_protected("._cover.jpg", built_in, extra) and not is_protected("._a.mp3", built_in, extra)


def _lib(tmp_path):
    lib = tmp_path / "lib"
    for name in ["a/Thumbs.db", "a/track.mp3", "b/._track.mp3", "b/thumbs.db", "b/cover.jpg", "desktop.ini"]:
        p = lib / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"12345")
    return lib


def _names(lib):
    return sorted(str(p.relative_to(lib)) for p in lib.rglob("*") if p.is_file())


def test_default_is_dry_run_and_deletes_nothing(tmp_path):
    lib = _lib(tmp_path)
    pats = tmp_path / "p.txt"
    pats.write_text("thumbs.db\n*.ini\n._*\n*.mp3\n")
    before = _names(lib)
    log = tmp_path / "run.log"
    assert main(["clean", str(lib), "--patterns", str(pats), "--log", str(log)]) == 0
    assert _names(lib) == before
    records = [json.loads(l) for l in log.read_text().splitlines()]
    assert records[0]["mode"] == "clean" and records[0]["dry_run"] is True
    deletes = sorted(r["path"].replace(str(lib) + "/", "") for r in records if r["type"] == "delete")
    assert deletes == ["a/Thumbs.db", "b/._track.mp3", "b/thumbs.db", "desktop.ini"]
    assert [r["path"] for r in records if r["type"] == "protected"] == [str(lib / "a" / "track.mp3")]


def test_delete_removes_only_matches_and_never_audio_or_symlinks(tmp_path):
    lib = _lib(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "thumbs.db").write_bytes(b"x")
    (lib / "dirlink").symlink_to(outside, target_is_directory=True)
    (lib / "filelink.ini").symlink_to(outside / "thumbs.db")
    pats = tmp_path / "p.txt"
    pats.write_text("thumbs.db\n*.ini\n*\n")  # '*' must not take audio, symlinks or the log
    log = lib / "run.log"
    assert main(["clean", str(lib), "--patterns", str(pats), "--delete", "--log", str(log)]) == 0
    assert (outside / "thumbs.db").exists()
    assert (lib / "filelink.ini").is_symlink()
    assert (lib / "a" / "track.mp3").exists() and log.exists()
    assert not (lib / "a" / "Thumbs.db").exists() and not (lib / "b" / "cover.jpg").exists()
    records = [json.loads(l) for l in log.read_text().splitlines()]
    assert records[0]["dry_run"] is False
    assert sorted(r["type"] for r in records if r["type"] == "skipped-symlink") == ["skipped-symlink"] * 2


def test_clean_usage_errors(tmp_path):
    with pytest.raises(SystemExit) as exc:
        main(["clean", str(tmp_path)])
    assert exc.value.code == 2
    assert main(["clean", str(tmp_path), "--patterns", str(tmp_path / "none"), "--log", str(tmp_path / "l")]) == 2


def test_protect_file_adds_to_the_default(tmp_path):
    lib = _lib(tmp_path)
    pats, prot = tmp_path / "p.txt", tmp_path / "protect.txt"
    pats.write_text("*\n")
    prot.write_text("# keep pictures\n*.jpg\n")
    log = tmp_path / "l.log"
    assert main(["clean", str(lib), "--patterns", str(pats), "--protect", str(prot), "--delete",
                 "--log", str(log)]) == 0
    assert _names(lib) == ["a/track.mp3", "b/cover.jpg"]  # mp3 (default) and jpg (added) both kept
    assert json.loads(log.read_text().splitlines()[0])["protected_list"] == ["*.flac", "*.mp3", "*.jpg"]
    assert main(["clean", str(lib), "--patterns", str(pats), "--protect", str(tmp_path / "none"),
                 "--log", str(log)]) == 2


def test_example_files_are_valid_and_consistent():
    import os
    here = os.path.join(os.path.dirname(__file__), "..", "examples")
    deletable = Matcher(load_patterns(os.path.join(here, "clean-patterns.txt")))
    built_in = Matcher(DEFAULT_PROTECTED)
    extra = Matcher(load_patterns(os.path.join(here, "clean-protect.txt")))
    assert is_protected("Folder.jpg", built_in, extra) and is_protected("a.cue", built_in, extra)
    # every file the example patterns name is actually deletable with the example protect list
    for name in ["Thumbs.db", ".DS_Store", "desktop.ini", "._01.mp3"]:
        assert deletable.matches(name) and not is_protected(name, built_in, extra)
