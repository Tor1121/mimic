"""Windows CPython host. No Git, pioasm, Node, pyserial or mpremote needed."""
import argparse
import contextlib
import ctypes
import os
from pathlib import Path
import re
import time

from corpus import HERE, assemble, case, PROFILES, LATE, settings


# These release a wire and leave it to the pad's own weak pull. How long it then
# takes to move is up to the wire, not to the PIO, and the prediction has it move
# at once. Decided before any reading: score only their stopped-clock state, where
# microseconds pass between two ticks. slow_wires.py finds them.
WEAK = (12, 13, 38, 39, 52, 53, 54, 55)


class Pico:
    """USB serial using the Windows API and the MicroPython raw REPL."""

    def __init__(self, port):
        if os.name != "nt" or not re.fullmatch(r"COM[1-9][0-9]*", port.upper()):
            raise ValueError("Specify a Windows COM port")
        from ctypes import wintypes as win
        self.pending = b""
        self.api = api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.CreateFileW.argtypes = [win.LPCWSTR, win.DWORD, win.DWORD, win.LPVOID,
                                    win.DWORD, win.DWORD, win.HANDLE]
        api.CreateFileW.restype = win.HANDLE
        handle = api.CreateFileW("\\\\.\\" + port.upper(), 0xc0000000, 0, None, 3, 0, None)
        if handle == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        self.handle = win.HANDLE(handle)
        try:
            # Immediate reads, bounded writes. RP2040 USB CDC ignores baud.
            limits = (ctypes.c_uint32 * 5)(0xffffffff, 0, 0, 0, 5000)
            if not api.SetCommTimeouts(self.handle, limits) or not api.EscapeCommFunction(self.handle, 5):
                raise ctypes.WinError(ctypes.get_last_error())
            self.write(b"\r\x03\x03\r\x01")
            self.until(b"raw REPL; CTRL-B to exit\r\n>")
        except BaseException:
            self.api.CloseHandle(self.handle)
            raise

    def write(self, data):
        count = ctypes.c_uint32()
        if not self.api.WriteFile(self.handle, data, len(data), ctypes.byref(count), None):
            raise ctypes.WinError(ctypes.get_last_error())
        if count.value != len(data):
            raise IOError("short serial write")

    def until(self, token):
        deadline = time.monotonic() + 20
        while token not in self.pending:
            if time.monotonic() >= deadline:
                raise TimeoutError("Pico did not answer, check MicroPython and close other terminals")
            buf = ctypes.create_string_buffer(4096)
            count = ctypes.c_uint32()
            if not self.api.ReadFile(self.handle, buf, len(buf), ctypes.byref(count), None):
                raise ctypes.WinError(ctypes.get_last_error())
            if count.value:
                self.pending += buf.raw[:count.value]
            else:
                time.sleep(0.005)
        data, _, self.pending = self.pending.partition(token)
        return data

    def execute(self, code):
        data = code.encode("ascii")
        for offset in range(0, len(data), 192):
            self.write(data[offset:offset+192])
            time.sleep(0.01)
        self.write(b"\x04")
        if self.until(b"OK"):
            raise IOError("unexpected raw REPL acknowledgement")
        result = self.until(b"\x04").decode("ascii").replace("\r\n", "\n")
        error = self.until(b"\x04")
        self.until(b">")
        if error:
            raise RuntimeError(error.decode("utf8", errors="replace"))
        return result

    def close(self):
        try:
            self.write(b"\r\x02")
        finally:
            self.api.CloseHandle(self.handle)


def expected():
    rows = {}
    for line in (HERE / "expected.txt").read_text().splitlines():
        if line.startswith("#"):
            continue
        k, *values = line.split()
        if int(k) in rows:
            raise ValueError("duplicate prediction")
        rows[int(k)] = values
    if list(rows) != [10*i+t for i in sorted(PROFILES) for t in range(3)] + [10*i+3 for i in LATE]:
        raise ValueError("incomplete prediction table")
    return rows


