"""Keep non-blind results separate and check the page against the runs."""
from collections import defaultdict
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
HELD = ROOT / "verif/heldout"
SECOND = HELD / "second"
HEADING = "## Second attempts with knowledge of the first results"


def original_gaps():
    wanted = {}
    for number, suffix in enumerate(("", "-2", "-3"), 1):
        page = (ROOT / "docs" / f"held-out{suffix}.md").read_text()
        original = page.partition(HEADING)[0].split("\n## Results\n")[1]
        for name in re.findall(r"^\| `([\w-]+)` \| \*\*(?:Speaks part of it|Not done)\*\* \|",
                               original, re.M):
            wanted[name] = number

    return wanted


def test_second_attempts_match_the_reports_and_replay():
    wanted = original_gaps()
    page = (ROOT / "docs/held-out-3.md").read_text()
    section = page.split(HEADING)[1].split("\n## ")[0]
    assert "non-blind second attempt" in section and "excluded from the" in section
    assert "71f4514" in section and "HTTP 403" in section
    rows = [line.strip("| ").split(" | ") for line in section.splitlines()
            if re.match(r"^\| \d+ \|", line)]
    assert len(rows) == len(wanted) == 9
    assert {name.strip("`"): int(n) for n, name, *_ in rows} == wanted

    skipped = re.findall(r"^\| ([a-z][a-z0-9_-]*) \| ([^|]+) \| ([^|]+) \|$",
                         (SECOND / "README.md").read_text(), re.M)
    unavailable = {}
    for name, document, host in skipped:
        suffix = "" if wanted[name] == 1 else str(wanted[name])
        specs = (HELD / f"specs{suffix}.tsv").read_text()
        assert f"{name}\thttps://{host}/" in specs
        unavailable[name] = document

    cases = defaultdict(set)
    for line in (SECOND / "replay.tsv").read_text().splitlines():
        node, chips, clocks, result = line.split("\t")
        path, case = node.split("::")
        name = (ROOT / path).relative_to(SECOND).parts[0]
        assert (ROOT / path).is_file() and case not in cases[name]
        assert int(chips) > 0 and int(clocks) > 0 and result == "identical"
        cases[name].add(case)
    assert set(cases) == wanted.keys() - unavailable.keys()

    for _, protocol, verdict, count, detail in rows:
        name = protocol.strip("`")
        if name in unavailable:
            assert (verdict, count) == ("Skipped", "—")
            assert detail.startswith(unavailable[name])
            continue
        assert int(count) == len(cases[name])
        report = (SECOND / name / "REPORT.md").read_text()
        if name == "ir_irmp":
            codes = re.findall(r"^\| [^|]+ \| (Read[^|]*|Unread|Cannot write) \|", report, re.M)
            read = sum(c.startswith("Read") for c in codes)
            again = codes.count("Read again")
            assert verdict == "Speaks part of it"
            assert f"{read} of {len(codes)} codes, including the original {again}" in detail
            assert again == sum(case.startswith("test_baseline[") for case in cases[name])
        else:
            summary = report.split("\n\n")[1]
            assert summary.startswith(f"**{verdict}**")
            assert detail.startswith(summary.split(". ", 1)[1])
