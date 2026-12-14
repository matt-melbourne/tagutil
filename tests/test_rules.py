import pytest

from tagutil.rules import RulesError, parse_rules, parse_rules_text


def errors(text):
    with pytest.raises(RulesError) as exc:
        parse_rules_text(text, "r")
    return exc.value.errors


def test_simple_replace_group():
    (g,) = parse_rules_text("@COMPOSER=J. S. Bach\n=COMPOSER=Johann Sebastian Bach\n")
    assert (g.tag, g.values, g.is_filter, g.line) == ("COMPOSER", ["J. S. Bach"], False, 1)
    (s,) = g.sections
    assert s.filters == []
    assert [(u.kind, u.tag, u.value) for u in s.updates] == [("=", "COMPOSER", "Johann Sebastian Bach")]


def test_replace_then_add_splits_a_value():
    (g,) = parse_rules_text(
        "@ARTIST=John Eliot Gardiner, The Monteverdi Choir\n"
        "=ARTIST=The Monteverdi Choir\n"
        "+CONDUCTOR=John Eliot Gardiner\n"
    )
    assert [(u.kind, u.tag) for u in g.sections[0].updates] == [("=", "ARTIST"), ("+", "CONDUCTOR")]


def test_alternative_match_values():
    (g,) = parse_rules_text(
        "@COMPOSER=J. S. Bach\n@COMPOSER=Bach, Johann Sebastian\n@COMPOSER=J. S. Bach (1685-1750)\n"
        "=COMPOSER=Johann Sebastian Bach\n"
    )
    assert g.values == ["J. S. Bach", "Bach, Johann Sebastian", "J. S. Bach (1685-1750)"]


def test_filter_group_with_sections_in_file_order():
    (g,) = parse_rules_text(
        "@ALBUM=Greatest Hits\n&ALBUMARTIST=Lenny Kravitz\n=ALBUM=GH - LK\n"
        "&ALBUMARTIST=Robbie Williams\n=ALBUM=GH - RW\n"
    )
    assert g.is_filter and len(g.sections) == 2
    assert g.sections[0].filters[0].value == "Lenny Kravitz"
    assert g.sections[1].updates[0].value == "GH - RW"


def test_several_filters_in_one_section():
    (g,) = parse_rules_text("@A=1\n&B=2\n&C=3\n=A=4\n")
    assert [f.tag for f in g.sections[0].filters] == ["B", "C"]


def test_remove_forms():
    g1, g2 = parse_rules_text("@CONDUCTOR=X\n-CONDUCTOR=X\n\n@GENRE=a\n@GENRE=b\n-GENRE\n")
    assert (g1.sections[0].updates[0].kind, g1.sections[0].updates[0].value) == ("-", "X")
    assert g2.sections[0].updates[0].value is None


def test_values_are_exact_and_may_contain_equals_signs():
    (g,) = parse_rules_text("@Title=a = b \n=TITLE=  x=y\n")
    assert g.values == ["a = b "]  # case of the tag name is normalised, the value is not
    assert g.sections[0].updates[0].value == "  x=y"


def test_blank_and_other_lines_end_groups_and_are_ignored():
    groups = parse_rules_text("// comment\n@A=1\n=A=2\n\n# note\n@A=3\n=A=4\n")
    assert [g.values for g in groups] == [["1"], ["3"]]


def test_at_line_after_updates_starts_a_new_group_without_a_blank_line():
    groups = parse_rules_text("@A=1\n=A=2\n@A=3\n=A=4\n")
    assert len(groups) == 2


def test_crlf_bom_and_utf8(tmp_path):
    f = tmp_path / "r.txt"
    f.write_bytes("﻿@ARTIST=Dvořák\r\n=ARTIST=Antonín Dvořák\r\n".encode("utf-8"))
    (g,) = parse_rules(str(f))
    assert g.values == ["Dvořák"] and g.sections[0].updates[0].value == "Antonín Dvořák"


@pytest.mark.parametrize(
    "text, fragment",
    [
        ("=A=1\n", "without a preceding '@'"),
        ("&A=1\n", "without a preceding '@'"),
        ("@A=1\n", "has no updates"),
        ("@A=1\n&B=2\n", "no updates"),
        ("@A\n=A=1\n", "needs a value"),
        ("@A=\n=A=1\n", "needs a value"),
        ("@=1\n=A=1\n", "no tag name"),
        ("@A=1\n@B=2\n=A=3\n", "same tag"),
        ("@A=1\n=B=2\n", "can only change the tag named by '@'"),
        ("@A=1\n-B\n", "can only change the tag named by '@'"),
        ("@A=1\n@A=2\n-A=1\n", "single '@' line"),
        ("@A=1\n-A=2\n", "single '@' line"),
        ("@A=1\n+B=2\n=A=3\n", "first update"),
        ("@A=1\n-A\n=A=2\n", "first update"),
        ("@A=1\n=A=2\n&B=3\n=A=4\n", "no filters"),
        ("@A=1\n=A=\n", "needs a value"),
        ("@A=1\n+B\n", "needs a value"),
        ("@A=1\n-A=\n", "empty value"),
        ("@#AudioData=1\n=A=2\n", "not supported"),
        ("@A=1\n&#AudioChannels=2\n=A=3\n", "not supported"),
        ("@A=1\n=A=2\n\n@A=1\n=A=3\n", "duplicate"),
        ("@A=1\n@A=1\n=A=2\n", "duplicate"),
    ],
)
def test_invalid_rules_are_rejected_with_line_numbers(text, fragment):
    errs = errors(text)
    assert any(fragment in e for e in errs), errs
    assert all(e.startswith("r:") and e.split(":")[1].isdigit() for e in errs)


def test_all_problems_are_reported_once_per_group():
    errs = errors("@A=1\n=B=1\n+C\n\n@D=1\n\n@E=1\n=E=2\n\n=X=1\n")
    assert len(errs) == 3
    assert errs[0].startswith("r:2:") and errs[1].startswith("r:5:") and errs[2].startswith("r:10:")


def test_unreadable_file(tmp_path):
    with pytest.raises(RulesError):
        parse_rules(str(tmp_path / "missing.txt"))
