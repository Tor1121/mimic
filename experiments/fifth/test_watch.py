from watch import monitor, plateau
import sys


def test_progress():
    assert not plateau([7] * 15)
    assert not plateau([7] * 15 + [6])
    assert not plateau([0] * 16)
    assert plateau([7] + [8] * 15)


def test_rounds(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    command = 'print("[INFO DRT-0199]   Number of violations = 7.\\n" * 15)'
    reset = 'print("[INFO DRT-0195] Start 0th optimization iteration")'
    assert monitor([sys.executable, "-c", f"{command}; {reset}; {command}"]) == 0
    assert not (tmp_path / "stop.txt").exists()


def test_stop(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    command = 'print("[INFO DRT-0199]   Number of violations = 7.\\n" * 16)'
    assert monitor([sys.executable, "-c", command]) == 15
    assert "No improvement on 7" in (tmp_path / "stop.txt").read_text()
