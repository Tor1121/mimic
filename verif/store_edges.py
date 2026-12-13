"""The store alone, clock by clock, with the same vectors for the model
(sw/mimic/store.py) and for the Verilog (src/mimic_store.v, with Icarus):
writes at an address and questions for each of the four machines, with the
address in either half of the word (HOSTRX_TOP), at the first and the last
address; which settings of STREAM_RX count; the host at the store's port in
the clock a machine's write wants it; the word read ahead for the host after
a machine has written it.

    PYTHONPATH=sw python3 verif/store_edges.py model
    python3 verif/store_edges.py rtl              (from the repository's root)

Each word is offered at the head of an RX queue for one clock, and whether
the store took it is checked on its own.

Written by a second AI tool in its review of the branch that brought in
writing at an address (docs/ai-usage-log.md, December 12). Three of its
expectations were changed to what the page now says: STREAM_RX shows the
address of a write as soon as the store has taken the word, not once it is
made (two places), and a write of STREAM_RX drops a word the store has
taken and not yet dealt with (one place). One vector failed for a fault:
the host read a stale word after a machine had written it. That is cured,
and the vector is as the tool wrote it.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

RX, PTR, DATA = 31, 27, 28
RUN, LOOK, BYTE, WRITE = 1 << 31, 1 << 30, 1 << 27, 1 << 26
MODE = RUN | LOOK | WRITE


def vectors(tick):
    for sm in range(4):
        for top in (0, 1):
            for addr in (0, 1, 21, 512, 1023):
                value = 0xa513 ^ addr
                config = MODE | sm << 28 | addr << 16
                tick(reset=True)
                tick(bus=(RX, config))
                tick(sm, top, 0xfc000000 | addr << 16 | value, pop=True)
                tick(mem=(addr, value), status=config | addr)
                question = (addr << 16 | 9) if top else (9 << 16 | addr)
                tick(sm, top, question, pop=True)
                tick()
                tick(sm, reply=value * 65537, status=config | addr)
    tick(reset=True)
    tick(bus=(PTR, 21))
    tick()
    tick(bus=(DATA, 0x1234))
    tick()
    for flags in range(16):
        config = sum(bit for i, bit in enumerate((RUN, LOOK, BYTE, WRITE)) if flags >> i & 1)
        expected = config
        if not config & LOOK:
            expected &= ~(BYTE | WRITE | RUN)
        if config & BYTE:
            expected &= ~WRITE
        tick(bus=(RX, config), status=expected)
        if config & RUN and config & LOOK and expected != MODE:
            tick(word=WRITE | 21 << 16 | (43 if config & BYTE else 21), pop=True)
            tick()
            tick(reply=0x12 if config & BYTE else 0x12341234, mem=(21, 0x1234))
    tick(bus=(RX, RUN | WRITE | 22 << 16 | 21))
    tick(word=WRITE | 9 << 16 | 0xabcd, pop=True)
    tick(mem=(21, 0xabcd), status=22 << 16 | 22)
    tick(bus=(RX, MODE))
    tick(word=0x04150013, pop=True)
    tick(reset=True, status=0, mem=(21, 0xabcd))
    tick(bus=(RX, MODE))
    tick(bus=(PTR, 21))
    tick()
    tick(word=0x04150013, pop=True)
    tick(mem=(21, 19))
    tick(bus=(PTR, 70))
    tick()
    tick(word=WRITE | 42 << 16 | 99, pop=True)
    tick(bus=(DATA, 5), mem=(70, 5), status=MODE | 42, label="host priority")       # (the address of the write in hand)
    tick(status=MODE | 42, label="host refill")
    tick(status=MODE | 42, mem=(42, 99))
    tick(bus=(PTR, 21))
    tick()
    tick(word=WRITE | 21 << 16 | 77, pop=True)
    tick(mem=(21, 77))
    for _ in range(16):
        tick()
    tick(read=77, label="prefetched STORE_DATA")
    tick(bus=(RX, MODE), word=0x04150013, pop=True, label="identical rearm")
    tick(mem=(21, 77), label="a write of STREAM_RX drops the word in transit")


def model():
    from mimic.store import MimicStore
    dev = MimicStore()
    # the vectors put words into a queue and set a register by hand, past the
    # host's bus: the replay (verif/replay) cannot follow that and leaves this
    # model out. The same vectors run on the Verilog itself, below.
    dev.set_by_hand = True

    def tick(sm=0, top=0, word=None, bus=None, reset=False, pop=False,
             reply=None, mem=None, status=None, read=None, label=""):
        if reset:
            dev.reset()
        else:
            fifo = dev.fifo[sm]
            dev.sm[sm].extctrl = top << 10
            if word is not None:
                fifo.rx.append(word)
            if read is not None:
                check(label, dev.own_read(DATA), read)
            dev.step(bus=("r", DATA) if read is not None else ("w", *bus) if bus else None)
            if word is not None:
                check(label + " pop", int(not fifo.rx), int(pop))
            check("reply", fifo.tx.popleft() if fifo.tx else -1, reply if reply is not None else -1)
        if mem:
            check(label + " memory", dev.mem[mem[0]], mem[1])
        if status is not None:
            check(label + " status", dev.own_read(RX), status)

    errors = []

    def check(label, got, want):
        if got != want:
            errors.append(f"{label}: got {got:#x}, expected {want:#x}")

    vectors(tick)
    if errors:
        print(*errors, sep="\n")
    return bool(errors)


def rtl():
    lines = ["""
