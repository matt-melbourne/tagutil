"""Command line interface: `tagutil update` and `tagutil catalogue`."""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import asdict

from .catalogue import DEFAULT_COLUMNS, Catalogue
from .backup import Backup, BackupError
from .engine import RuleSet
from .standardise import Standardiser
from .edit import Adder, Deleter, EditError, parse_source_tag, parse_tag_name, parse_where
from .extract import Extract
from .find import FindError, Finder, Results, parse_has, parse_missing
from .reader import TagReadError, read_tags
from .rules import RulesError, parse_rules
from .runlog import RunLog, default_log_path
from .clean import DEFAULT_PROTECTED, Matcher, PatternsError, is_protected, load_patterns
from .scan import audio_name_filter, iter_audio_files, iter_files
from .suggest import LEVELS, STRONG, SuggestError, Suggester, WEAK, load_keep, write_rules
from .tagmap import TagMapError, load_tagmap
from .updater import Updater

PROGRESS_INTERVAL = 1000

EXIT_OK, EXIT_FILE_ERRORS, EXIT_NOT_STARTED = 0, 1, 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tagutil", description="Batch tag editor and album catalogue for FLAC and MP3 files."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def tag_map(p):
        p.add_argument("--tag-map", metavar="FILE", help="CSV mapping tag names to ID3 frames (default: the shipped tagmap.csv)")

    def common(p, log=True):
        p.add_argument("dirs", nargs="+", metavar="DIR", help="directories to traverse (symlinks are not followed)")
        if log:
            p.add_argument("--log", metavar="FILE", help="run log, JSON Lines (default: tagutil-<timestamp>.log in the current directory)")

    def optional_log(p):
        # catalogue and extract change nothing, so their log is only written if there is
        # something to note, and may be turned off (errors then go to standard error).
        group = p.add_mutually_exclusive_group()
        group.add_argument("--log", metavar="FILE", help="run log, JSON Lines, written only if there is something to note (default name: tagutil-<timestamp>.log in the current directory)")
        group.add_argument("--no-log", action="store_true", help="write no log file; errors and skipped files are reported on standard error")

    def write_options(p):
        p.add_argument("--dry-run", action="store_true", help="log what would change without modifying anything")
        p.add_argument("--backup", action="store_true", help="back up each file before it is modified")
        p.add_argument("--backup-dir", metavar="DIR", help="where backups are written (required with --backup)")
        p.add_argument("--backup-mode", choices=["full", "tags"], default="full")
        p.add_argument("--preserve-mtime", action="store_true", help="keep the original modification time of modified files")

    up = sub.add_parser("update", help="apply a tag update rules file to the files")
    common(up)
    tag_map(up)
    up.add_argument("--rules", required=True, metavar="FILE", help="tag update rules file")
    up.add_argument("--only", choices=["flac", "mp3"], help="process only files of this type (default: both)")
    write_options(up)
    up.set_defaults(func=cmd_update)

    cat = sub.add_parser("catalogue", help="write a catalogue of all albums; modifies no files")
    common(cat, log=False)
    optional_log(cat)
    tag_map(cat)
    cat.add_argument("--tags", default=",".join(DEFAULT_COLUMNS), metavar="LIST",
                     help="comma-separated tags to output, as columns in this order; the rows are sorted by them in the same "
                          "order, case-insensitively. Replaces the default, so ALBUM and ALBUMARTIST appear only if listed "
                          "(default: %(default)s). Each row is still one album, and files without ALBUM or ALBUMARTIST are left out")
    cat.add_argument("--format", choices=["csv", "json"], default="csv")
    cat.add_argument("--output", metavar="FILE", help="catalogue file (default: standard output)")
    cat.set_defaults(func=cmd_catalogue)

    st = sub.add_parser("standardise", help="move the legacy 'ALBUM ARTIST' tag to ALBUMARTIST")
    common(st)
    tag_map(st)
    write_options(st)
    st.set_defaults(func=cmd_standardise)

    def scope_options(p):
        p.add_argument("--where", action="append", default=[], metavar="TAG[=VALUE]",
                       help="only change files where TAG has exactly this value (a multi-valued tag matches if any value does), "
                            "or, with just TAG, files that have any value for it. Can be repeated: a file must meet every one. "
                            "Without --where, every file is changed")
        p.add_argument("--unless", action="append", default=[], metavar="TAG[=VALUE]",
                       help="skip files where TAG has exactly this value, or, with just TAG, files that have any value for it "
                            "(so --unless TAG means only where TAG is missing). Can be repeated: a file is skipped if it meets any one")
        p.add_argument("--ignore-case", action="store_true", help="compare values (in --where and --unless, and --value when adding or deleting) without regard to case")

    ad = sub.add_parser("add", help="add a tag value to every file (or those matching --where); ALBUM and ALBUMARTIST cannot be changed")
    common(ad)
    tag_map(ad)
    ad.add_argument("--tag", required=True, metavar="TAG", help="tag to add the value to (no wildcards)")
    source = ad.add_mutually_exclusive_group(required=True)
    source.add_argument("--value", metavar="VALUE", help="value to add; skipped if the tag already has it")
    source.add_argument("--from-tag", metavar="SRC",
                        help="instead of a fixed value, copy the values of SRC from the same file (a file with no SRC is left alone). SRC may be any tag, including ALBUM or ALBUMARTIST")
    ad.add_argument("--set", action="store_true", help="make the value (or SRC's values) the tag's only value(s), replacing any others (default: add alongside them)")
    scope_options(ad)
    write_options(ad)
    ad.set_defaults(func=cmd_add)

    de = sub.add_parser("delete", help="delete a tag, or one value of it, from every file (or those matching --where); ALBUM and ALBUMARTIST cannot be changed")
    common(de)
    tag_map(de)
    de.add_argument("--tag", required=True, metavar="TAG", help="tag to delete; * ? [] wildcards allowed (protected tags are never matched by them)")
    de.add_argument("--value", metavar="VALUE", help="delete only this value (other values are kept); without it every value, so the whole tag, is deleted")
    scope_options(de)
    write_options(de)
    de.set_defaults(func=cmd_delete)

    ext = sub.add_parser("extract", help="list the distinct values of tags with their file counts; modifies no files")
    common(ext, log=False)
    optional_log(ext)
    tag_map(ext)
    ext.add_argument("--tags", required=True, metavar="LIST", help="a tag, or comma-separated tags, to extract")
    ext.add_argument("--format", choices=["csv", "json", "txt"], default="csv",
                     help="txt gives one TAG=value line per value, usable as rules input")
    ext.add_argument("--txt-count", action="store_true", help="with --format txt, append the file count as [n]")
    ext.add_argument("--show-source", action="store_true",
                     help="also show each file in which a value was found")
    ext.add_argument("--output", metavar="FILE", help="output file (default: standard output)")
    ext.set_defaults(func=cmd_extract)

    sp = sub.add_parser("suggest-splits", help="propose splitting values that hold several names (e.g. 'A / B') as a rules file for update; modifies no files")
    common(sp, log=False)
    optional_log(sp)
    tag_map(sp)
    sp.add_argument("--tag", required=True, metavar="TAG", help="the tag to look at, e.g. ARTIST (not ALBUM, ALBUMARTIST or ALBUM ARTIST)")
    sp.add_argument("--keep", action="append", default=[], metavar="FILE",
                    help="file of values never to propose, one per line, matched exactly (# starts a comment). Can be repeated. Optional")
    sp.add_argument("--strong", action="append", default=[], metavar="DELIM",
                    help="a strong delimiter; giving any replaces the defaults " + repr(STRONG) + ". Spaces count, so quote it")
    sp.add_argument("--weak", action="append", default=[], metavar="DELIM",
                    help="a weak delimiter; giving any replaces the defaults " + repr(WEAK))
    sp.add_argument("--min-confidence", choices=list(LEVELS), default="high",
                    help="proposals at or above this are live in the rules file; those below are commented out (default: high)")
    sp.add_argument("--output", metavar="FILE", help="rules file to write (default: standard output)")
    sp.set_defaults(func=cmd_suggest_splits)

    fd = sub.add_parser("find", help="list files that have a tag (or a given TAG=value), and/or files that have no value for a tag; modifies no files")
    common(fd, log=False)
    optional_log(fd)
    tag_map(fd)
    fd.add_argument("--has", action="append", default=[], metavar="TAG[=VALUE]",
                    help="list files where TAG has exactly this value (case-sensitive; a multi-valued tag matches if any value does), "
                         "or, with just TAG, files that have any value for it. Can be repeated")
    fd.add_argument("--missing", action="append", default=[], metavar="TAG",
                    help="list files that have no value for TAG. Can be repeated. With --has and --missing together, a file is listed if it meets any of them")
    fd.add_argument("--ignore-case", action="store_true",
                    help="compare the VALUE in --has TAG=VALUE without regard to case (tag names never matter)")
    fd.add_argument("--format", choices=["txt", "csv", "json"], default="txt",
                    help="txt is one path per line (default); csv and json add which condition(s) each file met (TAG=value, has TAG, no TAG)")
    fd.add_argument("--output", metavar="FILE", help="output file (default: standard output)")
    fd.set_defaults(func=cmd_find)

    cl = sub.add_parser("clean", help="remove non-audio files (thumbnails, indexes) named in a patterns file; dry run unless --delete")
    common(cl)
    cl.add_argument("--patterns", required=True, metavar="FILE", help="file of file-name patterns, one per line (* ? [] wildcards, # comments)")
    cl.add_argument("--protect", metavar="FILE", help="file of extra patterns for files that are never deleted, same format as --patterns (*.flac and *.mp3 are always protected)")
    cl.add_argument("--delete", action="store_true", help="actually delete the files (default: dry run, only log them)")
    cl.set_defaults(func=cmd_clean)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command in ("update", "standardise", "add", "delete"):
        if args.backup and args.dry_run:
            parser.error("--backup cannot be used with --dry-run")
        if args.backup and not args.backup_dir:
            parser.error("--backup requires --backup-dir")
        if args.backup_dir and not args.backup:
            parser.error("--backup-dir requires --backup")
    if args.command == "find" and not (args.has or args.missing):
        parser.error("find needs at least one --has TAG[=VALUE] or --missing TAG")
    if args.command == "extract" and args.txt_count and args.format != "txt":
        parser.error("--txt-count requires --format txt")
    return args.func(args)


