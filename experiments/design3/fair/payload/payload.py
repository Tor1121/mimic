# SPDX-License-Identifier: Apache-2.0
"""Independently check a five-page transfer, from SRAM reads to the resumed SMs."""
import argparse
import csv
from pathlib import Path
import subprocess

PAGES = (31, 0, 9, 22, 17)
FIELDS = """we fair hold pend queued pins busy sm page word
    jump wen ren address dout engine ptr mask bus_we bus_re bus_addr bus_data accept
    setup go sw_addr sw_data iw_addr iw_mask issue forced taken pc x memory""".split()


def image(page, offset):
    # Each word identifies its source. The marker is nonzero even for page 0.
    if offset == 0:
        return 0xE020 | (page ^ 11)                  # SET X, marker
    if offset == 1:
        return (page << 8) | 1                      # JMP 1 [page]
    return 0x4000 | ((32*page + offset)*7919 & 0x3FFF)


def pack(values, width):
    return sum(value << (i*width) for i, value in enumerate(values))


class Mismatch(AssertionError):
    def __init__(self, t, field, want, got):
        self.t, self.field = t, field
        super().__init__(f"clock {t}, {field} expected {want:#x}, got {got:#x}")


def decode(stdout):
    trace = []
    for line in stdout.splitlines():
        if line.startswith("TRACE "):
            _, clock, *values = line.split()
            if int(clock) != len(trace) or len(values) != len(FIELDS):
                raise ValueError(f"invalid trace at {len(trace)}")
            # Unknown or high-impedance digits must fail conversion.
            trace.append(dict(zip(FIELDS, (int(v, 16) for v in values))))
    if len(trace) != 498:
        raise ValueError(f"incomplete trace: {len(trace)} clocks")
    return trace


def check(trace, repeat_at, corrupt=False):
    # t=0 follows the simultaneous SETs. Each row describes state at t and
    # inputs for the next rising edge. No streams or waiting host operations.
    memory = [0]*128
    for sm, page in enumerate(PAGES[:4]):
        memory[32*sm] = 0xE000 | page
    for t, row in enumerate(trace):
        def expect(**values):
            for field, want in values.items():
                if row[field] != want:
                    raise Mismatch(t, field, want, row[field])

        job, phase = divmod(t, 99)
        active = job < 5
        sm = job % 4
        mask = 1 << sm
        hold = (15, 15, 13, 9, 1, 0)[job]
        pend = (14, 13, 9, 1, 0, 0)[job] | int(job == 0 and t > repeat_at)
        queued = list(PAGES[:4])
        if t > repeat_at:
            queued[0] = PAGES[4]
        expect(we=t == repeat_at, fair=1, busy=active, hold=hold, pend=pend,
               pins=pack(PAGES[:4], 5), queued=pack(queued, 5), wen=0, bus_re=0)
        if active:
            page = PAGES[job]
            expect(sm=sm, page=page, word=min(32, (phase+1)//3))

        def wanted(offset):
            return image(page, offset) ^ int(corrupt and page == 17 and offset == 23)

        # Each fetch after the first overlaps the preceding write's setup.
        fetch = active and (phase == 0 or (phase <= 92 and phase % 3 == 2))
        expect(ren=fetch)
        if fetch:
            expect(address=page*32 + (phase+1)//3)
        if active and (phase == 1 or (3 <= phase <= 93 and phase % 3 == 0)):
            expect(dout=wanted(phase//3))

        transfer = active and 1 <= phase <= 96
        accept = transfer and phase % 3 == 1
        setup = transfer and phase % 3 == 2
        go = transfer and phase % 3 == 0
        expect(engine=accept, accept=accept, setup=setup, go=go,
               bus_we=accept or phase == 97)
        if transfer:
            offset = (phase-1)//3
            data = wanted(offset)
            if accept:
                expect(ptr=offset, mask=mask, bus_addr=0x10, bus_data=data)
            else:
                expect(iw_addr=offset, iw_mask=mask, sw_addr=0x10, sw_data=data)
            if go:
                memory[32*sm + offset] = data
        expect(memory=pack(memory, 16))

        # SM0 stays held after the first jump. Its first page must never run.
        expect(issue=mask if phase == 97 else 0, jump=phase == 98,
               forced=mask if phase == 98 else 0, taken=mask if phase == 98 else 0)
        if phase == 97:
            expect(bus_addr=0x24 + 16*sm, bus_data=0)
        pc = [int(not 99 <= t <= 495), int(t != 198), int(t != 297), int(t != 396)]
        releases = (495, 198, 297, 396)
        x = [(page ^ 11) if t > end else 0
             for page, end in zip((17, 0, 9, 22), releases)]
        expect(pc=pack(pc, 5), x=pack(x, 32))


def save(path, trace):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("sm page offset read_edge address sample_hex accept_edge bus_hex "
                        "commit_edge sequencer_hex imem_hex".split())
        for job in range(5):
            base = 99*job
            for offset in range(32):
                read = base + (3*offset if offset else 1)
                accept = base + 3*offset + 2
                commit = accept + 1
                bus = trace[accept-1]
                live = trace[commit]
                value = live["memory"] >> (16*(32*bus["sm"] + bus["ptr"])) & 0xFFFF
                writer.writerow([bus["sm"], bus["page"], bus["ptr"], read,
                                 trace[read-1]["address"], f'{trace[read]["dout"]:04x}',
                                 accept, f'{bus["bus_data"]:04x}', commit,
                                 f'{live["sw_data"]:04x}', f'{value:04x}'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    out = args.out.resolve()
    out.mkdir(exist_ok=False)
    src = args.chip.resolve() / "src"
    rtl = [src / f"mimic_{m}.v" for m in "core sm fifo cfg seq crc mrx store".split()]
    words = [image(page, offset) for page in PAGES for offset in range(32)]
    if len(set(words)) != 160:
        raise ValueError("non-unique image")
    (out / "words.hex").write_text("".join(f"{w:04x}\n" for w in words))
    for latch in (1, 0):
        sim = f"sim-{latch}"
        subprocess.run(["iverilog", "-g2012", "-I", src, "-s", "payload",
                        f"-Ppayload.LATCH={latch}", "-o", sim,
                        Path(__file__).with_suffix(".sv").resolve(), *rtl], cwd=out, check=True)
        for repeat_at, bad in ((46, False), (98, False), (46, True)):
            case = f"latch-{latch}-repeat-{repeat_at}" + ("-corrupt" if bad else "")
            command = ["vvp", sim, f"+repeat_at={repeat_at}"] + (["+corrupt"] if bad else [])
            raw = subprocess.check_output(command, cwd=out, text=True)
            (out / (case + ".log")).write_text(raw)
            trace = decode(raw)
            try:
                check(trace, repeat_at)
            except Mismatch as error:
                if not bad or (error.t, error.field) != (465, "dout"):
                    raise
                # The deliberately altered word alone must explain the
                # rejection. Check the entire damaged trace, including X.
                check(trace, repeat_at, corrupt=True)
                print(case, "rejected page 17 offset 23:", error)
                continue
            if bad:
                raise AssertionError("bad image accepted")
            save(out / (case + ".csv"), trace)
            jumps = [t+1 for t, row in enumerate(trace) if row["taken"]]
            print(case, "160 words checked, JMP 0 edges", *jumps)


if __name__ == "__main__":
    main()
