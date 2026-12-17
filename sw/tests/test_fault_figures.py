"""Check the current chip's counts separately from the dated campaigns."""
from pathlib import Path
import re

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


@pytest.mark.parametrize("path", ["README.md", "STATUS.md", "docs/verification.md"])
def test_fault_figures(path):
    page = (ROOT / path).read_text().replace("\n> ", " ").replace("**", "")
    for pattern, expected in campaign().items():
        assert number(page, pattern) == expected, pattern
