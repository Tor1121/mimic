"""Can a store read ever escape the current frame?"""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def streams(chip):
    sys.path[:0] = [str(chip / path) for path in ("sw", "sw/tests", "verif/replay")]
    from guarded import GuardedEthernet
    from last_read import SavedEthernet
    from mimic import regs as R
    from mimic.drivers.ethernet import StoreEthernet
    from mimic.store import StoreHost
    from test_ethernet_store_rx import RX

    class Bus:
        def idle(self, n):
            pass

        def write(self, addr, value):
            log.append((addr, value))

        def read(self, addr):
            log.append((addr, None))
            if addr == R.STREAM_RX:
                return (limit << 16) | reached | ((reached < limit) << 31)
            if addr == R.sm_reg(0, R.SM_DBG_X):
                return (receiver.ROOM - bits) & 0xffffffff
            if addr in (R.STORE_DATA, R.IRQ, R.sm_reg(0, R.SM_ADDR), R.sm_reg(0, R.SM_DBG_OSR)):
                return 0
            raise ValueError(addr)

    lines = []
    for name, driver in (("SAVED", SavedEthernet), ("GUARDED", GuardedEthernet),
                         ("OLD", StoreEthernet)):
        receiver = driver.__new__(driver)
        receiver.host = StoreHost(Bus())
        receiver._idle = RX[receiver.RX_PROGRAM].public["idle"]
        limit = receiver.WORDS
        log = []
        receiver.host.stream_rx(0, 0, limit)
        if log != [(R.STREAM_RX, 0x80000000 | (limit << 16))]:
            raise ValueError(log)
        lines.append(f"localparam [31:0] {name} = 32'h{log[0][1]:08x};")
        # Sample all tail lengths at the bottom, near the minimum frame
        # and at the top. The solver ranges over all lengths in between.
        counts = {}
        for start in (0, 504, receiver.ROOM - 16):
            for bits in range(start, min(start + 19, receiver.ROOM + 2)):
                whole = bits // 16
                final = whole + 2 + (name == "GUARDED")
                request = whole + (bits % 16 >= 8) if name == "SAVED" else whole + 2
                receiver.listening = True
                reached = final - 1
                log = []
                if receiver.poll_raw() is not None or not receiver.listening or any(v is not None for _, v in log):
                    raise ValueError((bits, log))
                reached = final
                log = []
                if receiver.poll_raw() != (bytes(bits // 8), False) or receiver.listening:
                    raise ValueError((bits, log))
                tail = [(R.STREAM_RX, 0), (R.STORE_PTR, 0)] + [(R.STORE_DATA, None)] * request
                if log[-len(tail):] != tail or sum(a == (R.STREAM_RX, None) for a in log) != 1 + (name == "GUARDED"):
                    raise ValueError((bits, log))
                if bits in (512, 520):
                    counts[bits // 8] = len(log)
        print(name, "poll transfers", counts, flush=True)
    if GuardedEthernet.ROOM != SavedEthernet.ROOM or SavedEthernet.ROOM != 12144:
        raise ValueError("frame length changed")
    lines.append(f"localparam [13:0] MAX_BITS = {SavedEthernet.ROOM + 1};")
    return "\n".join(lines) + "\n"


def run(chip, work):
    for name in ("mimic_store.v", "mimic_regs.vh"):
        shutil.copyfile(chip / "src" / name, work / name)
    for name in ("addresses.v", "addresses.sby"):
        shutil.copyfile(HERE / name, work / name)
    (work / "streams.vh").write_text(streams(chip))

    def assertion(fragment):
        lines = (work / "addresses.v").read_text().splitlines()
        number, = [k for k, line in enumerate(lines, 1) if fragment in line]
        return rf"failed assertion .* at addresses[.]v:{number}[.].* step [0-9]+\b"

    for task, pattern in (
        ("order", "successful proof by k-induction"),
        ("past", assertion("assert(addr < written)")),
        ("fast", assertion("assert(reply == {16'd0, expected})")),
        ("again", "Reached cover statement in step "),
    ):
        expected = "FAIL" if task in ("past", "fast") else "PASS"
        result = subprocess.run(["sby", "-f", "addresses.sby", task], cwd=work,
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (work / (task + ".log")).write_text(result.stdout)
        if result.returncode or f"DONE ({expected}," not in result.stdout or not re.search(pattern, result.stdout):
            raise RuntimeError(result.stdout[-2300:])
        for line in result.stdout.splitlines():
            if re.search(pattern, line) or "DONE (" in line:
                print(line, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chip", type=Path)
    parser.add_argument("--keep", type=Path)
    args = parser.parse_args()
    if args.keep:
        args.keep.mkdir()
        run(args.chip.resolve(), args.keep)
    else:
        with TemporaryDirectory() as d:
            run(args.chip.resolve(), Path(d))
