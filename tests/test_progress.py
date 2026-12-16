import pytest

from tagutil import cli
from tagutil.cli import main


@pytest.fixture
def lib(tmp_path, make_flac):
    make_flac(tmp_path / "lib" / "a.flac", ALBUM="A", ALBUMARTIST="B")
    make_flac(tmp_path / "lib" / "b.flac", ALBUM="C", ALBUMARTIST="D")
    (tmp_path / "lib" / "Thumbs.db").write_text("x")
    (tmp_path / "lib" / "x.db").write_text("x")
    (tmp_path / "pat.txt").write_text("*.db\n")
    (tmp_path / "r.rules").write_text("@ALBUM=A\n=ALBUM=A2\n")
    return tmp_path


@pytest.mark.parametrize("args, start", [
    (["update", "--rules", "r.rules", "--dry-run"], "Updating tags (dry run)..."),
    (["update", "--rules", "r.rules"], "Updating tags..."),
    (["standardise"], "Standardising tags..."),
    (["extract", "--tags", "album"], "Extracting tag values..."),
    (["clean", "--patterns", "pat.txt"], "Looking for files to delete (dry run)..."),
])
def test_every_mode_says_it_has_started_and_counts_files(lib, capsys, monkeypatch, args, start):
    monkeypatch.setattr(cli, "PROGRESS_INTERVAL", 1)
    cmd, *rest = args
    rest = [str(lib / r) if r.endswith((".rules", ".txt")) else r for r in rest]
    assert main([cmd, str(lib / "lib"), *rest, "--log", str(lib / "l.log")]) == 0
    err = capsys.readouterr().err
    assert err.startswith(start)
    assert "1 " in err and "2 " in err and "processed" in err  # progress lines appear