module test;
reg clk=0, rst=1, we, re;
reg [6:0] a;
reg [31:0] d;
reg [127:0] head;
reg [3:0] empty, top_bits;
wire [31:0] data, answer;
wire pop, send;
wire [6:0] dest;
integer errors=0;
mimic_store dut(.clk(clk),.rst_n(rst),.h_addr(a),.h_we(we),.h_re(re),
 .h_wdata(d),.h_rdata(data),.rx_empty(empty),.rx_top(top_bits),.rx_head(head),
 .tx_full(4'b0),.seq_idle(1'b1),.seq_setup(1'b0),.seq_target(1'b0),.page_mask(20'b0),
 .page_val(20'b0),.c_re(pop),.c_we(send),.c_wdata(answer),.c_addr(dest));
initial begin
"""]

    def check(label, expr, want):
        lines.append(f'if ({expr} !== {want}) begin errors=errors+1; $display("{label}: got %h expected {want:#x}", {expr}); end')

    def tick(sm=0, top=0, word=None, bus=None, reset=False, pop=False,
             reply=None, mem=None, status=None, read=None, label=""):
        a, d = bus or (DATA if read is not None else RX, 0)
        lines.append(f"rst={int(not reset)}; we={int(bool(bus))}; re={int(read is not None)}; a={a}; d={d};")
        lines.append(f"head=128'h{(word or 0) << (32*sm):x}; empty={15 ^ ((word is not None) << sm)}; top_bits={top << sm}; #2;")
        if read is not None:
            check(label, "data", read)
        if word is not None:
            check(label + " pop", "pop", int(pop))
        if pop:
            check("RXF", "dest", 0x27 + 16 * sm)
        check("send", "send", int(reply is not None))
        if reply is not None:
            check("TXF", "dest", 0x26 + 16 * sm)
            check("reply", "answer", reply)
        lines.append("clk=1; #2; clk=0; we=0; re=0; a=31; #2;")
        if mem:
            check(label + " memory", f"dut.mem[{mem[0]}]", mem[1])
        if status is not None:
            check(label + " status", "data", status)

    vectors(tick)
    lines.append('if (errors) $fatal(1, "%d failures", errors); $finish; end endmodule')
    with tempfile.TemporaryDirectory() as folder:
        src = Path(folder) / "test.v"
        src.write_text("\n".join(lines))
        exe = src.with_suffix(".vvp")
        subprocess.run(["iverilog", "-g2012", "-Isrc", "-o", exe, src, "src/mimic_store.v"], check=True)
        return subprocess.call(["vvp", exe])


if __name__ == "__main__":
    sys.exit({"model": model, "rtl": rtl}[sys.argv[1]]())
