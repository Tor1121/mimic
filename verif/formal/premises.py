#!/usr/bin/env python3
"""What some proofs take for granted about their surroundings, checked on the core.

One block is proved alone with a sentence about what the rest of the chip
does. Here those sentences are assertions about the whole core instead:

  - the join bits of a queue change only in the clock after a flush
    (fifo.sby), and so no queue ever holds more than its depth
    (program/compare.sv);
  - one write never forces an instruction and restarts a machine at once
    (program/compare.sv).

One clock from any state in which every queue level fits. Reset empties the
queues, so the levels fit there and from then on. (That the store sees a busy
sequencer after a page word, which store.sby takes for granted, is proven on
the two blocks together by e1/progress.py, case `structure`.)

    python3 verif/formal/premises.py            (needs Yosys)
    python3 verif/formal/premises.py --faults   (two wrong versions must fail)
"""
import pathlib
import subprocess
import sys
import tempfile

SRC = pathlib.Path(__file__).resolve().parents[2] / "src"
FILES = "core sm fifo cfg seq crc mrx store".split()

CHECKS = """
    reg second = 1'b0;
    always @(posedge clk) second <= 1'b1;
    genvar p;
    generate for (p = 0; p < N_SM; p = p + 1) begin : premise
        reg [31:0] shiftctrl;
        reg        forced_now;
        always @* begin shiftctrl = g_sm[p].r_shiftctrl; forced_now = g_sm[p].force_v; end
        wire [1:0] join_now = shiftctrl[31:30];
        wire [3:0] tx = f_tx_level[4*p +: 4], rx = f_rx_level[4*p +: 4];
        wire       fits = tx <= (join_now[1] ? 0 : join_now[0] ? 8 : 4) && rx <= (join_now[0] ? 0 : join_now[1] ? 8 : 4);
        reg [1:0]  join_then;
        reg        flushed;
        always @(posedge clk) begin join_then <= join_now; flushed <= fifo_flush[p]; end
        always @* begin
            if (!second) assume (fits);
            else begin
                assert (join_now == join_then || flushed);
                assert (fits);
                assert (!(forced_now && (ctrl_restart[p] || ctrl_div_restart[p])));
            end
        end
    end endgenerate
endmodule
"""

FAULTS = {
    "a join change without a flush": ("core", "&& (sw_data[31:30] != r_shiftctrl[31:30])", "&& 1'b0"),
    "SM_INSTR also at the address of CTRL": ("core", "force_v   = wr && mine && (sm_off == A_SM_INSTR)",
                                             "force_v   = wr && ((mine && (sm_off == A_SM_INSTR)) || bus_addr == A_CTRL)"),
}


def holds(fault=None):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        for name in FILES:
            text = (SRC / f"mimic_{name}.v").read_text()
            if fault and fault[0] == name:
                assert text.count(fault[1]) == 1, fault
                text = text.replace(*fault[1:])
            if name == "core":
                head, end = text.rsplit("endmodule", 1)
                text = head + CHECKS + end
            (tmp / f"mimic_{name}.v").write_text(text)
        (tmp / "mimic_regs.vh").write_text((SRC / "mimic_regs.vh").read_text())
        blocks = " ".join(f"mimic_{n}.v" for n in FILES if n != "core")
        (tmp / "check.ys").write_text(f"""read_verilog {blocks}
read_verilog -formal -sv mimic_core.v
chparam -set LATCH 0 mimic_core
hierarchy -check -top mimic_core
proc; flatten; memory -nomap; opt -full; async2sync
select -assert-min 12 t:$assert t:$check
chformal -lower; opt_clean; async2sync; dffunmap; delete t:$mem_v2
sat -seq 2 -set-at 1 rst_n 1 -set-at 2 rst_n 1 -set-at 1 second 0 -set-assumes -prove-asserts -verify -timeout 300 mimic_core
""")
        run = subprocess.run(["yosys", "-Q", "-q", "check.ys"], cwd=tmp, text=True, capture_output=True)
        text = run.stdout + run.stderr
        if run.returncode and "proof did fail" not in text:
            sys.exit(text[-1500:])
        return run.returncode == 0


if __name__ == "__main__":
    if not holds():
        sys.exit("FAIL: the core as it is")
    print("PASS the core as it is", flush=True)
    if "--faults" in sys.argv:
        for name, fault in FAULTS.items():
            if holds(fault):
                sys.exit("NOT caught: " + name)
            print("PASS caught:", name, flush=True)
