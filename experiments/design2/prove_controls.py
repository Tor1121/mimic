"""Check both live mask registers and the receiver clock select on the combined bus."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from combine import BASE, REPO, SPEC, git, stage
from prove_legacy import cut, extract, port, run, split


def interface(work):
    """Expose the D and Q pins of the actual flops without changing their logic."""
    mod, flops, _ = cut(work / "joint.json")
    split(mod, flops, sorted(flops))
    assert len(flops) == 5418

    def named(name):
        return mod["netnames"][name]["bits"]

    for name in ("bus_addr", "bus_we", "bus_wdata", "sw_addr", "sw_setup", "sw_data",
                 "sw_target", "cod_ctrl", "pins", "phys"):
        port(mod, "tap_" + name, "output", named(name))
    for name in ("pin_match", "pin_match_b", "match_q", "match_b_q", "mrx_clock"):
        q = named(name)
        assert all(flops[k][1:] == ("0", 1) for k in q)
        port(mod, "tap_" + name, "output", q)
        port(mod, "next_" + name, "output", [flops[k][0] for k in q])

    (work / "core.json").write_text(json.dumps({"modules": {"core": mod}}))
    inputs, nets, links = [], [], []
    for name, spec in mod["ports"].items():
        size = len(spec["bits"])
        width = f"[{size - 1}:0] " if size > 1 else ""
        local = name.removeprefix("tap_")
        if spec["direction"] == "input":
            inputs.append(f"input {width}{local}")
        elif name.startswith(("tap_", "next_")) or name == "h_rdata":
            nets.append(f"wire {width}{local};")
        else:
            continue
        links.append(f".{name}({local})")
    inputs += ["output correct", "output together", "output independent", "output alias_rejected",
               "output busy_ignored"]
    return ("module check(\n" + ",\n".join(inputs) + ");\n" + "\n".join(nets) +
            "\ncore dut(" + ", ".join(links) + ");\n")


RULES = """
// Compare only the selected bits. A zero mask switches that comparison off.
function accepts;
    input [15:0] levels;
    input [31:0] rule;
    reg [15:0] mask;
    begin
        mask = rule[31:16];
        accepts = |mask && (levels & mask) == (rule[15:0] & mask);
    end
endfunction

wire load_a = sw_setup && sw_addr == 7'h60;
wire load_b = sw_setup && sw_addr == 7'h67;
wire busy = cod_ctrl[10] && cod_ctrl[5];
wire write_rate = bus_we && bus_addr == 7'h69;
wire [1:0] rate = bus_wdata == 2 ? 2 : (bus_wdata[0] ? 1 : 0);

assign correct =
    next_pin_match == (load_a ? sw_data : pin_match) &&
    next_pin_match_b == (load_b ? sw_data : pin_match_b) &&
    next_match_q == accepts(phys, pin_match) &&
    next_match_b_q == accepts(phys, pin_match_b) &&
    pins[26] == match_q && pins[30] == match_b_q &&
    next_mrx_clock == ((write_rate && !busy) ? rate : mrx_clock) &&
    (bus_addr != 7'h60 || sw_target) &&
    (bus_addr != 7'h67 || sw_target) &&
    (bus_addr != 7'h69 || !sw_target) &&
    (h_addr != 7'h60 || h_rdata == pin_match) &&
    (h_addr != 7'h67 || h_rdata == pin_match_b) &&
    (h_addr != 7'h69 || h_rdata == {30'd0, mrx_clock}) &&
    (h_addr != 7'h0d || h_rdata == pins);

// A comparison that could never fire would be useless. Check examples
// on which common mistakes would give different answers.
assign together = next_match_q && next_match_b_q && pin_match[31:16] != pin_match_b[31:16];
assign independent = next_match_q && !next_match_b_q && |pin_match_b[31:16];
assign alias_rejected = write_rate && !busy && bus_wdata == 32'hfffffffe && next_mrx_clock == 0;
assign busy_ignored = write_rate && busy && bus_wdata == 2 && mrx_clock == 0 && next_mrx_clock == 0;
endmodule
"""


def variant(work, fault):
    """Start with exactly the staged source. Change one expression in a private index."""
    with patch.dict(os.environ, GIT_INDEX_FILE=str(work / "index")):
        git(REPO, "read-tree", BASE)
        source = stage(REPO)
        assert source == SPEC["source"]
        if fault is None:
            return source
        old, new = fault
        core = "src/mimic_core.v"
        raw = subprocess.check_output(["git", "show", ":" + core], cwd=REPO)
        if raw.count(old) != 1:
            raise ValueError("Missing or ambiguous fault site")
        wrong = raw.replace(old, new)
        blob = subprocess.check_output(["git", "hash-object", "-w", "--stdin"],
                                       cwd=REPO, input=wrong).decode().strip()
        git(REPO, "update-index", "--cacheinfo", "100644", blob, core)
        assert git(REPO, "diff", "--cached", "--name-only", SPEC["staged_tree"]) == core
        return git(REPO, "write-tree", "--prefix=src/")


def check(work, fault=None):
    source = variant(work, fault)
    extract(work, "joint", source)
    (work / "rules.v").write_text(interface(work) + RULES)
    examples = """
        sat -set rst_n 1 -prove together 0 -falsify
        sat -set rst_n 1 -prove independent 0 -falsify
        sat -set rst_n 1 -prove alias_rejected 0 -falsify
        sat -set rst_n 1 -prove busy_ignored 0 -falsify
    """
    for fill in ("zero", "one"):
        run(work, f"""
            read_json core.json
            read_verilog rules.v
            hierarchy -check -top check
            proc
            flatten
            setundef -{fill}
            opt -full
            check -assert
            sat -set rst_n 1 -prove correct 1 {"-verify" if not fault else "-falsify"}
            {examples if not fault else ""}
        """)
        outcome = "two masks, clock selection and four examples passed" if not fault else "fault caught"
        print(source, fill, outcome, flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    for change in (None, (b"& pin_match_b[31:16]", b"& pin_match[31:16]"),
                   (b"bus_wdata == 32'd2", b"bus_wdata[1:0] == 2'd2")):
        with TemporaryDirectory() as tmp:
            check(Path(tmp), change)
