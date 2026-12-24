# SPDX-License-Identifier: Apache-2.0
"""Run the starvation program with each policy and find exact repeat periods."""
from pathlib import Path
import argparse
import re
import subprocess

HERE = Path(__file__).resolve().parent


def snapshots(path):
    # Compare complete settled register vectors. The only unpacked memory
    # is the store, checked separately by the testbench on every clock.
    names, state, scopes = {}, {}, []
    clock, started = None, False
    with path.open() as f:
        for line in f:
            if line.startswith("$scope "):
                scopes.append(line.split()[2])
            elif line.startswith("$upscope"):
                scopes.pop()
            elif line.startswith("$var "):
                _, kind, _, key, name, *_ = line.split()
                if name == "clk" and clock is None:
                    clock = key
                if kind == "reg" or key == clock:
                    names[key] = ".".join(scopes + [name])
                    state[key] = None
            elif line.startswith("#"):
                if started and state[clock] == "0":
                    if not all(v and not ("x" in v or "z" in v) for v in state.values()):
                        raise AssertionError([(names[k], v) for k, v in state.items()
                                              if not v or set(v)-set("01")])
                    yield tuple(state.values())
                started = True
            elif started and line.startswith("b"):
                bits, key = line[1:].split()
                if key in state:
                    state[key] = bits
            elif started and line.startswith(("0", "1", "x", "z")):
                key = line[1:].strip()
                if key in state:
                    state[key] = line[0]


def check(folder, fair):
    out = subprocess.check_output(["vvp", "sim"] + (["+fair"] if fair else []),
                                  cwd=folder, text=True)
    releases = re.findall(r"release (\d+) (\d+)", out)
    order = 4 if fair else 2
    assert [(int(t), int(m)) for t, m in releases] == [(99*(i+1), i % order) for i in range(12)]
    seen = {}
    for edge, state in enumerate(snapshots(folder / "cycle.vcd")):
        if state in seen:
            period = edge - seen[state]
            assert len(state) > 2000 and period == (396 if fair else 198), (edge, period)
            print("fair" if fair else "priority", "registers", len(state), "period", period,
                  "first", seen[state], "releases", " ".join(f"{m}@{t}" for t, m in releases))
            return
        seen[state] = edge
    raise AssertionError("no repeat")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.mkdir(exist_ok=False)
    src = a.chip.resolve() / "src"
    files = [src / f"mimic_{m}.v" for m in "core sm fifo cfg seq crc mrx store".split()]
    subprocess.run(["iverilog", "-g2012", "-I", src, "-s", "cycle", "-o", "sim",
                    HERE / "cycle.sv", *files], cwd=a.out, check=True)
    for mode in (False, True):
        check(a.out, mode)
        (a.out / "cycle.vcd").rename(a.out / ("fair.vcd" if mode else "priority.vcd"))

    subprocess.run(["iverilog", "-g2012", "-I", src, "-s", "limit", "-o", "limit",
                    HERE / "limit.sv", *files], cwd=a.out, check=True)
    for options in ([], ["+duplicate"]):
        events = subprocess.check_output(["vvp", "limit", *options], cwd=a.out, text=True)
        # A simulator may append a source pathname and time for $finish.
        # Check every event and print in the same Python stream as the periods.
        n = 5 if options else 4
        expected = [f"finished {100+99*i} {i%4}" for i in range(n)]
        expected += [f"last grant {1+99*(n-1)} release {1+99*n}"]
        observed = [line for line in events.splitlines() if not
                    re.fullmatch(r".*limit\.sv:\d+: \$finish called at \d+ \(1ps\)", line)]
        if observed != expected:
            raise ValueError(events)
        print(*observed, sep="\n")
