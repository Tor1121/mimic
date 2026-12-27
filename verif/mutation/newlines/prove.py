# SPDX-License-Identifier: Apache-2.0
"""Five of the faults in results.tsv cannot change what the chip does.

Two in mimic_mrx.v move the edge of a time window by one sample that makes no
difference. Yosys finds the receiver with the fault equivalent to the one
without it.

Three in mimic_sm.v change what a machine's held output is after reset
(held_data, held_dir, held_set). Reset also clears held_valid. Take two copies
of the whole chip in the same state, any state, except that these registers
may differ in a machine whose held_valid is 0. A solver shows that both give
the same outputs and go to the same next state, except again for the held
output of a machine whose held_valid is 0. So a difference after reset never
gets out. Without the condition on held_valid the same question fails.

Needs what e2double/after_reset.py needs, by the same name."""
from pathlib import Path
import re
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2double"))
from after_reset import open_up, yosys  # noqa: E402
from prove import RECEIVER, harmless  # noqa: E402


def stays_inside(folder, ports, names, only_if_invalid=True):
    n = len(names)
    valid, held = {}, {}
    for i, aliases in enumerate(names):
        for alias in aliases:
            if m := re.fullmatch(r"u_core\.g_sm\[(\d)\]\.u_sm\.held_(\w+)", alias):
                (valid if m[2] == "valid" else held)[i] = m[1]
    if len(valid) != 4 or len(held) != 4 * 34:
        sys.exit(f"found {len(valid)} valid bits and {len(held)} held bits")
    flag = {machine: i for i, machine in valid.items()}
    inputs = [p for p in ports if ports[p][0] == "input" and p != "held"]
    outputs = [p for p in ports if ports[p][0] == "output"]
    lines = ["module both(" + ", ".join(f"input [{ports[p][1] - 1}:0] {p}" for p in inputs)
             + f", input [{n - 1}:0] state, other, output same);", f"wire [{n - 1}:0] held_a = state, held_b, ok;"]
    for i in range(n):
        if i in held:
            may = f"!state[{flag[held[i]]}]" if only_if_invalid else "1'b1"
            lines.append(f"assign held_b[{i}] = {may} ? other[{i}] : state[{i}];")
            lines.append(f"assign ok[{i}] = taken_a[{i}] == taken_b[{i}] || !taken_a[{flag[held[i]]}];")
        else:
            lines.append(f"assign held_b[{i}] = state[{i}]; assign ok[{i}] = taken_a[{i}] == taken_b[{i}];")
    for copy in "ab":
        lines[2:2] = [f"wire [{ports[p][1] - 1}:0] {p}_{copy};" for p in outputs]
        lines.append(f"cut {copy}(.held(held_{copy}), " + ", ".join(
            [f".{p}({p})" for p in inputs] + [f".{p}({p}_{copy})" for p in outputs]) + ");")
    lines += ["assign same = &ok && " + " && ".join(f"{p}_a == {p}_b" for p in outputs if p != "taken") + ";",
              "endmodule"]
    (folder / "both.v").write_text("\n".join(lines))
    run = yosys("read_json cut.json; read_verilog both.v; hierarchy -top both; flatten; proc; opt -full; "
                "sat -verify -prove same 1 both", folder)
    if run.returncode and "proof did fail" not in run.stdout + run.stderr:
        sys.exit(run.stdout + run.stderr)
    return not run.returncode


if __name__ == "__main__":
    for where in ("mimic_mrx.v:76:45 6'd24 -> 6'd25", "mimic_mrx.v:77:60 6'd24 -> 6'd25"):
        harmless("mimic_mrx", RECEIVER, where)
    with tempfile.TemporaryDirectory() as tmp:
        ports, names, _ = open_up(Path(tmp))
        if not stays_inside(Path(tmp), ports, names):
            sys.exit("A held output that is not valid can be seen")
        print("PASS a held output that is not valid never gets out, in all four machines", flush=True)
        if stays_inside(Path(tmp), ports, names, only_if_invalid=False):
            sys.exit("The question without the condition did not fail")
        print("PASS without the condition the solver finds a difference")
