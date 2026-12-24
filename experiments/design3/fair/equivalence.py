# SPDX-License-Identifier: Apache-2.0
"""A shared, arbitrary store state, all old D pins, SRAM commands and outputs."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
from prove_off import cut, match, port, split  # noqa: E402


def yosys(folder, name, script):
    path = folder / (name + ".ys")
    path.write_text(script)
    with path.with_suffix(".log").open("w") as f:
        subprocess.run(["yosys", "-Q", path.name], cwd=folder, check=True,
                       stdout=f, stderr=subprocess.STDOUT)


def design(folder, name, src):
    yosys(folder, name, f"""read_verilog -lib {src}/RM_IHPSG13_1P_1024x16_c2_bm_bist.v
read_verilog -DMIMIC_SRAM_MACRO -I{src} {src}/mimic_store.v
hierarchy -check -top mimic_store
proc
memory_map
opt_clean
dffunmap
check -assert
write_json {name}.json
""")
    # Reuse the parent proof's FF and SRAM cuts without synthesising a wrapper.
    mod = json.loads((folder / (name + ".json")).read_bytes())["modules"]["mimic_store"]
    mod["cells"]["u_store.u_sram"] = mod["cells"].pop("u_sram")
    path = folder / (name + "-cut.json")
    path.write_text(json.dumps({"modules": {"mimic_core": mod}}))
    return cut(path)


def build(folder, gold, new):
    a, b = gold[0], new[0]
    pairs = match(gold, new)
    old_macro = split(a, gold[1], list(pairs))
    assert old_macro == split(b, new[1], list(pairs.values()))
    assert a["ports"].keys() == b["ports"].keys()
    extra, = new[1].keys() - set(pairs.values())
    assert ("fair_pages", 0) in new[2][extra] and new[1][extra][1:] == ("0", 1)
    outputs, wires, ref, rev, equal = [], [], [], [], []
    for name, p in a["ports"].items():
        other = b["ports"][name]
        width = len(p["bits"])
        assert len(other["bits"]) == width and other["direction"] == p["direction"]
        if p["direction"] == "input":
            outputs.append(f"input [{width-1}:0] {name}")
            ref.append(f".{name}({name})")
            rev.append(f".{name}({name})")
        else:
            wires.append(f"wire [{width-1}:0] old_{name}, new_{name};")
            ref.append(f".{name}(old_{name})")
            rev.append(f".{name}(new_{name})")
            if name != "h_rdata":
                equal.append(f"(old_{name} == new_{name})")
    port(b, "enabled", "input", [extra])
    port(b, "enabled_next", "output", [new[1][extra][0]])
    rev.extend([".enabled(enabled)", ".enabled_next(enabled_next)"])
    wires.append("wire enabled_next;")
    for n in ("pg_busy", "pg_jump", "pend", "pg_sm"):
        bits = a["netnames"][n]["bits"]
        port(a, n+"_seen", "output", bits)
        ref.append(f".{n}_seen({n})")
        wires.append(f"wire [{len(bits)-1}:0] {n};")
    chosen = {q for key in ("pg_sm", "pg_page", "pend") for q in a["netnames"][key]["bits"]}
    assert len(chosen) == 11 and chosen <= set(pairs)
    winner = [list(pairs).index(q) for q in reversed(a["netnames"]["pg_sm"]["bits"])]
    for key in ("old", "new"):
        parts = ", ".join(f"{key}_future[{i}]" for i in winner)
        wires.append(f"wire [1:0] {key}_winner = {{" + parts + "};")
    mask = sum(1 << i for i, q in enumerate(pairs) if q not in chosen)
    always_equal = [test for test in equal if test != "(old_future == new_future)"]
    assert len(always_equal) == len(equal) - 1
    always_equal += [f"(((old_future ^ new_future) & {len(pairs)}'h{mask:x}) == 0)"]
    outputs.extend(["input enabled", "output legacy", "output off_ok", "output same",
                    "output contest", "output policy_ok", "output uncontested", "output grant",
                    "output bounded", "output isolated", "output enabling", "output idle", "output correct", "output exact"])
    top = ["module compare(", ",\n".join(outputs) + ");", *wires,
           "reference a(" + ", ".join(ref) + ");",
           "variant b(" + ", ".join(rev) + ");",
           "wire datapath = " + " &&\n".join(equal) + ";",
           "wire outside = " + " &&\n".join(always_equal) + ";",
           """wire order_addr = h_addr == 7'h6b;
