#!/usr/bin/env python3
"""Is the SPI proof worth anything? Plant faults in mimic_spi.v, one at a
time, and check that the proof (spi.sby) no longer goes through for any of
them.

    cd verif/formal && python3 mutate_spi.py

Also runs the proof with the SCK half period relaxed to two clocks, where it
must fail (MISO is not ready in time), and at four, the documented limit.

Then the same for the second proof (task `fastwrite`): a master that only
writes, with two clocks between changes of SCK. It must go through for the
block as it is, and must not for any of the planted faults that concern a
write. The faults that concern only reading are not its business.
"""
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parents[1] / "src"

FAULTS = {
    "read strobe one bit late":
        ("if (!is_cmd && !rw && bitcnt == 3'd0 && bytecnt == 2'd0)",
         "if (!is_cmd && !rw && bitcnt == 3'd1 && bytecnt == 2'd0)"),
    "narrow write not repeated":
        ("2'd0: bus_wdata <= {4{rx_byte}};", "2'd0: bus_wdata <= {24'd0, rx_byte};"),
    "narrow read ignores HOSTRX_TOP":
        ("wire [1:0] rd_first = (is_fifo && rx_top) ? ~last_byte : 2'd0;", "wire [1:0] rd_first = 2'd0;"),
    "bytes 2 and 3 of a write swapped":
        ("2'd2: bus_wdata[23:16] <= rx_byte;\n                                2'd3: bus_wdata[31:24] <= rx_byte;",
         "2'd2: bus_wdata[31:24] <= rx_byte;\n                                2'd3: bus_wdata[23:16] <= rx_byte;"),
    "IMEM_DATA taken as four bytes":
        ("(addr == A_IMEM_DATA) ? 2'd2 : 2'd0", "(addr == A_IMEM_DATA) ? 2'd0 : 2'd0"),
    "write strobe also after two bytes":
        ("bus_we <= word_end;", "bus_we <= word_end || (byte_end && bytecnt == 2'd1);"),
    "status byte not frozen":
        ("tx_shift <= fifo_status;       // first byte out is the status",
         "tx_shift <= fifo_status; end if (is_cmd && bitcnt == 3'd0 && !sck_s[2]) begin tx_shift <= fifo_status;"),
    "MISO not zero during a write":
        ("tx_shift <= (is_cmd || rw) ? 8'd0 : rword[8*rd_byte +: 8];",
         "tx_shift <= is_cmd ? 8'd0 : rword[8*rd_byte +: 8];"),
    "SCK edge taken one synchroniser stage early":
        ("wire sck_rise = (sck_s[2:1] == 2'b01);", "wire sck_rise = (sck_s[1:0] == 2'b01);"),
    "next word of a read stream not fetched":
        ("load_read <= word_end;", "load_read <= 1'b0;"),
    "RX FIFO not treated as a FIFO register":
        ("(sm_rel[3:0] == A_SM_TXF || sm_rel[3:0] == A_SM_RXF)", "(sm_rel[3:0] == A_SM_TXF)"),
    # the four data lines
    "four lines: the two halves of a byte swapped":
        ("nib ? {shift_in[3:0], dq_s[5:3], mosi_q}", "nib ? {dq_s[5:3], mosi_q, shift_in[3:0]}"),
    "four lines also for a register that is no FIFO":
        ("wire       nib      = !is_cmd && is_fifo && (rw ? hostnib[0] : hostnib[1]);",
         "wire       nib      = !is_cmd && (rw ? hostnib[0] : hostnib[1]);"),
    "four lines in the command byte too":
        ("wire       nib      = !is_cmd && is_fifo && (rw ? hostnib[0] : hostnib[1]);",
         "wire       nib      = is_fifo && (rw ? hostnib[0] : hostnib[1]);"),
    "reads on four lines follow the bit for writes":
        ("(rw ? hostnib[0] : hostnib[1])", "hostnib[0]"),
    "writes on four lines follow the bit for reads":
        ("(rw ? hostnib[0] : hostnib[1])", "hostnib[1]"),
    "the three pins taken during a write too":
        ("assign dq_out_en = selected && nib && !rw;", "assign dq_out_en = selected && nib;"),
    "the three pins kept a clock after chip select":
        ("assign dq_out_en = selected && nib && !rw;", "assign dq_out_en = nib && !rw;"),
    "a read on four lines shifted out a bit at a time":
        ("tx_shift <= nib ? {tx_shift[3:0], 4'b0000} : {tx_shift[6:0], 1'b0};", "tx_shift <= {tx_shift[6:0], 1'b0};"),
    "four lines: second half of a byte counted as a bit":
        ("bitcnt <= nib ? {~bitcnt[2], 2'b00} : bitcnt + 3'd1;", "bitcnt <= (nib && !bitcnt[2]) ? 3'd4 : bitcnt + 3'd1;"),
    "the low three bits of a half byte read from the wrong end":
        ("assign dq_out    = tx_shift[6:4];", "assign dq_out    = tx_shift[2:0];"),
    "the written word does not stay after its strobe":
        ("            bus_we <= 1'b0;\n            bus_re <= 1'b0;\n",
         "            bus_we <= 1'b0;\n            bus_re <= 1'b0;\n            if (bus_we) bus_wdata <= 32'd0;\n"),
}