def _size(n: int) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            return f"{n} bytes" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1000


def _fail(message: str) -> int:
    print(f"tagutil: error: {message}", file=sys.stderr)
    return EXIT_NOT_STARTED


def _check_dirs(dirs: list[str]) -> str | None:
    for d in dirs:
        if os.path.islink(d):
            return f"{d} is a symbolic link; symlinks are not followed, so give the real path"
        if not os.path.isdir(d):
            return f"{d} is not a directory"
    return None


def _drop_overlaps(dirs: list[str]) -> tuple[list[str], list[str]]:
    """Split dirs into those to scan and those dropped because another given
    directory already contains them (or is the same directory), so no file is
    processed twice. Order is kept."""
    real = [os.path.realpath(d) for d in dirs]

    def covered(i: int) -> bool:
        for j in range(len(dirs)):
            if j == i:
                continue
            inside = os.path.commonpath([real[i], real[j]]) == real[j]
            if inside and (real[i] != real[j] or j < i):
                return True
        return False

    kept = [d for i, d in enumerate(dirs) if not covered(i)]
    dropped = [d for i, d in enumerate(dirs) if covered(i)]
    return kept, dropped


def _note_dropped(dropped: list[str]) -> None:
    for d in dropped:
        print(f"tagutil: {d} is inside another given directory (or repeated), so it is scanned once", file=sys.stderr)


