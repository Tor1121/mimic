"""docs/demo.md shows five demonstrations, their output and a picture of
each. Here they are run: each must pass by its own checks, every line it
prints must stand in the document as printed, and the pictures in the
repository must be the ones a fresh run draws."""
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sw" / "examples"))
sys.path.insert(0, str(ROOT / "docs" / "img"))

import demos        # noqa: E402
import make_waves   # noqa: E402

DOC = (ROOT / "docs" / "demo.md").read_text()
_runs = {}


def run(name):
    if name not in _runs:
        lines = []
        sim, pins, pic = demos.DEMOS[name](say=lines.append)
        _runs[name] = (lines, sim, pins, pic)
    return _runs[name]


@pytest.mark.parametrize("name", list(demos.DEMOS))
def test_the_document_shows_what_the_demo_prints(name):
    lines, _, _, _ = run(name)
    assert lines
    for line in lines:
        assert line in DOC, "docs/demo.md does not have this line of `demos.py %s`:\n%s" % (name, line)
    assert "examples/demos.py %s" % name in DOC


@pytest.mark.parametrize("name", list(demos.DEMOS))
def test_the_picture_in_the_repository_is_the_one_a_run_draws(name):
    _, _, _, pic = run(name)
    path = ROOT / "docs" / "img" / ("wave_%s.svg" % name)
    assert path.read_text() == make_waves.draw(pic), "run docs/img/make_waves.py"
    assert "img/wave_%s.svg" % name in DOC


@pytest.mark.parametrize("name", list(demos.DEMOS))
def test_a_waveform_file_is_written(name, tmp_path):
    _, sim, pins, pic = run(name)
    path = tmp_path / (name + ".vcd")
    sim.write_vcd(str(path), names=pins, clk_hz=pic.clk_hz)
    text = path.read_text()
    for signal in pins.values():
        assert " %s $end" % signal in text


def test_the_command_line(capsys):
    demos.main(["uart"])
    out = capsys.readouterr().out
    assert out.startswith("== uart: ") and out.rstrip().endswith("ok")
    with pytest.raises(SystemExit):
        demos.main(["no-such-demo"])
