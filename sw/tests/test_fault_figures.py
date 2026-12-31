"""Check the final chip's counts, and those of the dated campaign before it."""
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "verif/mutation/unnoticed/results.md"


def number(text, pattern):
    match, = re.findall(pattern, text)
    return int(match.replace(",", ""))


def campaign():
    report = REPORT.read_text()
    rows = [line.split("|")[3:-1] for line in report.splitlines()
            if re.match(r"^\| (I|R|M|D|Retry|Total) \|", line)]
    *runs, totals = [[int(field.replace(",", "")) for field in row] for row in rows]
    assert totals == list(map(sum, zip(*runs)))
    faults, invalid, caught, survivors, pending = totals
    assert faults == invalid + caught + survivors + pending

    # Only the final table classifies the survivors. The inverted output
    # timed out separately and needs its own pin mismatch to count as caught.
    review = report.split("## All hardware survivors")[1]
    harmless = [line for line in review.splitlines() if "| a |" in line]
    by_reading = sum("**RTL**" in line for line in harmless)
    missed = review.count("| b |")
    assert survivors == len(harmless) + missed + review.count("| b* |")
    assert pending == report.count("**b** on rerun with the pin stage")
    catches = caught + survivors - len(harmless) + pending
    summary = " ".join(report.split("## Campaigns")[0].replace("**", "").split())
    assert number(summary, r"([\d,]+) planted hardware faults") == faults
    assert number(summary, r"([\d,]+) do not build") == invalid
    assert number(summary, r"now catch ([\d,]+)") == catches
    assert number(summary, r"(\d+) cannot change behaviour") == len(harmless)
    assert number(summary, r"proofs support (\d+)") == len(harmless) - by_reading
    assert number(summary, r"(\d+) rely on reading the code") == by_reading
    assert number(summary, r"(\d+) change documented behaviour") == missed
    hidden = number(report, r"Time limits hid \*\*(\d+) of the")
    return {
        r"([\d,]+) hardware faults": faults,
        r"([\d,]+) do not build": invalid,
        r"Standing checks now catch ([\d,]+)": catches,
        r"([\d,]+) cannot change behaviour": len(harmless),
        r"Machine-checked proofs cover ([\d,]+)": len(harmless) - by_reading,
        r"([\d,]+) rely on reading the code": by_reading,
        r"(\d+) planted faults changed documented behaviour": missed,
        r"Time limits hid (\d+) of them": hidden,
    }


FINAL = ROOT / "verif/mutation/final"
# What the pages say about the final chip. Every time, not only once.
SAID = {
    "all": r"\b(?:all|of|Of|of the) (\d,\d{3})(?: small faults| that|, the checks| faults)",
    "caught": r"(?:caught|catch) (\d,\d{3})\b|(\d,\d{3}) caught",
    "harmless": r"\b(\d+) (?:are )?proven (?:to change nothing|harmless)",
    "unbuilt": r"\b(\d+) do not build",
}


def verdict_rows():
    return [line.split("\t") for line in (FINAL / "results.tsv").read_text().splitlines()[1:]]


def test_every_fault_has_a_verdict():
    """The list is the one the tool makes in this source. It needs the repository's history,
    which the automatic run of all software tests has and the shallow one does not."""
    sys.path[:0] = [str(FINAL), str(FINAL.parent)]
    try:
        import batches
        for commit in (batches.FROZEN, batches.BEFORE):
            if subprocess.run(["git", "cat-file", "-e", commit + "^{commit}"], cwd=ROOT, capture_output=True).returncode:
                pytest.skip("commit %s is not in this checkout" % commit[:8])
        planted = [edit for batch in batches.batches() for edit in batch]
    finally:
        del sys.path[:2]
    assert sorted(row[0] for row in verdict_rows()) == sorted(planted) and len(set(planted)) == len(planted)


def final_campaign():
    """Count the verdicts and the proofs."""
    rows = verdict_rows()
    assert len({row[0] for row in rows}) == len(rows)
    verdicts = Counter(row[1] for row in rows)
    counts = {"all": len(rows), "harmless": verdicts.pop("harmless, proven"),
              "caught": verdicts.pop("caught") + verdicts.pop("caught by a check outside the tool"),
              "unbuilt": verdicts.pop("does not build")}
    assert not verdicts, "a fault without a verdict"
    proofs = dict(line.split("\t") for line in (FINAL / "proofs.tsv").read_text().splitlines())
    assert set(proofs) == {row[0] for row in rows if row[1] == "harmless, proven" and row[2].startswith("settle.py")}
    return counts


@pytest.mark.parametrize("path", ["README.md", "STATUS.md", "docs/verification.md", "verif/mutation/final/README.md"])
def test_final_figures(path):
    page = " ".join((ROOT / path).read_text().replace("\n> ", " ").replace("**", "").split())
    counts = final_campaign()
    if path.startswith("verif"):
        table = {"all": r"\| All \| ([\d,]+) \|", "caught": r"\| Caught: a check fails \| ([\d,]+) \|",
                 "harmless": r"\| Not noticed, and proven to change nothing \| (\d+) \|",
                 "unbuilt": r"\| Does not build, so there is no chip to test \| (\d+) \|"}
        assert {k: number(page, v) for k, v in table.items()} == counts
        return
    if path == "docs/verification.md":      # the dated campaign follows under its own heading
        page = page.split("An earlier version, where faults did get through.")[0]
    for name, pattern in SAID.items():
        found = {int("".join(m.groups(default="")).replace(",", "")) for m in re.finditer(pattern, page)}
        assert found == {counts[name]}, (name, found)


def test_fault_figures():
    page = (ROOT / "docs/verification.md").read_text().replace("\n> ", " ").replace("**", "")
    page = page.split("An earlier version, where faults did get through.")[1]
    for pattern, expected in campaign().items():
        assert number(page, pattern) == expected, pattern
