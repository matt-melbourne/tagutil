# Tag Utility — Specification

Status: DRAFT. Sections marked **TBD** still need decisions from the project owner.

## 1. Purpose

A batch editor for metadata tags in music files (primarily FLAC and MP3). It applies user-defined rules to change tags across many files at once, and generates a catalogue of all albums in a music library. It is not a GUI application.

## 2. Scope

### In scope
- Reading and writing tags in FLAC and MP3 files.
- Rule-driven batch modification of tags, with rules in MinimServer's tag update file format (see section 7).
- Generating a catalogue of all albums found in the library.

### Out of scope
- A graphical interface.
- Audio decoding, transcoding, or audio content editing.
- Formats other than FLAC and MP3 (may be added later; TBD).

## 3. Definitions

| Term | Meaning |
|------|---------|
| Tag | A metadata field in a music file: Vorbis comments in FLAC, ID3 frames in MP3 |
| Rule | A declarative instruction describing a tag change, applied to files that match it |
| Album | A unique combination of the ALBUM and ALBUMARTIST tag values |
| Catalogue | The generated listing of all albums in the library (see FR-10) |

## 4. Users and Interface

- Form: Python script, run from the command line. Batch operation, no GUI.
- Language: Python 3.9 or later (confirmed by owner).
- Tag library: `mutagen` (confirmed by owner), for both FLAC and MP3.
- Target platforms: TBD (Linux confirmed as the development environment).

## 5. Functional Requirements

| ID | Requirement | Acceptance criterion |
|----|-------------|----------------------|
| FR-1 | Recursively traverse one or more directories given on the command line, finding FLAC and MP3 files and applying rule changes to those that need them | Given a directory tree, all `.flac` and `.mp3` files are found; other files are ignored; only files whose tags differ after the rules are applied are modified |
| FR-12 | Never follow symbolic links | Symlinked directories are not entered, and symlinked files are not read or modified. Every skipped symlink is recorded in the log, with its path |
| FR-2 | Read tags from FLAC and MP3 files into a common internal representation | The same logical tag (e.g. Album Artist) is read identically from both formats |
| FR-3 | Write modified tags back to the file in the correct native format | After a write, re-reading the file returns the new values; audio data is unchanged |
| FR-4 | Load rules from a rules file | Invalid rules are reported with file and line and nothing is modified |
| FR-5 | Apply rules to the matching files | Only files matching a rule's conditions are changed |
| FR-13 | Tag update and catalogue generation are separate modes | A run either updates tags or generates a catalogue, never both; catalogue mode modifies no files and needs no rules file |
| FR-14 | `--preserve-mtime` option | Without it, a modified file's modification time is updated; with it, the original modification time is restored after the write |
| FR-6 | Dry-run option (`--dry-run`) that reports intended changes without writing | In dry-run, no file or backup is created or modified, and a log file lists every file that would change and how (tag, old value, new value) |
| FR-7 | Report a summary of changes made | Output lists files changed, tags changed (old and new values), and any errors |
| FR-11 | Backup option (`--backup`, with `--backup-mode full\|tags`), usable only without `--dry-run` | Before a file is modified, a backup is kept (a full copy, or a tags-only record); only files that will change are backed up. Combining `--backup` with `--dry-run` is rejected with an error |
| FR-8 | Continue past per-file errors | An unreadable or read-only file is reported and the rest of the batch completes |
| FR-9 | Support multi-valued tags | Multiple values for one tag (e.g. several artists or genres) are preserved or set correctly in FLAC and ID3v2.4; rules act only on matching values (section 7) |
| FR-15 | Never change a file's ID3 version | An ID3v2.3 file stays v2.3 after a write; if a rule would give a tag several values in a v2.3 file, that file is left unmodified and logged as an error |
| FR-16 | `extract` mode lists the distinct values of one or more tags, with the number of files carrying each | `tagutil extract DIR --tags genre,date` gives one row per tag and distinct value with a count; modifies no files |
| FR-17 | `clean` mode removes non-audio files (thumbnails, index files) whose names match a patterns file | Dry run by default: matching files are only logged. With `--delete` they are deleted. FLAC and MP3 files, symlinks, directories and the run log are never deleted |
| FR-18 | `standardise` mode moves the legacy `ALBUM ARTIST` tag to ALBUMARTIST | See "Standardise mode (FR-18)". Same safety as `update`: backup option, dry run, read-back verification, only changed files written |
| FR-19 | `find` mode lists files that have a given TAG=value or any value of TAG, and files that have no value for a tag | `tagutil find DIR --has TAG[=VALUE] --missing TAG`; exact, case-sensitive match; modifies no files |
| FR-20 | `add` and `delete` modes put a tag value on, or take a tag (or one value of it) off, every file, or only the files matching `--where` | See "Add and delete modes (FR-20)". Same safety as `update`: backup option, dry run, MP3 refusals, read-back verification, only changed files rewritten. ALBUM, ALBUMARTIST and `ALBUM ARTIST` can never be changed |
| FR-21 | `add` and `delete` gain `--unless TAG[=VALUE]` (skip files that have the tag or value) and `add` gains `--from-tag SRC` (copy values from another tag in the same file) | See "Unless and from-tag (FR-21)". Same safety as FR-20; ALBUM, ALBUMARTIST and `ALBUM ARTIST` still cannot be a target |
| FR-22 | `suggest-splits` mode scans a library for values of one tag that look like several names joined by a delimiter (e.g. `ARTIST=Elton John / Kiki Dee`) and writes a rules file that splits them, to be reviewed and then passed to `update`; `--keep FILE` (optional) lists values never to propose. First pass: FLAC files only; MP3 files are never modified | See "Suggest-splits mode (FR-22, proposed)". `suggest-splits` modifies no files; the rules file is applied by `update --only flac` (new filter), so dry run, backup and the log all apply |
| FR-10 | Generate a catalogue of all albums, with a configurable output and a user-specified tag list | Each album (ALBUM and ALBUMARTIST pair) appears once with the tags in the list; tags that do not exist for an album are ignored for that album |

## 6. Album Catalogue

The catalogue output is configurable.

- Album identity: one entry per unique ALBUM and ALBUMARTIST pair. This holds even when `--tags` does not list them: they still decide which tracks form an album, so each album is one row, and a file without them is still left out.
- Tag list (`--tags`): the user gives the tags to output as a list of tag names, which are the columns in that order and also the sort keys (see Sorting). Tag names are used exactly as they appear in the files, as for rules. The list replaces the default, so ALBUM and ALBUMARTIST are shown only if listed. An empty list is a usage error (exit 2).
  - A tag in the list that does not exist for an album is ignored for that album: it is left out of that album's entry and does not cause an error.
  - If no tag list is given, the default is `ALBUMARTIST,ALBUM`.
