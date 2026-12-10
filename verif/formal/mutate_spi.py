#!/usr/bin/env python3
"""Is the SPI proof worth anything? Plant faults in mimic_spi.v, one at a
time, and check that the proof (spi.sby) no longer goes through for any of
them.

    cd verif/formal && python3 mutate_spi.py

Also runs the proof with the SCK half period relaxed to two clocks, where it
must fail (MISO is not ready in time), and at four, the documented limit.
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
         "tx_shift <= fifo_status; end if (is_cmd && bitcnt == 3'd0 && !sck_f) begin tx_shift <= fifo_status;"),
    "MISO not zero during a write":
        ("                        : (is_cmd || rw)    ? 8'd0",
         "                        : is_cmd            ? 8'd0"),
    "SCK taken one synchroniser stage early":
        ("wire sck_now  = (sck_s[2] == sck_s[1]) ? sck_s[1] : sck_f;",
         "wire sck_now  = (sck_s[1] == sck_s[0]) ? sck_s[0] : sck_f;"),
    "no spike filter on SCK":
        ("wire sck_now  = (sck_s[2] == sck_s[1]) ? sck_s[1] : sck_f;", "wire sck_now  = sck_s[1];"),
    "no spike filter on chip select":
        ("wire csn_now  = (csn_s[2] == csn_s[1]) ? csn_s[1] : csn_f;", "wire csn_now  = csn_s[1];"),
    "SCK filter lets a spike through when low":
        ("wire sck_now  = (sck_s[2] == sck_s[1]) ? sck_s[1] : sck_f;",
         "wire sck_now  = (sck_s[2] == sck_s[1] || !sck_f) ? sck_s[1] : sck_f;"),
    "MISO waits for the filter":
        (": sck_low_seen ? tx_next[7] : tx_shift[7];", ": tx_shift[7];"),
    "MISO runs ahead whenever SCK is low":
        ("wire       sck_low_seen = sck_f && !(sck_s[2] && sck_s[1]);", "wire       sck_low_seen = !(sck_s[2] && sck_s[1]);"),
    "MOSI read with the first high sample of SCK":
        ("wire mosi_q   = mosi_s[1];",
         "reg mosi_d; always @(posedge clk) mosi_d <= mosi_s[1]; wire mosi_q = mosi_d;"),
    "next word of a read stream not fetched":
        ("load_read <= word_end;", "load_read <= 1'b0;"),
    "RX FIFO not treated as a FIFO register":
        ("(sm_rel[3:0] == A_SM_TXF || sm_rel[3:0] == A_SM_RXF)", "(sm_rel[3:0] == A_SM_TXF)"),
}


def prove(spi_v, defines=""):
    """Run the proof on a copy of the block; True if it goes through."""
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        (d / "mimic_spi.v").write_text(spi_v)
        sby = (HERE / "spi.sby").read_text()
        sby = sby.replace("-DFORMAL ", f"-DFORMAL {defines} ")
        sby = sby.replace("../../src/mimic_spi.v", str(d / "mimic_spi.v"))
        sby = sby.replace("../../src/mimic_regs.vh", str(SRC / "mimic_regs.vh"))
        sby = re.sub(r"^spi_props\.vh$", str(HERE / "spi_props.vh"), sby, flags=re.M)
        (d / "spi.sby").write_text(sby)
        r = subprocess.run(["sby", "-f", "spi.sby", "prove"], cwd=d, capture_output=True, text=True)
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
    if bad:
        sys.exit("unexpected: " + ", ".join(bad))


if __name__ == "__main__":
    main()
