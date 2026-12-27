"""Exercise the actual board scripts via machine.mem32 and the Verilated core."""
import ctypes
import io
import struct
import sys
import types
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import random_machines as first
import random_second as second
import random_third as third

first.model_paths()
from test_silicon_irq_release import Registers, R
from mimic.model import Mimic

FIELDS = "pc x y isr osr isr_cnt osr_cnt delay exec_instr exec_valid forced phase wait_index child_blocked div_cnt div_frac div_late clkdiv execctrl shiftctrl pinctrl".split()
LABELS = "read pads_out pads_oe irq fdebug enable compat input_stage imem_ptr".split()
LABELS += [f"sm{i}.{name}" for i in range(4) for name in FIELDS]
LABELS += [f"sm{i}.{q}.{j}" for i in range(4) for q in ("tx", "rx") for j in ["count", *range(8)]]
FORMAT = struct.Struct(f"={len(LABELS)}I")
IDS = range(-1, 2048)
HERE = first.HERE


def snapshot(m, answer):
    state = [answer or 0, m.pads_out, m.pads_oe, m.irq, m.fdebug, m.sm_enable,
             m.pio_compat, m.input_stage, m.imem_ptr | m.imem_mask << 8]
    for s in m.sm:
        state.extend((s.pc, s.x, s.y, s.isr, s.osr, s.isr_cnt, s.osr_cnt, s.delay, s.exec_instr,
                      s.exec_valid, s.forced, s.phase, s.wait_index, s.child_blocked,
                      s.div_cnt, s.div_frac, s.div_late, s.clkdiv, s.execctrl, s.shiftctrl, s.pinctrl))
    for f in m.fifo:
        for q in (f.tx, f.rx):
            state.append(len(q))
            state.extend(q)
            state.extend([0]*(8-len(q)))
    return FORMAT.pack(*state)


class Bus(Registers):
    GLOBAL = {**Registers.GLOBAL, 60: R.DBG_PADOUT, 64: R.DBG_PADOE}

    def __init__(self, suite, library, model):
        self.chip, self.pads = model(), {}
        self.suite = suite
        self.current = "setup"
        self.clocks = 0
        self.rtl = ctypes.CDLL(library) if library else None
        if self.rtl:
            self.rtl.reset_core.restype = None
            self.rtl.edge.restype = None
            self.rtl.edge.argtypes = [ctypes.c_uint32]*4 + [ctypes.c_void_p]
            self.rtl.reset_core()
            self.buffer = ctypes.create_string_buffer(FORMAT.size)
        self.tick(("w", R.PIO_COMPAT, 0x50))

    def tick(self, bus=None):
        m = self.chip
        pins = m.pads_out & m.pads_oe
        answer = m.step(pins, bus)
        self.clocks += 1
        if self.rtl:
            op = 0 if not bus else 1 if bus[0] == "w" else 2
            self.rtl.edge(pins, op, bus[1] if bus else 0, bus[2] if op == 1 else 0, self.buffer)
            ref = snapshot(m, answer)
            if self.buffer.raw != ref:
                diff = [(n, a, b) for n, a, b in zip(LABELS, FORMAT.unpack(ref),
                                                       FORMAT.unpack(self.buffer.raw)) if a != b]
                detail = (self.suite, self.current, self.clocks, pins, bus, diff)
                Path("third-mismatch.txt").write_text(repr(detail))
                self.rtl = None
                raise AssertionError(detail)
        return answer

    def access(self, *bus):
        self.tick()
        self.tick()
        return self.tick(bus)

    def settle(self, us):
        for _ in range(270):
            self.tick()


def run(suite, library=None, model=Mimic, ids=IDS):
    source = {1: first.SCRIPT.read_text, 2: second.script,
              3: third.script}[suite]()
    regs = Bus(suite, library, model)
    env = {"__name__": "offline"}
    fake = types.SimpleNamespace(mem32=regs, freq=lambda: 125000000)
    stream = io.StringIO()
    with patch.dict(sys.modules, machine=fake), patch("time.sleep_us", regs.settle, create=True), \
            redirect_stdout(stream):
        exec(source, env)
        generate = env["case"]

        def tracked(k):
            if library and Path("third-mismatch.txt").exists():
                raise RuntimeError("see third-mismatch.txt")
            pair = generate(k)
            regs.current = (k, pair)
            if k % 256 == 0:
                print(suite, k, regs.clocks, file=sys.stderr, flush=True)
            return pair

        env["case"] = tracked
        env["main"](ids)
    assert regs.pads == {0x40014014: 5, 0x4001401c: 5}
    rows = first.parse(stream.getvalue(), ids)
    assert all(rows[k, 0] == rows[k, 1] for k in ids)
    print(suite, len(ids)-1, "pairs", regs.clocks, "clocks", library or "model", flush=True)
    return {k: rows[k, 0] for k in ids}


def check(suite, library):
    rows = run(suite, library)
    if suite == 3 and third.EXPECTED.exists():
        frozen = third.expected()
        bad = [k for k in IDS if rows[k] != frozen[k]]
        if bad:
            raise AssertionError(f"changed predictions for {bad}")
        print("all predictions reproduced")
    elif suite == 3:
        with third.EXPECTED.open("x") as out:
            print("# PIO_COMPAT 0x50 unmodified model. Third measurements pending.", file=out)
            for k in IDS:
                print(k, *rows[k], file=out)
    else:
        filename = ("machines", "second")[suite-1] + "-2026-12-26.txt"
        measured = first.parse((HERE / filename).read_text(), IDS)
        bad = [k for k in IDS if any(rows[k] != measured[k, t] for t in (0, 1))]
        print("prior Pico differences", len(bad), bad, flush=True)
        assert not bad


if __name__ == "__main__":
    check(int(sys.argv[1]), sys.argv[2])