- Configuration: command-line options (a config file is not part of the first version).
- Output format: selectable by the user. First version supports CSV and JSON. Other formats (Markdown, HTML) are possible later.
- Tags with different values across the tracks of one album: all distinct values are listed (none are dropped). Multi-valued tags are handled the same way. In CSV, several values in one cell are joined with ` | `. In JSON, they are an array. A tag an album does not have is an empty CSV cell and an absent JSON key. If ALBUM or ALBUMARTIST itself has several values on a file, the tuple of values is the album's identity, shown joined with ` | `.
- Sorting: by the listed tags in the order given, so the default is ALBUMARTIST then ALBUM. The CSV columns and JSON keys follow the same order. A multi-valued tag sorts on its values joined with ` | `; an album without the tag sorts first. Ties are broken by ALBUMARTIST then ALBUM, so the order is always the same. Order is not important because the catalogue is searched rather than read, so the sort is kept in one place in the code (`Catalogue._sort_key`). The comparison is case-insensitive, so "abba" and "ABBA" sort together. Albums with a missing ALBUMARTIST are left out of the catalogue, so their sort position does not arise.
- Album artist tag name: the catalogue reads ALBUMARTIST, and falls back to `ALBUM ARTIST` (with a space) when ALBUMARTIST is absent or empty. If a file has both, ALBUMARTIST wins. The names are hard-coded (`ALBUM_ARTIST_NAMES` in `catalogue.py`). The entry always reports the value under ALBUMARTIST.
- Grouping: none; the catalogue is a flat list.
- Files with no ALBUM or ALBUMARTIST: left out of the catalogue and reported in the log as a `missing-album-tags` record.
- Compilations and multi-disc sets need no special handling. All discs of a multi-disc set share one ALBUM and ALBUMARTIST pair and so merge into one entry. A compilation with a common ALBUMARTIST (e.g. "Various Artists") is one entry however the track artists differ. If the tracks of an album disagree on ALBUMARTIST they appear as separate entries, which helps reveal tagging mistakes.
- The catalogue is a separate mode from tag modification (see section 8). It reads the tags currently in the files and never modifies them, so it has no dependency on rules.

### Extract mode (FR-16)
- Output: for each requested tag, each distinct value and the number of files that carry it. A count is always given, so a count of 1 marks a unique value. A value repeated within one file counts once for that file.
- Values are compared exactly, so "Rock" and "rock" are separate rows (a quick way to find tagging inconsistencies). Sorted by tag in the order given, then value case-insensitively.
- Text (`--format txt`): one `TAG=value` line per distinct value, so the output can be turned into rules input. `--txt-count` (txt only; a usage error otherwise) appends ` [count]` to each line. Values containing a newline cannot be represented on one line.
- CSV columns `TAG,VALUE,COUNT`. JSON `{"GENRE": [{"value": "Rock", "count": 2}]}`. Tag names are case-insensitive on the command line, as for the catalogue. A tag found in no file simply has no rows.
- `--show-source` adds the file(s) in which each value was found (sorted by path). Text: after each `TAG=value` line (with ` [count]` if `--txt-count`), one line per file, indented by one space; this is no longer usable as rules input. CSV gets a fourth column `SOURCE` with one row per file (COUNT repeats); JSON gets a `"files"` list per value. Unlike plain extract it keeps every path in memory, so on a very large library it uses memory in proportion to the number of tagged files.
- Files without the tag are not counted. Unreadable files, symlinks and the run log behave as for the catalogue (record `mode: extract`).

### Standardise mode (FR-18)
- `tagutil standardise <dirs> [--dry-run] [--backup --backup-dir DIR] [--backup-mode] [--preserve-mtime] [--log] [--tag-map]`. A fixed transformation (`tagutil/standardise.py`) run through the same pipeline as `update`, so it has the same backup, dry-run, logging, read-back verification and exit codes.
- Only `ALBUM ARTIST`: its values become ALBUMARTIST and `ALBUM ARTIST` is removed. Both present with the same set of values: `ALBUM ARTIST` is removed. Both present with different values: the file is left untouched and logged as an `error`. No `ALBUM ARTIST`: not touched. Running it again changes nothing.
- On MP3 the change is the `TXXX:ALBUM ARTIST` frame removed and TPE2 written; the ID3 version is not changed. Rules and the catalogue are unaffected (rules match names exactly; the catalogue falls back from ALBUMARTIST to `ALBUM ARTIST`).

### Find mode (FR-19)
- `tagutil find <dirs> [--has TAG[=VALUE]]... [--missing TAG]... [--ignore-case] [--format txt|csv|json] [--output FILE] [--tag-map FILE] [--log FILE | --no-log]`. At least one `--has` or `--missing` is required (usage error, exit 2). Both options can be repeated. Implemented in `tagutil/find.py`.
- `--has TAG=VALUE`: the file has that exact value for TAG (case-sensitive, as for rules; a multi-valued tag matches if any value does). The value may not be empty (`--has TAG=` is an error). `--ignore-case` makes the VALUE comparison case-insensitive (Unicode case folding, whole value only; tag names are always case-insensitive; `--missing` and `--has TAG` are unaffected); it is recorded in the log header. `--has TAG` with no `=` matches any file that has at least one value for TAG, and is the exact opposite of `--missing TAG`. `--missing TAG`: the file has no value for TAG. Tag names are upper-cased; there is no alias between `ALBUM ARTIST` and ALBUMARTIST (exact names, as for rules).
- With several conditions a file is listed if it meets any of them, once only. `csv` and `json` give a `matched` field listing the conditions it met (`TAG=value`, `has TAG`, `no TAG`); `txt` (default) is one path per line.
- Results are written as they are found, so the result list is never held in memory. A file whose tags cannot be read is logged as an `error` and not listed (it is not reported as missing the tag). No match is not an error. Modifies no files; uses the same scanner as the other modes. Log, `--no-log`, start line and 1000-file progress as for `extract`.

### Add and delete modes (FR-20)
Unconditional edits of one tag across a library, for tags other than the album identity (per-album editing belongs in a tag editor). Not rules-driven: `update` stays MinimServer-format, where every rule needs an `@` match.
- `tagutil add <dirs> --tag TAG --value VALUE [--set] [--where TAG[=VALUE]]... [--ignore-case]` and `tagutil delete <dirs> --tag TAG [--value VALUE] [--where TAG[=VALUE]]... [--ignore-case]`, plus the `update` write options (`--dry-run`, `--backup`, `--backup-dir`, `--backup-mode`, `--preserve-mtime`, `--log`, `--tag-map`). They run through the same `Updater` as `update` and `standardise`.
- **add:** appends VALUE unless the tag already has exactly that value (so a re-run changes nothing). `--set` makes VALUE the tag's only value instead, replacing the others. No wildcards in `--tag`. An empty value is rejected.
- **delete:** without `--value`, removes the tag: every value of it, as `-TAG` does in rules. With `--value`, removes only that value and keeps the others; a tag left with no values is removed. `--tag` may use `*`, `?` and `[]` wildcards (matched on the upper-cased logical name, so on MP3 they also reach TXXX tags); a wildcard never matches a protected tag.
- **`--where TAG[=VALUE]`:** limits the files changed. Matching is as in `find --has` (exact, case-sensitive; a multi-valued tag matches if any value does; just TAG means any value). Unlike `find`, repeated `--where` conditions must all hold. `--ignore-case` applies to `--where` values, `delete --value` and `add --value` (with it, a value that differs only in case from an existing one counts as already present, so nothing is added; `--set` still replaces it). Without `--where`, every file is changed.
- **Protected tags:** `ALBUM`, `ALBUMARTIST` and `ALBUM ARTIST` cannot be added, set or deleted. Naming one in `--tag` is a usage error (exit 2, nothing touched). They may still be used in `--where`.
- MP3 refusals are those of `update` (`engine.mp3_problem`): for example a second value on ID3v2.3, and RATING and LYRICS. The file is left untouched and logged as an `error`.

### Unless and from-tag (FR-21)
Extends `add` and `delete` (FR-20); everything in FR-20 not mentioned here is unchanged.

