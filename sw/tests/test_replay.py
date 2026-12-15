"""verif/replay: the chip's Verilog given what a test gives the model.

The record of the run of December 12, 2026 over the two held-out rounds is
checked against the pages that cite it; and, where the compiled simulation
has been built (`make -C verif/replay`), a test is replayed here."""
import collections
import os
import pathlib
import re
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
REPLAY = ROOT / "verif" / "replay"
RECORD = REPLAY / "heldout-2026-12-12.tsv"
SIM = REPLAY / "obj_dir" / "Vreplay_top"


def record():
    """run -> [tests, chips, clocks, tests that differed], in the record's order."""
    runs = collections.OrderedDict()
    for line in RECORD.read_text().splitlines():
        test, chips, clocks, verdict = line.split("\t")
        kind, name = re.match(r"verif/heldout/(runs2?)/([^/]+)/test_", test).groups()
        r = runs.setdefault((kind, name), [0, 0, 0, 0])
        r[0] += 1
        r[1] += int(chips)
        r[2] += int(clocks)
        r[3] += verdict != "identical"
    return runs


def table(page):
    """The rows of the table under "Afterwards" on a round's page: name -> four numbers."""
    text = (ROOT / "docs" / page).read_text().partition("### Afterwards: the same tests with the Verilog beside the model")[2]
    rows = re.findall(r"^\| ([a-z0-9_ -]+) \| (\d+) \| ([\d,]+) \| ([\d,]+) \| (\d+) \|$", text, re.M)
    return {name: [int(x.replace(",", "")) for x in rest] for name, *rest in rows}


@pytest.mark.parametrize("page, kind", [("held-out.md", "runs"), ("held-out-2.md", "runs2")])
def test_the_tables_on_the_pages_are_the_record(page, kind):
    mine = {name: r for (k, name), r in record().items() if k == kind}
    assert len(mine) == 8
    assert sorted(mine) == sorted(p.name for p in (ROOT / "verif" / "heldout" / kind).iterdir() if p.is_dir())
    shown = table(page)
    total = shown.pop("all eight")
    assert shown == mine
    assert total == [sum(r[i] for r in mine.values()) for i in range(4)]
    assert total[3] == 0 and total[2] > 1_000_000


def test_the_run_on_the_chip_with_the_four_changes_gave_the_same_table():
    """December 13: both rounds again, on the Verilog with the four changes
    of December 12, on another machine. The pages say the table came out
    the same, line for line."""
    again = REPLAY / "heldout-2026-12-13.tsv"
    assert again.read_text() == RECORD.read_text()
    assert len(again.read_text().splitlines()) == 538


def test_the_record_is_of_every_test_and_none_differed():
    runs = record()
    assert len(runs) == 16
    assert sum(r[0] for r in runs.values()) == 538
    assert sum(r[2] for r in runs.values()) == 58_009_781
    assert all(r[3] == 0 for r in runs.values())
    # the counts of tests are those each round's page gives for its runs
    first = (ROOT / "docs" / "held-out.md").read_text()
    for name, n in (("am230x", 13), ("tdm_audio", 85), ("mcs48", 25), ("em4100", 19), ("aud", 36), ("lpc", 23)):
        assert runs[("runs", name)][0] == n
        assert re.search(r"`%s` %d(?: passed)?[,.]" % (name, n), first), name
    second = (ROOT / "docs" / "held-out-2.md").read_text()
    for name in ("sda2506", "t55xx", "maple_bus"):
        assert re.search(r"`%s` %d(?: passed)?[,.]" % (name, runs[("runs2", name)][0]), second), name


def test_the_verification_page_gives_the_two_records():
    page = (ROOT / "docs" / "verification.md").read_text()
    held = [sum(r[i] for r in record().values()) for i in range(4)]
    assert "| The 16 runs of the two held-out rounds, every test | %d | %d | %s | 0 |" % (held[0], held[1], f"{held[2]:,}") in page
    tests = chips = clocks = differed = 0
    for line in (REPLAY / "suite-2026-12-12.tsv").read_text().splitlines():
        _, c, k, verdict = line.split("\t")
        if int(c):
            tests += 1
            chips += int(c)
            clocks += int(k)
            differed += verdict != "identical"
    assert (tests, chips, clocks, differed) == (1180, 2544, 60367975, 0)
    assert "| The software suite (`sw/tests`), every test that makes a model of the chip | 1,180 | 2,544 | 60,367,975 | 0 |" in page


@pytest.mark.skipif(not SIM.exists(), reason="the replay simulation is not built (make -C verif/replay)")
def test_a_test_is_replayed_and_a_wrong_answer_is_noticed(tmp_path):
    """The SPI target's tests under the plugin: they pass and say how much
    was replayed. Then the same with a simulation that is told lies about
    what the model drove (the plugin's records with one pad turned over):
    it must fail."""
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(REPLAY), str(ROOT / "sw")]))
    env.pop("REPLAY_LOG", None)                 # (this test may itself be running under the plugin, with a record kept)
    env.pop("REPLAY_SIM", None)
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "recorder", "-p", "no:cacheprovider",
           str(ROOT / "sw" / "tests" / "test_spi_target.py"), "-k", "bytes_both_ways or one_after_the_other"]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=ROOT / "sw")
    assert r.returncode == 0, r.stdout + r.stderr
    m = re.search(r"replayed on the Verilog: 2 tests, 2 chips, (\d+) clocks", r.stdout)
    assert m and int(m.group(1)) > 1000, r.stdout
    liar = tmp_path / "liar.sh"                 # turns over pad 3 in what the model is said to have driven
    liar.write_text("#!/bin/sh\npython3 -c \"\nimport sys\nd = sys.stdin.buffer.read()\n"
                    "b = bytearray(d)\nfor i in range(10, len(b), 16):\n    b[i] ^= 8\n"
                    "sys.stdout.buffer.write(bytes(b))\n\" | %s\n" % SIM)
    liar.chmod(0o755)
    r = subprocess.run(cmd, capture_output=True, text=True, env=dict(env, REPLAY_SIM=str(liar)), cwd=ROOT / "sw")
    assert r.returncode != 0 and "the Verilog differs from the model" in r.stdout, r.stdout
