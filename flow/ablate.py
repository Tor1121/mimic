#!/usr/bin/env python3
"""Where does the area go? Synthesize the chip with one thing removed or
rewritten at a time and print the change in cell area.

    flow/ablate.py [name ...]        (needs yosys and PDK_LIB, like flow/synth.sh)

Two kinds of variant. ATTRIBUTION variants cut a feature out to see what it
costs; they change behaviour and are not proposals. REWRITE variants keep the
behaviour and are candidates for the design. The numbers are Yosys cell areas
before placement: good for ranking, not for sign-off.
"""
import concurrent.futures
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOP = "tt_um_tor1121_mimic"

SM, CORE, FIFO, CRC = "mimic_sm.v", "mimic_core.v", "mimic_fifo.v", "mimic_crc.v"

VARIANTS = {
    # ---------------------------------------------------------- attribution
    "attr: no CRC unit": [
        (SM, "wire       crc_attach   = cfg_extctrl[12];           // EXTCTRL.CRC",
             "wire       crc_attach   = 1'b0;"),
        (CORE, "                A_CRC_CTRL:          bus_rdata = crc_ctrl_rd;\n"
               "                A_CRC_REG:           bus_rdata = crc_value;\n", "")],
    "attr: CRC register and controls not readable by the host": [
        (CORE, "                A_CRC_CTRL:          bus_rdata = crc_ctrl_rd;\n"
               "                A_CRC_REG:           bus_rdata = crc_value;\n", "")],
    "attr: CRC unit with one parameter set": [
        (CRC, "wire [31:0] poly      = setb ? poly_b : poly_a;", "wire [31:0] poly      = poly_a;"),
        (CRC, "wire [31:0] residue   = setb ? res_b  : res_a;", "wire [31:0] residue   = res_a;"),
        (CRC, "wire        init_ones = setb ? ctrl[8] : ctrl[0];", "wire        init_ones = ctrl[0];"),
        (CRC, "wire        send_inv  = setb ? ctrl[9] : ctrl[1];", "wire        send_inv  = ctrl[1];")],
    "attr: CRC unit 16 bits wide": [
        (CRC, "wire [31:0] poly      = setb ? poly_b : poly_a;",
              "wire [31:0] poly      = (setb ? poly_b : poly_a) & 32'hFFFF0000;"),
        (CRC, "wire [31:0] residue   = setb ? res_b  : res_a;",
              "wire [31:0] residue   = (setb ? res_b  : res_a) & 32'hFFFF0000;"),
        (CRC, "crc <= shift ? next : now;", "crc <= (shift ? next : now) & 32'hFFFF0000;")],
    "attr: CRC unit cannot send (no CRC_SEND)": [
        (SM, "wire        out_crc  = crc_one & crc_send;", "wire        out_crc  = 1'b0;")],
    "attr: CRC start value always zero": [
        (CRC, "wire [31:0] init = init_ones ? span : 32'd0;", "wire [31:0] init = 32'd0;")],
    "attr: no stall watchdog": [
        (SM, "assign wdt_fire = evaluate & stall & wait_stall & wdt_en & wdt_cnt[wdt_log2];",
             "assign wdt_fire = 1'b0;")],
    "attr: no read-back of X, Y, ISR, OSR, state": [
        (CORE, "                    A_SM_DBG_X:     rd = d_x;\n"
               "                    A_SM_DBG_Y:     rd = d_y;\n"
               "                    A_SM_DBG_ISR:   rd = d_isr;\n"
               "                    A_SM_DBG_OSR:   rd = d_osr;\n"
               "                    A_SM_DBG_STATE: rd = d_state;\n", "")],
    "attr: no read-back of the five configuration registers": [
        (CORE, "                    A_SM_CLKDIV:    rd = r_clkdiv;\n", ""),
        (CORE, "                    A_SM_EXECCTRL:  rd = {exec_stalled, r_execctrl[30:0]};\n",
               "                    A_SM_EXECCTRL:  rd = {exec_stalled, 31'd0};\n"),
        (CORE, "                    A_SM_SHIFTCTRL: rd = r_shiftctrl;\n", ""),
        (CORE, "                    A_SM_PINCTRL:   rd = r_pinctrl;\n", ""),
        (CORE, "                    A_SM_EXTCTRL:   rd = r_extctrl;\n", "")],
    "attr: FIFOs cannot be joined": [
        (CORE, ".join_tx(r_shiftctrl[SHIFTCTRL_FJOIN_TX_LSB]),", ".join_tx(1'b0),"),
        (CORE, ".join_rx(r_shiftctrl[SHIFTCTRL_FJOIN_RX_LSB]),", ".join_rx(1'b0),")],
    "attr: no fractional clock divider": [
        (SM, "wire [7:0]  div_fracval = cfg_clkdiv[15:8];", "wire [7:0]  div_fracval = 8'd0;")],
    "attr: MOV without bit reversal": [
        (SM, "(arg[4:3] == 2'd2) ? bitrev(src_val) : src_val;", "src_val;")],
    "attr: no narrow host words": [
        (CORE, "assign hostw[3*g +: 3] = r_extctrl[EXTCTRL_HOSTW_LSB +: 3];", "assign hostw[3*g +: 3] = 3'd0;")],
    "attr: pins never written (no OUT/SET/MOV PINS, no side-set)": [
        (SM, "assign pins_mask = ip_mask | ss_pins;", "assign pins_mask = 32'd0;"),
        (SM, "assign dirs_mask = id_mask | ss_dirs;", "assign dirs_mask = 32'd0;")],
    "attr: no side-set": [
        (SM, "wire        ss_active = evaluate & (ss_count != 3'd0) & (~side_en | ds[4]);",
             "wire        ss_active = 1'b0;")],
    "attr: IN base fixed at pin 0": [
        (SM, "wire [31:0] in_pins = rotr32(pins, in_base);", "wire [31:0] in_pins = pins;")],
    "attr: IN and OUT do not shift": [
        (SM, "wire [31:0] sh_out   = rotl32(sh_in, sh_amt);", "wire [31:0] sh_out   = sh_in;")],
    "attr: JMP X-- and Y-- do not decrement": [
        (SM, "3'd2: begin take = (x != 32'd0); x_n = x - 32'd1; end", "3'd2: begin take = (x != 32'd0); end"),
        (SM, "3'd4: begin take = (y != 32'd0); y_n = y - 32'd1; end", "3'd4: begin take = (y != 32'd0); end")],
    "attr: no JMP X!=Y": [
        (SM, "3'd5: take = (x != y);", "3'd5: take = 1'b0;")],
    "attr: program counter stuck at 0 (no fetch multiplexer)": [
        (CORE, "wire [15:0] mem_instr = mem[16*pc +: 16];", "wire [15:0] mem_instr = mem[15:0];")],
    "attr: clock divider fixed at 1": [
        (SM, "wire tick     = (div_cnt == 16'd0);", "wire tick     = 1'b1;")],
    "attr: no IN instruction": [
        (SM, "            OP_IN: begin\n                if (phase) begin", "            OP_IN: if (1'b0) begin\n                if (phase) begin")],
    "attr: no OUT instruction": [
        (SM, "            OP_OUT: begin\n                if (autopull", "            OP_OUT: if (1'b0) begin\n                if (autopull")],
    "attr: no MOV instruction": [
        (SM, "            OP_MOV: begin\n                case (hi)", "            OP_MOV: if (1'b0) begin\n                case (hi)")],
    "attr: no EXEC (OUT EXEC, MOV EXEC), no host-forced instruction": [
        (SM, "                        3'd7: exec_new = 1'b1;\n", "                        3'd7: ;\n"),
        (SM, "                    3'd4: exec_new = 1'b1;\n", "                    3'd4: ;\n"),
        (CORE, ".force_valid(force_v),", ".force_valid(1'b0),")],
    "attr: no autopull refill in the background": [
        (SM, "wire refill = active & autopull & ~osr_written & (osr_cnt_e >= pull_thresh)\n                  & ~tx_empty & ~pop_instr;",
             "wire refill = 1'b0;")],
    "attr: Y register removed (reads 0, writes ignored)": [
        (SM, "                x <= x_n;  y <= y_n;  isr <= isr_n;  isr_cnt <= isr_cnt_n;",
             "                x <= x_n;  isr <= isr_n;  isr_cnt <= isr_cnt_n;")],
    # -------------------------------------------------------------- rewrites
    "rewrite: fetch as AND-OR of a decoded program counter": [
        (CORE, "            wire [15:0] mem_instr = mem[16*pc +: 16];",
               "            reg [15:0] mem_instr;\n            integer fw;\n            always @* begin\n"
               "                mem_instr = 16'd0;\n"
               "                for (fw = 0; fw < IMEM_SIZE; fw = fw + 1)\n"
               "                    mem_instr = mem_instr | (mem[16*fw +: 16] & {16{pc == fw}});\n"
               "            end")],
    "attr: no state machines at all (FIFOs, memories, bus remain)": [
        (CORE, ".en(sm_enable[g]),", ".en(1'b0),"),
        (CORE, ".force_valid(force_v),", ".force_valid(1'b0),"),
        (SM, "wire active   = forced | (en & tick);", "wire active   = 1'b0;")],
}