**`--unless TAG[=VALUE]`** (on `add` and `delete`)
- Excludes files from the change. A file is changed only if every `--where` condition holds **and** no `--unless` condition holds. Matching is as for `--where`: exact and case-sensitive, a multi-valued tag matches if any value does, a bare TAG means any value for it, and `--ignore-case` applies to the value.
- Repeatable. A file is skipped if it meets **any** of the `--unless` conditions ("unless A or B").
- `--unless TAG` is how to say "only where TAG is missing", for example `tagutil add DIR --tag COMPILATION --value 1 --unless COMPILATION`. This is the same test as `find --missing TAG`.
- Like `--where`, it may name ALBUM, ALBUMARTIST or `ALBUM ARTIST`, because it only reads them.
- Conditions are evaluated against the tags as read, as everywhere else.

**`--from-tag SRC`** (on `add` only)
- Replaces `--value`: exactly one of the two is required. For each file in scope, the values of SRC in that file are copied to `--tag`, verbatim and in order. Without `--set` each is appended unless already present (the `--ignore-case` rule of FR-20 applies); with `--set` the target ends up with exactly SRC's values.
- A file whose SRC is missing or empty is left unchanged: nothing is added and it is not an error, so `--from-tag` can run over a whole library.
- SRC may be a protected tag (ALBUM, ALBUMARTIST, `ALBUM ARTIST`), since it is only read. The **target** `--tag` may not be: that rule from FR-20 is unchanged. SRC equal to `--tag` is a usage error (exit 2). No wildcards in SRC.
- To avoid overwriting existing data, combine with `--unless`: `tagutil add DIR --tag ARTISTSORT --from-tag ARTIST --unless ARTISTSORT`.
- If the result would leave the target with several values on an ID3v2.3 file (for example appending SRC to a target that already has a value), the file is refused by `engine.mp3_problem` as for any multi-value result (left untouched, logged as an `error`); `--set` avoids this when SRC has one value. A v2.3 file never reads back with several values in one tag (they are stored joined by `/`), so a copy from such a file is one value.
- The run log header records `from_tag` and `unless`; `change` records are as for FR-20. Re-running changes nothing.

### Suggest-splits mode (FR-22)
Finds values that probably hold several names (a duet credited as `Elton John / Kiki Dee`) and proposes splitting them into separate values of the same tag, which FLAC and ID3v2.4 store natively (FR-9). It cannot know whether `AC/DC` is one band or two, so it only proposes. A person reviews the output, and the writing is done by `update` (FR-4, FR-5), so this mode adds no write path.

```
tagutil suggest-splits DIR... --tag ARTIST [--keep FILE] [--strong DELIM]... [--weak DELIM]... [--min-confidence high|medium|low] [--output FILE] [--log FILE | --no-log] [--tag-map FILE]
tagutil update DIR... --rules splits.rules --only flac --dry-run
```

**Scan**
- Reads tags only, one file at a time, like `extract`. Memory holds the distinct values of TAG and their file counts (FLAC and MP3 counted separately), not the files. Modifies no files and never writes to the keep file.
- **FLAC only in the first pass.** MP3 files are read, so they count as evidence (see "attested") and are counted per value, but they are never proposed for change. A value is proposed only if at least one FLAC file carries it. Values found only on MP3 files are not proposed and are counted in the output header. This avoids ID3v2.3 multi-value refusals (FR-15) and any ID3 handling in this first version. Extending to MP3 (ID3v2.4 only) is later work.
- `--tag` is one tag name (upper-cased, no wildcards). It works on any tag, so `--tag ARTISTSORT` or `--tag COMPOSER` is a separate run. ALBUM, ALBUMARTIST and `ALBUM ARTIST` are refused as a usage error (exit 2), as in FR-20; whether that should be relaxed is an open question.
- Each distinct value is judged once, whatever the number of files that carry it.

**Candidates and delimiters**
- A value is a candidate if it contains a delimiter. Delimiters are in two classes. **Strong** (default): ` / ` (spaced), `;`, ` feat. `, ` feat `, ` ft. `, ` featuring `, ` vs. `, ` vs `. **Weak** (default): bare `/`, ` & `, ` and `, ` with `, ` + `, `,`. Spaced delimiters match only with the spaces, so `AC/DC` is not a strong candidate. Delimiters made of letters match case-insensitively (`Feat.`, `FEAT.`); the others match exactly. `--strong DELIM` and `--weak DELIM` are repeatable; giving any replaces that class's defaults, and spaces in a DELIM are significant (quote it in the shell). The lists in use are written to the output header and the log. An empty or all-spaces delimiter, or one given as both strong and weak, is a usage error.
- If a value holds a strong delimiter it is split on the strong delimiters only, so `Simon & Garfunkel / Foo` gives `Simon & Garfunkel` and `Foo`. Otherwise it is split on the weak ones. Parts are trimmed. A value with an empty part, or with fewer than two distinct parts, is not proposed and is logged as a `skipped-value` record.
- A part is **attested** if some file in the scan has exactly that part (case-sensitive, whole value) as a value of the same tag.

**Confidence**
- **high:** strong delimiter, and every part is attested. **medium:** a strong delimiter with some part not attested, or a weak delimiter with every part attested. **low:** a weak delimiter with some part not attested.
- A value listed in `--keep` is never proposed, whatever its confidence.

**Output: a rules file**
- Written to `--output` (default standard output). Each proposal is one ordinary group, in the format of section 7, one group per distinct value, so no `@` line repeats:
  ```
  # high: 212 FLAC files, 9 MP3 files not changed; both parts attested
  @ARTIST=Elton John / Kiki Dee
  =ARTIST=Elton John
  +ARTIST=Kiki Dee
  ```
  The first part replaces the matching value in place (`=`) and the rest are appended (`+`), so the order of the parts is kept and other values on the file are untouched. For three or more parts there is one more `+` line each.
- Proposals at or above `--min-confidence` (default `high`) are written live. Those below it are written **fully commented out**, every line of the group prefixed with `#`, so the reviewer sees what was found and why. To accept one, remove the `#` from all of its lines. Commenting out part of a group is a parse error and `update` stops before changing anything (section 7).
- The file starts with comment lines giving the command, tag, delimiters, keep file and the counts by confidence. Groups are sorted by confidence (high first), then by value, so the output is the same for the same library.
- Run unedited, the file changes only high-confidence values. `update` then applies it with its usual safety: `--dry-run`, `--backup`, read-back verification and a run log. It is idempotent: after the split, the value no longer exists, so a second run of the same rules changes nothing.
- A value with leading or trailing whitespace is not proposed, because the space would be invisible in a reviewed file and easily lost by an editor; it is logged as a `skipped-value` record. (The rules parser in fact keeps such spaces in values, so `update` could match one; this rule is a choice, not a parser limit.)

**The keep file (`--keep FILE`)**
- This is how a decision not to split persists between runs. It is a plain UTF-8 text file kept by the user, one value per line, compared exactly and case-sensitively against the whole value (as `@` is). Blank lines are ignored. A line starting with `#` is a comment, so a value that itself starts with `#` cannot be listed.
- `--keep` is optional. It is also how known names are protected: add `AC/DC`, `Simon & Garfunkel` and the like, and they are never proposed.
- Listed values are skipped silently; the number skipped is reported in the summary. A keep entry that matches nothing is not an error. The tool never adds to or rewrites the file: to reject a proposal, add its value to the file.
- A keep file that cannot be read is a usage error (exit 2). `--keep` may be repeated to use several files. The paths are recorded in the log header.
- Without `--keep`, nothing is remembered between runs. Splits already applied need no record, because the split value is gone from the library.

