"""The untrusted side: one simulated Mimic with its host, behind a pipe.

    python3 chip.py CANDIDATE.py PHASE_NS

It speaks the line-by-line protocol of the test files (FORMAT.md, part 3).
The chip runs at 48 MHz, so it sees the wires and changes them only on its
own clock edges, at whole nanoseconds. Wires A, B, C, D are pads 0 to 3.
CANDIDATE.py defines setup(desk), which loads the chip before the wires are powered,
and serve(desk), which runs from power-up on. `desk` is all the outside processor has:

    desk.host           the calls of mimic.host, over SPI (desk.host.bus is the bus)
    desk.run(clocks)    let time pass
    desk.interrupt()    the chip's interrupt pin
    desk.flag(pad)      the level of output pad 12, 13, 14 or 15, wired to the processor

After power-up the registers that show pads, program counters or a machine's
working registers cannot be read: that would let the processor watch the wires.

With INVENTED_VERILOG=1 every clock also runs on the chip's Verilog (build it with
`make -C verif/replay`), and a difference ends the run with an error.
"""
import importlib.util
import json
import os
import sys

THINK = 24          # clocks after each SPI transaction for the outside processor (0.5 us)
SLEEP = 96_000      # quiet clocks (2 ms) after which the chip waits for the next edge


class Over(Exception):
    """The controller closed the pipe. The capture is complete."""


class Wires:
    def __init__(self, phase, lines, answer):
        self.phase, self.lines, self.answer = phase, lines, answer
        self.k = 0
        self.level = 0xF
        self.low = self.sent = 0        # wires the chip pulls low: now, and as last told
        self.quiet = 0
        self.waiting = None             # a message not yet answered
        self.asleep = False
        self.sim = None
        self.powered = False

    def time(self, k):
        return self.phase + k * 125 // 6

    def read(self):
        line = self.lines.readline()
        if not line:
            raise Over
        return json.loads(line)

    def pads(self):
        """Levels on this clock edge. What the chip put out on the last clock
        reaches the wires on this edge."""
        if not self.powered:
            return 0xF
        now, after = self.time(self.k), self.time(self.k + 1)
        self.k += 1
        if self.sim.out:
            out, oe = self.sim.out[-1] & 0xF, self.sim.oe[-1] & 0xF
            if out & oe:
                raise RuntimeError("the chip drives a wire high")
            self.low = oe
        if self.asleep and self.low:
            raise RuntimeError("the chip answered after %d quiet clocks" % SLEEP)
        self.quiet = 0 if self.low or self.sent else self.quiet + 1
        while True:
            message = self.waiting or self.read()
            at, changes, wake = message
            if at > now:
                self.waiting = message
                return self.level
            self.waiting, self.asleep = None, False
            for wire, level in changes.items():
                bit = 1 << "ABCD".index(wire)
                self.level = self.level | bit if level else self.level & ~bit
                self.quiet = 0
            drive = {}
            if wake and at == now:
                drive = {w: 0 if self.low >> i & 1 else None for i, w in enumerate("ABCD")
                         if (self.low ^ self.sent) >> i & 1}
                self.sent = self.low
            self.asleep = at == now and self.quiet > SLEEP
            self.answer([drive, None if self.asleep else after if at == now else now])


class Desk:
    def __init__(self, sim):
        self.host, self.run, self.interrupt = sim.host, sim.run, sim.model.host_irq
        self._out = sim.out

    def flag(self, pad):
        if pad not in (12, 13, 14, 15):
            raise ValueError("only output pads 12 to 15 are wired to the processor")
        return self._out[-1] >> pad & 1


def close_the_windows(bus, wires):
    """From power-up on, refuse to read what shows a level or a moment."""
    from mimic import regs as R
    hidden = {R.DBG_PADOUT, R.DBG_PADOE, R.PINS} | {
        R.sm_reg(sm, offset) for sm in range(4) for offset in (
            R.SM_ADDR, R.SM_INSTR, R.SM_DBG_X, R.SM_DBG_Y, R.SM_DBG_ISR, R.SM_DBG_OSR, R.SM_DBG_STATE)}
    for name in ("read", "read_stream"):
        def guarded(addr, *more, read=getattr(bus, name)):
            if wires.powered and addr in hidden:
                raise PermissionError("register 0x%02X shows the wires" % addr)
            return read(addr, *more)
        setattr(bus, name, guarded)


def main():
    recorder = None
    if os.environ.get("INVENTED_VERILOG"):
        import recorder         # before the first model is made
    from mimic.sim import Sim

    spec = importlib.util.spec_from_file_location("candidate", sys.argv[1])
    candidate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(candidate)
    out = sys.stdout
    sys.stdout = sys.stderr
    wires = Wires(int(sys.argv[2]), sys.stdin,
                  lambda reply: print(json.dumps(reply, separators=(",", ":")), file=out, flush=True))
    sim = Sim(pads=wires.pads, spi=True, clk_per_bit=8, write_clk_per_bit=6)
    wires.sim = sim
    for name in ("xfer", "xfer_write", "xfer_nibble"):     # the processor needs time as well
        def slow(tx, send=getattr(sim.bus, "_" + name, None) or getattr(sim.spi, name)):
            rx = send(tx)
            sim.model_bus.idle(THINK)
            return rx
        setattr(sim.bus, "_xfer" if name == "xfer" else name, slow)
    close_the_windows(sim.host.bus, wires)
    desk = Desk(sim)
    try:
        candidate.setup(desk)
        wires.powered = True
        candidate.serve(desk)
        while True:
            sim.run(1000)
    except Over:
        pass
    if recorder:
        recorder._finish()
        (clocks, status, said), = recorder.done
        if status or said != "%d clocks identical" % clocks:
            print("the Verilog differs from the model:", said, file=sys.stderr)
            sys.exit(3)
        print("the Verilog did the same on %d clocks" % clocks, file=sys.stderr)


if __name__ == "__main__":
    main()