def cmd_update(args) -> int:
    problem = _check_dirs(args.dirs)
    if problem:
        return _fail(problem)
    args.dirs, dropped = _drop_overlaps(args.dirs)
    _note_dropped(dropped)
    try:
        tagmap = load_tagmap(args.tag_map)
        groups = parse_rules(args.rules)
    except TagMapError as exc:
        return _fail(str(exc))
    except RulesError as exc:
        for line in exc.errors:
            print(line, file=sys.stderr)
        return _fail(f"{len(exc.errors)} problem(s) in the rules file; nothing was modified")
    return _run_updater(args, RuleSet(groups), tagmap, dropped, "update", rules=args.rules, only=args.only)


def cmd_standardise(args) -> int:
    problem = _check_dirs(args.dirs)
    if problem:
        return _fail(problem)
    args.dirs, dropped = _drop_overlaps(args.dirs)
    _note_dropped(dropped)
    try:
        tagmap = load_tagmap(args.tag_map)
    except TagMapError as exc:
        return _fail(str(exc))
    return _run_updater(args, Standardiser(), tagmap, dropped, "standardise")


def _cmd_edit(args, build) -> int:
    problem = _check_dirs(args.dirs)
    if problem:
        return _fail(problem)
    args.dirs, dropped = _drop_overlaps(args.dirs)
    _note_dropped(dropped)
    try:
        tagmap = load_tagmap(args.tag_map)
        where = [parse_where(w) for w in args.where]
        unless = [parse_where(u, "--unless") for u in args.unless]
        editor = build(where, unless)
    except (TagMapError, EditError) as exc:
        return _fail(str(exc))
    header = {"tag": editor.tag, "value": editor.value, "from_tag": getattr(editor, "from_tag", None),
              "where": args.where, "unless": args.unless, "ignore_case": args.ignore_case}
    return _run_updater(args, editor, tagmap, dropped, args.command, **header)


