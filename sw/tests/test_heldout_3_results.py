"""The third held-out round's results (docs/held-out-3.md, "Results"): that
the numbers and names on the page are those of the runs, of the judge
task's table and of the replay's record, which are all in the repository."""
import collections
import csv
import importlib.util
import pathlib
import re

from mimic.asm import assemble

ROOT = pathlib.Path(__file__).resolve().parents[2]
RESULTS = (ROOT / "docs" / "held-out-3.md").read_text().partition("\n## Results\n")[2]
RUNS = ROOT / "verif" / "heldout" / "runs3"
JUDGE = ROOT / "verif" / "heldout" / "judge3" / "results.tsv"
RECORD = ROOT / "verif" / "replay" / "heldout3-2026-12-14.tsv"

spec = importlib.util.spec_from_file_location("heldout_round3_again", ROOT / "verif" / "heldout" / "round3.py")
round3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(round3)
POOL = round3.pool()
VERDICTS = ("Speaks it", "Speaks part of it", "Does not fit", "Not done")
WORDS = {0: "none", 1: "one", 3: "three", 19: "nineteen"}


def rows():
    """name -> the cells of its row in the table "The 23"."""
    out = {}
    for line in RESULTS.splitlines():
        m = re.match(r"\| `([a-z0-9_]+)` \|", line)
        if m:
            out[m.group(1)] = [c.strip() for c in line.strip("|").split("|")]
    return out


def verdict(cells):
    return cells[1].strip("*")


def judge():
    return {r["run"]: r for r in csv.DictReader(JUDGE.open(), delimiter="\t")}


def test_every_run_is_kept_as_five_files():
    """What a task delivered (report, program, driver, test) and the
    organiser's note, and nothing else."""
    assert sorted(p.name for p in RUNS.iterdir()) == POOL
    for name in POOL:
        assert sorted(p.name for p in (RUNS / name).iterdir()) == sorted(
            ["ORGANISER.md", "REPORT.md", "driver.py", name + ".pio", "test_%s.py" % name]), name


def test_the_sentence_counts_the_rows():
    table = rows()
    assert sorted(table) == POOL
    count = collections.Counter(verdict(c) for c in table.values())
    assert set(count) <= set(VERDICTS)
    flat = " ".join(RESULTS.split())
    assert "Of the 23, %s speak the protocol, %s speak part of it and %s was not done. None was shown not to fit." % (
        WORDS[count["Speaks it"]], WORDS[count["Speaks part of it"]], WORDS[count["Not done"]]) in flat
    assert count["Does not fit"] == 0
    # the three rounds side by side: this round's column
    for label, n in (("Speaks it", count["Speaks it"]), ("Speaks part of it", count["Speaks part of it"])):
        assert re.search(r"^\| %s \| 4 \| 7 \| %d \|$" % (label, n), RESULTS, re.M) or \
            re.search(r"^\| %s \| 3 \| 1 \| %d \|$" % (label, n), RESULTS, re.M), label
    assert "that 30 came back read by somebody else's decoder and 7 read in part" in flat
    assert 4 + 7 + count["Speaks it"] == 30 and 3 + 1 + count["Speaks part of it"] == 7


def test_every_writer_claimed_the_verdict_its_row_has():
    """The page says so. The claims are in each report's first lines and in
    the judge task's table."""
    assert "Every writer claimed the verdict its row has." in " ".join(RESULTS.split())
    table, judged = rows(), judge()
    for name in POOL:
        mine = verdict(table[name])
        assert judged[name]["claimed_verdict"].lower().startswith(mine.lower()), name
        head = " ".join((RUNS / name / "REPORT.md").read_text().split()[:60])
        claimed = [v for v in VERDICTS if v.lower() in head.lower()]
        # "Speaks it" is not inside "Speaks part of it", so at most one of the four is found
        assert claimed == [mine], (name, claimed)


def test_the_programs_have_the_sizes_the_table_gives():
    """Every program a row names, with the number of instructions after it,
    assembles to that many words from the run's own file."""
    table = rows()
    seen = 0
    for name in POOL:
        sizes = {n: len(p.instructions) for n, p in assemble((RUNS / name / (name + ".pio")).read_text()).items()}
        assert max(sizes.values()) <= 32
        cell = table[name][3]
        named = re.findall(r"`([a-z0-9_]+)` (\d+)", cell)
        assert named, name
        for prog, n in named:
            assert sizes[prog] == int(n), (name, prog)
            seen += 1
        if name == "sdq":                       # "(32, 29, 25, 31, 18 and 21)": the six programs of the memory
            six = [int(x) for x in re.search(r"\(([\d, and]+)\)", cell).group(1).replace("and", ",").split(",") if x.strip()]
            assert six == [sizes[p] for p in ("sdq_command", "sdq_address", "sdq_select", "sdq_reply", "sdq_check", "sdq_buffer")]
    assert seen >= 30


