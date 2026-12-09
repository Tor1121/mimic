"""The held-out round (docs/held-out.md): that the rule in the repository
is the rule on the page, and that the chip is the frozen one."""
import hashlib
import importlib.util
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
PAGE = (ROOT / "docs" / "held-out.md").read_text()

spec = importlib.util.spec_from_file_location("heldout_pool", ROOT / "verif" / "heldout" / "pool.py")
pool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pool)


def test_the_chip_is_the_frozen_one():
    def digest(files):
        h = hashlib.sha256()
        for p in sorted(files):
            h.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
        return h.hexdigest()
    assert digest(p for p in (ROOT / "src").glob("*") if p.is_file()) in PAGE, \
        "src/ has changed while the held-out round is open"
    assert digest(ROOT / "sw" / "mimic" / n for n in ("asm.py", "isa.py", "model.py")) in PAGE, \
        "the model, the instruction set or the assembler has changed while the held-out round is open"


def test_the_pool_on_the_page_is_what_the_rule_makes():
    names = pool.pool()
    block = re.search(r"That leaves 40:\n\n```\n(.*?)```", PAGE, re.S).group(1).split()
    assert block == names and len(names) == 40
    every = pool.rows(pool.SNAPSHOT)
    logic = [r for r in every if r[1] == "logic"]
    util = [r for r in logic if "Util" in r[2].split(",")]
    assert (len(every), len(logic), len(util), len(pool.touched())) == (131, 68, 7, 21)       # the page's four numbers
    assert all(name in {r[0] for r in logic} for name in pool.touched())                      # nothing is dropped twice
    assert not set(pool.touched()) & {r[0] for r in util}
    assert pool.SIGROK_COMMIT[:7] in PAGE


def test_every_dropped_protocol_names_something_that_exists():
    for name, where in pool.touched().items():
        files = re.findall(r"sw/examples/[a-z0-9_]+\.pio|docs/protocols\.md", where)
        files += ["sw/examples/" + f for f in re.findall(r"(?<![/\w])([a-z0-9_]+\.pio)", where)]
        assert files or "official" in where or "Pico-PIO-USB" in where or "Debug Probe" in where, name
        for f in set(files):
            assert (ROOT / f).exists(), (name, f)


def test_the_draw_is_a_ranking_by_hash_and_nothing_else():
    r = "c7fcca7d93e4541866ab8ba44cd6b9a4038a0643be2667731e1a5904bdca7f6c"       # some other round's randomness
    drawn = pool.draw(r)
    key = lambda name: hashlib.sha256((r + ":" + name).encode()).hexdigest()   # noqa: E731
    assert len(drawn) == 8 and drawn == sorted(pool.pool(), key=key)[:8]
    assert pool.draw(r.upper()) == drawn
    assert pool.draw("0" * 64) != drawn


def test_the_round_named_on_the_page():
    """Round 33,346,612 of the same chain was at 2026-10-24 12:00:00 UTC
    (a draw another entry published): the arithmetic gives it back."""
    import datetime
    then = datetime.datetime(2026, 10, 24, 12, 0, 0, tzinfo=datetime.timezone.utc)
    assert pool.drand_round(then) == 33346612
    assert pool.drand_round(then + datetime.timedelta(seconds=1)) == 33346613
    assert "{:,}".format(pool.drand_round()) in PAGE and "2026-12-10 12:00:00 UTC" in PAGE