def compare(raw):
    lines = iter(raw.splitlines())
    if next(lines, "") != "# public 125000000":
        raise ValueError("missing or wrong board clock")
    bad = {}
    phase = weak = 0
    want = expected()
    for k, prediction in want.items():
        trials = []
        fast = []
        for t in range(2):
            row = next(lines, "").split()
            if row[:2] != [str(k), str(t)] or row.count("|") != 1:
                raise ValueError(f"missing or invalid case {k} trial {t}")
            sep = row.index("|")
            for part in (row[2:sep], row[sep+1:]):
                if any(not x.isdecimal() or int(x) > 0xffffffff for x in part):
                    raise ValueError(f"invalid reading at {k}")
            fast.append(row[sep+1:])
            for state, extra in ((row[10:sep], 14 if k % 10 == 3 else 0), (fast[-1], 0)):
                if not state:
                    raise ValueError(f"missing state at {k}")
                levels = int(state[0])
                counts = [(levels >> j) & 15 for j in (0, 4, 8, 12)]
                if max(counts) > 8 or len(state) != 15 + sum(counts) + extra:
                    raise ValueError(f"malformed FIFO record at {k}")
            trials.append(row[2:] if "|" in prediction else row[2:sep])
        if k // 10 in WEAK:
            weak += trials[0] != prediction or trials[1] != prediction
            # Leave out the eight sample words and the full-speed state.
            end = prediction.index("|") if "|" in prediction else len(prediction)
            trials = [trial[8:end] for trial in trials]
            prediction = prediction[8:end]
        if trials[0] != trials[1]:
            bad[k] = "repeats differ"
        elif trials[0] != prediction:
            j = next((j for j, (a, b) in enumerate(zip(trials[0], prediction)) if a != b), None)
            bad[k] = "length" if j is None else f"field {j} expected {prediction[j]} got {trials[0][j]}"
        if "|" not in want[k] and k // 10 not in WEAK and fast[0] != fast[1]:
            phase += 1
            print(k, "free-running end state varied")
    if list(lines) != ["# done"]:
        raise ValueError("incomplete or extra readings")
    for k, reason in bad.items():
        print(k, reason)
    print("not scored:", weak, "of", sum(k // 10 in WEAK for k in want),
          "full-speed readings of wires on a weak pull differ")
    print(len(bad), "of", len(want), "different,", phase, "unscored end-state variations")
    return bool(bad)


def collect(board, programs, log):
    if settings(programs) != (HERE / "settings.csv").read_text():
        raise ValueError("settings differ from reviewed manifest")
    if set(programs) != set(PROFILES):
        raise ValueError("incomplete source set")
    header = board.execute((HERE / "reader.py").read_text() +
                           '\nprint("# public", freq())\n')
    if header != "# public 125000000\n":
        raise ValueError("use stock 125 MHz RP2040 MicroPython")
    log.write(header)
    for pos, (i, program) in enumerate(programs.items(), 1):
        code = "\n".join("run(" + repr(case(i, program, t)) + ")" for t in range(3))
        log.write(board.execute(code + "\n"))
        log.flush()
        print(pos, "/", len(programs), i, program.name, flush=True)
    for i in LATE:
        log.write(board.execute("run(" + repr(case(i, programs[i], 3)) + ")\n"))
        log.flush()
    log.write("# done\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    subs = ap.add_subparsers(dest="command", required=True)
    run = subs.add_parser("run")
    run.add_argument("port")
    run.add_argument("path", type=Path)
    subs.add_parser("compare").add_argument("path", type=Path)
    for cmd in (run, subs.add_parser("check")):
        cmd.add_argument("--cache", type=Path, default=Path.home() / ".mimic-pio-sources")
    args = ap.parse_args()
    expected()
    if args.command != "compare":
        programs = assemble(args.cache)
        if args.command == "check":
            print(len(programs), "programs assembled")
            return
        with args.path.open("x", encoding="ascii") as log, contextlib.closing(Pico(args.port)) as board:
            collect(board, programs, log)
    raise SystemExit(compare(args.path.read_text(encoding="ascii")))


if __name__ == "__main__":
    main()