def test_the_judge_tasks_numbers_are_its_tables():
    judged = judge()
    assert sorted(judged) == POOL
    total = {k: sum(int(r[k]) for r in judged.values()) for k in ("passed", "failed", "xfailed", "skipped")}
    assert total == {"passed": 184, "failed": 0, "xfailed": 6, "skipped": 0}
    assert {n: int(r["xfailed"]) for n, r in judged.items() if int(r["xfailed"])} == {"caliper": 3, "cjtag": 3}
    flat = " ".join(RESULTS.split())
    assert "**184 tests passed, six failed as their runs say they do**" in flat
    assert "184 passed and the same six failed as expected" in flat
    # its own planted fault in every run: refused in all, by the decoder's comparison in five
    assert all(r["extra_check"].startswith("refused, ") for r in judged.values())
    by_decoder = sorted(n for n, r in judged.items()
                        if " decoder " in r["extra_check"] and "after decoder equality" not in r["extra_check"])
    assert by_decoder == ["dsi", "ir_sirc", "pjdl", "qi", "stepper_motor"]
    assert "all 23 were refused, five by the decoder's comparison and eighteen by" in flat
    assert all(r["fits"].lower().startswith("yes") for r in judged.values())


def record():
    runs = collections.OrderedDict()
    for line in RECORD.read_text().splitlines():
        test, chips, clocks, result = line.split("\t")
        name = re.match(r"verif/heldout/runs3/([^/]+)/test_", test).group(1)
        r = runs.setdefault(name, [0, 0, 0, 0])
        r[0] += 1
        r[1] += int(chips)
        r[2] += int(clocks)
        r[3] += result != "identical"
    return runs


def test_the_replays_table_is_its_record():
    mine = record()
    assert sorted(mine) == POOL
    text = RESULTS.partition("### The same tests with the Verilog beside the model")[2].partition("\n### ")[0]
    shown = {name: [int(x.replace(",", "")) for x in rest]
             for name, *rest in re.findall(r"^\| ([a-z0-9_ ]+) \| (\d+) \| ([\d,]+) \| ([\d,]+) \| (\d+) \|$", text, re.M)}
    total = shown.pop("all 23")
    assert shown == dict(mine)
    assert total == [sum(r[i] for r in mine.values()) for i in range(4)] == [190, 223, 55_620_948, 0]
    assert "| The 23 runs of the third held-out round, every test (December 14) | 190 | 223 | 55,620,948 | 0 |" in (
        ROOT / "docs" / "verification.md").read_text()
    # the judge task's replay, on its own machine, counted the same
    judged = judge()
    for name, (tests, chips, clocks, bad) in mine.items():
        r = judged[name]
        assert (int(r["replay_tests"]), int(r["replay_chips"]), int(r["replay_clocks"]), int(r["differences"])) == (
            tests, chips, clocks, bad), name


def test_each_note_has_the_text_that_started_the_task():
    """ORGANISER.md quotes, whole, what the owner pasted: the text the rule
    prints for the name. The two runs whose specification was replaced have
    the third task's text as well, with the new address."""
    def quoted(text):
        return "\n".join("> " + line if line else ">" for line in text.rstrip("\n").split("\n"))
    for name in POOL:
        note = (RUNS / name / "ORGANISER.md").read_text()
        assert quoted(round3.task(name)) in note, name
        if name == "swim":      # its writer asked the owner one thing, after its commit; the note says so
            assert "## Messages after the start\n\nNone from the organising session." in note
            assert "whether it might open its pull request" in note and "commit `0903c6b` at 06:19" in note
            continue
        assert "## Messages after the start\n\nNone." in note, name
    for name, address in (("miller", "https://www.ti.com/lit/an/snla028/snla028.pdf"),
                          ("ir_rc6", "https://www.mikrocontroller.net/articles/IRMP_-_english")):
        note = (RUNS / name / "ORGANISER.md").read_text()
        assert "> Specification: " + address in note
        assert "## The text that started the third task, whole" in note
        assert address in RESULTS or address.rsplit("/", 1)[-1] in RESULTS or name in RESULTS


def test_what_was_used_names_runs_whose_own_files_use_it():
    """The lists under "What was used of what the chip has": a run is named
    for a mechanism only if its driver or its report names it, and the
    nine named as using none have a driver that names none."""
    section = RESULTS.partition("### What was used of what the chip has")[2].partition("\n### ")[0]
    flat = " ".join(section.split())

    def listed(after):
        part = flat.partition(after)[2]
        return re.findall(r"`([a-z0-9_]+)`", part.partition(")")[0])

    def found(name, pattern, files=("driver.py", "REPORT.md")):
        return any(re.search(pattern, (RUNS / name / f).read_text()) for f in files)

    stream, look, write = r"(?i)stream_[tr]x", r"\bLOOK\b|look_?up", r"\bWRITES\b|addressed"
    streams = listed("ten runs (")
    assert len(streams) == 10 and all(found(n, stream, ("driver.py",)) for n in streams), streams
    looking = listed("six runs (")
    assert len(looking) == 6 and all(found(n, look) for n in looking), looking
    writing = listed("five runs (")
    assert len(writing) == 5 and all(found(n, write) for n in writing), writing
    none = listed("Nine runs used none of the store and missed nothing (")
    assert len(none) == 9
    for n in none:
        assert not found(n, stream + r"|\bLOOK\b|\bWRITES\b", ("driver.py",)), n
    assert sorted(set(streams) | set(looking) | set(writing) | set(none)) == POOL
    assert not set(none) & (set(streams) | set(looking) | set(writing))
