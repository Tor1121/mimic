"""The second held-out round (docs/held-out-2.md): that the rule in the
repository is the rule on the page, and that the chip is the frozen one."""
import hashlib
import importlib.util
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
PAGE = (ROOT / "docs" / "held-out-2.md").read_text()

spec = importlib.util.spec_from_file_location("heldout_round2", ROOT / "verif" / "heldout" / "round2.py")
round2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(round2)

REGISTERED, _, RESULTS = PAGE.partition("\n## Results\n")
CLOSED = "The round is closed." in RESULTS
FROZEN = ("asm.py", "isa.py", "model.py", "store.py")


def digest(files):
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def test_the_chip_is_the_frozen_one():
    """While the round is open, the chip's sources are the ones the page
    names. Once the results are on the page the round is closed and the
    chip may change again; the results then name the same two digests."""
    named = re.findall(r"\b[0-9a-f]{64}\b", REGISTERED.partition("## The chip, frozen")[2].partition("\n## ")[0])
    assert len(named) == 2
    if CLOSED:
        for d in named:
            assert d in RESULTS, "the results do not name the frozen chip's digest " + d
        return
    src = [p for p in (ROOT / "src").glob("*") if p.is_file()]
    assert len(src) == 15                                       # "fifteen files"
    assert digest(src) == named[0], "src/ has changed while the second held-out round is open"
    assert digest(ROOT / "sw" / "mimic" / n for n in FROZEN) == named[1], \
        "the model, the store's model, the instruction set or the assembler has changed while the round is open"


def test_the_pool_on_the_page_is_what_the_rule_makes():
    names = round2.pool()
    block = re.search(r"That leaves\n32:\n\n```\n(.*?)```", PAGE, re.S).group(1).split()
    assert block == names and len(names) == 32
    assert set(round2.FIRST_ROUND) <= set(round2.first.pool()) and len(round2.first.pool()) == 40
    assert not set(names) & set(round2.FIRST_ROUND)


def test_the_first_round_s_eight_are_the_first_round_s_draw():
    """The eight taken out of the pool are what the first round's page and
    rule say were drawn, not a list typed again."""
    first_page = (ROOT / "docs" / "held-out.md").read_text()
    randomness = re.search(r"\b[0-9a-f]{64}\b", first_page.partition("\n## Results\n")[2].partition("randomness")[2]).group(0)
    assert tuple(round2.first.draw(randomness)) == round2.FIRST_ROUND


def test_the_round_on_the_page_is_the_rule_s():
    number = round2.drand_round()
    assert "round {:,}".format(number) in REGISTERED
    assert "**%s UTC**" % round2.WHEN.strftime("%Y-%m-%d %H:%M:%S") in REGISTERED
    assert round2.WHEN > round2.first.WHEN
    # the time first registered is on the page too, as the one that was given up
    assert "December 12, 20:00:00 UTC (round 34,767,412)" in REGISTERED
    assert round2.drand_round() == 34741012
    assert number == round2.first.drand_round() + int((round2.WHEN - round2.first.WHEN).total_seconds()) // 3


def test_the_draw_is_a_ranking_of_the_pool():
    a = round2.draw("00" * 32)
    b = round2.draw("ff" * 32)
    assert len(a) == len(set(a)) == 8 and set(a) <= set(round2.pool()) and a != b
    assert round2.draw("00" * 32, n=32)[:8] == a and sorted(round2.draw("00" * 32, n=32)) == round2.pool()


def test_the_brief_freezes_what_the_page_freezes():
    brief = (ROOT / "verif" / "heldout" / "BRIEF2.md").read_text()
    for name in FROZEN:
        assert "sw/mimic/" + name in brief.replace("\n  ", " ")
    assert "verif/heldout/runs2/" in brief and "docs/held-out-2.md" in brief


def test_the_results_are_the_draw_and_every_run_is_kept():
    """Once the round is closed: the eight on the page are what the rule
    draws from the randomness the page gives, each has a row with one of
    the four verdicts, and each run's report and the organiser's messages
    to it are in the repository as they were written."""
    if not CLOSED:
        assert "Not yet drawn." in RESULTS or "randomness" in RESULTS
        return
    randomness = re.search(r"\b[0-9a-f]{64}\b", RESULTS.partition("randomness")[2]).group(0)
    drawn = round2.draw(randomness)
    specs = {r[0] for r in round2.first.rows(round2.SPECS)}
    assert specs == set(drawn)
    for name in drawn:
        rows = [line for line in RESULTS.splitlines() if line.startswith("| `%s` |" % name)]
        assert len(rows) == 1, name
        assert sum(v in rows[0] for v in ("**Speaks it**", "**Speaks part of it**", "**Does not fit**", "**Not done**")) == 1, name
        run = round2.RUNS / name
        assert (run / "REPORT.md").stat().st_size > 200, name
        assert (run / "ORGANISER.md").exists(), name
