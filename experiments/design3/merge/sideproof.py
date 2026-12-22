# SPDX-License-Identifier: Apache-2.0
"""Check measured SM side-set priority and WAIT sources on isolated staged RTL."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

from recovery import HERE, identity, require


def settings(**values):
    return " ".join(f"-set {signal} {value}" for signal, value in values.items())


def after_reset(direction, manchester):
    # First frame reset. For a line-code overlap the program at PC0
    # issues OUT PINS,1 then stalls twice on WAIT 1 JMPPIN, side 1.
    # The other case forces the optional side word into a disabled SM.
    ctrl = (direction << 29) | (3 << 24) | (31 << 12)
    common = settings(restart=0, clkdiv_restart=0, cfg_clkdiv=1 << 16, cfg_shiftctrl=0,
                      pad_oe=3, pins=0, cfg_extctrl=1 << 14, cod_manch=1, cod_lvl=0,
                      cod_stuff=0, cod_idle=0, cod_nrzi=0, pio_options=4, audit_pin=0,
                      force_valid=0, rst_n=1)
    if manchester:
        cfg = settings(cfg_execctrl=ctrl, cfg_pinctrl=(1 << 29) | (2 << 20), en=1,
                       mem_instr=0x30e0)
        event = f"-set-at 2 mem_instr {0x6001} -set-at 3 a_overlap 1 -set-at 4 fl_go 0"
    else:
        cfg = settings(cfg_execctrl=ctrl | (1 << 30), cfg_pinctrl=2 << 29, en=0,
                       force_instr=0x38e0, mem_instr=0)
        event = "-set-at 2 force_valid 1 -set-at 3 a_retry 1 -set-at 4 forced 1"
    return f"-seq 4 {common} {cfg} -set-at 1 rst_n 0 {event} -prove-skip 3 -prove a_retry 0"


def witnesses():
    def one(target, **values):
        return f"-seq 1 -set rst_n 1 {settings(**values)} -prove {target} 0"

    # Source 3 mismatches with the pin base at 31 and an encoded index
    # of 31. The selected pin is 2, ignoring the upper index bits.
    for options in (0, 4, 8, 15):
        yield f"jump-{options}", one("a_jmp_miss", pio_options=options, exec_valid=0,
                                    cfg_execctrl=31 << 24, mem_instr=0x30ff,
                                    stall=int(options < 8))
    yield "optional-off", one("a_silent", stall=1)
    yield "wrap", one("a_wrapped")
    yield "poll", one("a_phase")
    for direction, lane in enumerate(("level", "dir")):
        yield "flip-" + lane, after_reset(direction, True)
        yield "force-" + lane, after_reset(direction, False)


# One selected RTL edit per query in a separate instrumented copy.
# Never edit the monitor or the supplied source.
FAULTS = {
    "wait-ignore-v0": ("!(v0 && arg[6:5] == 2'd3)", "1'b1",
                       settings(a_jmp_miss=1, pio_options=8)),
    "wait-always-v0": ("!(v0 && arg[6:5] == 2'd3)", "!(arg[6:5] == 2'd3)",
                       settings(a_jmp_miss=1, pio_options=4)),
    "wait-offset": ("jmp_pin + {3'd0, idx[1:0]}", "jmp_pin + idx",
                    settings(a_jmp_miss=1, pio_options=0)),
    "optional": ("(~side_en | ds[4])", "(~side_en | ds[3])", settings(a_silent=1)),
    "clip": ("(cfg_pinctrl[31:29] > 3'd5) ? 3'd5 : cfg_pinctrl[31:29]",
             "(cfg_pinctrl[31:29] > 3'd5) ? 3'd4 : cfg_pinctrl[31:29]",
             settings(a_wrapped=1)),
    "stall": ("evaluate & (ss_count != 3'd0)", "evaluate & !stall & (ss_count != 3'd0)",
              settings(a_jmp_miss=1, pio_options=4)),
    "flip-level": ("(ss_val32 & ss_pins)", "(ss_val32 & ss_pins & {32{!fl_go}})",
                   settings(a_collision=1, cfg_execctrl=0)),
    "flip-direction": ("side_pindir ? ss_mask32 : 32'd0", "side_pindir && !fl_go ? ss_mask32 : 32'd0",
                       settings(a_collision=1, cfg_execctrl=1 << 29)),
    "flip-polarity": ("{30'd0, cod_tx_level, ~cod_tx_level}",
                      "{30'd0, ~cod_tx_level, cod_tx_level}",
                      settings(a_collision=1, cfg_execctrl=1 << 29)),
}


def damage(rtl):
    substitutions = {}
    for index, (old, new, _) in enumerate(FAULTS.values(), 1):
        other = substitutions.get(old, old)
        substitutions[old] = f"((audit_fault == 4'd{index}) ? ({new}) : ({other}))"
    for old, new in substitutions.items():
        require(rtl.count(old) == 1, f"Fault location {old}")
        rtl = rtl.replace(old, new)
    return rtl


def job(chip, sm, root, edited=False, resume=False):
    src = chip / "src"
    rtl = (src / "mimic_sm.v").read_text()
    out = root / ("controls" if edited else f"{chip.name}-{sm}")
    extra = "    input wire [4:0] audit_pin,\n"
    if edited:
        rtl = damage(rtl)
        extra += "    input wire [3:0] audit_fault,\n"
    site = "    input  wire        clk,"
    require(rtl.count(site) == rtl.count("endmodule") == 1, "Unexpected SM")
    rtl = rtl.replace(site, extra + site)
    rtl = rtl.replace("endmodule", (HERE / "side.vh").read_text() + "\nendmodule")
    proof = f"""read_verilog -formal -sv -I"{src}" case.v
