"""Compare a disabled trial with the main worktree given as argument.

Cut mimic_core at the shared sequential state and unchanged child instances.
With arbitrary identical inputs at those cuts, check all child inputs, next
state and primary outputs. The reference also says when the new bits
can leave zero. Run from the project root with python3 (assertions on).
"""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def children(root):
    """Include the receiver in the proof. All remaining children must be identical."""
    files = {f.name: f.read_bytes() for f in (root / "src").glob("*.v")
             if f.name not in ("mimic_core.v", "mimic_mrx.v")}
    header = (root / "src" / "mimic_regs.vh").read_bytes()
    files["header"] = header.replace(constant, b"")
    return files


def design(root, variant, path):
    source = path / (variant + ".json")
    subprocess.run(["yosys", "-q", "-p",
                    "read_verilog -defer -Isrc src/*.v; hierarchy -top mimic_core; "
                    "blackbox *mimic_store* *mimic_crc* *mimic_sm* "
                    "*mimic_seq* *mimic_fifo* *mimic_cfg*; proc; flatten; opt_clean; "
                    f'dffunmap; write_json "{source}"'], cwd=root, check=True)
    modules = json.loads(source.read_text())["modules"]
    m = modules["mimic_core"]
    ports = m["ports"]
    boundary = {}
    disabled = set()
    for name, cell in list(m["cells"].items()):
        kind, wires = cell["type"], cell["connections"]
        if kind in modules:
            boundary[name] = (kind, cell["parameters"])
            for pin, bits in wires.items():
                if not bits:
                    continue
                assert cell["port_directions"][pin] in ("input", "output")
                drive = cell["port_directions"][pin] == "output"
                ports[name + "." + pin] = dict(bits=bits, direction="input" if drive else "output")
        elif kind == "$adff":
            assert wires["CLK"] == ports["clk"]["bits"] and wires["ARST"] == ports["rst_n"]["bits"]
            names = [n for n, v in m["netnames"].items()
                     if v["bits"] == wires["Q"] and not n.startswith("$")]
            # n1 also drives the new output on the voter.
            state = min(n for n in names if not n.endswith("half_sample"))
            ports["next_" + state] = dict(bits=wires["D"], direction="output")
            if state in added:
                assert variant == "gate" and cell["parameters"]["ARST_VALUE"] == "0" * added[state]
                assert int(cell["parameters"]["CLK_POLARITY"], 2) == 1
                assert int(cell["parameters"]["ARST_POLARITY"], 2) == 0
                disabled.update(wires["Q"])
            else:
                boundary[state] = (kind, cell["parameters"])
                ports["old_" + state] = dict(bits=wires["Q"], direction="input")
        else:
            assert "ff" not in kind and "latch" not in kind
            continue
        del m["cells"][name]
    if variant == "gate":
        assert len(disabled) == sum(added.values())
        for cell in m["cells"].values():
            for bits in cell["connections"].values():
                bits[:] = ["0" if b in disabled else b for b in bits]
        for port in ports.values():
            port["bits"] = ["0" if b in disabled else b for b in port["bits"]]
    else:
        # Derive the expected next enables independently from the bus transaction.
        high = 1 + max(b for n in m["netnames"].values() for b in n["bits"] if isinstance(b, int))
        out = list(range(high, high + added[enable]))
        inputs = {n: ports[n]["bits"] for n in ("h_we", "h_addr", "h_wdata")}
        m["cells"]["arm"] = dict(type="reference", hide_name=0, connections=dict(inputs, en=out))
        for state, width in added.items():
            bits = out if state == enable else ["0"] * width
            ports["next_" + state] = dict(bits=bits, direction="output")
    m["netnames"] = {n: dict(hide_name=0, bits=p["bits"], attributes={}) for n, p in ports.items()}
    m["attributes"] = {}
    source.write_text(json.dumps({"modules": {variant: m}}))
    return boundary


if not __debug__:
    raise RuntimeError("Enable Python assertions for this proof")
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("trial", choices=["capture", "vote"])
parser.add_argument("main", type=Path, help="path to the unmodified main worktree")
args = parser.parse_args()
if args.trial == "capture":
    enable, added = "match_irq", {"match_irq": 2}
    constant = b"localparam [6:0]  A_MATCH_IRQ = 7'h6C;\n"
    condition = "(h_we && h_addr == 7'h6c && h_wdata < 4) ? h_wdata[1:0] : 2'b00"
else:
    enable, added = "vote_en", {"vote_en": 1, "vote_history": 3, "vote_q": 1}
    constant = b"localparam [6:0]  A_VOTE5 = 7'h6D;\n"
    condition = "h_we && h_addr == 7'h6d && h_wdata == 1"
assert children(args.main) == children(Path.cwd()), "other sources differ"
with tempfile.TemporaryDirectory() as work:
    path = Path(work)
    gold = design(args.main, "gold", path)
    gate = design(".", "gate", path)
    assert gold == gate, "child instances, shared state or reset mismatch"
    shared = sum(int(params["WIDTH"], 2) for kind, params in gold.values() if kind == "$adff")
    print(f"{shared} shared state bits, {sum(added.values())} new bits", flush=True)
    (path / "arm.v").write_text(f"""
module reference(input h_we, input [6:0] h_addr, input [31:0] h_wdata, output [{added[enable] - 1}:0] en);
    assign en = {condition};
endmodule
""")
    subprocess.run(["yosys", "-p", "read_verilog arm.v; read_json gold.json; read_json gate.json; "
                    "miter -equiv -flatten gold gate compare; hierarchy -top compare; "
                    "opt_clean; check -assert; sat -verify -prove trigger 0"], cwd=work, check=True)