def area(patches):
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        shutil.copytree(ROOT / "src", d / "src")
        shutil.copytree(ROOT / "flow", d / "flow", ignore=shutil.ignore_patterns("reports", "local"))
        (d / "flow" / "reports").mkdir()
        for f, old, new in patches:
            p = d / "src" / f
            s = p.read_text()
            if s.count(old) != 1:
                raise SystemExit(f"patch does not apply exactly once in {f}: {old[:60]!r}")
            p.write_text(s.replace(old, new))
        env = dict(os.environ, FLATTEN="-flatten")
        r = subprocess.run([str(d / "flow" / "synth.sh"), TOP, "chip"], env=env, capture_output=True, text=True)
        m = re.search(r"Chip area for module '[^']*': ([\d.]+)", r.stdout)
        if not m:
            raise SystemExit(r.stdout[-2000:] + r.stderr[-2000:])
        stat = (d / "flow" / "reports" / "chip.stat").read_text()
        cells = dict((k, int(v)) for v, k in re.findall(r"^\s+(\d+)\s+[\d.E+]+\s+(sg13cmos5l_\w+)", stat, re.M))
        flops = sum(v for k, v in cells.items() if "df" in k)
        latches = sum(v for k, v in cells.items() if "dlh" in k or "dll" in k)
        return float(m.group(1)), flops, latches


def main():
    want = sys.argv[1:]
    names = [n for n in VARIANTS if not want or any(w in n for w in want)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as pool:
        base = pool.submit(area, [])
        futs = {n: pool.submit(area, VARIANTS[n]) for n in names}
        b, bf, bl = base.result()
        print(f"{'as it is':58s} {b:9.0f} um^2  {bf} flip-flops, {bl} latches")
        for n in names:
            a, f, l = futs[n].result()
            print(f"{n:58s} {a - b:+9.0f} um^2 ({100 * (a - b) / b:+5.1f}%)  flip-flops {f - bf:+d}")


if __name__ == "__main__":
    main()