chparam -set SM_ID {sm} -set MRX {int(sm == 0)} -set SUPPORT_COMPAT 1 mimic_sm
hierarchy -check -top mimic_sm
proc
flatten
memory_map
async2sync
opt -full
dffunmap
check -assert
select -assert-none t:$assume
"""
    show = "-show a_ok,a_jmp_miss,a_retry,a_overlap,a_silent,a_phase,a_wrapped"
    guard = "-set audit_fault 0 " if edited else ""
    proof += f"sat -seq 1 -set rst_n 1 {guard}-prove a_ok 1 -verify\n"
    expected = ["SUCCESS"]
    if edited:
        traces = {tag: f"-seq 1 -set rst_n 1 -set audit_fault {i} {scope} -prove a_ok 1"
                  for i, (tag, (_, _, scope)) in enumerate(FAULTS.items(), 1)}
    else:
        traces = dict(witnesses()) if sm == 0 else {}
    for tag, cmd in traces.items():
        proof += f"sat {cmd} -falsify {show} -dump_vcd {tag}.vcd\n"
        expected.append("FAIL")
    # Optional reuse is for already completed local jobs. Reject stale
    # source, different queries or an incomplete witness set.
    if resume and out.is_dir():
        require((out / "case.v").read_bytes() == rtl.encode() and
                (out / "proof.ys").read_bytes() == proof.encode(), f"Stale proof {out}")
    else:
        out.mkdir()
        (out / "case.v").write_text(rtl)
        (out / "proof.ys").write_text(proof)
        with (out / "log").open("wb") as stream:
            process = subprocess.run(["yosys", "-Q", "-T", "proof.ys"], cwd=out,
                                     stdout=stream, stderr=subprocess.STDOUT)
        require(not process.returncode, f"Solver failed in {out}")
    log = (out / "log").read_text()
    result = re.findall(r"(?m)^SAT proof finished .*: (SUCCESS|FAIL)!$", log)
    require("ERROR:" not in log and result == expected, f"Unexpected result {out}\n{log[-520:]}")
    first = log.split("SAT proof finished", 1)[0]
    require("No constraints for initial state found." in first and
            "Import proof-constraint: \\a_ok = 1'1" in first, "Unexpected universal query")
    for tag in traces:
        require((out / (tag + ".vcd")).stat().st_size > 0, f"No witness {tag}")
    portable = proof.replace(str(src), "SRC")
    return dict(sm=sm, mrx=int(sm == 0), case=sha256(rtl.encode()).hexdigest(),
                query=sha256(portable.encode()).hexdigest())


def run(top, out, resume=False):
    out.mkdir(exist_ok=resume)
    source = {v: identity(top / v, v) for v in ("e1", "e2")}
    edits = job(top / "e1", 0, out, True, resume)
    clean = {v: [job(top / v, sm, out, False, resume) for sm in range(4)] for v in source}
    return dict(src=source, driver=sha256(Path(__file__).read_bytes()).hexdigest(),
                cases=clean, witnesses_per_sm0=list(dict(witnesses())),
                edits_e1_sm0=edits, rejected=list(FAULTS))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("top", type=Path, help="staged e1 and e2 folders")
    p.add_argument("out", type=Path, help="fresh working directory")
    p.add_argument("--resume", action="store_true", help="also accept identical completed local jobs")
    args = p.parse_args()
    print(json.dumps(run(args.top.resolve(), args.out.resolve(), args.resume), indent=2))
