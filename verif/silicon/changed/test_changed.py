"""No serial port, network or upstream instruction images needed."""
import ast
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import changed
import public_pio


def test_compare_entry(tmp_path, capsys):
    table = changed.expected(changed.BOARD.read_text())
    with pytest.raises(ValueError, match="board script"):
        changed.expected(changed.BOARD.read_text()+"\n")
    header = "# changed " + changed.digest(changed.EXPECTED.read_text())
    lines = [header] + [f"{k} {trial} {trace}" for k, (_, _, trace) in enumerate(table)
                        for trial in range(2)] + ["# done"]
    path = tmp_path/"mock.txt"
    path.write_text("\n".join(lines))
    with patch.object(sys, "argv", ["changed.py", "compare", str(path)]), pytest.raises(SystemExit) as result:
        changed.main()
    assert result.value.code == 0
    for k, pos in ((0, 0), (600, 7)):
        row = 1+2*k
        trace = table[k][2]
        value = int(trace[pos], 16) ^ 1
        lines[row] = f"{k} 0 {trace[:pos]}{value:x}{trace[pos+1:]}"
    assert changed.compare("\n".join(lines), table, header)
    output = capsys.readouterr().out
    for k in (0, 600):
        assert table[k][0]+" trial 0 tick 2 " in output
    for bad in (lines[:-1], lines+[lines[-1]], lines[1:], lines[:1]+lines[2:]):
        with pytest.raises(ValueError):
            changed.compare("\n".join(bad), table, header)


def test_run_entry(tmp_path, monkeypatch):
    path = tmp_path/"mock.txt"
    cases = [("example", (i,)) for i in range(21)]
    source = changed.BOARD.read_text()
    frozen = tmp_path/"mock.tsv"
    frozen.write_text(changed.predictions(cases, ["0"*196]*len(cases)))
    monkeypatch.setattr(changed, "EXPECTED", frozen)
    monkeypatch.setattr(changed, "COUNT", len(cases))
    monkeypatch.setattr(changed, "generate", lambda cache: cases)
    monkeypatch.setattr(sys, "argv", ["changed.py", "run", "COM9", str(path)])
    batches = []

    class Port:
        def __init__(self, port):
            assert port == "COM9"

        def execute(self, code):
            if code == source:
                return ""
            assert code.startswith("batch(")
            start, inputs = ast.literal_eval(code[5:])
            assert inputs == [c for _, c in cases[start:start+len(inputs)]]
            batches.append(start)
            return "".join(f"{i} {t} {'0'*196}\n" for i, in inputs for t in range(2))

        def close(self):
            batches.append("closed")

    monkeypatch.setattr(public_pio, "Pico", Port)
    with pytest.raises(SystemExit) as result:
        changed.main()
    assert result.value.code == 0
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        changed.main()
    assert path.read_bytes() == before and batches == [0, 20, "closed"]


@pytest.mark.parametrize("fail", [False, True])
def test_cleanup(fail):
    regs = {}
    machine = SimpleNamespace(mem32=regs, freq=lambda: 125000000,
                              disable_irq=lambda: 0, enable_irq=lambda token: None)
    env = {}
    with patch.dict(sys.modules, machine=machine), patch("time.sleep_us", create=True):
        exec(changed.BOARD.read_text(), env)
    b, sm, rst = env["B"], env["SM"], env["RST"]
    regs.update(dict.fromkeys(range(b, b+0x140, 4), 0))
    regs.update(dict.fromkeys(range(b+72, sm, 4), 0xdead))
    for i in range(4):
        for j, value in enumerate((65536, 0x1f000, 0xc0000, 0, 0, 0x14000000)):
            regs[sm+24*i+4*j] = value
    regs[rst+8] = 1024
    pins = {base+stride*i: 42 for base, stride in ((0x40014004, 8), (0x4001c004, 4))
            for i in range(1, 6)}
    regs.update(pins)
    calls = []

    def trial(c):
        calls.append(c)
        regs[b] = 1
        if fail:
            raise RuntimeError("injected")
        return "ok"

    env["trial"] = trial
    if fail:
        with pytest.raises(RuntimeError, match="injected"):
            env["batch"](0, [1])
    else:
        env["batch"](0, [1])
    assert calls == ([1] if fail else [1, 1])
    assert regs[b] == 0 and regs[rst+8192] == regs[rst+12288] == 1024
    assert pins.items() <= regs.items()
    regs[b] = 1
    with pytest.raises(ValueError, match="in use"):
        env["batch"](0, [1])
    assert regs[b] == 1


def test_the_pico_gave_every_predicted_trace(capsys):
    """The readings of December 27, 2026, against predictions made before them."""
    header = "# changed " + changed.digest(changed.EXPECTED.read_text())
    raw = (changed.HERE / "readings-2026-12-27.txt").read_text(encoding="ascii")
    assert not changed.compare(raw, changed.expected(changed.BOARD.read_text()), header)
    assert "0 of 3000 different, 0 repeat mismatches" in capsys.readouterr().out
