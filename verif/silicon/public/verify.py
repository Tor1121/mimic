"""Offline lockstep and negative controls. No serial device access."""
import argparse
import ctypes
import io
import sys
import types
from contextlib import redirect_stdout
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch

import corpus
from corpus import HERE
from public_pio import WEAK

sys.path.insert(0, str(HERE.parent))
import third_check as lock
import third_faults


class Bench(lock.Bus):
    mask = inverted = drain = 0

    def tick(self, bus=None):
        m = self.chip
        # The upper eight pads of the model are output-only. The RP2040
        # mapping uses them only for fixed-direction output lanes.
        pins = ((m.pads_out & (m.pads_oe | 0xff00)) | (self.drain & m.pads_oe))
        pins = (pins ^ self.inverted) & self.mask
        answer = m.step(pins, bus)
        if m.sm_enable & 1:
            n = len(self.current[1])
            assert m.sm[0].pc < n and n <= m.sm[1].pc < n + len(self.current[11]), (self.current[0], m.sm[0].pc, m.sm[1].pc)
        self.clocks += 1
        if self.rtl:
            op = 0 if not bus else 1 if bus[0] == "w" else 2
            self.rtl.edge(pins, op, bus[1] if bus else 0, bus[2] if op == 1 else 0, self.buffer)
            ref = lock.snapshot(m, answer)
            if self.buffer.raw != ref:
                diff = [(n, a, b) for n, a, b in zip(lock.LABELS, lock.FORMAT.unpack(ref),
                                                       lock.FORMAT.unpack(self.buffer.raw)) if a != b]
                detail = self.current, self.clocks, pins, bus, diff
                Path("public-mismatch.txt").write_text(repr(detail))
                self.rtl = None
                raise AssertionError(detail)
        return answer

    def settle(self, us):
        # Test for quiescence before the hardware read. Free-running
        # divider counters are omitted. PC alone cannot detect a delay.
        self.stable = True
        for j in range(768):
            self.tick()
            if j >= 640:
                m = self.chip
                now = (m.pads_out, m.pads_oe, m.irq, [
                    (s.pc, s.x, s.y, s.isr, s.osr, s.isr_cnt, s.osr_cnt, s.delay,
                     s.phase, s.exec_valid, tuple(f.tx), tuple(f.rx))
                    for s, f in zip(m.sm[:2], m.fifo)])
                if j > 640 and now != old:
                    self.stable = False
                old = now


def run(programs, library=None, fault=None):
    model = third_faults.mutant(fault) if fault else lock.Mimic
    regs = Bench("public", library, model)
    env = {"__name__": "offline"}
    fake = types.SimpleNamespace(mem32=regs, freq=lambda: 125000000, disable_irq=lambda: 0,
                                 enable_irq=lambda key: None)
    with patch.dict(sys.modules, machine=fake), patch("time.sleep_us", regs.settle, create=True):
        exec((HERE / "reader.py").read_text(), env)
    results = {}
    batches = [(i, range(3)) for i in programs] + [(i, (3,)) for i in corpus.LATE if i in programs]
    for i, trials in batches:
        p = programs[i]
        for t in trials:
            c = corpus.case(i, p, t)
            regs.current = c
            regs.mask = c[9] | c[10]
            regs.inverted = c[10] if 93 <= i <= 96 else 0
            regs.drain = c[9] if i in (12, 13) else 0
            out = io.StringIO()
            with redirect_stdout(out):
                env["run"](c)
            assert all(value == 5 for value in regs.pads.values())
            lines = out.getvalue().splitlines()
            assert len(lines) == 2 and lines[0].split()[2:] == lines[1].split()[2:], c[0]
            fast = regs.stable and c[3] <= 1024 and c[12] <= 1024
            results[c[0]] = (fast, lines)
        if i % 10 == 0:
            print("through", i, regs.clocks, flush=True)
    print(len(results), "cases", regs.clocks, "clocks", fault or library, flush=True)
    return results


def projection(line, fast):
    return line.split()[2:] if fast else line.partition("|")[0].split()[2:]


def scored(key, line, fast):
    """Without the full-speed part where a wire hangs on a weak pull."""
    return line.partition("|")[0].split()[10:] if key // 10 in WEAK else projection(line, fast)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cache", type=Path)
    ap.add_argument("--library", required=True)
    ap.add_argument("--raw", type=Path)
    args = ap.parse_args()
    programs = corpus.assemble(args.cache)
    rows = run(programs, args.library)
    if args.raw:
        with args.raw.open("x") as out:
            print("# public 125000000", file=out)
            for fast, lines in rows.values():
                print(*lines, sep="\n", file=out)
            print("# done", file=out)
    text = "# Unmodified model 0x50. Public Pico readings pending.\n"
    for key, (fast, lines) in rows.items():
        text += str(key) + " " + " ".join(projection(lines[0], fast)) + "\n"
    dest = HERE / "expected.txt"
    if dest.exists():
        assert dest.read_text() == text
    else:
        with dest.open("x") as out:
            out.write(text)
    print("including full speed state", sum(a for a, _ in rows.values()), flush=True)
    with ProcessPoolExecutor(4) as pool:
        jobs = {name: pool.submit(run, programs, fault=name) for name in third_faults.FAULTS}
    for name, future in jobs.items():
        mutant = future.result()
        bad = [k for k, (fast, lines) in rows.items()
               if scored(k, lines[0], fast) != scored(k, mutant[k][1][0], fast)]
        print(name, len(bad), "cases", len({k//10 for k in bad}), "programs", sorted({k//10 for k in bad}), flush=True)


if __name__ == "__main__":
    main()