**Limits, stated rather than hidden**
- Only TAG itself is changed. ARTISTSORT, ARTISTS and similar tags are not touched; run `suggest-splits` on each separately.
- **MP3 files are never modified.** `update` gains `--only flac|mp3` (a file-type filter, usable with any rules file, default both) so the generated rules can be applied to FLAC files alone; without it `update` would also split matching ID3v2.4 MP3 files. The output header says to use `--only flac`. MP3 counts per value are shown in each group's comment (for example `212 FLAC files, 9 MP3 files not changed`).
- Exit codes: 0 success (including no candidates found); 1 finished with per-file read errors; 2 did not start (usage error, unreadable keep file, protected tag, symlinked root, unwritable output).
- The run log follows `extract` and `find`: written only if there is something to note, `--no-log` sends records to standard error.

### Clean mode (FR-17)
- Patterns file (required, `--patterns`): one pattern per line, UTF-8. Blank lines and lines starting with `#` are ignored and surrounding whitespace is stripped. Wildcards `*`, `?` and `[seq]` are allowed. An empty file, an unreadable file or a pattern containing `/` stops the run before anything is touched (exit 2, errors reported as `file:line:`).
- Patterns match the file name only, not the path, and ignore case (so `thumbs.db` matches `Thumbs.db`).
- Uses the same scanner as the other modes (`scan.iter_files`), so directories are traversed the same way, symlinks are never followed, and overlapping directories are scanned once.
- Dry run is the default. `--delete` is required to delete. Both write the same log: a `delete` record (path, bytes) for each match (in dry run, one that would be deleted), a `summary` record, and the header's `dry_run` flag says which kind of run it was. The console summary gives counts and the total size, and in a dry run reminds you to add `--delete`.
- Only regular files are deleted. Directories (including emptied ones) are left alone, and so are symlinks, even one whose name matches (it is logged as `skipped-symlink`).
- Protected files are never deleted, whatever the patterns say (a `*` pattern is safe). A matching one is logged as `protected` and left alone. `*.flac` and `*.mp3` are always protected. `--protect FILE` adds the patterns in FILE to them (same format and matching as `--patterns`), so the built-in protection cannot be removed by mistake. The full protected list is recorded in the log header. An empty or unreadable protect file stops the run (exit 2). Examples: `examples/clean-patterns.txt` and `examples/clean-protect.txt`.
- Protection always wins over the delete patterns: there is no way for a more specific delete pattern to override a protect line (decided with the owner, to keep the rules simple). The one exception is for the built-in `*.flac` and `*.mp3` only: a name starting with `._`, the macOS AppleDouble files such as `._01.mp3`, which carry an audio extension but are not audio. `._*` therefore removes them. Patterns added with `--protect` have no exception, so `--protect` with `*.mp3`-like lines keeps `._` files that match them.
- The run log file itself is never deleted, even if it lies inside a scanned directory and matches a pattern.
- A file that cannot be deleted is an `error` record and the run continues (exit 1).
- No backup: deleted files are gone.

## 7. Rules (MinimServer "Tag update" format)

The rules file follows MinimServer's tag update file format (https://minimserver.com/ug-other.html#Tag%20update). The feature is named `tagUpdate` in MinimServer, not `tagValues`. In MinimServer it changes tags only in the server's internal view; this tool applies the same rules to the files on disk. The file is UTF-8.

### Line format
`<instruction><tag-name>=<tag-value>`. Any line that starts with none of the instruction characters below, including a blank line, ends the current group and is otherwise ignored.

| Instruction | Meaning |
|-------------|---------|
| `@` | Match. Starts an update group. Consecutive `@` lines must use the same tag name and act as alternatives (any one matching value triggers the group). The same `@` line may not be repeated elsewhere in the file. |
| `&` | Filter (optional). Follows an `@` line. A file must match all `&` lines in a section for that section's updates to apply. |
| `=` | Replace. `=<tag>=<new value>`. Must be the first update in a group or section. The tag name must be the same as in the `@` line(s). |
| `-` | Remove. `-<tag>=<value>` (group must have a single `@` line, and the value must equal it) or `-<tag>` (any number of `@` lines). Must be the first update in a group or section. |
| `+` | Add a new tag: `+<tag>=<value>`. May be first in a group or section, or follow `=`, `-`, `~` or another `+`. |
| `~` | Set (tagutil extension, not in MinimServer): `~<tag>=<value>`. The tag ends up with exactly that one value, whatever it held before (all other values removed). Any tag, not only the `@` tag; may appear anywhere among the updates, and may be followed by `+`. The same tag may not be set twice in one group or section. An empty value is rejected. |

### Parsing details (implemented in `tagutil/rules.py`)
- Tag names in rules are normalised to upper case. Values are exact: no trimming, and everything after the first `=` is the value, so a value may itself contain `=`.
- Empty values are rejected for `@`, `&`, `=`, `+` and `-TAG=value`.
- A rules file may start with a UTF-8 byte order mark, and may use CRLF line endings.
- An `@` line that follows update lines starts a new group, even without a blank line between them.
- A `&` line after updates is an error in a simple group, because only a group whose first line after the `@` lines is `&` is a filter group.
- Any tag name that starts with `#` is rejected as an unsupported special tag.
- Comments: there is no comment syntax (MinimServer has none). A line that starts with none of the instruction characters is ignored, so a line starting with `#` acts as a comment. This is a supported convention, not an accident: `suggest-splits` (FR-22) writes its doubtful proposals as `#`-commented groups and its explanations as `#` lines, so it must keep working. Such a line also ends the current group, which has two consequences: a group is commented out by commenting out every one of its lines (or lines at the end of it), and commenting out a line in the middle of a group, or only its `@` line, leaves the update lines after it without a group, which is an error (`'<kind>' line without a preceding '@' line`, or a group with no updates) and stops the run before anything is modified (exit 2). A comment cannot follow a rule on the same line, because everything after the first `=` is the value. This is how the parser behaves today, not a separate feature, so adding real comment syntax later would need a decision here.
- Every problem is reported as `file:line: message`, at most one per group, and any problem stops the run before anything is modified (exit code 2).

### Semantics
- Matching is exact and case-sensitive.
- A simple group is one or more `@` lines followed by updates, applied to every file matching any `@` line.
- A filter group has `@` lines followed by filter sections (`&` lines plus updates). Sections are checked in file order, and the first section whose filters all match is applied; the rest are skipped. The MinimServer page implies this but does not say so explicitly. TBD: confirm against MinimServer's behaviour.
- `=` and `-` can only change or remove the tag named in the `@` line. Changing another tag in the same files needs a separate group.
- The special tags `#AudioData` and `#AudioChannels` are not supported. A rules file that uses them is rejected at load time with an error giving the file and line number, and nothing is modified (FR-4).

### Order of evaluation (implemented in `tagutil/engine.py`)
- Every `@` match and `&` filter is checked against the tags as they were read from the file, never against the result of an earlier group. A group therefore cannot match a value that another group produced. With `@A=1 =A=2` followed by `@A=2 =A=3`, a file with A=1 ends with A=2.
- The updates of all matching groups are then applied, in file order, to a working copy.
- Re-running the same rules over the result changes nothing.
- A tag's change is logged as one `change` record with its full list of old and new values.

### Multi-valued tags
The MinimServer page does not define behaviour when a file has several values for the same tag. This tool's rule: each rule acts only on the value it matches. It never edits "the first value", and it does not treat multiple values as an error.
- `@` and `&`: match if any one value of the tag equals the rule's value.
- `=` (replace): the matching value is replaced in place, keeping its position. Other values are untouched. If the new value already exists on that tag, the duplicate is dropped.
- `-<tag>=<value>`: removes only that value. If it was the last value, the tag is removed.
- `-<tag>`: removes all values of that tag.
- `+` (add): appends the value. If the exact value is already present, nothing is done, which keeps re-runs idempotent.
- Alternative `@` lines: every value matching any of them is processed, then the result is de-duplicated.

