# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`tagutil` is a Python command-line batch tag editor and album catalogue generator for FLAC and MP3 files. It is designed for a library of more than 1 TB, so files are processed one at a time and only tag data is read. `SPEC.md` is the source of truth for behaviour: it holds the requirements (FR-n), the decisions made with the owner (see its Decision Log) and the remaining open questions. Read the relevant section before changing behaviour, and update it when a decision changes.

## Commands

The project uses a virtualenv in `.venv` (mutagen and pytest are installed there). The system Python has neither.

```
.venv/bin/python -m pytest -q                      # all tests
.venv/bin/python -m pytest tests/test_rules.py -q  # one file
.venv/bin/python -m pytest -q -k duplicate         # tests matching a name
.venv/bin/python -m tagutil catalogue DIR --tags albumartist,album,genre,date --format json --output cat.json
.venv/bin/python -m tagutil extract DIR --tags genre,date
.venv/bin/python -m tagutil find DIR --has genre=Rock --missing composer
.venv/bin/python -m tagutil clean DIR --patterns junk.txt        # dry run; add --delete to remove
.venv/bin/python -m tagutil update DIR --rules rules.txt --dry-run   # --only flac|mp3 limits it to one file type
.venv/bin/python -m tagutil suggest-splits DIR --tag ARTIST --keep keep.txt --output splits.rules   # then: update DIR --rules splits.rules --only flac --dry-run
.venv/bin/python -m tagutil standardise DIR --dry-run
.venv/bin/python -m tagutil add DIR --tag MOOD --value Calm --where GENRE=Ambient --dry-run
.venv/bin/python -m tagutil delete DIR --tag COMMENT --dry-run
```

`update`, `standardise`, `add`, `delete` and `clean` always write a JSON Lines run log, by default `tagutil-<timestamp>.log` in the current directory. `catalogue`, `extract`, `find` and `suggest-splits` write it only if there is something to note, and take `--no-log` to skip it (records go to stderr). Pass `--log` to put it elsewhere, and delete stray logs if you run from the repo root. There is no linter configured.

## Packaging

```
./package.sh [OUTPUT_DIR]      # builds tagutil-<version>.tar.gz (default: current directory)
```

`package.sh` reads the version from `pyproject.toml` and bundles the source, tests, examples, `SPEC.md`, `CLAUDE.md`, `install.sh` and a `wheels/` directory (mutagen, pytest and its dependencies, fetched with `pip download`, so it needs network access on the build machine; without it the archive is built with no wheels and a warning). It leaves out `.venv`, caches, run logs, `bin/` and any earlier `tagutil-*.tar.gz`. On the target machine, `install.sh [--dev]` creates `.venv` from the bundled wheels (or PyPI if there are none) and writes the launcher `bin/tagutil`, which runs `python -m tagutil` from the unpacked directory; it needs Python 3.9+ with `venv`. Set `PYTHON=` to choose the interpreter. Don't name the launcher `tagutil` at the top level: it would clash with the package directory. If you add a runtime dependency or a data file, update `pyproject.toml` and the `pip download` line in `package.sh`.

## Architecture

Nine independent modes, chosen by subcommand in `tagutil/cli.py`. `find` (`tagutil/find.py`) lists files that have a TAG[=value] or lack a tag, streaming results. `suggest-splits` (`tagutil/suggest.py`, FR-22) reads a library and writes a rules file proposing to split values such as `ARTIST=A / B` into several values of the tag; confident proposals are live groups, doubtful ones are fully `#`-commented, and an optional `--keep` file lists values never to propose. It never writes to audio files: a person reviews the rules and `update --only flac` applies them (MP3 files are not proposed for change in this first version). `catalogue` and `extract` (distinct values of chosen tags with file counts, `tagutil/extract.py`) never modify files and need no rules. `clean` (`tagutil/clean.py`) deletes non-audio files named in a patterns file, as a dry run unless `--delete` is given, and never deletes protected files (`*.flac`, `*.mp3`, plus any added with `--protect`) except `._*` AppleDouble ones. `update` applies a rules file. `add` and `delete` (`tagutil/edit.py`) put a tag value on, or take a tag or one value off, every file or those matching `--where` and not `--unless` (`add --from-tag` copies another tag's values), and never touch ALBUM, ALBUMARTIST or `ALBUM ARTIST`; like `standardise` they have the `apply(tags)` interface and run through the `Updater`. `standardise` (`tagutil/standardise.py`) moves the legacy `ALBUM ARTIST` tag to `ALBUMARTIST`; it is a fixed transformation with the same `apply(tags)` interface as `RuleSet`, run through the same `Updater` (a `Refused` exception leaves a file untouched and logs an error). Exit codes: 0 success, 1 finished with per-file errors, 2 did not start (usage error, invalid rules or tag map, symlinked root, backup directory inside a scanned directory).

Pipeline for `update`, one file at a time:

`scan.iter_files` (with `scan.audio_name_filter`, which `--only` narrows) -> `reader.read_tags` -> `engine.RuleSet.apply` -> `engine.mp3_problem` -> `backup.Backup.save` -> `writer.write_*` -> read-back verification (`updater.Updater.process`) -> log records.

- **Logical tags.** Everything between reader and writer works on `{TAG NAME: [values]}` with upper-case names. FLAC Vorbis names are used as is. MP3 ID3 frames are translated through `tagutil/tagmap.csv` (columns `name,id3v23,id3v24,handler`), which is data, not code. Frames with no entry become `TXXX` tags named after their description. The reader relies on mutagen converting ID3v2.2 and v2.3 frames to v2.4 in memory, so it uses the `id3v24` column only. The writer loads with `translate=False` so v2.3 files stay v2.3 and never get upgraded.
- **Rules.** `rules.py` only parses MinimServer's tag update format (`@ & = - +` lines) into `Group` objects, reporting every problem as `file:line:`. `engine.py` applies them. Matches and filters are evaluated against the tags as read, never against the output of an earlier group. Rules act on the matching value of a multi-valued tag only.
- **Things the engine refuses on MP3** are decided in `engine.mp3_problem` (ID3v2.2, RATING, LYRICS, several values on ID3v2.3, odd DATE forms, a total without its number). A refused file is left untouched and logged as an `error`. The same check runs in dry-run so a dry-run predicts a real run.
- **Shared frames.** TPOS, TRCK and MVIN each hold two logical tags (number and total). `writer._write_number_total` edits them as a pair.
- **Safety invariants.** Symlinks are never followed (scanner skips and logs them, and a symlinked root is refused). Artwork is never read or changed. Only files whose tags actually change are backed up or rewritten. Re-running the same rules changes nothing.

## Tests

`tests/conftest.py` builds minimal FLAC files by hand (a STREAMINFO block plus mutagen) and MP3 files that are ID3 tags with no audio, so tests need no fixtures on disk or ffmpeg. `tests/data/composer.rules` is a real rule from the owner. Tests that run the CLI pass `--log` into `tmp_path` so no logs leak into the repo.
