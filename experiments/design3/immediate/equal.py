# SPDX-License-Identifier: Apache-2.0
"""Check that changing the decoder cannot affect data, gates or control."""
import argparse
from pathlib import Path
import json
import subprocess
import sys

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
from prove_off import cut, match, port  # noqa: E402


def yosys(folder, name, script):
    path = folder / (name + ".ys")
    path.write_text(script)
    with path.with_suffix(".log").open("w") as f:
        subprocess.run(["yosys", "-Q", path.name], cwd=folder, check=True,
                       stdout=f, stderr=subprocess.STDOUT)


def module(folder, name, src, sm, support, mutant, separate):
    file = src / "mimic_sm.v"
    text = file.read_text()
    if mutant:
        old = "16{!inject && exec_valid}"
        assert text.count(old) == 1
        text = text.replace(old, "16{exec_valid}")
    if separate:
        # Compare the output of each mux on the actual select signals.
        # Feed an arbitrary common independent word to every consumer,
        # *including* any logic feeding back to D or a clock gate.
        clock = "    input  wire        clk,"
        decl = "    wire [15:0] instr ="
        assert text.count(clock) == text.count(decl) == 1
        text = text.replace(clock, """    input wire [15:0] instr,
    output wire [15:0] selected,
""" + clock).replace(decl, "    assign selected =")
    if mutant or separate:
        file = folder / (name + ".v")
        file.write_text(text)
    yosys(folder, name, f"""read_verilog -I{src} {file}
chparam -set SM_ID {sm} -set MRX {int(sm==0)} -set SUPPORT_COMPAT {support} mimic_sm
hierarchy -check -top mimic_sm
proc
memory_map
opt_clean
dffunmap
check -assert
rename mimic_sm mimic_core
write_json {name}.json
""")
    return cut(folder / (name+".json"))


def prove(folder, a, b, sm, support, separate, mutant=False):
    folder.mkdir(exist_ok=False)
    first = module(folder, "a", a, sm, support, False, separate)
    second = module(folder, "b", b, sm, support, mutant, separate)
    pairs = match(first, second)
    assert len(pairs) == len(second[1]) and len(pairs) > 200
    pair = {}
    for (mod, flops, _), name, bits in [
            (first, "reference", list(pairs)), (second, "trial", list(pairs.values()))]:
        port(mod, "past", "input", bits)
        port(mod, "future", "output", [flops[q][0] for q in bits])
        # Also check the load enables which drive the two integrated gates
        # and the scratch data before those gates in the physical circuit.
        for net in ("load_x", "load_y", "scratch"):
            port(mod, "watch_" + net, "output", mod["netnames"][net]["bits"])
        pair[name] = mod
    (folder / "cut.json").write_text(json.dumps({"modules": pair}))
    for fill in ("zero", "one"):
        verdict = "-falsify" if mutant else "-verify"
        yosys(folder, fill, f"""read_json cut.json
miter -equiv -flatten reference trial compare
hierarchy -check -top compare
check -assert
setundef -{fill}
opt -full
sat -prove trigger 0 {verdict}
""")
    print(f"SM{sm} support={support} {len(pairs)} state bits",
          "overlapping selects rejected" if mutant else "equivalent", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use Python with assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("d1", type=Path)
    p.add_argument("d2", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--separate", action="store_true",
                   help="Prove selector equality and decoder equality independently")
    a = p.parse_args()
    out = a.out.resolve()
    out.mkdir(exist_ok=False)
    src = a.d1.resolve() / "src", a.d2.resolve() / "src"
    diff = [p.name for p in src[0].iterdir() if p.is_file()
            and p.read_bytes() != (src[1] / p.name).read_bytes()]
    assert diff == ["mimic_sm.v"], diff
    for sm in range(4):
        prove(out / ("sm" + str(sm)), *src, sm, 1, a.separate)
    prove(out / "nocompat", *src, 0, 0, a.separate)
    prove(out / "mutant", *src, 0, 1, a.separate, mutant=True)
