"""Plant faults in a temporary copy. Require each recorded SAT outcome."""
import argparse
from pathlib import Path
import subprocess
import tempfile

FORMAL = Path(__file__).resolve().parent.parent
RTL = FORMAL.parents[1] / "src" / "mimic_sm.v"
# Description, first word, unique substitution site, expression, replacement.
FAULTS = [
    ("JMP unconditional", "0001", "3'd0: take = 1'b1;", "1'b1", "1'b0"),
    ("JMP X zero", "0022", "3'd1: take = ~scr_nz;", "~scr_nz", "scr_nz"),
    ("JMP Y zero", "0062", "3'd3: take = ~scr_nz;", "~scr_nz", "scr_nz"),
    ("JMP comparison", "00a2", "take = (x != y);", "x != y", "x == y"),
    ("JMP pin", "00c2", "take = pin_bit;", "pin_bit", "~pin_bit"),
    ("JMP OSR threshold", "00e2", "take = (osr_cnt < pull_thresh);", "osr_cnt < pull_thresh", "osr_cnt >= pull_thresh"),
    ("WAIT polarity", "2080", "stall = (lvl != arg[7]) &&", "lvl != arg[7]", "lvl == arg[7]"),
    ("IN count", "4003", "isr_cnt_n = isr_cnt_inc;", "isr_cnt_inc", "6'd0"),
    ("IN data", "4001", "isr_n = isr_shifted;", "isr_shifted", "~isr_shifted"),
    ("OUT to ISR", "60c3", "isr_cnt_n = n;", " n", "6'd0"),
    ("OUT empty stall", "6001", "if (autopull && osr_cnt >= pull_thresh", "autopull", "1'b0"),
    ("PULL empty event", "80c0", "txstall_r = 1'b1;", "1'b1", "1'b0"),
    ("PULL removes word", "80a0", "pop_instr = !peek;", "!peek", "peek"),
    ("PULL data", "80a0", "osr_e = tx_data;", "tx_data", "~tx_data"),
    ("PUSH full event", "8000", "rxstall_r = 1'b1;\n                        if", "1'b1", "1'b0"),
    ("PUSH transfer", "8020", "push = 1'b1;  push_data = isr;", "1'b1", "1'b0"),
    ("MOV EXEC latch", "a081", "exec_instr <= exec_new_instr;", "exec_new_instr", "~exec_new_instr"),
    ("MOV OSR", "a0e1", "osr_e = res;", "res", "~res"),
    ("IRQ set", "c000", "irq_set[irqn] = 1'b1;", "1'b1", "1'b0"),
    ("IRQ phase", "c020", "phase <= phase_n;\n                        if (!wait_stall)", "phase_n", "1'b0"),
    ("X write", "e021", "if (x_en) x <= scratch;", "scratch", "~scratch"),
    ("Y write", "e041", "if (y_en) y <= scratch;", "scratch", "~scratch"),
    ("wrap target", "a042", "? wrap_bottom : pc", "wrap_bottom", "~wrap_bottom"),
    ("PC advance", "a042", ": pc + 5'd1;", "5'd1", "5'd2"),
    ("delay load", "a142", ": delay_field;", "delay_field", "5'd0"),
    ("side-set enable", "b042", "ss_active = evaluate &", "evaluate", "1'b0"),
    ("pin mask", "e001", "assign pins_mask = ip_mask |", "ip_mask", "32'd0"),
    ("direction mask", "e081", "assign dirs_mask = id_mask |", "id_mask", "32'd0"),
    ("injection latch", "a042", "exec_instr <= force_instr;", "force_instr", "~force_instr"),
    ("divider fraction", "a042", "div_frac <= frac_sum[7:0];", "frac_sum[7:0]", "8'd0"),
    ("divider period", "a042", "div_cnt  <= div_m1 +", "div_m1", "~div_m1"),
    ("IRQ WAIT retry value", "d824", "rotl32({27'd0, ss_field}, sideset_base)",
     "ss_field", "(phase ? ~ss_field : ss_field)"),
]


