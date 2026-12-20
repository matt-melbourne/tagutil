import io
import json

import pytest
from mutagen.flac import FLAC
from mutagen.id3 import ID3, TPE1

from tagutil.cli import main
from tagutil.engine import RuleSet
from tagutil.rules import parse_rules_text
from tagutil.suggest import Suggester, SuggestError, load_keep, write_rules


def suggest(values, keep=(), **kw):
    """values: {value: (flac files, mp3 files)}"""
    s = Suggester("ARTIST", keep=keep, **kw)
    for value, (flac, mp3) in values.items():
        for _ in range(flac):
            s.add({"ARTIST": [value]}, True)
        for _ in range(mp3):
            s.add({"ARTIST": [value]}, False)
    return s.run()


def by_value(proposals):
    return {p.value: p for p in proposals}


def test_confidence_levels():
    proposals, _, _ = suggest({
        "Elton John / Kiki Dee": (2, 0), "Elton John": (5, 0), "Kiki Dee": (1, 0),   # strong, both attested
        "Baz / Qux": (1, 0),                                                          # strong, not attested
        "Foo/Bar": (1, 0), "Foo": (1, 0), "Bar": (1, 0),                              # weak, attested
        "AC/DC": (3, 0),                                                              # weak, not attested
    })
    p = by_value(proposals)
    assert p["Elton John / Kiki Dee"].confidence == "high"
    assert p["Baz / Qux"].confidence == "medium"
    assert p["Foo/Bar"].confidence == "medium"
    assert p["AC/DC"].confidence == "low"
    order = {"high": 0, "medium": 1, "low": 2}
    assert [order[x.confidence] for x in proposals] == sorted(order[x.confidence] for x in proposals)  # high first
    assert "Elton John" not in p  # no delimiter, no proposal


def test_spaced_slash_is_strong_and_bare_slash_weak():
    proposals, _, _ = suggest({"AC/DC": (1, 0), "A / B": (1, 0)})
    p = by_value(proposals)
    assert p["AC/DC"].delimiter == "weak" and p["A / B"].delimiter == "strong"


def test_strong_delimiter_keeps_weak_ones_inside_parts():
    proposals, _, _ = suggest({"Simon & Garfunkel / Foo": (1, 0)})
    assert proposals[0].parts == ["Simon & Garfunkel", "Foo"]


def test_letter_delimiters_ignore_case_and_three_parts():
    proposals, _, _ = suggest({"A FEAT. B ft. C": (1, 0)})
    assert proposals[0].parts == ["A", "B", "C"]


def test_keep_values_are_never_proposed_and_counted():
    proposals, _, stats = suggest({"AC/DC": (3, 0), "A / B": (1, 0)}, keep={"AC/DC"})
    assert [p.value for p in proposals] == ["A / B"] and stats["kept"] == 1


def test_keep_is_exact_and_case_sensitive():
    proposals, _, _ = suggest({"ac/dc": (1, 0)}, keep={"AC/DC"})
    assert len(proposals) == 1


def test_mp3_only_values_are_not_proposed_but_mp3_counts_are_shown():
    proposals, _, stats = suggest({"A / B": (0, 4), "C / D": (2, 3)})
    assert [p.value for p in proposals] == ["C / D"]
    assert (proposals[0].flac, proposals[0].mp3) == (2, 3)
    assert stats["mp3_only"] == 1


def test_mp3_files_count_as_evidence():
    proposals, _, _ = suggest({"A / B": (1, 0), "A": (0, 1), "B": (0, 1)})
    assert proposals[0].confidence == "high"


def test_unproposable_values_are_skipped_with_a_reason():
    s = Suggester("ARTIST")
    for v in (" A / B", "A / B ", "A /  / B", "A / A", "A / B\nC"):
        s.add({"ARTIST": [v]}, True)
    proposals, skipped, _ = s.run()
    assert proposals == [] and len(skipped) == 5


def test_a_value_is_counted_once_per_file():
    s = Suggester("ARTIST")
    s.add({"ARTIST": ["A / B", "A / B"]}, True)
    assert s.run()[0][0].flac == 1


def test_custom_delimiters_replace_the_defaults():
    proposals, _, _ = suggest({"A x B": (1, 0), "A / B": (1, 0)}, strong=[" x "], weak=[])
    assert [p.value for p in proposals] == ["A x B"]


def test_bad_delimiters_are_rejected():
    with pytest.raises(SuggestError):
        Suggester("ARTIST", strong=[" "])
    with pytest.raises(SuggestError):
        Suggester("ARTIST", strong=["/"], weak=["/"])


def test_load_keep(tmp_path):
    f = tmp_path / "keep.txt"
    f.write_text("# a comment\nAC/DC\n\nSimon & Garfunkel\n", encoding="utf-8")
    assert load_keep([str(f)]) == {"AC/DC", "Simon & Garfunkel"}
    with pytest.raises(SuggestError):
        load_keep([str(tmp_path / "missing.txt")])


def render(values, min_confidence="high", **kw):
    proposals, skipped, stats = suggest(values, **kw)
    buf = io.StringIO()
    write_rules(buf, "ARTIST", proposals, skipped, stats, min_confidence, [" / "], ["/"], [])
    return buf.getvalue()


def test_generated_rules_parse_and_split_idempotently():
    text = render({"Elton John / Kiki Dee": (1, 0), "Elton John": (1, 0), "Kiki Dee": (1, 0), "A / B / C": (1, 0)}, "medium")
    rules = RuleSet(parse_rules_text(text, "r"))
    _, result = rules.apply({"ARTIST": ["Elton John / Kiki Dee"]})
    assert result["ARTIST"] == ["Elton John", "Kiki Dee"]
    _, result = rules.apply({"ARTIST": ["Solo", "A / B / C"]})
    assert result["ARTIST"] == ["Solo", "A", "B", "C"]
    assert rules.apply(result)[0] == []


