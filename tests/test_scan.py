import os

from tagutil.scan import iter_audio_files


def test_finds_only_flac_and_mp3_recursively(tmp_path):
    for name in ["a.flac", "sub/b.MP3", "sub/deep/c.flac", "sub/notes.txt", "d.wav"]:
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"")
    found = sorted(os.path.relpath(p, tmp_path) for p in iter_audio_files([str(tmp_path)]))
    assert found == ["a.flac", "sub/b.MP3", "sub/deep/c.flac"]


def test_symlinks_are_not_followed_and_are_reported(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (real / "a.flac").write_bytes(b"")
    root = tmp_path / "root"
    root.mkdir()
    (root / "dirlink").symlink_to(real, target_is_directory=True)
    (root / "filelink.flac").symlink_to(real / "a.flac")
    skipped = []
    found = list(iter_audio_files([str(root)], on_symlink=skipped.append))
    assert found == []
    assert sorted(os.path.basename(p) for p in skipped) == ["dirlink", "filelink.flac"]
