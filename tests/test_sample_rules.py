import json
from pathlib import Path

from tagutil.cli import main
from tagutil.engine import RuleSet
from tagutil.rules import parse_rules, parse_rules_text

SAMPLE = str(Path(__file__).parent / "data" / "composer.rules")


def test_owner_sample_parses_as_one_group_with_three_alternatives():
    (g,) = parse_rules(SAMPLE)
    assert g.tag == "COMPOSER" and len(g.values) == 3 and not g.is_filter
    assert g.sections[0].updates[0].value == "Johann Sebastian Bach"


def test_each_spelling_is_normalised_and_correct_spelling_is_left_alone():
    rs = RuleSet(parse_rules(SAMPLE))
    for spelling in ["J. S. Bach", "Bach, Johann Sebastian", "J. S. Bach (1685-1750)"]:
        _, result = rs.apply({"COMPOSER": [spelling]})
        assert result["COMPOSER"] == ["Johann Sebastian Bach"]
    assert rs.apply({"COMPOSER": ["Johann Sebastian Bach"]})[0] == []
    assert rs.apply({"COMPOSER": ["J. S. Bach", "Bach, Johann Sebastian"]})[1]["COMPOSER"] == ["Johann Sebastian Bach"]


def test_dry_run_on_files(tmp_path, make_flac):
    lib = tmp_path / "lib"
    make_flac(lib / "a.flac", COMPOSER="Bach, Johann Sebastian")
    make_flac(lib / "b.flac", COMPOSER="Mozart")
    log = tmp_path / "l.log"
    assert main(["update", str(lib), "--rules", SAMPLE, "--dry-run", "--log", str(log)]) == 0
    changes = [r for r in map(json.loads, log.read_text().splitlines()) if r["type"] == "change"]
    assert [(c["path"].split("/")[-1], c["old"], c["new"]) for c in changes] == [
        ("a.flac", ["Bach, Johann Sebastian"], ["Johann Sebastian Bach"])
    ]


COMPILATION = str(Path(__file__).parent / "data" / "compilation.rules")


def test_compilation_sample_parses_into_five_groups():
    groups = parse_rules(COMPILATION)
    assert [g.tag for g in groups] == ["ALBUMARTIST", "COMPOSER", "COMPOSER", "COMPOSER", "GENRE"]
    assert groups[0].sections[0].updates[0].tag == "COMPILATION"


def test_compilation_sample_changes_tags():
    rs = RuleSet(parse_rules(COMPILATION))
    _, result = rs.apply({
        "ALBUMARTIST": ["Various Artists"],
        "COMPOSER": ["Mozart, Wolfgang Amadeus (1756-1791)"],
        "GENRE": ["classical"],
    })
    assert result["COMPILATION"] == ["1"]
    assert result["COMPOSER"] == ["Wolfgang Amadeus Mozart"]
    assert result["COMPOSERSORT"] == ["Mozart, Wolfgang Amadeus"]
    assert result["GENRE"] == ["Classical"]
    # already-correct values are left alone, so a re-run changes nothing
    assert rs.apply(result)[0] == []


def test_album_artist_with_space_is_read_as_albumartist_in_rules():
    text = "@ALBUM ARTIST=VA\n&album artist=VA\n=ALBUM ARTIST=Various Artists\n"
    (g,) = parse_rules_text(text)
    assert g.tag == "ALBUMARTIST"
    assert g.sections[0].filters[0].tag == "ALBUMARTIST"
    assert g.sections[0].updates[0].tag == "ALBUMARTIST"