def test_groups_below_min_confidence_are_fully_commented_out():
    text = render({"Foo / Bar": (1, 0), "AC/DC": (1, 0)})  # both below high
    assert parse_rules_text(text, "r") == []
    assert "#@ARTIST=AC/DC\n#=ARTIST=AC\n#+ARTIST=DC" in text
    live = render({"Foo / Bar": (1, 0), "AC/DC": (1, 0)}, "medium")
    assert [g.values for g in parse_rules_text(live, "r")] == [["Foo / Bar"]]
    assert "#@ARTIST=AC/DC" in live


def test_output_is_deterministic():
    values = {"B / C": (1, 0), "A / D": (1, 0), "x/y": (1, 0)}
    assert render(values, "low") == render(dict(reversed(list(values.items()))), "low")


def test_no_candidates_gives_header_only():
    text = render({"Elton John": (1, 0)})
    assert parse_rules_text(text, "r") == [] and text.startswith("# tagutil suggest-splits")


# --- command line ------------------------------------------------------------

@pytest.fixture
def library(tmp_path, make_flac):
    lib = tmp_path / "lib"
    make_flac(lib / "1.flac", ARTIST="Elton John / Kiki Dee")
    make_flac(lib / "2.flac", ARTIST="Elton John")
    make_flac(lib / "3.flac", ARTIST="Kiki Dee")
    make_flac(lib / "4.flac", ARTIST="AC/DC")
    make_flac(lib / "5.flac", ARTIST="Foo / Bar")
    mp3 = lib / "6.mp3"
    tags = ID3()
    tags.add(TPE1(encoding=3, text=["Elton John / Kiki Dee"]))
    tags.save(str(mp3), v2_version=4)
    return lib


def run_suggest(tmp_path, lib, *extra):
    out = tmp_path / "splits.rules"
    code = main(["suggest-splits", str(lib), "--tag", "artist", "--output", str(out),
                 "--log", str(tmp_path / "s.log"), *extra])
    return code, out


def test_suggest_then_update_only_flac_end_to_end(tmp_path, library):
    code, out = run_suggest(tmp_path, library)
    assert code == 0
    text = out.read_text(encoding="utf-8")
    assert "@ARTIST=Elton John / Kiki Dee" in text and "1 MP3 not changed" in text
    assert "#@ARTIST=Foo / Bar" in text and "#@ARTIST=AC/DC" in text  # below high
    mp3_before = (library / "6.mp3").read_bytes()
    code = main(["update", str(library), "--rules", str(out), "--only", "flac", "--log", str(tmp_path / "u.log")])
    assert code == 0
    assert FLAC(str(library / "1.flac"))["ARTIST"] == ["Elton John", "Kiki Dee"]
    assert FLAC(str(library / "4.flac"))["ARTIST"] == ["AC/DC"]
    assert FLAC(str(library / "5.flac"))["ARTIST"] == ["Foo / Bar"]
    assert (library / "6.mp3").read_bytes() == mp3_before  # MP3 untouched
    # a second pass finds nothing left to propose
    code, out2 = run_suggest(tmp_path, library, "--min-confidence", "low")
    assert "@ARTIST=Elton John / Kiki Dee" not in out2.read_text(encoding="utf-8")


def test_update_without_only_would_change_the_mp3(tmp_path, library):
    _, out = run_suggest(tmp_path, library)
    main(["update", str(library), "--rules", str(out), "--log", str(tmp_path / "u.log")])
    assert ID3(str(library / "6.mp3"))["TPE1"].text == ["Elton John", "Kiki Dee"]


def test_update_only_is_recorded_in_the_log_header(tmp_path, library):
    _, out = run_suggest(tmp_path, library)
    log = tmp_path / "u.log"
    main(["update", str(library), "--rules", str(out), "--only", "mp3", "--dry-run", "--log", str(log)])
    header = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
    assert header["only"] == "mp3"
    assert not any(json.loads(l).get("path", "").endswith(".flac") for l in log.read_text().splitlines()[1:])


def test_keep_file_end_to_end(tmp_path, library):
    keep = tmp_path / "keep.txt"
    keep.write_text("AC/DC\nFoo / Bar\n", encoding="utf-8")
    _, out = run_suggest(tmp_path, library, "--keep", str(keep), "--min-confidence", "low")
    text = out.read_text(encoding="utf-8")
    assert "AC/DC" not in text.replace("# left out", "") and "Foo / Bar" not in text
    assert "2 listed in the keep file" in text


def test_protected_tags_missing_keep_and_bad_delimiters_do_not_start(tmp_path, library):
    out = tmp_path / "o.rules"
    for extra in (["--tag", "albumartist"], ["--tag", "artist", "--keep", str(tmp_path / "nope")],
                  ["--tag", "artist", "--strong", " "]):
        assert main(["suggest-splits", str(library), *extra, "--output", str(out), "--no-log"]) == 2
    assert not out.exists()


def test_suggest_splits_modifies_no_files(tmp_path, library):
    before = {p: p.read_bytes() for p in library.iterdir()}
    run_suggest(tmp_path, library, "--min-confidence", "low")
    assert before == {p: p.read_bytes() for p in library.iterdir()}


def test_unreadable_file_is_an_error_exit_1(tmp_path, library):
    (library / "bad.flac").write_bytes(b"garbage")
    code, _ = run_suggest(tmp_path, library)
    assert code == 1