def cmd_add(args) -> int:
    def build(where, unless):
        tag = parse_tag_name(args.tag, wildcards=False)
        if args.value == "":
            raise EditError("--value must not be empty")
        source = parse_source_tag(args.from_tag, tag) if args.from_tag is not None else None
        return Adder(tag, args.value, args.set, where, args.ignore_case, unless, source)
    return _cmd_edit(args, build)


def cmd_delete(args) -> int:
    def build(where, unless):
        tag = parse_tag_name(args.tag, wildcards=True)
        if args.value == "":
            raise EditError("--value must not be empty")
        return Deleter(tag, args.value, where, args.ignore_case, unless)
    return _cmd_edit(args, build)


def _run_updater(args, ruleset, tagmap, dropped, mode, **header) -> int:
    """Shared by update, standardise, add and delete: back up, apply, write, verify and log, file by file."""
    backup = None
    if args.backup:
        try:
            backup = Backup(args.backup_dir, args.backup_mode, args.dirs)
        except BackupError as exc:
            return _fail(str(exc))
    try:
        log = RunLog(
            args.log or default_log_path(),
            mode=mode,
            dry_run=args.dry_run,
            **header,
            directories=args.dirs,
            overlapping_skipped=dropped,
            backup=args.backup_mode if args.backup else None,
            preserve_mtime=args.preserve_mtime,
        )
    except OSError as exc:
        return _fail(f"cannot write log file: {exc.strerror}")

    updater = Updater(ruleset, tagmap, log, args.dry_run, backup, args.preserve_mtime)
    counts = updater.counts

    def on_symlink(path):
        counts.symlinks += 1
        log.write("skipped-symlink", path=path)

    def on_scan_error(path, exc):
        counts.errors += 1
        log.write("error", path=path, message=exc.strerror or str(exc))

    label = {"update": "Updating tags", "standardise": "Standardising tags", "add": "Adding tag values", "delete": "Deleting tags"}[mode]
    print(f"{label}{' (dry run)' if args.dry_run else ''}...", file=sys.stderr)
    with log:
        for path in iter_files(args.dirs, audio_name_filter(getattr(args, "only", None)), on_symlink, on_scan_error):
            updater.process(path)
            if counts.files % PROGRESS_INTERVAL == 0:
                print(f"{counts.files} files processed", file=sys.stderr)
        log.write("summary", **asdict(counts))

    verb = "would change" if args.dry_run else "changed"
    print(
        f"{'Dry run: ' if args.dry_run else ''}{counts.files} files read, {counts.changed} {verb} "
        f"({counts.tag_changes} tag changes, {_size(counts.bytes_changed)} in those files), "
        f"{counts.backups} backed up, "
        f"{counts.symlinks} symlinks skipped, {counts.errors} errors. Log: {log.path}",
        file=sys.stderr,
    )
    return EXIT_FILE_ERRORS if counts.errors else EXIT_OK


