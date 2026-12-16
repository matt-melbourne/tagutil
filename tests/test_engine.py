import pytest

from tagutil.engine import RuleSet, mp3_problem
from tagutil.rules import parse_rules_text


def run(rules, tags):
    changes, result = RuleSet(parse_rules_text(rules)).apply(tags)
    return {c.tag: (c.old, c.new) for c in changes}, result


def test_replace_only_the_matching_value_in_place():
    ch, res = run("@COMPOSER=J. S. Bach\n=COMPOSER=Johann Sebastian Bach\n",
                  {"COMPOSER": ["Anon", "J. S. Bach", "Z"]})
    assert res["COMPOSER"] == ["Anon", "Johann Sebastian Bach", "Z"]
    assert ch == {"COMPOSER": (["Anon", "J. S. Bach", "Z"], ["Anon", "Johann Sebastian Bach", "Z"])}


def test_no_match_no_change():
    assert run("@A=1\n=A=2\n", {"A": ["3"], "B": ["1"]})[0] == {}
    assert run("@A=1\n=A=2\n", {})[0] == {}


def test_match_is_case_sensitive():
    assert run("@A=bach\n=A=X\n", {"A": ["Bach"]})[0] == {}


def test_replace_drops_duplicates():
    _, res = run("@A=1\n=A=2\n", {"A": ["1", "2"]})
    assert res["A"] == ["2"]


def test_alternatives_all_replaced_and_deduplicated():
    _, res = run("@A=x\n@A=y\n=A=z\n", {"A": ["x", "y", "w"]})
    assert res["A"] == ["z", "w"]


def test_split_artist_into_artist_and_conductor():
    ch, res = run("@ARTIST=Gardiner, Choir\n=ARTIST=Choir\n+CONDUCTOR=Gardiner\n",
                  {"ARTIST": ["Gardiner, Choir"]})
    assert res == {"ARTIST": ["Choir"], "CONDUCTOR": ["Gardiner"]}
    assert ch["CONDUCTOR"] == ([], ["Gardiner"])


def test_remove_one_value_and_remove_tag_when_last():
    _, res = run("@C=X\n-C=X\n", {"C": ["X", "Y"]})
    assert res == {"C": ["Y"]}
    _, res = run("@C=X\n-C=X\n", {"C": ["X"]})
    assert res == {}


def test_remove_all_values():
    _, res = run("@G=a\n@G=b\n-G\n", {"G": ["a", "c"], "X": ["1"]})
    assert res == {"X": ["1"]}


def test_add_is_idempotent():
    rules = "@A=1\n+B=2\n"
    ch, res = run(rules, {"A": ["1"]})
    assert res["B"] == ["2"]
    assert run(rules, {"A": ["1"], "B": ["2"]})[0] == {}


def test_rerunning_replace_changes_nothing():
    rules = "@A=1\n=A=2\n+B=3\n"
    _, res = run(rules, {"A": ["1"]})
    assert run(rules, res)[0] == {}


def test_filter_sections_first_match_wins_and_filters_need_all_to_match():
    rules = (
        "@ALBUM=GH\n&ALBUMARTIST=K\n=ALBUM=GH - K\n&ALBUMARTIST=R\n=ALBUM=GH - R\n"
        "&ALBUMARTIST=R\n=ALBUM=never\n"
    )
    assert run(rules, {"ALBUM": ["GH"], "ALBUMARTIST": ["R"]})[1]["ALBUM"] == ["GH - R"]
    assert run(rules, {"ALBUM": ["GH"], "ALBUMARTIST": ["Q"]})[0] == {}
    assert run(rules, {"ALBUM": ["GH"]})[0] == {}
    both = "@A=1\n&B=2\n&C=3\n=A=9\n"
    assert run(both, {"A": ["1"], "B": ["2"]})[0] == {}
    assert run(both, {"A": ["1"], "B": ["2"], "C": ["3"]})[1]["A"] == ["9"]


def test_groups_match_original_tags_not_earlier_results():
    _, res = run("@A=1\n=A=2\n\n@A=2\n=A=3\n", {"A": ["1"]})
    assert res["A"] == ["2"]


def test_groups_apply_in_file_order_to_one_tag():
    _, res = run("@A=1\n+B=x\n\n@C=1\n+B=y\n", {"A": ["1"], "C": ["1"]})
    assert res["B"] == ["x", "y"]


def test_input_is_not_modified():
    tags = {"A": ["1"]}
    run("@A=1\n=A=2\n", tags)
    assert tags == {"A": ["1"]}


def changes_for(rules, tags):
    ch, res = RuleSet(parse_rules_text(rules)).apply(tags)
    return ch, res


