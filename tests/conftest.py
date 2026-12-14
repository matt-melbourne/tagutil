import struct

import pytest
from mutagen.flac import FLAC
from mutagen.id3 import ID3, TALB, TCON, TIT2, TPE1, TPE2, TPOS, TRCK, TXXX, COMM


def _streaminfo() -> bytes:
    # min/max blocksize, min/max framesize, then 44100 Hz, 2 channels, 16 bit, 0 samples, md5
    packed = (44100 << 44) | (1 << 41) | (15 << 36) | 0
    return struct.pack(">HH", 4096, 4096) + b"\0" * 6 + struct.pack(">Q", packed) + b"\0" * 16


@pytest.fixture
def make_flac():
    def make(path, **tags):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fLaC" + bytes([0x80]) + (34).to_bytes(3, "big") + _streaminfo())
        audio = FLAC(str(path))
        audio.add_tags()
        for key, values in tags.items():
            audio.tags[key] = values if isinstance(values, list) else [values]
        audio.save()
        return path

    return make


@pytest.fixture
def make_mp3():
    def make(path, album=None, albumartist=None, extra=(), version=4):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
        tags = ID3()
        if album:
            tags.add(TALB(encoding=3, text=album))
        if albumartist:
            tags.add(TPE2(encoding=3, text=albumartist))
        for frame in extra:
            tags.add(frame)
        tags.save(str(path), v2_version=version)
        return path

    return make
