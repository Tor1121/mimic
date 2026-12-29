"""The organiser's script, rehearsed with the practice pair instead of the sealed files."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import invented  # noqa: E402

SIGNATURE = "ab" * 48
NUMBER = {"round": 1, "signature": SIGNATURE, "randomness": sha256(bytes.fromhex(SIGNATURE)).hexdigest()}


def archive(path, directory, prefix=""):
    with ZipFile(path, "w") as z:
        for f in sorted(directory.iterdir()):
            if f.is_file():
                z.write(f, prefix + f.name)
    return path


def test_the_forty():
    levels = [level for _, level in invented.SHEETS.values()]
    assert [levels.count(x) for x in ("easy", "medium", "hard")] == [10, 16, 14]
    assert sorted(invented.SHEETS) == [*range(1, 27), *range(41, 55)]
    assert len({name for name, _ in invented.SHEETS.values()}) == 40


def test_the_page_has_every_name_and_hash():
    page = (HERE.parents[1] / "docs" / "invented.md").read_text()
    for name, _ in invented.SHEETS.values():
        assert name in page
    for name, value in invented.SEALED.items():
        assert re.search(rf"{re.escape(name)}.*{value}", page)


def test_another_archive_is_refused(tmp_path):
    other = archive(tmp_path / "sheets-v3.zip", HERE / "practice" / "sheets")
    with pytest.raises(ValueError, match="not the announced"):
        invented.opened(other, "sheets-v3.zip")


def test_nothing_runs_before_it_is_filled_in(monkeypatch):
    monkeypatch.setattr(invented, "BASE", None)
    monkeypatch.setattr(invented, "ROUND", None)
    with pytest.raises(ValueError, match="BASE"):
        invented.base()
    with pytest.raises(ValueError, match="ROUND"):
        invented.beacon(NUMBER)


def test_the_public_number(monkeypatch):
    monkeypatch.setattr(invented, "ROUND", 1)
    assert invented.beacon(NUMBER) == NUMBER["randomness"]
    for wrong in ({"round": 2}, {"signature": "cd" * 48}, {"randomness": "0" * 64}, {"signature": ""}):
        with pytest.raises(ValueError):
            invented.beacon({**NUMBER, **wrong})
    soon = datetime.now(timezone.utc) + timedelta(hours=1)
    monkeypatch.setattr(invented, "ROUND", int(soon.timestamp() - 1692803367) // 3 + 1)
    with pytest.raises(ValueError, match="future"):
        invented.beacon({**NUMBER, "round": invented.ROUND})


def test_the_runs_follow_from_the_number():
    one, two = invented.runs("a" * 64, 7), invented.runs("a" * 64, 8)
    assert one == invented.runs("a" * 64, 7) != two and one != invented.runs("b" * 64, 7)
    assert [mode for mode, _, _ in one] == list(invented.MODES)
    assert len({seed for _, seed, _ in one}) == 5 and all(0 <= phase <= 20 for _, _, phase in one)


@pytest.fixture
def practice(monkeypatch, tmp_path):
    """Practice Lane takes the place of the 40."""
    monkeypatch.setattr(invented, "SHEETS", {1: ("Practice Lane", "easy")})
    sheets = archive(tmp_path / "s.zip", HERE / "practice" / "sheets", "sheets/")
    hidden = archive(tmp_path / "h.zip", HERE / "practice" / "hidden", "hidden/")
    monkeypatch.setattr(invented, "SEALED", {
        "sheets-v3.zip": sha256(sheets.read_bytes()).hexdigest(),
        "sheets-hard2.zip": sha256(sheets.read_bytes()).hexdigest(),
        "hidden-v3.zip": sha256(hidden.read_bytes()).hexdigest()})
    return sheets, hidden


def test_a_package(practice, monkeypatch, tmp_path):
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True).stdout.strip()
    monkeypatch.setattr(invented, "BASE", head)
    invented.pack(practice[0], practice[0], tmp_path / "out")
    with ZipFile(tmp_path / "out" / "01_Practice_Lane.zip") as z:
        assert sorted(z.namelist()) == ["01_Practice_Lane.txt", "BRIEF.md", "INTERFACE.txt", "mimic.zip"]
        brief = z.read("BRIEF.md").decode()
    assert brief.startswith("# Program number 01: Practice Lane\n") and "{" not in brief


def test_the_package_for_the_rehearsal_holds_no_solution(tmp_path):
    invented.rehearse("HEAD", tmp_path / "r.zip")
    with ZipFile(tmp_path / "r.zip") as z:
        assert "{" not in z.read("BRIEF.md").decode()
        (tmp_path / "mimic.zip").write_bytes(z.read("mimic.zip"))
    names = ZipFile(tmp_path / "mimic.zip").namelist()
    assert "mimic/verif/invented/rehearsal/ridge.py" in names and "mimic/verif/invented/play.py" in names
    assert not [n for n in names if "/rehearsal/lane" in n or "/practice/hidden/" in n]


def deliver(path, source):
    with ZipFile(path, "w") as z:
        z.writestr("01/candidate.py", source)


def test_the_rehearsed_delivery_counts_as_alone(practice, monkeypatch, tmp_path):
    monkeypatch.setattr(invented, "MODES", ("min",))
    hidden = invented.unpack(practice[1], "hidden-v3.zip", tmp_path / "x")
    deliver(tmp_path / "00.zip", (HERE / "rehearsal" / "lane_alone.py").read_text())
    assert invented.score(NUMBER["randomness"], hidden, tmp_path / "00.zip", 1) == (["pass"], True)


def test_a_score(practice, monkeypatch, tmp_path):
    monkeypatch.setattr(invented, "MODES", ("max",))
    hidden = invented.unpack(practice[1], "hidden-v3.zip", tmp_path / "x")
    good, silent, crash, empty = (tmp_path / n for n in ("good", "silent", "crash", "empty"))
    deliver(good, (HERE / "rehearsal" / "lane.py").read_text())
    deliver(silent, "ALONE = True\ndef setup(desk): pass\ndef serve(desk): pass\n")
    deliver(crash, "def setup(desk): pass\ndef serve(desk): desk.host.bus.read(13)\n")
    with ZipFile(empty, "w") as z:
        z.writestr("REPORT.md", "nothing")
    number = NUMBER["randomness"]
    assert invented.score(number, hidden, good, 1) == (["pass"], False)
    results, alone = invented.score(number, hidden, silent, 1)
    assert alone and results != ["pass"]
    assert invented.score(number, hidden, crash, 1) == (["the candidate stopped"], False)
    assert invented.score(number, hidden, empty, 1) == (["no candidate.py"], False)


def test_a_changed_delivery_is_noticed(practice, monkeypatch, tmp_path):
    monkeypatch.setattr(invented, "HERE", tmp_path)
    deliver(tmp_path / "01.zip", "x = 1\n")
    (tmp_path / "deliveries.tsv").write_text(f"01\tPractice Lane\t{invented.deliveries(tmp_path)[1]}\n")
    assert invented.deliveries(tmp_path) == invented.registered()
    deliver(tmp_path / "01.zip", "x = 2\n")
    assert invented.deliveries(tmp_path) != invented.registered()
    (tmp_path / "01.zip").unlink()
    with pytest.raises(ValueError, match="no delivery"):
        invented.deliveries(tmp_path)
