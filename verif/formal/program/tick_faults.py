"""Plant one fault at a time in a temporary copy. Require an assertion witness."""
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


def instrument():
    text = RTL.read_text().replace("    reg [4:0]  delay;", """    (* anyconst *) wire [5:0] fault;
    reg [4:0]  delay;""")
    assert "wire [5:0] fault;" in text
    for i, (_, _, site, expr, change) in enumerate(FAULTS, 1):
        assert text.count(site) == 1 and site.count(expr) == 1, site
        edit = f"(fault == 6'd{i} ? ({change}) : ({expr}))"
        text = text.replace(site, site.replace(expr, edit))
    return text


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        mutant = Path(tmp) / "mutant.v"
        mutant.write_text(instrument())
        commands = [f"""read_verilog -formal {mutant}
chparam -set MRX 1 mimic_sm
proc
expose mimic_sm/w:stall mimic_sm/w:div_cnt mimic_sm/w:div_frac mimic_sm/w:exec_instr mimic_sm/w:cod_tx_flip mimic_sm/w:active mimic_sm/w:evaluate
read_verilog -formal -sv program/reference.sv program/compare.sv
prep -top compare -flatten
async2sync
chformal -lower
opt -full
check -assert"""]
        for i, (label, word, *_) in enumerate(FAULTS, 1):
            # Thirty-one mutations must fail without host intervention. Exercise
            # the latch mutation with a stopped, delay-free NOP only.
            host = ("-set enabled 0 -set-at 2 inject 1 -set-at 2 injected 16'ha042"
                    if label == "injection latch" else "-set inject 0")
            if label == "IRQ WAIT retry value":
                # SM0 waiting for flag 4, side 1 on level 0. Only the
                # second evaluation is faulty. Keep the flag high.
                host += (" -set enabled 1 -set clkdiv 65536 -set pinctrl 32'h40000000"
                         " -set execctrl 32'h4001f000 -set-at 2 irq 0 -set-at 3 irq 16")
            commands.append(f"sat -seq 3 -set-assumes {host} -set dut.fault {i} -set-at 2 fetched 16'h{word} "
                            "-prove-asserts -falsify -show dut.fault -show fetched")
        script = Path(tmp) / "faults.ys"
        script.write_text("\n".join(commands))
        with subprocess.Popen(["yosys", "-Q", "-T", "-s", script], cwd=FORMAL,
                              stdout=subprocess.PIPE, text=True) as proc:
            found = 0
            for line in proc.stdout:
                if "SAT proof finished - model found: FAIL" in line:
                    label, word, *_ = FAULTS[found]
                    found += 1
                    print(f"{found:02d} {word} {label}: FAIL (depth 3)", flush=True)
            if proc.wait() or found != len(FAULTS):
                raise SystemExit(f"expected {len(FAULTS)} counterexamples, found {found}")
