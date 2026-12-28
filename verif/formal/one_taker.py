#!/usr/bin/env python3
"""Who takes a word from an RX FIFO? For any state of the core and any input:

  - at most one of the host, the link and the store takes it in a clock,
    and the FIFO drops the word exactly when one of them does;
  - while the host holds a copy (h_hold), neither of the others takes it;
  - a host read that found nothing (h_got low) removes nothing;
  - with no copy out, a link and the store are never kept waiting by it.

One clock from an arbitrary state, so no limit on what came before. The other
half, that the SPI port holds from the copy to the read, is in spi_props.vh.

    python3 verif/formal/one_taker.py            (needs Yosys)
    python3 verif/formal/one_taker.py --faults   (five wrong versions must fail)
"""
import pathlib
import subprocess
import sys
import tempfile

SRC = pathlib.Path(__file__).resolve().parents[2] / "src"
FILES = "core sm fifo cfg seq crc mrx store".split()

CHECKS = """
    genvar p;
    generate for (p = 0; p < N_SM; p = p + 1) begin : one_taker
        localparam [6:0] Q = 7'h27 + 16*p;
        wire asks  = h_re && h_addr == Q;                       // the host's own read
        wire store = bus_re && bus_addr == Q && !asks;          // the store's engine has the bus
        wire link  = (p < N_SM-1) && link_move[(p+1) % N_SM];
        wire drop  = (g_sm[p].host_pop || link) && !rx_empty[p];
        always @* begin
            assert ((asks && h_got) + store + link <= 1);
            assert (drop == ((asks && h_got && !rx_empty[p]) || store || link));
            if (h_hold && h_addr == Q) assert (!store && !link);
            if (!(h_hold && h_addr == Q) && !asks && p < N_SM-1 && link_en[(p+1) % N_SM] && !rx_empty[p]
                && !tx_full[(p+1) % N_SM] && !host_txf[(p+1) % N_SM] && !fifo_flush[p] && !fifo_flush[(p+1) % N_SM]
                && !(bus_re && bus_addr == Q))
                assert (link);
        end
    end endgenerate
endmodule
"""

FAULTS = {
    "the link does not wait for a copy": (" & ~rx_held[PREV]", ""),
    "the store does not wait for a copy": ("(rx_empty | rx_held)", "(rx_empty)"),
    "an empty read removes a word": (" && !rx_miss[g];", ";"),
    "a read of the store stops the store's own take": ("h_re && (h_addr == RXF) && !h_got", "h_re && !h_got"),
    "a copy of another queue holds this one": ("h_hold && (h_addr == RXF)", "h_hold"),
}


def holds(fault=None):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        for name in FILES:
            text = (SRC / f"mimic_{name}.v").read_text()
            if name == "core":
                if fault:
                    assert text.count(fault[0]) == 1, fault
                    text = text.replace(*fault)
                head, end = text.rsplit("endmodule", 1)
                text = head + CHECKS + end
            (tmp / f"mimic_{name}.v").write_text(text)
        (tmp / "mimic_regs.vh").write_text((SRC / "mimic_regs.vh").read_text())
        blocks = " ".join(f"mimic_{n}.v" for n in FILES if n != "core")
        script = f"""read_verilog {blocks}
read_verilog -formal -sv mimic_core.v
chparam -set LATCH 0 mimic_core
hierarchy -check -top mimic_core
proc; flatten; memory -nomap; opt -full; async2sync; chformal -assume -remove
select -assert-min {4 * 4} t:$assert t:$check
chformal -lower; opt_clean; async2sync; dffunmap; delete t:$mem_v2
sat -seq 1 -prove-asserts -verify -timeout 300 mimic_core
"""
        (tmp / "check.ys").write_text(script)
        run = subprocess.run(["yosys", "-Q", "-q", "check.ys"], cwd=tmp, text=True, capture_output=True)
        text = run.stdout + run.stderr
        if run.returncode and "proof did fail" not in text:
            sys.exit(text[-1500:])
        if run.returncode and "-v" in sys.argv:
            print(text[-3000:])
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
