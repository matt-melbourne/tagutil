"""Directory traversal. Symbolic links are never followed (FR-12)."""
from __future__ import annotations

import os
from typing import Callable, Iterator, Optional

AUDIO_EXTENSIONS = (".flac", ".mp3")


def is_audio_name(name: str) -> bool:
    return name.lower().endswith(AUDIO_EXTENSIONS)


def audio_name_filter(only: Optional[str] = None) -> Callable[[str], bool]:
    """A name test for the audio files to process: both kinds, or only "flac" or only "mp3"."""
    if only is None:
        return is_audio_name
    return lambda name: name.lower().endswith("." + only)


def iter_audio_files(
    roots: list[str],
    on_symlink: Optional[Callable[[str], None]] = None,
    on_error: Optional[Callable[[str, OSError], None]] = None,
) -> Iterator[str]:
    """Yield the path of every .flac and .mp3 file under each root."""
    return iter_files(roots, is_audio_name, on_symlink, on_error)


def iter_files(
    roots: list[str],
    match: Callable[[str], bool],
    on_symlink: Optional[Callable[[str], None]] = None,
    on_error: Optional[Callable[[str, OSError], None]] = None,
) -> Iterator[str]:
    """Yield the path of every regular file under each root whose name `match` accepts.

    Files are yielded as they are found, so the whole list is never held in
    memory. A symlink to a directory, or a symlink whose name `match` accepts, is
    reported through on_symlink and skipped. Directories that cannot be listed
    are reported through on_error.
    """
    for root in roots:
        stack = [root]
        while stack:
            directory = stack.pop()
            try:
                with os.scandir(directory) as it:
                    entries = sorted(it, key=lambda e: e.name)
            except OSError as exc:
                if on_error:
                    on_error(directory, exc)
                continue
            subdirs = []
            for entry in entries:
                if entry.is_symlink():
                    if on_symlink and (match(entry.name) or entry.is_dir()):
                        on_symlink(entry.path)
                elif entry.is_dir(follow_symlinks=False):
                    subdirs.append(entry.path)
                elif match(entry.name) and entry.is_file(follow_symlinks=False):
                    yield entry.path
            # reversed so the stack pops subdirectories in alphabetical order
            stack.extend(reversed(subdirs))
