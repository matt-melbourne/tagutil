# tagutil

A command-line batch tag editor and album catalogue generator for FLAC and MP3 files.

- **Update** tags in bulk using rules in [MinimServer's tag update format](https://minimserver.com/ug-other.html#Tag%20update).
- **Catalogue** every album in a library to CSV or JSON.
- **Find** files that have a tag (or a given `TAG=value`), or have no value for it.
- **Extract** the distinct values of chosen tags, with file counts, to spot inconsistencies.
- **Suggest splits** for values that hold several names, such as `ARTIST=Elton John / Kiki Dee`, as a rules file for you to review and apply.
- **Standardise** the legacy `ALBUM ARTIST` tag to `ALBUMARTIST`.
- **Add** or **delete** a tag (or one value of it) across files, optionally only where another tag matches.
- **Clean** out junk files such as `Thumbs.db` and `.DS_Store`.

It is built for large libraries (over 1 TB): files are processed one at a time, only tag data is read, and unchanged files are never rewritten. It is not a GUI and does not decode, transcode or edit audio.

## ⚠️ Warning: use at your own risk

`tagutil` rewrites the tags in your music files, and `clean --delete` permanently deletes files. It has had only limited testing: the automated tests use small synthetic FLAC and MP3 files, and it has not been tried on a wide range of real-world libraries, taggers or unusual files. Bugs, data loss and corrupted tags are possible, and the software is provided as is, with no warranty.

Before running it on a library you care about:

- **Back up first.** Copy your files, or use `--backup --backup-dir DIR` with `update`, `standardise`, `add` and `delete`. `clean --delete` does not back up what it deletes.
- **Dry run first.** Use `--dry-run` (for `update`, `standardise`, `add` and `delete`) or leave out `--delete` (for `clean`), then read the run log.
- **Try a small test folder** of copies before pointing it at the whole library.
- **Check the results** in your player or tag editor before you delete your backups.

`SPEC.md` is the full specification and the source of truth for behaviour.

## Requirements

- Python 3.9 or later, with the `venv` module (on Debian/Ubuntu: `apt install python3-venv`), or uv
- [mutagen](https://mutagen.readthedocs.io/) 1.45 or later (installed by pip, see below)
- Developed on Linux

## Installation

Clone the repository and install it into a virtualenv. `pip install -e .` reads the dependency (mutagen) from `pyproject.toml`, and the `-e` (editable) form means a later `git pull` takes effect without reinstalling.

```
git clone git@github.com:matt-melbourne/tagutil.git
cd tagutil
python3 -m venv .venv
.venv/bin/pip install -e .            # or '.[dev]' to add pytest
.venv/bin/tagutil --help
```

To run `tagutil` without typing the path, link it onto your `PATH` (for example `ln -s "$PWD/.venv/bin/tagutil" ~/bin/tagutil`) or activate the venv with `source .venv/bin/activate`.

If you only want mutagen and will run from inside the clone, `.venv/bin/pip install mutagen` followed by `.venv/bin/python -m tagutil --help` also works, but it does not enforce the minimum mutagen version or give you the `tagutil` command.

To run the tests: `.venv/bin/pip install -e '.[dev]'` then `.venv/bin/python -m pytest -q`.

### Using uv

[uv](https://docs.astral.sh/uv/) reads the same `pyproject.toml`:

```
git clone git@github.com:matt-melbourne/tagutil.git
cd tagutil
uv sync                      # creates .venv; add --extra dev for pytest
uv run tagutil --help
```

Alternatively, `uv tool install -e .` puts `tagutil` on your `PATH` directly.

## Usage

Exactly one mode is chosen per run, by subcommand. Every command takes one or more library directories, searched recursively. **Symlinks are never followed**, and a root directory that is itself a symlink is refused. Overlapping or repeated directories are scanned once.

| Command | Purpose | Modifies files |
|---|---|---|
| `tagutil update DIR... --rules FILE` | Apply a rules file | Yes (unless `--dry-run`) |
| `tagutil catalogue DIR...` | Write a catalogue of all albums | No |
| `tagutil extract DIR... --tags LIST` | List distinct tag values with counts | No |
| `tagutil find DIR... --has TAG[=VALUE]` / `--missing TAG` | List files that have a tag or value, or lack a tag | No |
| `tagutil suggest-splits DIR... --tag TAG` | Propose splitting multi-name values as a rules file for `update` | No |
| `tagutil standardise DIR...` | Move the legacy `ALBUM ARTIST` tag to `ALBUMARTIST` | Yes (unless `--dry-run`) |
| `tagutil add DIR... --tag TAG --value VALUE` | Add a tag value to files | Yes (unless `--dry-run`) |
| `tagutil delete DIR... --tag TAG [--value VALUE]` | Delete a tag, or one value of it, from files | Yes (unless `--dry-run`) |
| `tagutil clean DIR... --patterns FILE` | Remove unwanted non-audio files | Deletes only with `--delete` |

### update

```
tagutil update /music --rules rules.txt --dry-run
tagutil update /music --rules rules.txt --only flac --dry-run    # leave MP3 files alone
tagutil update /music --rules rules.txt --backup --backup-dir /backups --backup-mode tags
```

| Option | Meaning |
|---|---|
| `--rules FILE` | Rules file (required) |
| `--only flac\|mp3` | Process only files of this type (default: both). Recorded in the log header |
| `--dry-run` | Log what would change; write and back up nothing |
| `--backup` | Back up each file before it is modified. Requires `--backup-dir`; not allowed with `--dry-run` |
| `--backup-dir DIR` | Where backups go. Must not be inside a scanned directory |
| `--backup-mode full\|tags` | `full` (default) copies the whole file; `tags` stores only the original tags as `<path>.tags.json` |
| `--preserve-mtime` | Keep the original modification time (by default it is updated so other applications notice the retag) |
| `--tag-map FILE` | Override the tag-to-ID3-frame mapping |
| `--log FILE` | Run log location (default `tagutil-<timestamp>.log` in the current directory) |

Run with `--dry-run` first. Its summary gives the total size of the files that would change, which is the space `full` backups need.

Only files whose tags actually change are backed up or rewritten. Re-running the same rules changes nothing. Artwork is never read or changed, and the ID3 version of a file is never changed. Each run's backups go in a timestamped subfolder, mirroring the original path. Backups are never deleted and there is no restore command yet: restore `full` backups by copying the files back.

### Rules format

Rules use MinimServer's tag update format. The file is UTF-8, and tag names are the FLAC/Vorbis names.

| Line | Meaning |
|---|---|
| `@TAG=value` | Match files where the tag has this value. Starts a group; several `@` lines on the same tag are alternatives |
| `&TAG=value` | Filter. All `&` lines in a section must match |
| `=TAG=value` | Replace (must be first update; tag must be the one in `@`) |
| `-TAG=value` / `-TAG` | Remove that value / remove all values |
| `+TAG=value` | Add a tag value |
| `~TAG=value` | Set: the tag ends up with exactly this one value (tagutil extension, not in MinimServer) |

`~` can name any tag and may come anywhere in the updates. It removes whatever values the tag has and writes the one value, so it never leaves a second value behind the way `+` can:

```
@COMPOSER=Beethoven
=COMPOSER=Ludwig van Beethoven
~COMPOSERSORT=Beethoven, Ludwig van
```

Any other line, including a blank one, ends the group. Example:

```
@COMPOSER=J. S. Bach
=COMPOSER=Johann Sebastian Bach

@ARTIST=John Eliot Gardiner, The Monteverdi Choir
=ARTIST=The Monteverdi Choir
+CONDUCTOR=John Eliot Gardiner

@ALBUM=Greatest Hits
&ALBUMARTIST=Lenny Kravitz
=ALBUM=Greatest Hits - Lenny Kravitz
&ALBUMARTIST=Robbie Williams
=ALBUM=Greatest Hits - Robbie Williams
```

Comments: there is no special comment syntax, but any line that does not start with `@`, `&`, `=`, `-`, `+` or `~` is ignored, so start a line with `#` to comment it out. This is a supported convention (`suggest-splits` relies on it). A line like that also ends the current group, so comment out a whole group (every one of its lines), or lines at the end of a group. Commenting out a line in the middle, or only the `@` line, leaves the update lines after it without a group, which is an error and stops the run before anything is changed. A comment cannot follow a rule on the same line, because everything after the first `=` is part of the value.

```
#@COMPOSER=J. S. Bach
#=COMPOSER=Johann Sebastian Bach

@GENRE=classical
=GENRE=Classical
```

Things to know:

- Matching is exact and case-sensitive, and is done against the tags as read from the file, never against the result of an earlier group.
- On multi-valued tags, a rule acts only on the value it matches.
- `#AudioData` and `#AudioChannels` are not supported.
- Any problem in the rules file is reported as `file:line: message`, and nothing is modified (exit 2).

### catalogue

```
tagutil catalogue /music                                    # columns ALBUMARTIST, ALBUM
tagutil catalogue /music --tags albumartist,album,genre,date --format json --output catalogue.json
tagutil catalogue /music --tags genre,albumartist,album     # sorted by genre first
```

One entry per unique ALBUM and ALBUMARTIST pair. `--tags` is the list of columns, in order, and the rows are sorted by those columns in the same order (case-insensitive). The default is `ALBUMARTIST,ALBUM`. Giving `--tags` replaces the default, so ALBUM and ALBUMARTIST appear only if you list them, and the first tag listed is the main sort key. For example `--tags album,albumartist` sorts by album first, and `--tags genre` gives one genre per album, sorted by genre. An album is still the ALBUM and ALBUMARTIST pair even when they are not shown, so each album is one row. Differing values across tracks are all listed (joined with ` | ` in CSV, an array in JSON). Files with no ALBUM or ALBUMARTIST are left out and logged as `missing-album-tags`.

Options: `--tags LIST` (columns and sort order, default `ALBUMARTIST,ALBUM`), `--format csv|json`, `--output FILE` (default standard output), `--tag-map FILE`, `--log FILE` or `--no-log`.

### find

Lists the files that have a tag (or a given value of it), and/or the files that have no value for a tag:

```
tagutil find /music --has genre=Rock                      # files with GENRE=Rock
tagutil find /music --has genre                           # files with any GENRE
tagutil find /music --missing composer                    # files with no COMPOSER
tagutil find /music --has genre=Rock --missing composer   # either condition
tagutil find /music --missing albumartist --format csv --output no-artist.csv
```

- `--has TAG=VALUE`: the value must match exactly and case-sensitively, as in rules. A multi-valued tag matches if any of its values does. Can be repeated.
- `--ignore-case`: compare the `VALUE` in `--has TAG=VALUE` without regard to case, so `--has album="fly away" --ignore-case` finds `Fly Away`. Whole values are still compared, not parts of them. Tag names never matter.
- `--has TAG` (no value): the file has at least one value for that tag. It is the opposite of `--missing TAG`, so the two lists together cover every readable file.
- `--missing TAG`: the file has no value for that tag. Can be repeated. Tag names are not case-sensitive (`composer` is `COMPOSER`) but `ALBUM ARTIST` and `ALBUMARTIST` are different tags.
- With both, a file is listed if it meets any condition, and once only.
- `--format txt|csv|json`: `txt` (the default) is one path per line, so it can be piped on. `csv` and `json` add a `matched` field saying which conditions each file met (`GENRE=Rock`, `has GENRE`, `no COMPOSER`).
- Other options: `--output FILE` (default standard output), `--tag-map FILE`, `--log FILE` or `--no-log`.
- Results are written as they are found, and no file is modified. A file whose tags cannot be read is logged as an error and is not listed. Finding nothing is not an error (exit 0).

### extract

```
tagutil extract /music --tags genre,date
tagutil extract /music --tags genre --format txt --txt-count
tagutil extract /music --tags genre --format txt --show-source
```

Lists each distinct value of the given tags with the number of files carrying it. Values are compared exactly, so `Rock` and `rock` are separate rows. Formats: `csv` (`TAG,VALUE,COUNT`), `json`, and `txt` (one `TAG=value` line each, handy as input for rules; `--txt-count` appends ` [n]`).

`--show-source` also lists the files each value was found in. In txt, each `TAG=value` line is followed by one line per file, indented by one space (so it is no longer usable as rules input). CSV gets an extra `SOURCE` column (one row per file) and JSON a `files` list. It keeps all paths in memory, so use it on a narrower tag or folder for a very large library.

Options: `--tags LIST` (required), `--format csv|json|txt`, `--txt-count`, `--output FILE`, `--tag-map FILE`, `--log FILE` or `--no-log`.

### add and delete

Change one tag on every file, or only on files where another tag matches. `ALBUM`, `ALBUMARTIST` and `ALBUM ARTIST` cannot be changed by these commands.

```
tagutil add /music --tag MOOD --value Calm --where GENRE=Ambient --dry-run
tagutil add /music --tag GROUPING --value Archive --set
tagutil add /music --tag ARTISTSORT --from-tag ARTIST --unless ARTISTSORT
tagutil delete /music --tag COMMENT
tagutil delete /music --tag GENRE --value Rock
tagutil delete /music --tag "REPLAYGAIN_*" --backup --backup-dir /backups
```

- `add` appends the value unless the tag already has it. `--set` makes it the tag's only value. No wildcards in `--tag`.
- `delete` without `--value` removes every value of the tag. With `--value` it removes only that value and keeps the rest. `--tag` may use `*`, `?` and `[]` wildcards, which never match the protected tags.
- `--from-tag SRC` (instead of `--value`) copies the values of SRC from the same file; a file with no SRC is left alone. SRC may be any tag, but the tag being added to may not be ALBUM or ALBUMARTIST.
- `--where TAG[=VALUE]` limits which files change (repeat it: all must hold). `--unless TAG[=VALUE]` skips files that have the tag or value (repeat it: any one skips a file), so `--unless TAG` means "only where TAG is missing". `--ignore-case` makes `--where` and `--unless` values, `delete --value` and `add --value` case-insensitive (so `add` skips a value that differs from an existing one only by case).
- Same write options and safety as `update`: `--dry-run`, `--backup`, `--backup-dir`, `--preserve-mtime`, `--log`, `--tag-map`; MP3 files that cannot be changed correctly are left alone and logged as errors.

### suggest-splits

Finds values that probably hold several names, such as `ARTIST=Elton John / Kiki Dee`, and proposes splitting them into separate values of the same tag (so a search for either artist finds the track). It cannot know whether `AC/DC` is one band or two, so it never changes a file itself: it writes a rules file, you review it, and `update` applies it.

```
tagutil suggest-splits /music --tag ARTIST --keep keep.txt --output splits.rules
# review splits.rules, then:
tagutil update /music --rules splits.rules --only flac --dry-run
tagutil update /music --rules splits.rules --only flac --backup --backup-dir /backups
```

Each proposal is an ordinary group in the rules format, one per distinct value:

```
# high: 212 FLAC files, 9 MP3 not changed; strong delimiter; 2 of 2 parts found elsewhere
@ARTIST=Elton John / Kiki Dee
=ARTIST=Elton John
+ARTIST=Kiki Dee

# low: 3 FLAC files, 0 MP3 not changed; weak delimiter; 0 of 2 parts found elsewhere
#@ARTIST=AC/DC
#=ARTIST=AC
#+ARTIST=DC
```

- **Confidence.** *Strong* delimiters are ` / ` (with spaces), `;`, ` feat. `, ` feat `, ` ft. `, ` featuring `, ` vs. ` and ` vs `. *Weak* ones are a bare `/`, ` & `, ` and `, ` with `, ` + ` and `,`. A part is *found elsewhere* if some file has exactly that part as a whole value of the same tag. **high** is a strong delimiter with every part found elsewhere; **medium** is a strong delimiter with a part not found, or a weak delimiter with every part found; **low** is a weak delimiter with a part not found. If a value has a strong delimiter only the strong ones split it, so `Simon & Garfunkel / Foo` keeps the duo together.
- **Review.** Proposals at or above `--min-confidence` (default `high`) are live; the rest are written fully commented out so you can see what was found. To accept one, remove the `#` from **every** line of its group (commenting out only part of a group is an error that stops `update` before anything is changed). Run unedited, the file changes only high-confidence values.
- **Remembering decisions.** `--keep FILE` is optional: a plain text file of values never to propose, one per line, matched exactly and case-sensitively (`#` starts a comment). Put `AC/DC`, `Simon & Garfunkel` and other known names there and they stop coming back on later runs. The tool never writes to it. `--keep` can be repeated.
- **FLAC only, for now.** MP3 files are read (they count as evidence, and each proposal shows how many MP3 files carry the value), but they are never proposed for change. Always apply the result with `update --only flac`: without `--only`, `update` would also split matching ID3v2.4 MP3 files.
- **Delimiters.** `--strong DELIM` and `--weak DELIM` (repeatable) replace the default list for that class. Spaces count, so quote them: `--strong ' x '`.
- **Skipped values.** Values with leading or trailing spaces, a line break, an empty part, or fewer than two distinct parts are not proposed and are logged as `skipped-value`.
- **Refused tags.** `ALBUM`, `ALBUMARTIST` and `ALBUM ARTIST` are refused (exit 2). Only the named tag is split: run it again for ARTISTSORT and the like.

Options: `--tag TAG` (required), `--keep FILE`, `--strong DELIM`, `--weak DELIM`, `--min-confidence high|medium|low`, `--output FILE` (default standard output), `--tag-map FILE`, `--log FILE` or `--no-log`.

### standardise

Moves the legacy `ALBUM ARTIST` tag (with a space) to `ALBUMARTIST`:

```
tagutil standardise /music --dry-run
tagutil standardise /music --backup --backup-dir /backups
```

- File has only `ALBUM ARTIST`: its values are written as `ALBUMARTIST` and `ALBUM ARTIST` is removed.
- File has both with the same values: `ALBUM ARTIST` is removed.
- File has both with different values: left untouched and logged as an `error` to resolve by hand (exit code 1).
- Files without `ALBUM ARTIST` are not touched.

It takes `--dry-run`, `--backup`, `--backup-dir`, `--backup-mode`, `--preserve-mtime`, `--log` and `--tag-map`, with the same meaning as for `update`. On MP3 the `TXXX:ALBUM ARTIST` frame is removed and `TPE2` written.

### clean

```
tagutil clean /music --patterns examples/clean-patterns.txt             # dry run
tagutil clean /music --patterns examples/clean-patterns.txt --delete    # delete for real
```

The patterns file has one file-name pattern per line (`*`, `?`, `[seq]`; `#` comments), matched against the name only and ignoring case. Without `--delete` it is a dry run that only logs matches.

Protected files are never deleted, whatever the patterns say: `*.flac` and `*.mp3` always, plus any patterns in a `--protect FILE`. The one exception is macOS `._*` AppleDouble files that carry an audio extension, which `._*` can remove. Symlinks, directories and the run log are never deleted. Deleted files are not backed up. See `examples/clean-patterns.txt` and `examples/clean-protect.txt`.

## Supported tags

Rules, the catalogue, `find` and `extract` all use FLAC/Vorbis tag names. For MP3, names are translated to ID3 frames through `tagutil/tagmap.csv` (the table in SPEC.md, Appendix A, taken from MinimServer's tag mappings). Frames with no entry appear as `TXXX` tags named after their description, upper-cased. Use `--tag-map FILE` to override or extend the mapping.

MP3 limits (a refused file is left untouched and logged as an error):

- ID3v2.2 files can be read but not written.
- RATING and LYRICS cannot be changed on MP3 (they work on FLAC).
- ID3v2.3 files stay v2.3, so a rule that would leave a tag with several values is refused for that file.
- In ID3v2.3, DATE can only be `YYYY` or `YYYY-MM-DD`.
- A total (e.g. TOTALTRACKS) cannot be set on a file that has no number.

## Run log and exit codes

Every run records events as JSON Lines. `update`, `standardise`, `add`, `delete` and `clean` always write a log. `catalogue`, `extract`, `find` and `suggest-splits` write one only if there is something to note, and accept `--no-log` to print such records to standard error instead. Record types include `change`, `backup`, `error`, `skipped-symlink`, `skipped-value`, `delete`, `missing-album-tags` and `summary`. Delete stray logs if you run from the repo root.

| Exit code | Meaning |
|---|---|
| 0 | Completed with no errors |
| 1 | Completed, but some files had errors (see the log) |
| 2 | Did not start: usage error, invalid rules or tag map, symlinked root, or backup directory inside a scanned directory |

## Licence

Copyright (C) 2026 Matt Melbourne. `tagutil` is free software, released under the [GNU General Public License, version 2 or (at your option) any later version](LICENSE) (GPL-2.0-or-later). It comes with no warranty. It depends on [mutagen](https://mutagen.readthedocs.io/), which is licensed GPL-2.0-or-later.

## Development

```
.venv/bin/python -m pytest -q                       # all tests
.venv/bin/python -m pytest tests/test_rules.py -q   # one file
.venv/bin/python -m pytest -q -k duplicate          # by name
```

Tests build minimal FLAC and MP3 files in code, so they need no audio fixtures or ffmpeg. See `CLAUDE.md` for the architecture and `SPEC.md` for requirements, the decision log and open questions.
