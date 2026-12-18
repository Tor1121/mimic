"""The XY2-100 second attempt stopped at the supplied manuals."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SECOND = ROOT / "verif/heldout/second"


def test_xy2_stop_is_documented_without_a_replay():
    page = (ROOT / "docs/held-out-3.md").read_text()
    row, = (line for line in page.splitlines() if line.startswith("| 1 | `xy2-100` |"))
    assert "| Skipped | — |" in row
    assert "Mach-DSP" in row and "no parity is used" in row
    assert "AN00006" in row and "no parity rule" in row
    report = (SECOND / "README.md").read_text()
    assert "MACH-DSP-9021, p. 13" in report and "AN00006" in report
    assert not (SECOND / "xy2-100").exists()
    assert "/xy2-100/" not in (SECOND / "replay.tsv").read_text()