### ID3 versions
- The ID3 version of a file is never changed. In particular, ID3v2.3 files are not upgraded to ID3v2.4.
- FLAC and ID3v2.4 store multiple values natively. ID3v2.3 has no standard way to do so.
- If applying the rules to an ID3v2.3 file would leave a tag with more than one value, that file is not modified. An `error` record is written to the log and the run continues (FR-8). ID3v2.3 files where every tag keeps a single value are edited normally, staying v2.3.

### Examples (from MinimServer's documentation)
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

### Differences from MinimServer to decide
- Extension: the `~` (set) update line, added so one rule can replace every value of a tag with a single value, which `+` (adds a second value) and `-`/`=` (limited to the `@` tag) cannot do. Rules files that use it will not load in MinimServer; files that do not are unaffected. Every other line still follows MinimServer.
- Tag names: rule tag names are the MinimServer tag names, which equal the FLAC (Vorbis comment) names. For MP3 they are translated to ID3 frames using the table in Appendix A (source: https://minimserver.com/ug-library.html#Tag%20mappings). Frames with no table entry (TXXX) map to a tag named after the frame description, upper-cased.
- MinimServer's `writeTagChanges` (a report of changes) corresponds to FR-7. `writeAllTags` (list of every tag value, used to get exact match values) could be a useful extra command. TBD.

## 8. Inputs and Outputs

- The tool has two independent modes. Exactly one is chosen per run, and neither depends on the other:
  - **Tag update mode**: applies the rules file to the files. Options: `--rules`, `--only flac|mp3` (process only files of that type; default both; recorded in the log header as `only`), `--dry-run`, `--backup`, `--backup-dir`, `--preserve-mtime`, `--log`.
  - **Catalogue mode**: generates the album catalogue and modifies no files. Options: tag list, output format, output path (names TBD).
  - **Extract mode**: lists the distinct values of the tags given in `--tags` (one tag or a comma-separated list) with a count of files per value. Options: `--tags`, `--format csv|json|txt`, `--txt-count`, `--show-source`, `--output`. Modifies no files.
  - **Standardise mode**: `tagutil standardise <dirs>` moves `ALBUM ARTIST` to ALBUMARTIST (FR-18).
  - **Find mode**: `tagutil find <dirs> --has TAG[=VALUE] --missing TAG` lists files with a tag or value, or without a tag (FR-19). Modifies no files.
  - **Add and delete modes**: `tagutil add <dirs> --tag TAG --value VALUE` and `tagutil delete <dirs> --tag TAG [--value VALUE]` change one tag on every file, or those matching `--where` (FR-20).
  - **Clean mode**: `tagutil clean <dirs> --patterns FILE [--protect FILE] [--delete]` removes unwanted files such as `Thumbs.db`. Without `--delete` it is a dry run. Modifies no audio file.
  The mode is selected by subcommand: `tagutil update <dirs> --rules FILE ...` and `tagutil catalogue <dirs> --tags ... --format csv|json --output FILE`. `tagutil extract <dirs> --tags ... --format csv|json --output FILE`. Each subcommand accepts only its own options, so for example `--backup` with `catalogue` is a usage error.
- Inputs: one or more library directories (traversed recursively, symlinks not followed). A directory that lies inside another given directory, or is given twice, is dropped with a note on the console and in the log header (`overlapping_skipped`), so no file is processed twice. Overlap is judged on resolved paths, by whole path components (`/m/jazz2` is not inside `/m/jazz`), plus mode-specific options above.
- Outputs: tag update mode produces modified files (unless dry-run), a log and a console summary. Catalogue mode produces the catalogue file.
- Exit codes: `0` the run completed with no errors. `1` the run completed but some files had errors (unreadable files, ID3v2.3 multi-value refusals, backup failures), all recorded in the log. `2` the run did not start (usage error, invalid rules or tag-map file, backup directory inside a scanned directory).
- Example invocations: TBD

## 9. Data Safety

Because the tool rewrites user files in bulk, safety needs deciding:

### Backups (`--backup`, FR-11)
- Not available with `--dry-run`.
- Requires `--backup-dir <path>`. The backup directory must not be inside any scanned directory, otherwise backups would be picked up as music files on a later run. The tool refuses to start if it is.
- Only files whose tags will actually be changed are backed up. Files the rules do not change are never copied.
- Backup type is chosen with `--backup-mode full|tags` (default `full`):
  - `full`: a complete copy of the original file. Restoring is a plain file copy, and it is the safest option if a write is interrupted.
  - `tags`: a record of the file's original tags only, stored as a JSON file with the same relative path plus a `.tags.json` suffix. It is much smaller, which matters for a library of more than 1 TB. It is enough to undo a rule change because the audio data is never modified. Restoring needs the tool, so a tag-based restore function (`--restore`) is planned for a later version. Embedded artwork is not included in the record, because the tool never touches artwork.
- Estimating space: run the same command with `--dry-run` first. Its summary (console and a final `summary` log record) gives the total size of the files that would change, which is the space `full` backups need (tags-only backups are far smaller). Compare it with the free space in the backup location.
- Disk space: with `full` backups, the backup location needs room for every changed file. Before each copy the tool checks that the backup location has enough free space for that file. If not, the file is not modified, the failure is logged as an error, and the run continues. TBD: whether to also estimate the total needed before starting.
- Layout: each run creates a subfolder named by timestamp under the backup directory. Inside it the file's original absolute path is mirrored (so two scanned directories can never collide), with the original filename. Runs never overwrite earlier backups.
- Timing: a file is copied immediately before it is modified, and only if it is actually going to change. Unchanged files are not copied.
- Failure: if the backup copy fails, the file is not modified, the failure is logged as an error, and the run continues.
- Retention: the tool never deletes backups.
- Restore: the first version has no restore function. `full` backups are restored by hand, by copying the files back, and the owner considers this sufficient for now. A tag-based restore function for `tags` backups may be added later. Until it exists, `tags` backups cannot be restored by the tool.

### Change log (every run, FR-7)
- Location: `--log <path>`. Default: `tagutil-YYYYMMDD-HHMMSS.log` in the current directory. The default never falls inside the music library.
- Format: JSON Lines, one record per event. The first record is a header stating the run mode (dry-run or real), the rules file and the scanned directories.
- Record types: `backup` (file path, backup path), `change` (file path, tag, old values, new values, both as lists), `skipped-symlink` (path), `error` (path, message). Dry-run and real runs use the same format. In dry-run, `change` records describe what would change.
- Console output: a short summary only (counts of files changed, skipped and failed).
- `catalogue`, `extract` and `find` (which modify nothing): the log file is created only if there is something to record (an `error`, `skipped-symlink` or `missing-album-tags` record). A clean run leaves no file, and the console summary says `Log: none (nothing to note)`. `--no-log` (not combinable with `--log`) writes no file at all and instead prints each such record to standard error as `type: path: message`. The directory for `--log` is checked at the start, so an unwritable location still stops the run with exit 2. A directory dropped as overlapping (`overlapping_skipped` in the header) counts as something to record, so it causes a log file, unless `--no-log` is given (the console note still appears). `update`, `standardise` and `clean` always write their log and have no `--no-log`, because the log is their change record and dry-run report.

- File modification times: by default a modified file gets a new modification time, so other applications notice the retag. The `--preserve-mtime` option keeps the original modification time instead. Files that are not modified are never touched.
- Preserve tags the rules do not touch, including unknown tags: required.
- Embedded artwork is never read, changed or removed by the tool, in any mode. Rules cannot target artwork (picture frames, FLAC picture blocks), and the catalogue does not include it.
- Re-runs should be idempotent (applying the same rules twice changes nothing the second time): required.

## 10. Error Handling and Edge Cases

TBD. Cases to cover:
- Corrupt or unreadable files
- Read-only files
- Files with no tags
- ID3 version differences (see section 7) and text encodings
- Non-ASCII tag values
- Very large libraries

## 11. Non-Functional Requirements

- Library size: more than 1 TB, so the tool must scale to a very large number of files.
  - Files are processed one at a time as the directory tree is traversed. The tool never holds the whole file list or all tags in memory.
  - Only tag data is read, never the audio data. Unchanged files are not rewritten.
  - Catalogue mode keeps in memory only the per-album aggregate (the ALBUM and ALBUMARTIST pairs and the listed tags), not per-track data.
  - A progress indicator is shown on the console (standard error): `N files processed` every 1000 files.
  - TBD: a target throughput (e.g. files per second), to be measured against a real sample.
- Compatibility: TBD
- Logging verbosity levels: TBD

## 12. Testing and Acceptance

- Test framework: pytest (in use; the tests build their own minimal FLAC and MP3 files, so no fixtures on disk or ffmpeg are needed).
- Tests should use small sample FLAC and MP3 fixtures, not the real library. The owner will provide a small sample of real files, which serves as the first fixtures, together with a sample tag update file.
- Done when: TBD

## 13. Milestones

1. Scan a directory and print tags for FLAC and MP3 files (read-only).
2. Generate a basic album catalogue.
3. Apply a single simple rule with dry-run, then with writes.
4. Rules file format with multiple rules.
5. MinimServer-derived rule behaviours.

## 14. Open Questions

Needs your input:
- [ ] Can you provide your current tag update file, to use as test cases?
- [ ] Any other formats wanted later (e.g. M4A, Ogg, WavPack)?

Mapping details (Appendix A):
- [ ] What is the exact tag naming for COMM frames with descriptions, so they can be supported later? (Sample files would show it.)

Smaller details:
- [x] Names of the catalogue options and the log record type for files missing ALBUM or ALBUMARTIST. Closed as built: `--tags`, `--format csv|json`, `--output`, `--log`/`--no-log`, `--tag-map`; the record type is `missing-album-tags`.
- [x] How multiple values are written in the CSV and JSON catalogue outputs. Closed as built: CSV joins them with ` | ` in one cell; JSON writes a list. Values are sorted case-insensitively.
- [x] Are skipped files with no read permission reported as errors (exit code 1)? Closed as built: yes. A file that cannot be read is an `error` record, and so is a directory that cannot be listed; the run continues and exits 1.
- [ ] Definition of done. (The test framework is settled: pytest.)

FR-22 decisions (all settled; built 2026-12-20):
- [x] Rules file as the output of `suggest-splits`, and the `#` comment convention becoming a documented feature (section 7). Decided 2026-12-20: yes to both. Section 7 still needs to say so when this is implemented.
- [x] The default delimiter lists and the syntax of `--strong` / `--weak`. Decided 2026-12-20: use the lists in the FR-22 section to begin with and change them if real use shows a need.
- [x] Known names as extra evidence. Decided 2026-12-20: no separate list; known names that must not be split go in the optional keep file.
- [x] ALBUMARTIST. Decided 2026-12-20: refused for the moment.
- [x] `--keep` optional. Decided 2026-12-20: yes.
- [x] ID3v2.3 files. Decided 2026-12-20: MP3 files are not modified in the first pass; `suggest-splits` proposes only values carried by FLAC files and shows MP3 counts; `update` gains `--only flac|mp3`.
- [x] Leading and trailing spaces in values. Decided 2026-12-20: such values are not proposed. The parser does keep spaces in values (checked), so this is a choice rather than a limit.

## 15. Decision Log

| Date | Decision | Reason |
|------|----------|--------|
| 2026-12-14 | Python command-line script, batch only, no GUI | Owner requirement |
| 2026-12-14 | FLAC and MP3 are the initial formats | Owner requirement |
| 2026-12-14 | Rules use MinimServer's tag update file format (`tagUpdate`), applied to files on disk | Owner requirement; confirmed from MinimServer docs |
| 2026-12-16 | Rules match tag names exactly: `ALBUM ARTIST` and ALBUMARTIST are different tags, so `@ALBUM ARTIST` updates only `ALBUM ARTIST` and `@ALBUMARTIST` only ALBUMARTIST. Standardising on ALBUMARTIST and removing the legacy `ALBUM ARTIST` is the separate `standardise` mode (FR-18). Replaces the same-day alias decision | Owner decision |
| 2026-12-16 | Added `standardise` subcommand (FR-18): ALBUM ARTIST moved to ALBUMARTIST; both present with different values is an error and the file is left alone. Named `standardise` because `clean` is taken | Owner request and decision |
| 2026-12-16 | Added the `~TAG=value` (set) update line as a deliberate extension of the MinimServer format: follow MinimServer, extend where it makes sense. Replaces all values of any tag with one value. A line starting with `~` previously ended a group | Owner decision |
| 2026-12-14 | Rule tag names equal the tag names in the files exactly; no mapping | Owner statement |
| 2026-12-14 | Replicate the whole MinimServer tag update format | Owner requirement |
| 2026-12-14 | Albums identified by ALBUM and ALBUMARTIST tags | Owner requirement |
| 2026-12-14 | `--dry-run` writes a log of planned changes; `--backup` available only without dry-run | Owner requirement |
| 2026-12-14 | Traverse a set of directories recursively; do not follow symlinks | Owner requirement |
| 2026-12-14 | Skipped symlinks are recorded in the log | Owner requirement |
| 2026-12-14 | Backups: full-file copies under `--backup-dir`, timestamped run folders, mirrored structure, never deleted. Log: JSON Lines at `--log`, default timestamped file in the current directory | Suggested defaults, accepted by owner |
| 2026-12-14 | `catalogue` and `extract` write their log only when there is something to record, and accept `--no-log` (records go to standard error). `update` and `clean` always log | Owner decision |
| 2026-12-14 | Catalogue output is configurable, with a user-specified tag list; tags missing for an album are ignored for that album | Owner requirement |
| 2026-12-14 | Catalogue: CSV and JSON first, command-line configuration, all distinct values listed, files missing ALBUM or ALBUMARTIST left out and logged | Suggested defaults, accepted by owner |
| 2026-12-16 | Catalogue accepts `ALBUM ARTIST` as well as ALBUMARTIST, ALBUMARTIST taking priority; hard-coded | Owner decision |
| 2026-12-14 | Tag update and catalogue generation are independent modes; a run does one or the other | Owner requirement |
| 2026-12-14 | `#AudioData` and `#AudioChannels` are not supported | Owner decision |
| 2026-12-14 | Modification time updated by default; `--preserve-mtime` keeps it | Owner requirement, so retagged files are picked up by other applications |
| 2026-12-14 | Catalogue sorted by ALBUMARTIST then ALBUM, alphabetically and case-insensitively; may change | Owner decision |
| 2026-12-16 | Catalogue columns (CSV) and keys (JSON) are ordered ALBUMARTIST, ALBUM, then the listed tags, matching the sort order | Owner request |
| 2026-12-17 | Catalogue `--tags` is the ordered list of columns and also the sort order, default `ALBUMARTIST,ALBUM`; it replaces the default rather than adding to it, so ALBUM and ALBUMARTIST need not be listed. Album identity stays the ALBUM and ALBUMARTIST pair, so a row is still one album. Supersedes the 2026-12-16 column-order entry | Owner request |
| 2026-12-17 | Dry run: an unwritable file that would change is still an `error`, but its `change` records are logged too (with `writable: false`); untouched files are not flagged | Owner request |
| 2026-12-17 | Added `find` subcommand (FR-19): `--has TAG[=VALUE]` (no value means any value) and `--missing TAG`, repeatable, a file listed if it meets any; exact case-sensitive match; txt/csv/json output; syntax chosen by me at the owner's invitation | Owner request; syntax confirmed by owner 2026-12-19 |
| 2026-12-17 | `find --ignore-case` makes the `--has TAG=VALUE` comparison case-insensitive; the default stays case-sensitive, as for rules | Owner request |
| 2026-12-19 | Added `add` and `delete` subcommands (FR-20) as separate modes, not rules: unconditional edits of one tag, optional `--where TAG[=VALUE]` scope (all conditions must hold). `delete` without `--value` removes every value; wildcards allowed in the tag name only. ALBUM, ALBUMARTIST and `ALBUM ARTIST` cannot be changed. `add` appends if missing, `--set` replaces | Owner request and decisions; `add` appends and `--set` replaces (my defaults, to confirm); `--ignore-case` also applies to `add --value` (owner decision) |
| 2026-12-19 | Added `--unless TAG[=VALUE]` to `add` and `delete`, and `--from-tag SRC` to `add` (FR-21), as proposed: `--unless` is repeatable and a file is skipped if it meets any one condition; a file whose `--from-tag` source is missing or empty is left unchanged silently (also with `--set`, so a missing source never clears the target); `--from-tag` source may be a protected tag, the target may not; `--ignore-case` applies to `--unless` values | Owner approved the proposal as drafted |
| 2026-12-20 | Drafted `suggest-splits` (FR-22): proposes splits of one tag as a rules file for `update`, with an optional `--keep` file of values never to split; ALBUMARTIST refused for now; `#`-commented groups for low-confidence proposals; leading/trailing-space values not proposed; known names go in the keep file, not a separate list; first pass FLAC only, with a new `update --only flac|mp3` filter so MP3 files are never modified. Default delimiter lists agreed as drafted, to be revised if real use needs it | Owner review of the draft |
| 2026-12-20 | Built `suggest-splits` (FR-22) and `update --only flac\|mp3` as specified. Details settled in the build: a value with a line break is skipped (a rules file is line-based); a keep file may start with a BOM; delimiters must not be empty or all spaces or be both strong and weak; `skipped-value` log records carry the value in `message`, so `--no-log` still shows it on standard error | Implementation |
| 2026-12-21 | Dropped `package.sh`, `install.sh` and the release tarball. Installation is now a git clone plus a venv and `pip install -e .` (or `uv sync`); dependencies are declared only in `pyproject.toml`, with no requirements file. Offline install from bundled wheels is no longer supported | Owner decision |
| 2026-12-21 | Licensed under GPL-2.0-or-later (`LICENSE`, `pyproject.toml`, README), matching mutagen, the one runtime dependency. Chosen as the safe fit for a tool that imports a GPL library | Owner decision |
| 2026-12-14 | Rules act only on the matching value of a multi-valued tag; not first-value-only and not an error | Suggested default, accepted by owner |
| 2026-12-14 | ID3 version is never changed (no v2.3 to v2.4 upgrade); multi-value results on a v2.3 file are logged as an error and the file is left unmodified | Owner decision |
| 2026-12-14 | The tag mapping lives in a separate file, with a shipped default and a `--tag-map` override; composite cases stay in code | Suggested design, accepted by owner |
| 2026-12-14 | MP3 tag names are translated to ID3 frames using MinimServer's tag mapping table (Appendix A) | Owner pointed to MinimServer's documentation |
| 2026-12-14 | Mode chosen by subcommand (`update`, `catalogue`); exit codes 0, 1, 2; rules using `#AudioData` or `#AudioChannels` rejected at load; compilations and multi-disc sets need no special catalogue handling | Suggested defaults, accepted by owner |
| 2026-12-14 | Mapping file is CSV (columns `name,id3v23,id3v24,handler`), not TOML | Table-shaped data; standard library on all Python versions |
| 2026-12-14 | `mutagen` is the tag library | Owner confirmed |
| 2026-12-14 | Library is more than 1 TB; the tool streams files one at a time and reads only tags. A small real sample will be provided for tests | Owner information |
| 2026-12-14 | Two backup modes (`full`, `tags`); only files whose tags will change are backed up; free space checked per file | Owner decision; space check is a suggested default |
| 2026-12-14 | No restore function in the first version (full backups restored by hand; tag-based restore later). Artwork is never touched, so tags backups exclude it | Owner decision |
| 2026-12-14 | Appendix A edge cases: number/total halves edited separately; ID3v2.3 DATE limited to YYYY and YYYY-MM-DD; RATING unsupported for MP3; TXXX fallback for unmapped names; ID3v2.2 read-only; COMM with description untouched | Suggested defaults, accepted by owner |
| 2026-12-14 | Milestones 1 and 2 built (skeleton, scan, tag reader, catalogue mode). Root directories that are themselves symlinks are refused (exit 2). Catalogue mode also writes the run log. `update` is a stub. | Implementation |
| 2026-12-14 | Rules parser built (`tagutil/rules.py`); `tagutil update` validates the rules file and then stops, because applying rules is not implemented yet | Implementation |
| 2026-12-14 | Rule engine built (`tagutil/engine.py`). Groups match against the original tags. `update --dry-run` reads files, logs every change and every file that could not be written correctly, and modifies nothing. Real (writing) runs are refused until writing is built | Implementation |
| 2026-12-14 | Writing built: FLAC and MP3 writers, backups (full and tags), `--preserve-mtime`, read-back verification, `backup` log records. Backups mirror the absolute path, not the path relative to the scanned root. LYRICS is unsupported for MP3 like RATING | Implementation |
| 2026-12-14 | Python 3.9+ accepted. Backup space is estimated by a dry-run, which sums the sizes of the files that would change | Owner decision |
| 2026-12-14 | Overlapping or repeated directories are dropped so each file is processed once | Owner decision |
| 2026-12-17 | `extract --show-source` lists every file for each value (txt: indented one space under the `TAG=value [n]` line); combinable with `--txt-count`. Holds all paths in memory | Owner request and format |
| 2026-12-14 | Added `extract` subcommand (FR-16), with `--format txt` (`TAG=value` lines) and `--txt-count` (appends `[n]`): distinct tag values with file counts, always showing the count | Owner request; always showing the count confirmed by owner 2026-12-19 |
| 2026-12-14 | Added `clean` subcommand (FR-17) with `--patterns` and `--delete`, dry run by default; case-insensitive file-name patterns; protected files (`*.flac`, `*.mp3` always, more can be added with `--protect`) never deleted except `._*` AppleDouble files; no backup of deleted files | Owner request; case-insensitive matching confirmed by owner 2026-12-19 |
| 2026-12-14 | `clean`: `--protect` adds to the built-in protected list; protection always overrides delete patterns (no more-specific-pattern override); the `._` AppleDouble exception applies to the built-in list only | Owner decision (the `._` scope is my interpretation) |
| 2026-12-14 | Tool also generates an album catalogue | Owner requirement |

## Appendix A. Tag name mapping (FLAC and ID3)

Rules and the catalogue use the FLAC/Vorbis name. For MP3 the tool translates it to the ID3 frame below. The mappings are taken from MinimServer's documentation. MPEG-4 and ID3v2.2 are out of scope, so their columns are omitted.

| Tag name (FLAC) | ID3v2.3 | ID3v2.4 |
|---|---|---|
| ALBUM | TALB | TALB |
| ALBUMARTIST | TPE2 | TPE2 |
| ALBUMARTISTSORT | TSO2 | TSO2 |
| ALBUMSORT | TSOA | TSOA |
| ARTIST | TPE1 | TPE1 |
| ARTISTSORT | TSOP | TSOP |
| BPM | TBPM | TBPM |
| COMMENT | COMM | COMM |
| COMPILATION | TCMP | TCMP |
| COMPOSER | TCOM | TCOM |
| COMPOSERSORT | TSOC | TSOC |
| CONDUCTOR | TPE3 | TPE3 |
| CONTENTGROUP | TIT1 | TIT1 |
| COPYRIGHT | TCOP | TCOP |
| DATE | TYER, TDAT | TDRC |
| DISCNUMBER | TPOS | TPOS |
| DISCSUBTITLE | none | TSST |
| ENCODEDBY | TENC | TENC |
| GENRE | TCON | TCON |
| GROUPING | GRP1 | GRP1 |
| INITIALKEY | TKEY | TKEY |
| ISRC | TSRC | TSRC |
| LABEL | TPUB | TPUB |
| LANGUAGE | TLAN | TLAN |
| LYRICIST | TEXT | TEXT |
| LYRICS | USLT | USLT |
| MOOD | none | TMOO |
| MOVEMENT | MVNM | MVNM |
| MOVEMENTNUMBER | MVIN | MVIN |
| MOVEMENTTOTAL | MVIN | MVIN |
| ORIGINALALBUM | TOAL | TOAL |
| ORIGINALARTIST | TOPE | TOPE |
| ORIGINALDATE | TORY | TDOR |
| RELEASEDATE | none | TDRL |
| RATING | POPM | POPM |
| REMIXER | TPE4 | TPE4 |
| SUBTITLE | TIT3 | TIT3 |
| TOTALDISCS | TPOS | TPOS |
| TOTALTRACKS | TRCK | TRCK |
| TRACKNUMBER | TRCK | TRCK |
| TITLE | TIT2 | TIT2 |
| TITLESORT | TSOT | TSOT |
| WORK | none | none |
| any other name | TXXX (description = the name) | TXXX (description = the name) |

### Mapping file
- The name-to-frame mapping is data kept in a separate file, not in the script. The tool ships a default mapping file containing the table above, and works with no setup.
- `--tag-map FILE` (`update`, `standardise`, `catalogue`, `extract` and `find`; not `clean`, which reads no tags) overrides or extends the default mapping.
- Format: CSV, read with Python's standard `csv` module (works on every Python 3 version). One row per tag name, with the columns `name,id3v23,id3v24,handler`. A frame list is quoted and comma-separated (e.g. `"TYER,TDAT"`). An empty cell means no frame in that ID3 version. `handler` is empty for simple rows, or names a special handler: `date`, `number` (the part before the slash of a number/total frame), `total` (the part after it), or `rating`.
- Example rows:
```csv
name,id3v23,id3v24,handler
ALBUM,TALB,TALB,
DATE,"TYER,TDAT",TDRC,date
DISCNUMBER,TPOS,TPOS,number
RATING,POPM,POPM,rating
MOOD,,TMOO,
```
- The file holds simple name-to-frame rows. The composite cases (shared frames, DATE across TYER and TDAT, the RATING conversion) are handled in code. The file only names which special handler applies.
- The file is validated at startup. If it is malformed, the tool exits with code 2 and modifies nothing.

### Writing (implemented in `tagutil/writer.py`)
- Only the tags named in the changes are rewritten. Other tags, unknown frames and embedded artwork are left as they were, and the ID3 version never changes. An MP3 with no ID3v2 tag gets a new v2.4 tag.
- Text is written as UTF-8 in ID3v2.4 and UTF-16 in ID3v2.3.
- A user text frame (`TXXX`) whose description is the name of a mapped tag, such as `TXXX:CONDUCTOR`, is merged into that tag when it is read. When that tag is written, its values go into the mapped frame (`TPE3`) and the `TXXX` frame is removed.
- ORIGINALDATE in ID3v2.3 can only be `YYYY` (TORY). Several values in a number or total tag are refused.
- DATE in ID3v2.3: TYER and TDAT are rewritten and any TIME frame is removed.
- Before any write the file must be writable. In a dry run a file that changes but is not writable is logged as an `error` (so a dry run predicts the real run, which would fail on it) and its `change` records are still written, each with `"writable": false`, so you can see which tags would change if it were writable. Files the rules do not change are never flagged, writable or not. After a write the file is read back, and if any changed tag differs from the expected values an `error` is logged.
- A modified file gets a new modification time unless `--preserve-mtime` is given.

### Mapping notes (from MinimServer)
- TXXX: the frame maps to a tag named after its description, upper-cased. For example, TXXX "Performer" = "Yo-Yo Ma" is PERFORMER = Yo-Yo Ma.
- COMM: if a comment frame has a description, the upper-cased description is appended to the name. For example, description "Songs-DB_Custom4" gives the tag COMMENT "SONGS-DB_CUSTOM4".
- RATING: POPM maps to RATING only if no TXXX:RATING frame exists. A POPM value of 1 to 255 is converted to a RATING of 1 to 5.

### Edge cases
- **Shared frames (TPOS, TRCK, MVIN):** these hold a number and a total, like "3/12", and are presented as two tags (DISCNUMBER and TOTALDISCS, TRACKNUMBER and TOTALTRACKS, MOVEMENTNUMBER and MOVEMENTTOTAL). A rule on one half matches and edits only that half, as an exact string ("03" and "3" are different values). The other half is kept. If both halves end up empty, the frame is removed. If a rule would set a total on a file with no number, that file is left unmodified and logged as an error.
- **DATE:** in ID3v2.4 it is TDRC, read and written as is. In ID3v2.3 it is built from TYER (year) and TDAT (day and month): it is read as `YYYY`, or `YYYY-MM-DD` when TDAT is present. Only those two forms are written (the year to TYER, with TDAT set or removed to match). Any other form on an ID3v2.3 file leaves that file unmodified and is logged as an error.
- **LYRICS:** also not supported for MP3 files in the first version (USLT frames); a rule that changes it is handled the same way as RATING.
- **RATING:** not supported for MP3 files in the first version, because the POPM conversion is complex and a wrong conversion silently damages data. A rule that targets RATING on an MP3 file leaves that file unmodified and logs an error. FLAC files work normally, since RATING is plain text there.
- **Names with no frame in an ID3 version, and WORK:** fall back to a TXXX frame with the name as its description. For example, MOOD on ID3v2.3 is written as `TXXX:MOOD`. This matches the reading rule (`TXXX:MOOD` is read back as MOOD), so the tag round-trips.
- **ID3v2.2 files:** catalogue mode reads them (mutagen converts the frames in memory). Update mode refuses to write them: the file is left unmodified and logged as an error with the reason "ID3v2.2 not supported". They are not upgraded, consistent with FR-15.
- **COMM frames with descriptions:** only the COMM frame with an empty description is addressable, as COMMENT. COMM frames with descriptions are left untouched. TBD: add support once the exact tag naming is confirmed against MinimServer's documentation or the owner's sample files.
