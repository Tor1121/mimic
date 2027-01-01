"""Count the December 15 protocols alongside the earlier family tables."""
from pathlib import Path
import re

from test_protocol_count import counted, rows

ROOT = Path(__file__).resolve().parents[2]
ADDITIONS = {
    "S.BUS": "test_sbus.py",
    "Servo PPM sum": "test_chosen_pulses.py",
    "SENT": "test_chosen_pulses.py",
    "ISO 7816 T=0": "test_t0.py",
    "ADB": "test_chosen_buses.py",
    "N64 Joybus": "test_chosen_buses.py",
    "HD44780": "test_hd44780.py",
}


def test_combined_protocol_counts():
    ours, others, emulator_only = counted()
    header, additions = rows("Seven families added on December 15", "The first 35 families")
    assert sorted(row[0] for row in additions) == sorted(ADDITIONS)
    for row in additions:
        evidence = f"../sw/tests/{ADDITIONS[row[0]]}"
        assert evidence in row[header.index("Model")]
        assert (ROOT / "docs" / evidence).is_file()
        assert not row[header.index("Chip")] and not row[header.index("Board")]

    assert ADDITIONS.keys().isdisjoint(ours | others | emulator_only)
    project = ours | ADDITIONS.keys()
    total = len(project | others)
    for path, occurrences in (("docs/in-depth.md", 2), ("docs/status-in-detail.md", 1),
                              ("docs/check-it-yourself.md", 1), ("docs/protocols.md", 1)):
        page = (ROOT / path).read_text()
        assert re.findall(r"\*\*(\d+) protocol families\b", page) == [str(total)] * occurrences, path
    summary = " ".join((ROOT / "docs/protocols.md").read_text().split())
    assert f"Of these, {len(project)} use programs written for this project and {len(others)} use existing Pico programs" in summary