MEASURED_FAULTS = [
    ("IRQ WAIT fails to retire", "d824", "stall = !measured;  phase_n", "!measured", "1'b1"),
    ("wrong saved flag", "c024", "wait_index <= irqn;", "irqn", "~irqn"),
    ("repeat side-set on poll", "d824", "ss_mask32 = ss_active ?", "ss_active", "ss_active | poll_irq"),
    ("read pending word", "e021", "measured ? mem_instr : instr", "mem_instr", "instr"),
    ("forget blocked child", "a080", "child_blocked <= exec_valid & stall", "exec_valid", "1'b0"),
    ("replace interrupted delay", "a242", "if (!(measured && forced))", "measured", "1'b0"),
    ("drop forced EXEC permission", "a042", "forced <= measured && forced && exec_new", "measured", "1'b0"),
    ("spend delay on release", "c224", "if (do_delay)", "do_delay", "do_delay || (poll_irq && !phase_n)"),
    ("skip nonblocking indexed PUSH", "8001", "(!measured || cfg_extctrl[31])", "measured", "1'b0"),
    ("sample only on divider ticks", "c024", "measured & ~active", "measured", "measured & tick"),
    ("sample only while enabled", "c024", "~active & ~irq[wait_index]", "~active", "~active & en"),
    ("sample neighbouring flag", "c024", "~irq[wait_index]", "wait_index", "wait_index ^ 3'd1"),
    ("discard EXEC delay", "a180", "exec_new && !measured", "!measured", "1'b1"),
    ("use carry immediately", "a042", "measured ? div_late : frac_sum[8]", "div_late", "frac_sum[8]"),
    ("lose saved carry", "a042", "div_late <= frac_sum[8];", "frac_sum[8]", "1'b0"),
    ("direct tests use old pins", "00c2", "? pads_now : pins[15:0]", "pads_now", "pins[15:0]"),
    ("WAIT PIN uses new pads", "20a0", "&& !by_in_base)", "!by_in_base", "1'b1"),
    ("IN and MOV use new pads", "4001", "rotr32(pins, in_base)", "pins", "{pins[31:16], pads_now}"),
]


