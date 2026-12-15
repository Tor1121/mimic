"""Check one-step compatibility of two Mimic cores, including their state.

    python3 verif/equiv/legacy.py /path/to/old/src src

For changes that preserve the behaviour even on reserved writes, use
--all-writes. With an extension present this also provides a negative
control. Allowing a write that selects a new feature should fail.

This is an additional RTL check. The latch implementation and the clock
gates are checked separately. Use the FF implementation on both sides,
expose the SRAM pins and cut all registers. Every old register output,
bus input and memory response is free and common to the two sides.
Assume legacy writes, including any write in the sequencer. Check every
old next-state bit, clock, reset and output, and check that the new bits
remain zero and the write restriction is preserved by the transition.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(log, *command):
    with open(log, "w") as out:
        status = subprocess.call(command, stdout=out, stderr=subprocess.STDOUT)
    text = Path(log).read_text()
    if status:
        raise RuntimeError(text[-2000:])
    return text


def cut(name, src):
    Path(name).symlink_to(src, target_is_directory=True)
    Path(name + ".ys").write_text(f"""
read_verilog -lib {name}/RM_IHPSG13_1P_1024x16_c2_bm_bist.v
read_verilog -DMIMIC_SRAM_MACRO -I{name} {name}/mimic*.v
chparam -set LATCH 0 mimic_core
hierarchy -check -top mimic_core
proc; flatten; opt_clean; memory_map; opt -fast; dffunmap
simplemap t:$dff t:$adff
splitnets; opt_clean
expose -evert t:RM_IHPSG13_*
opt_clean
write_rtlil {name}.il
""")
    run(name + ".log", "yosys", name + ".ys")
    dest = Path(name + ".cut.il")
    run(name + ".cut.log", sys.executable, HERE / "cut_registers.py",
        name + ".il", dest, name + ".names")
    # A source location can be left on its own when a cell is cut.
    rtlil = re.sub(r"^  attribute \\src .*\n", "", dest.read_text(), flags=re.M)
    dest.write_text(rtlil)
    core = rtlil.split("module \\mimic_core\n")[1].split("\nend\n")[0]
    ports = {}
    for line in core.splitlines():
        match = re.fullmatch(r"  wire (?:width (\d+) )?(input|output) \d+ (\\\S+)", line)
        if match:
            width, kind, raw = match.groups()
            # The per-word clock gates give FIFO words a generate scope.
            key = re.sub(r"u_fifo\.g_word(\[\d+\])\.word", r"u_fifo.mem\1", raw[1:])
            assert key not in ports
            ports[key] = kind, int(width or 1), raw
        elif line.startswith("  wire ") and re.search(r" (input|output|inout) ", line):
            raise ValueError(line)
    return ports


def vector(items):
    return "{" + ",".join(items) + "}"


def miter(before, after, all_writes):
    ports = [[], []]
    signals = {}
    n_inputs = n_outputs = 0
    for key, (kind, width, raw) in sorted(before.items()):
        assert after[key][:2] == (kind, width)
        if kind == "input":
            a = b = f"pins[{n_inputs + width - 1}:{n_inputs}]"
            n_inputs += width
        else:
            part = f"[{n_outputs + width - 1}:{n_outputs}]"
            a, b = "old_out" + part, "new_out" + part
            n_outputs += width
        signals[key] = b
        ports[0].append(f".{raw} ({a})")
        ports[1].append(f".{after[key][2]} ({b})")

    # Each new FF should reset to zero and stay there. Compare its D,
    # CLK, async reset and reset value even with arbitrary old state.
    new = after.keys() - before.keys()
    state = {key[:-5] for key in new if key.endswith(".ff_q")}
    expected = {"d": "1'b0", "clk": signals["clk"], "arst": "~" + signals["rst_n"], "rval": "1'b0"}
    checks = []
    assert len(new) == 5 * len(state)
    for root in sorted(state):
        kind, width, raw = after[root + ".ff_q"]
        assert (kind, width) == ("input", 1)
        ports[1].append(f".{raw} (1'b0)")
        for field, value in expected.items():
            kind, width, raw = after[root + ".ff_" + field]
            assert (kind, width) == ("output", 1)
            bit = f"extra[{len(checks)}]"
            ports[1].append(f".{raw} ({bit})")
            checks.append(f"({bit} != {value})")

    def seq(field, width, end):
        return vector(signals[f"u_seq.sw_{field}[{i}].ff_{end}"] for i in reversed(range(width)))

    def legal(end):
        return f"legal({seq('addr', 7, end)}, {seq('data', 32, end)})"

    # Ignore no reads, including reads of reserved addresses. A pending
    # store access can complete a write while h_we is low.
    print(f"{n_inputs} free input/state bits, {n_outputs} common outputs, {len(state)} extra FFs", flush=True)
    Path("joint.v").write_text(f"""
module joint(input [{n_inputs - 1}:0] pins, output bad);
wire [{n_outputs - 1}:0] old_out, new_out;
wire [{max(0, len(checks) - 1)}:0] extra;
old_core a({','.join(ports[0])});
new_core b({','.join(ports[1])});
function legal(input [6:0] addr, input [31:0] data);
    begin
        case (addr)
            7'h61, 7'h62, 7'h2e, 7'h3e, 7'h4e, 7'h5e: legal = 0;
            7'h28, 7'h38, 7'h48, 7'h58: legal = !(data & 32'hc0000000);
            7'h1e: legal = !data[27];
            7'h18: legal = !data[2] && !data[10];
            default: legal = 1;
        endcase
        if ({int(all_writes)}) legal = 1;
    end
endfunction
wire write = {signals['h_we']} || ({signals['u_store.wait_q.ff_q']} && !{signals['h_re']});
wire allowed = !write || legal({signals['h_addr']}, {signals['h_wdata']});
wire extra_error = {" || ".join(checks) or "1'b0"};
assign bad = allowed && {legal('q')} &&
             (old_out != new_out || extra_error || !{legal('d')});
endmodule
""")


def prove(fill):
    Path("check.ys").write_text(f"""
read_rtlil before.cut.il
hierarchy -top mimic_core
rename mimic_core old_core
design -stash first
read_rtlil after.cut.il
hierarchy -top mimic_core
rename mimic_core new_core
design -copy-from first old_core
read_verilog joint.v
hierarchy -check -top joint
proc; flatten; opt -fast; techmap; opt -fast; setundef -{fill}; opt -fast
check -assert
aigmap; opt_clean
write_aiger -symbols joint.aig
""")
    run("synth.log", "yosys", "check.ys")
    result = run("abc.log", "yosys-abc", "-c",
                 "read_aiger joint.aig; strash; balance; &get; &cec -m")
    if "Networks are equivalent." not in result:
        raise RuntimeError(result.split("INPUT:", 1)[0][-2000:])
    print(f"Equivalent with undefined values set to {fill}", flush=True)


def main(old, new, all_writes):
    old, new = Path(old).resolve(), Path(new).resolve()
    with tempfile.TemporaryDirectory() as work:
        home = Path.cwd()
        try:
            os.chdir(work)
            miter(cut("before", old), cut("after", new), all_writes)
            for fill in ("zero", "one"):
                prove(fill)
        finally:
            os.chdir(home)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path, help="old source directory")
    parser.add_argument("new", type=Path, help="new source directory")
    parser.add_argument("--all-writes", action="store_true", help="also allow writes to new settings")
    main(**vars(parser.parse_args()))
