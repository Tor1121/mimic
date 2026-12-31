"""The example in docs/in-depth.md is run as it is printed."""
import pathlib
import re

from mimic.sim import Sim

ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_readme_example(tmp_path, monkeypatch):
    text = (ROOT / "docs/in-depth.md").read_text()
    code = re.search(r"## Try it.*?```python\n(.*?)```", text, re.S).group(1)
    monkeypatch.chdir(ROOT / "sw")                       # where the page says to be
    code = code.replace('"uart.vcd"', repr(str(tmp_path / "uart.vcd")))
    scope = {}
    exec(compile(code, "in-depth.md", "exec"), scope)
    sim = scope["sim"]
    assert isinstance(sim, Sim)
    div = 48e6 / (8 * 115200)
    wave = sim.wave(12)
    first_low = wave.index(0, wave.index(1))             # idle high, then the start bit
    bits = [wave[first_low + round((i + 0.5) * 8 * div)] for i in range(10)]
    assert bits == [0] + [(ord("A") >> i) & 1 for i in range(8)] + [1]     # start, 'A', stop: 115200 8N1
    vcd = (tmp_path / "uart.vcd").read_text()
    assert "$var wire 1 ! tx $end" in vcd
    assert vcd.splitlines()[-1] == "#%d" % (len(wave) * round(1e9 / 48e6))
