"""Check a repeating state, not just a long wait. Compare settled falling edges."""
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[2] / "src"


def snapshots(path):
    # All scalar/vector state inside the core, including every generated
    # IMEM and FIFO register. The only reg array is the store memory,
    # checked separately by the write-enable assertion in the testbench.
    state = {}
    clock = None
    for line in path.read_text().splitlines():
        if line.startswith("$var "):
            _, kind, _, key, name, *_ = line.split()
            if name == "clk" and clock is None:
                clock = key
            if kind == "reg":
                state[key] = None
        elif line.startswith("#"):
            if clock and state.get(clock) == "0":
                yield tuple(state.values())
        elif line.startswith("b"):
            bits, key = line[1:].split()
            if key in state:
                state[key] = bits
        elif line.startswith(("0", "1", "x", "z")):
            key = line[1:]
            if key == clock or key in state:
                state[key] = line[0]


with TemporaryDirectory() as work:
    files = [SRC / f"mimic_{m}.v" for m in "core sm fifo cfg seq crc mrx store".split()]
    subprocess.run(["iverilog", "-g2012", "-I", SRC, "-s", "starvation", "-o", "sim",
                    HERE / "starvation.sv", *files], cwd=work, check=True)
    result = subprocess.check_output(["vvp", "sim"], cwd=work, text=True)
    print(result)
    assert re.findall(r"service\s+(\d)", result)[:4] == ["0", "1", "0", "1"]
    seen = {}
    for edge, state in enumerate(snapshots(Path(work) / "store.vcd")):
        if state in seen:
            print(f"Identical state at clocks {seen[state]} and {edge}, period {edge-seen[state]}")
            assert len(state) > 2000 and None not in state
            assert all(set(bits) <= set("01") for bits in state), "unknown register value"
            assert edge-seen[state] == 198
            break
        seen[state] = edge
    else:
        raise AssertionError("no cycle")