wire writing = h_we && order_addr;
assign legacy = rst_n && !enabled && !(writing && h_wdata[0]);
assign off_ok = datapath && (old_h_rdata == new_h_rdata) && !enabled_next;
assign policy_ok = enabled_next == (writing ? h_wdata[0] : enabled);
wire response = new_h_rdata == (order_addr && enabled ? 1 : old_h_rdata);
assign same = datapath && response;
assign isolated = outside && response;
assign bounded = rst_n && !(|(pend & ~old_hold));
assign idle = rst_n && !pg_busy;
assign enabling = rst_n && !enabled && writing && h_wdata[0];
wire [3:0] from_machine;
genvar i;
generate for (i=0;i<4;i=i+1) begin
    assign from_machine[i] = old_pages_en[i] && !old_hold[i] && |page_mask[i*5 +: 5];
end endgenerate
wire [3:0] from_host = h_we && h_addr == 7'h1d ? 4'b1 << h_wdata[9:8] : 0;
wire [3:0] pending = pend | from_machine | from_host;
wire can_grant = !pg_busy || pg_jump;
assign contest = can_grant && |(pending & (pending-4'b1));
assign grant = can_grant && |pending;
// Independent scan around the ring. The RTL masks higher entries
// and otherwise chooses the first low entry.
function automatic [1:0] first;
    input [1:0] start;
    input [3:0] requests;
    begin
        if (requests[start]) first = start;
        else if (requests[start+2'd1]) first = start+2'd1;
        else if (requests[start+2'd2]) first = start+2'd2;
        else first = start+2'd3;
    end
endfunction
wire [1:0] lowest = first(2'd0,pending);
wire [1:0] rotated = first(pg_sm+2'd1,pending);
wire [1:0] expected = enabled && pg_busy ? rotated : lowest;
assign correct = !grant || (old_winner == lowest && new_winner == expected);
assign exact = same == !(grant && lowest != expected);
assign uncontested = rst_n && !contest;
endmodule"""]
    (folder / "compare.v").write_text("\n".join(top) + "\n")
    (folder / "stores.json").write_text(json.dumps({"modules": {"reference": a, "variant": b}}))
    print(len(pairs), "common state bits,", sum(old_macro.values()), "SRAM command bits,",
          len(equal)-2, "other output ports plus readback,", 1, "new bit", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use an interpreter with assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("parent", type=Path)
    p.add_argument("trial", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.mkdir(exist_ok=False)
    build(a.out, design(a.out, "parent", a.parent.resolve() / "src"),
          design(a.out, "trial", a.trial.resolve() / "src"))
    for fill in ("zero", "one"):
        yosys(a.out, fill, f"""read_json stores.json
read_verilog compare.v
hierarchy -check -top compare
proc
flatten
check -assert
setundef -{fill}
opt -full
sat -set rst_n 1 -prove policy_ok 1 -verify
sat -set legacy 1 -prove off_ok 1 -verify
sat -set rst_n 1 -set enabled 0 -prove same 1 -verify
sat -set uncontested 1 -prove same 1 -verify
sat -set idle 1 -prove same 1 -verify
sat -set bounded 1 -prove isolated 1 -verify
sat -set rst_n 1 -prove correct 1 -verify
sat -set rst_n 1 -prove exact 1 -verify
sat -set enabling 1 -prove contest 0 -falsify
sat -set legacy 1 -prove contest 0 -falsify
sat -set uncontested 1 -set enabled 1 -prove grant 0 -falsify
sat -set bounded 1 -set enabled 1 -set h_we 0 -set h_re 0 -set contest 1 -prove same 1 -falsify
""")
        log = (a.out / (fill + ".log")).read_text()
        assert log.count("SUCCESS!") == 8 and log.count("FAIL!") == 4
        print(fill, "policy, arbitrary off, enabling edge, uncontested, idle, isolated grant,"
              " exact winners and exception, three witnesses, contention control OK")