# the planted faults a proof about writes alone has to catch
WRITE_FAULTS = [
    "narrow write not repeated",
    "bytes 2 and 3 of a write swapped",
    "IMEM_DATA taken as four bytes",
    "write strobe also after two bytes",
    "SCK edge taken one synchroniser stage early",
    "RX FIFO not treated as a FIFO register",
    "four lines: the two halves of a byte swapped",
    "four lines also for a register that is no FIFO",
    "four lines in the command byte too",
    "writes on four lines follow the bit for reads",
    "the three pins taken during a write too",
    "four lines: second half of a byte counted as a bit",
    "the written word does not stay after its strobe",
]


def prove(spi_v, defines="", task="prove"):
    """Run a proof on a copy of the block; True if it goes through."""
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        (d / "mimic_spi.v").write_text(spi_v)
        sby = (HERE / "spi.sby").read_text()
        sby = sby.replace("-DFORMAL ", f"-DFORMAL {defines} ")
        sby = sby.replace("../../src/mimic_spi.v", str(d / "mimic_spi.v"))
        sby = sby.replace("../../src/mimic_regs.vh", str(SRC / "mimic_regs.vh"))
        sby = re.sub(r"^spi_props\.vh$", str(HERE / "spi_props.vh"), sby, flags=re.M)
        (d / "spi.sby").write_text(sby)
        r = subprocess.run(["sby", "-f", "spi.sby", task], cwd=d, capture_output=True, text=True)
        return "DONE (PASS" in r.stdout


def main():
    src = (SRC / "mimic_spi.v").read_text()
    bad = []
    ok = prove(src)
    print(f"{'the block as it is':45s} {'proven' if ok else 'NOT PROVEN'}")
    if not ok:
        bad.append("unmodified")
    for name, (old, new) in FAULTS.items():
        assert src.count(old) == 1, f"fault '{name}' no longer applies to mimic_spi.v"
        caught = not prove(src.replace(old, new))
        print(f"{name:45s} {'caught' if caught else 'NOT CAUGHT'}")
        if not caught:
            bad.append(name)
    for half, want in ((2, False), (4, True)):
        got = prove(src, f"-DF_MIN_HALF={half}")
        print(f"{'SCK half period of %d clocks' % half:45s} {'proven' if got else 'not proven'}")
        if got != want:
            bad.append(f"half period {half}")
    print("writes only, SCK half period of 2 clocks (task fastwrite):")
    ok = prove(src, task="fastwrite")
    print(f"{'  the block as it is':45s} {'proven' if ok else 'NOT PROVEN'}")
    if not ok:
        bad.append("fastwrite, unmodified")
    for name in WRITE_FAULTS:
        old, new = FAULTS[name]
        caught = not prove(src.replace(old, new), task="fastwrite")
        print(f"{'  ' + name:45s} {'caught' if caught else 'NOT CAUGHT'}")
        if not caught:
            bad.append("fastwrite, " + name)
    if bad:
        sys.exit("unexpected: " + ", ".join(bad))


if __name__ == "__main__":
    main()