def _log_note(log) -> str:
    if log.path:
        return log.path
    return "none (--no-log)" if log.disabled else "none (nothing to note)"


def cmd_catalogue(args) -> int:
    problem = _check_dirs(args.dirs)
    if problem:
        return _fail(problem)
    args.dirs, dropped = _drop_overlaps(args.dirs)
    _note_dropped(dropped)
    try:
        tagmap = load_tagmap(args.tag_map)
    except TagMapError as exc:
        return _fail(str(exc))

    columns = []
    for name in (t.strip().upper() for t in args.tags.split(",")):
        if name and name not in columns:
            columns.append(name)
    if not columns:
        return _fail("--tags needs at least one tag name")
    if args.output:
        out_dir = os.path.dirname(os.path.abspath(args.output))
        if not os.path.isdir(out_dir) or not os.access(out_dir, os.W_OK):
            return _fail(f"cannot write to {out_dir}")
    try:
        log = RunLog(
            None if args.no_log else (args.log or default_log_path()),
            lazy=True,
            mode="catalogue",
            directories=args.dirs,
            overlapping_skipped=dropped,
            tags=columns,
            format=args.format,
        )
    except OSError as exc:
        return _fail(f"cannot write log file: {exc.strerror}")
    if dropped:
        log.force()  # a dropped overlapping directory is worth noting in the header

    catalogue = Catalogue(columns)
    counts = {"files": 0, "no_album": 0, "symlinks": 0, "errors": 0}

    def on_symlink(path):
        counts["symlinks"] += 1
        log.write("skipped-symlink", path=path)

    def on_scan_error(path, exc):
        counts["errors"] += 1
        log.write("error", path=path, message=exc.strerror or str(exc))

    print("Generating catalogue...", file=sys.stderr)  # stderr, as stdout may carry the catalogue
    with log:
        for path in iter_audio_files(args.dirs, on_symlink, on_scan_error):
            counts["files"] += 1
            if counts["files"] % PROGRESS_INTERVAL == 0:
                print(f"{counts['files']} files processed", file=sys.stderr)
            try:
                tags = read_tags(path, tagmap)
            except TagReadError as exc:
                counts["errors"] += 1
                log.write("error", path=path, message=str(exc))
                continue
            if not catalogue.add(tags):
                counts["no_album"] += 1
                log.write("missing-album-tags", path=path)

        writer = catalogue.write_json if args.format == "json" else catalogue.write_csv
        if args.output:
            with open(args.output, "w", newline="", encoding="utf-8") as fh:
                writer(fh)
        else:
            writer(sys.stdout)

    print(
        f"{counts['files']} files read, {len(catalogue)} albums, "
        f"{counts['no_album']} without ALBUM/ALBUMARTIST, "
        f"{counts['symlinks']} symlinks skipped, {counts['errors']} errors. "
        f"Log: {_log_note(log)}",
        file=sys.stderr,
    )
    return EXIT_FILE_ERRORS if counts["errors"] else EXIT_OK


