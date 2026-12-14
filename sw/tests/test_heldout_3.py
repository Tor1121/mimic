"""The third held-out round (docs/held-out-3.md): that the rule in the
repository is the rule on the page, and that the chip is the frozen one."""
import hashlib
import importlib.util
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
PAGE = (ROOT / "docs" / "held-out-3.md").read_text()

spec = importlib.util.spec_from_file_location("heldout_round3", ROOT / "verif" / "heldout" / "round3.py")
round3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(round3)
second = round3.second

REGISTERED, _, RESULTS = PAGE.partition("\n## Results\n")
CLOSED = "The round is closed." in RESULTS
FROZEN = ("asm.py", "isa.py", "model.py", "store.py")
VERDICTS = ("**Speaks it**", "**Speaks part of it**", "**Does not fit**", "**Not done**")


def digest(files):
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def verilog():
    """The chip's own Verilog: not the memory block's model, and not the
    build's settings, which the page leaves free."""
    return [p for p in (ROOT / "src").glob("*")
            if p.suffix in (".v", ".vh") and not p.name.startswith("RM_")]


def test_the_chip_is_the_frozen_one():
    """While the round is open, the chip's Verilog and the four files that
    say what a program means are the ones the page names. Once the results
    are on the page the round is closed and the chip may change again; the
    results then name the same two digests."""
    named = re.findall(r"\b[0-9a-f]{64}\b", REGISTERED.partition("## The chip, frozen")[2].partition("\n## ")[0])
    assert len(named) == 2
    if CLOSED:
        for d in named:
            assert d in RESULTS, "the results do not name the frozen chip's digest " + d
        return
    assert len(verilog()) == 11                                 # "eleven files"
    assert digest(verilog()) == named[0], "the Verilog in src/ has changed while the third held-out round is open"
    assert digest(ROOT / "sw" / "mimic" / n for n in FROZEN) == named[1], \
        "the model, the store's model, the instruction set or the assembler has changed while the round is open"


def test_the_pool_on_the_page_is_what_the_rule_makes():
    names = round3.pool()
    block = re.search(r"That leaves 23:\n\n```\n(.*?)```", PAGE, re.S).group(1).split()
    assert block == names and len(names) == 23
    assert len(second.pool()) == 32 and set(names) < set(second.pool())
    assert not set(names) & set(round3.SECOND_ROUND) and not set(names) & set(second.FIRST_ROUND)


def test_the_second_round_s_eight_are_the_second_round_s_draw():
    """The eight taken out of the pool are what the second round's page
    and rule say were drawn, not a list typed again."""
    results = (ROOT / "docs" / "held-out-2.md").read_text().partition("\n## Results\n")[2]
    randomness = re.search(r"\b[0-9a-f]{64}\b", results.partition("randomness")[2]).group(0)
    assert tuple(second.draw(randomness)) == round3.SECOND_ROUND


def test_what_was_taken_out_since_has_a_program_here_and_is_named_on_the_page():
    """A name leaves the pool only for a reason that can be looked at: the
    program that was written for it."""
    out = round3.worked_on_since()
    assert sorted(out) == ["mdio"]
    assert set(out) <= set(second.pool()) - set(round3.SECOND_ROUND)
    for name in out:
        assert (ROOT / "sw" / "examples" / (name + ".pio")).exists()
        assert "`%s`" % name in REGISTERED.partition("## The pool")[2].partition("\n## ")[0]
        # and nothing of it sits among the round's runs
        assert not (round3.RUNS / name).exists()


def test_nothing_in_the_pool_has_a_program_here_before_the_round():
    """The other side of the same rule: while the round is open, no name of
    the pool has a program among the examples or a driver beside them."""
    if CLOSED:
        return
    for name in round3.pool():
        assert not (ROOT / "sw" / "examples" / (name + ".pio")).exists(), name
        assert not (ROOT / "sw" / "mimic" / "drivers" / (name + ".py")).exists(), name


def test_every_name_of_the_pool_has_one_specification():
    """The page says the registration counts only with a specification
    named for every protocol: one row each, an address that is an address,
    and what the document is."""
    rows = second.first.rows(round3.SPECS)
    assert sorted(r[0] for r in rows) == round3.pool()
    for name, address, what in rows:
        assert re.fullmatch(r"https://\S+", address), name
        assert len(what) > 30, name
    # the page's count of copies kept by somebody else is the list's
    assert sum("copy" in what for _, _, what in rows) == 7
    assert "Seventeen of the 23" in " ".join(REGISTERED.split())
    assert "seven of them in somebody else's copy" in " ".join(REGISTERED.split())


def test_the_brief_freezes_what_the_page_freezes():
    brief = (ROOT / "verif" / "heldout" / "BRIEF3.md").read_text()
    flat = brief.replace("\n  ", " ")
    for name in FROZEN:
        assert "sw/mimic/" + name in flat
    assert "`src/`" in flat and "Do not change any existing file" in flat
    assert "verif/heldout/runs3/" in brief and "docs/held-out-3.md" in brief
    assert "Do not read the decoder's source" in flat
    assert "say so and stop" in flat
    assert "git config user.name Codex" in brief        # the writer's commits carry the tool's name and nobody else's
    # the brief is the same for every protocol: it names none of them
    for name in round3.pool():
        assert not re.search(r"\b%s\b" % re.escape(name), brief), name


def test_every_task_starts_with_the_same_text_but_for_its_name_and_its_specification():
    """What the owner pastes is printed by the rule, so nobody words a
    task by hand: the name, the specification of the list, the command,
    and the pointer to the brief."""
    rows = {r[0]: r for r in second.first.rows(round3.SPECS)}
    shapes = set()
    for name in round3.pool():
        text = round3.task(name)
        _, address, what = rows[name]
        assert text.startswith("Held-out round 3, protocol: %s\nSpecification: %s\n(%s)\n" % (name, address, what))
        assert "verif/heldout/BRIEF3.md" in text and "git config user.name Codex" in text
        assert "heldout3/%s origin/main" % name in text
        shapes.add(text.replace(what, "W").replace(address, "A").replace(name, "N"))
    assert len(shapes) == 1
    try:
        round3.task("mdio")
    except ValueError:
        pass
    else:
        raise AssertionError("a task was printed for a name that is not in the pool")


def test_the_brief_tells_the_writer_of_what_the_chip_gained_no_more_than_the_pages_do():
    """The brief may say that a thing exists and where it is described. It
    may not say when to use it."""
    brief = (ROOT / "verif" / "heldout" / "BRIEF3.md").read_text()
    for word in ("should use", "best", "recommend", "hint"):
        assert word not in brief.lower(), word


def test_the_results_are_the_whole_pool_and_every_run_is_kept():
    """Once the round is closed: every name of the pool has one row with
    one of the four verdicts, and each run's report and the organiser's
    messages to it are in the repository as they were written. Nothing of
    the pool is left out, whatever its result."""
    if not CLOSED:
        assert "Not yet run." in RESULTS or "| `" in RESULTS
        return
    for name in round3.pool():
        rows = [line for line in RESULTS.splitlines() if line.startswith("| `%s` |" % name)]
        assert len(rows) == 1, name
        assert sum(v in rows[0] for v in VERDICTS) == 1, name
        run = round3.RUNS / name
        assert (run / "REPORT.md").stat().st_size > 200, name
        assert (run / "ORGANISER.md").exists(), name