@pytest.mark.parametrize(
    "version, rules, tags, fragment",
    [
        ((2, 2, 0), "@A=1\n=A=2\n", {"A": ["1"]}, "ID3v2.2"),
        ((2, 4, 0), "@RATING=1\n=RATING=5\n", {"RATING": ["1"]}, "RATING"),
        ((2, 3, 0), "@A=1\n+A=2\n", {"A": ["1"]}, "several values"),
        ((2, 3, 0), "@DATE=1999\n=DATE=June 1999\n", {"DATE": ["1999"]}, "YYYY"),
        ((2, 4, 0), "@A=1\n+TOTALTRACKS=12\n", {"A": ["1"]}, "without TRACKNUMBER"),
    ],
)
def test_mp3_problems_are_detected(version, rules, tags, fragment):
    ch, res = changes_for(rules, tags)
    assert fragment in mp3_problem(version, ch, res)


@pytest.mark.parametrize(
    "version, rules, tags",
    [
        ((2, 4, 0), "@A=1\n+A=2\n", {"A": ["1"]}),
        ((2, 3, 0), "@A=1\n=A=2\n", {"A": ["1"]}),
        ((2, 3, 0), "@DATE=1999\n=DATE=2000-01-02\n", {"DATE": ["1999"]}),
        ((2, 4, 0), "@A=1\n+TOTALTRACKS=12\n", {"A": ["1"], "TRACKNUMBER": ["3"]}),
    ],
)
def test_mp3_changes_that_can_be_written(version, rules, tags):
    ch, res = changes_for(rules, tags)
    assert mp3_problem(version, ch, res) is None


def test_tilde_sets_a_tag_to_exactly_one_value():
    from tagutil.engine import RuleSet
    from tagutil.rules import parse_rules_text
    rs = RuleSet(parse_rules_text("@COMPOSER=Bach\n~COMPOSERSORT=Bach, J. S.\n"))
    for existing in ([], ["Old"], ["Old", "Older"], ["Bach, J. S."]):
        tags = {"COMPOSER": ["Bach"], **({"COMPOSERSORT": existing} if existing else {})}
        assert rs.apply(tags)[1]["COMPOSERSORT"] == ["Bach, J. S."]
    assert rs.apply({"COMPOSER": ["Bach"], "COMPOSERSORT": ["Bach, J. S."]})[0] == []  # idempotent
    assert rs.apply({"COMPOSER": ["Other"], "COMPOSERSORT": ["Old"]})[0] == []  # not matched


def test_tilde_on_the_matched_tag_and_with_other_updates():
    from tagutil.engine import RuleSet
    from tagutil.rules import parse_rules_text
    rs = RuleSet(parse_rules_text("@COMPOSER=Bach\n~COMPOSER=J. S. Bach\n+GENRE=Classical\n~GENRE=Baroque\n+GENRE=Organ\n"))
    _, result = rs.apply({"COMPOSER": ["Bach", "Other"], "GENRE": ["Pop"]})
    assert result == {"COMPOSER": ["J. S. Bach"], "GENRE": ["Baroque", "Organ"]}


def test_tilde_works_inside_filter_sections():
    from tagutil.engine import RuleSet
    from tagutil.rules import parse_rules_text
    rs = RuleSet(parse_rules_text("@COMPOSER=Bach\n&GENRE=Pop\n~COMPOSERSORT=A\n&GENRE=Rock\n~COMPOSERSORT=B\n"))
    assert rs.apply({"COMPOSER": ["Bach"], "GENRE": ["Rock"], "COMPOSERSORT": ["x", "y"]})[1]["COMPOSERSORT"] == ["B"]


def test_tilde_errors():
    import pytest
    from tagutil.rules import RulesError, parse_rules_text
    for text, message in [
        ("@A=1\n~B=x\n~B=y\n", "twice"),
        ("@A=1\n~B\n", "needs a value"),
        ("@A=1\n~B=\n", "needs a value"),
        ("~B=x\n", "without a preceding"),
        ("@A=1\n~B=x\n=A=2\n", "first update"),
    ]:
        with pytest.raises(RulesError) as exc:
            parse_rules_text(text)
        assert message in exc.value.errors[0], (text, exc.value.errors)
    parse_rules_text("@A=1\n~B=x\n~C=y\n+B=z\n")  # different tags, and + after ~, are fine


def test_tilde_on_disk_flac_and_mp3(tmp_path, make_flac, make_mp3):
    from mutagen.flac import FLAC
    from mutagen.id3 import ID3, TSOC
    from tagutil.cli import main
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", COMPOSER="Bach", COMPOSERSORT=["Old", "Older"])
    make_mp3(lib / "a.mp3", version=3, extra=[TSOC(encoding=3, text=["Old"])])
    rules = tmp_path / "r.rules"
    rules.write_text("@COMPOSER=Bach\n~COMPOSERSORT=Bach, J. S.\n\n@COMPOSERSORT=Old\n~COMPOSERSORT=Bach, J. S.\n")
    code = main(["update", str(lib), "--rules", str(rules), "--log", str(tmp_path / "l.log")])
    assert code == 0 and FLAC(lib / "a.flac")["COMPOSERSORT"] == ["Bach, J. S."]
    frames = ID3(lib / "a.mp3")
    assert frames["TSOC"].text == ["Bach, J. S."] and frames.version == (2, 3, 0)