def cmd_extract(args) -> int:
    problem = _check_dirs(args.dirs)
    if problem:
        return _fail(problem)
    args.dirs, dropped = _drop_overlaps(args.dirs)
    _note_dropped(dropped)
    try:
        tagmap = load_tagmap(args.tag_map)
    except TagMapError as exc:
        return _fail(str(exc))

    names = []
    for name in (t.strip().upper() for t in args.tags.split(",")):
        if name and name not in names:
            names.append(name)
    if not names:
        return _fail("--tags needs at least one tag name")
    if args.output:
        out_dir = os.path.dirname(os.path.abspath(args.output))
        if not os.path.isdir(out_dir) or not os.access(out_dir, os.W_OK):
            return _fail(f"cannot write to {out_dir}")
    try:
        log = RunLog(
            None if args.no_log else (args.log or default_log_path()),
            lazy=True,
            mode="extract",
            directories=args.dirs,
            overlapping_skipped=dropped,
            tags=names,
            format=args.format,
        )
    except OSError as exc:
        return _fail(f"cannot write log file: {exc.strerror}")
    if dropped:
        log.force()  # a dropped overlapping directory is worth noting in the header

    extract = Extract(names, args.show_source)
    counts = {"files": 0, "symlinks": 0, "errors": 0}

    def on_symlink(path):
        counts["symlinks"] += 1
        log.write("skipped-symlink", path=path)

    def on_scan_error(path, exc):
        counts["errors"] += 1
        log.write("error", path=path, message=exc.strerror or str(exc))

    print("Extracting tag values...", file=sys.stderr)
    with log:
        for path in iter_audio_files(args.dirs, on_symlink, on_scan_error):
            counts["files"] += 1
            if counts["files"] % PROGRESS_INTERVAL == 0:
                print(f"{counts['files']} files processed", file=sys.stderr)
            try:
                tags = read_tags(path, tagmap)
            except TagReadError as exc:
                counts["errors"] += 1
                log.write("error", path=path, message=str(exc))
                continue
            extract.add(tags, path)

        if args.format == "txt":
            def writer(fh):
                extract.write_txt(fh, args.txt_count)
        else:
            writer = extract.write_json if args.format == "json" else extract.write_csv
        if args.output:
            with open(args.output, "w", newline="", encoding="utf-8") as fh:
                writer(fh)
        else:
            writer(sys.stdout)

    print(
        f"{counts['files']} files read, {len(extract)} distinct values, "
        f"{counts['symlinks']} symlinks skipped, {counts['errors']} errors. "
        f"Log: {_log_note(log)}",
        file=sys.stderr,
    )
    return EXIT_FILE_ERRORS if counts["errors"] else EXIT_OK