def instrument(faults):
    text = RTL.read_text().replace("    reg [4:0]  delay;", """    (* anyconst *) wire [5:0] fault;
    reg [4:0]  delay;""")
    assert "wire [5:0] fault;" in text
    for i, (_, _, site, expr, change) in enumerate(faults, 1):
        assert text.count(site) == 1 and site.count(expr) == 1, site
        edit = f"(fault == 6'd{i} ? ({change}) : ({expr}))"
        text = text.replace(site, site.replace(expr, edit))
    return text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measured", action="store_true")
    measured = parser.parse_args().measured
    faults = FAULTS + MEASURED_FAULTS if measured else FAULTS
    params = "-set SUPPORT_COMPAT 1" if measured else ""
    expose = ("mimic_sm/w:div_late mimic_sm/w:instr mimic_sm/w:child_blocked mimic_sm/w:wait_index mimic_sm/w:poll_irq"
              if measured else "")
    step = "-DMEASURED program/measured_step.sv" if measured else ""
    with tempfile.TemporaryDirectory() as tmp:
        mutant = Path(tmp) / "mutant.v"
        mutant.write_text(instrument(faults))
        commands = [f"""read_verilog -formal {mutant}
chparam -set MRX 1 {params} mimic_sm
proc
expose mimic_sm/w:stall mimic_sm/w:div_cnt mimic_sm/w:div_frac mimic_sm/w:exec_instr mimic_sm/w:cod_tx_flip mimic_sm/w:active mimic_sm/w:evaluate {expose}
read_verilog -formal -sv {step} program/reference.sv program/compare.sv
prep -top compare -flatten
async2sync
chformal -lower
opt -full
check -assert"""]
        trials = []

        def trial(i, depth, settings, caught=True, word=None):
            label, first, *_ = faults[i - 1]
            word = word or first
            trials.append((i, label, word, depth, caught))
            require = "-falsify" if caught else "-verify"
            commands.append(f"sat -seq {depth} -set-assumes {settings} -set dut.fault {i} "
                            f"-set-at 2 fetched 16'h{word} -prove-asserts {require} "
                            "-show dut.fault -show fetched")

        # Exercise both consumers of each shared expression.
        other = {45: "61f0", 48: "2080", 50: "a020"}  # OUT EXEC, WAIT GPIO, MOV X
        for i, (label, *_) in enumerate(faults, 1):
            # Preserve all 32 original depth-3 stimuli, including the
            # stopped NOP for fault 29 and the flag-high retry for 32.
            host = "-set inject 0"
            depth = 3
            # Fault 36 needs the visible memory word to differ from the NOP.
            if label in ("injection latch", "read pending word", "drop forced EXEC permission"):
                injected = "a080" if label == "drop forced EXEC permission" else "a042"
                host = f"-set enabled 0 -set-at 2 inject 1 -set-at 2 injected 16'h{injected}"
                if injected == "a080":
                    depth = 4
            if label in ("IRQ WAIT retry value", "repeat side-set on poll"):
                host += (" -set enabled 1 -set clkdiv 65536 -set pinctrl 32'h40000000"
                         " -set execctrl 32'h4001f000 -set-at 2 irq 0 -set-at 3 irq 16")
                if label == "repeat side-set on poll":
                    host += " -set-at 3 fetched 16'hd824"
            if label == "forget blocked child":
                # MOV EXEC, PINS supplies WAIT 1 IRQ 4. The flag stays low.
                host += " -set pins 32'h20c4 -set irq 0 -set pinctrl 0 -set enabled 1 -set clkdiv 65536"
                depth = 4
            if label == "replace interrupted delay":
                host = ("-set-at 2 enabled 1 -set-at 2 inject 0 -set-at 3 enabled 0 "
                        "-set-at 3 inject 1 -set-at 3 injected 16'ha042 -set pinctrl 0")
                depth = 5
            if label == "spend delay on release":
                host += " -set enabled 1 -set clkdiv 65536 -set pinctrl 0 -set irq 0"
                depth = 4
            if label.startswith("sample "):
                # IRQ WAIT 4 at divider 3. Keep flag 4 high (flag 5 low)
                # on the first gap clock, then clear it on the second.
                enabled = int(label != "sample only while enabled")
                host += (" -set clkdiv 196608 -set restart_div 0 -set-at 2 enabled 1"
                         f" -set-at 3 enabled {enabled} -set-at 4 enabled {enabled}"
                         " -set-at 2 irq 0 -set-at 3 irq 16 -set-at 4 irq 0")
                depth = 5
            if label == "discard EXEC delay":
                host += " -set enabled 1 -set pinctrl 0 -set shiftctrl 0"
            if label in ("use carry immediately", "lose saved carry"):
                # At 1.5 the second pulse produces the first carry.
                host += " -set enabled 1 -set restart_div 0 -set clkdiv 98304"
                depth = 4
            if i in (48, 49, 50):
                host += (" -set enabled 1 -set pins 0 -set pads_now 1"
                         " -set pinctrl 0 -set execctrl 126976 -set shiftctrl 0")
            trial(i, depth, host, caught=not (measured and i in (20, 32)))
            if i in other:
                trial(i, depth, host, word=other[i])
            if measured and i == 20:
                # The stalled update first runs on the poll, one edge later.
                trial(i, 4, host + " -set enabled 1 -set clkdiv 65536 -set-at 3 irq 1")
        script = Path(tmp) / "faults.ys"
        script.write_text("\n".join(commands))
        with subprocess.Popen(["yosys", "-Q", "-T", "-s", script], cwd=FORMAL,
                              stdout=subprocess.PIPE, text=True) as proc:
            found = 0
            for line in proc.stdout:
                if "SAT proof finished" not in line:
                    continue
                i, label, word, depth, caught = trials[found]
                expected = "model found: FAIL" if caught else "no model found: SUCCESS"
                if expected not in line:
                    raise SystemExit(f"unexpected result for {label}: {line}")
                found += 1
                outcome = "FAIL" if caught else "not caught"
                print(f"{i:02d} {word} {label}: {outcome} (depth {depth})", flush=True)
            if proc.wait() or found != len(trials):
                raise SystemExit(f"expected {len(trials)} solver results, found {found}")