def cmd_suggest_splits(args) -> int:
    problem = _check_dirs(args.dirs)
    if problem:
        return _fail(problem)
    args.dirs, dropped = _drop_overlaps(args.dirs)
    _note_dropped(dropped)
    try:
        tagmap = load_tagmap(args.tag_map)
        tag = parse_tag_name(args.tag, wildcards=False)
        keep = load_keep(args.keep)
        strong = args.strong or STRONG
        weak = args.weak or WEAK
        suggester = Suggester(tag, strong, weak, keep)
    except (TagMapError, EditError, SuggestError) as exc:
        return _fail(str(exc))
    if args.output:
        out_dir = os.path.dirname(os.path.abspath(args.output))
        if not os.path.isdir(out_dir) or not os.access(out_dir, os.W_OK):
            return _fail(f"cannot write to {out_dir}")
    try:
        log = RunLog(
            None if args.no_log else (args.log or default_log_path()),
            lazy=True,
            mode="suggest-splits",
            directories=args.dirs,
            overlapping_skipped=dropped,
            tag=tag,
            strong=strong,
            weak=weak,
            keep=args.keep,
            min_confidence=args.min_confidence,
        )
    except OSError as exc:
        return _fail(f"cannot write log file: {exc.strerror}")
    if dropped:
        log.force()

    counts = {"files": 0, "symlinks": 0, "errors": 0}

    def on_symlink(path):
        counts["symlinks"] += 1
        log.write("skipped-symlink", path=path)

    def on_scan_error(path, exc):
        counts["errors"] += 1
        log.write("error", path=path, message=exc.strerror or str(exc))

    print("Looking for values to split...", file=sys.stderr)
    with log:
        for path in iter_audio_files(args.dirs, on_symlink, on_scan_error):
            counts["files"] += 1
            if counts["files"] % PROGRESS_INTERVAL == 0:
                print(f"{counts['files']} files processed", file=sys.stderr)
            try:
                tags = read_tags(path, tagmap)
            except TagReadError as exc:
                counts["errors"] += 1
                log.write("error", path=path, message=str(exc))
                continue
            suggester.add(tags, path.lower().endswith(".flac"))

        proposals, skipped, stats = suggester.run()
        for value, reason in skipped:
            log.write("skipped-value", message=f"{value!r}: {reason}", value=value)

        def writer(fh):
            write_rules(fh, tag, proposals, skipped, stats, args.min_confidence, strong, weak, args.keep)
        if args.output:
            with open(args.output, "w", newline="", encoding="utf-8") as fh:
                writer(fh)
        else:
            writer(sys.stdout)

    live = sum(1 for p in proposals if LEVELS[p.confidence] >= LEVELS[args.min_confidence])
    print(
        f"{counts['files']} files read, {len(proposals)} values proposed ({live} live), "
        f"{stats['kept']} kept, {stats['mp3_only']} only on MP3, {len(skipped)} skipped, "
        f"{counts['symlinks']} symlinks skipped, {counts['errors']} errors. Log: {_log_note(log)}",
        file=sys.stderr,
    )
    return EXIT_FILE_ERRORS if counts["errors"] else EXIT_OK


def cmd_find(args) -> int:
    problem = _check_dirs(args.dirs)
    if problem:
        return _fail(problem)
    args.dirs, dropped = _drop_overlaps(args.dirs)
    _note_dropped(dropped)
    try:
        tagmap = load_tagmap(args.tag_map)
        finder = Finder([parse_has(h) for h in args.has], [parse_missing(m) for m in args.missing], args.ignore_case)
    except TagMapError as exc:
        return _fail(str(exc))
    except FindError as exc:
        return _fail(str(exc))
    if args.output:
        out_dir = os.path.dirname(os.path.abspath(args.output))
        if not os.path.isdir(out_dir) or not os.access(out_dir, os.W_OK):
            return _fail(f"cannot write to {out_dir}")
    try:
        log = RunLog(
            None if args.no_log else (args.log or default_log_path()),
            lazy=True,
            mode="find",
            directories=args.dirs,
            overlapping_skipped=dropped,
            has=args.has,
            missing=args.missing,
            ignore_case=args.ignore_case,
            format=args.format,
        )
    except OSError as exc:
        return _fail(f"cannot write log file: {exc.strerror}")
    if dropped:
        log.force()

    counts = {"files": 0, "listed": 0, "symlinks": 0, "errors": 0}

    def on_symlink(path):
        counts["symlinks"] += 1
        log.write("skipped-symlink", path=path)

    def on_scan_error(path, exc):
        counts["errors"] += 1
        log.write("error", path=path, message=exc.strerror or str(exc))

    out = open(args.output, "w", newline="", encoding="utf-8") if args.output else sys.stdout
    results = Results(args.format, out)
    print("Searching...", file=sys.stderr)
    try:
        with log:
            for path in iter_audio_files(args.dirs, on_symlink, on_scan_error):
                counts["files"] += 1
                if counts["files"] % PROGRESS_INTERVAL == 0:
                    print(f"{counts['files']} files processed", file=sys.stderr)
                try:
                    tags = read_tags(path, tagmap)
                except TagReadError as exc:
                    counts["errors"] += 1
                    log.write("error", path=path, message=str(exc))
                    continue
                matched = finder.check(tags)
                if matched:
                    results.add(path, matched)
            results.close()
    finally:
        if args.output:
            out.close()
    counts["listed"] = results.count
    print(
        f"{counts['files']} files read, {counts['listed']} listed, "
        f"{counts['symlinks']} symlinks skipped, {counts['errors']} errors. "
        f"Log: {_log_note(log)}",
        file=sys.stderr,
    )
    return EXIT_FILE_ERRORS if counts["errors"] else EXIT_OK


def cmd_clean(args) -> int:
    problem = _check_dirs(args.dirs)
    if problem:
        return _fail(problem)
    args.dirs, dropped = _drop_overlaps(args.dirs)
    _note_dropped(dropped)
    try:
        patterns = load_patterns(args.patterns)
        extra_protect = load_patterns(args.protect) if args.protect else []  # adds to the built-in list
        protect = DEFAULT_PROTECTED + [p for p in extra_protect if p not in DEFAULT_PROTECTED]
    except PatternsError as exc:
        for line in exc.errors:
            print(line, file=sys.stderr)
        return _fail(f"invalid patterns file; nothing was deleted")
    matcher = Matcher(patterns)
    built_in, extra = Matcher(DEFAULT_PROTECTED), Matcher(extra_protect)
    dry_run = not args.delete
    log_path = args.log or default_log_path()
    try:
        log = RunLog(
            log_path,
            mode="clean",
            dry_run=dry_run,
            patterns=args.patterns,
            pattern_list=patterns,
            protected=args.protect,
            protected_list=protect,
            directories=args.dirs,
            overlapping_skipped=dropped,
        )
    except OSError as exc:
        return _fail(f"cannot write log file: {exc.strerror}")

    own_log = os.path.realpath(log_path)
    counts = {"files": 0, "matched": 0, "deleted": 0, "bytes": 0, "protected": 0, "symlinks": 0, "errors": 0}

    def on_symlink(path):
        counts["symlinks"] += 1
        log.write("skipped-symlink", path=path)

    def on_scan_error(path, exc):
        counts["errors"] += 1
        log.write("error", path=path, message=exc.strerror or str(exc))

    print(f"Looking for files to delete{' (dry run)' if dry_run else ''}...", file=sys.stderr)
    with log:
        for path in iter_files(args.dirs, matcher.matches, on_symlink, on_scan_error):
            name = os.path.basename(path)
            if os.path.realpath(path) == own_log:
                continue  # never delete the run log being written
            counts["files"] += 1
            if counts["files"] % PROGRESS_INTERVAL == 0:
                print(f"{counts['files']} matching files processed", file=sys.stderr)
            if is_protected(name, built_in, extra):
                counts["protected"] += 1
                log.write("protected", path=path)
                continue
            try:
                size = os.lstat(path).st_size
                if not dry_run:
                    os.remove(path)
            except OSError as exc:
                counts["errors"] += 1
                log.write("error", path=path, message=exc.strerror or str(exc))
                continue
            counts["matched"] += 1
            counts["bytes"] += size
            if not dry_run:
                counts["deleted"] += 1
            log.write("delete", path=path, bytes=size)
        log.write("summary", **counts)

    verb = "deleted" if args.delete else "would delete"
    print(
        f"{'Dry run: ' if dry_run else ''}{counts['matched']} files matched, "
        f"{verb} {counts['matched']} ({_size(counts['bytes'])}), "
        f"{counts['protected']} protected files kept, "
        f"{counts['symlinks']} symlinks skipped, {counts['errors']} errors. Log: {log.path}"
        + ("" if args.delete else " Re-run with --delete to remove them."),
        file=sys.stderr,
    )
    return EXIT_FILE_ERRORS if counts["errors"] else EXIT_OK
