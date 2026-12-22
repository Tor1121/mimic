"""Compare the two assembled receivers in the actual state machine."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def images(chip):
    sys.path[:0] = [str(chip / path) for path in ("sw", "sw/tests", "verif/replay")]
    from last_read import SavedEthernet
    from mimic.drivers.ethernet import StoreEthernet
    from mimic.sim import Sim
    from test_ethernet_store_rx import RX, TX, RD, TD

    fields = "clkdiv execctrl shiftctrl pinctrl extctrl wdt_limit".split()

    def load(driver):
        b = Sim()
        driver(b.host, TX, RX, TD, RD, pulse_log2=None)
        return b.model.imem[0], [getattr(b.model.sm[0], name) for name in fields]

    before, original = load(StoreEthernet)
    after, settings = load(SavedEthernet)
    changed = [(i, x, y) for i, (x, y) in enumerate(zip(before, after)) if x != y]
    if len(before) != 32 or len(after) != 32 or changed != [(18, 0x4002, 0xa0e0)] or original != settings:
        raise ValueError((changed, original, settings))
    lines = []
    for key, data in zip(fields, settings):
        size = 24 if key == "wdt_limit" else 32
        lines.append(f"localparam [{size-1}:0] {key.upper()} = {size}'h{data:x};")
    for key, code in (("ORIGINAL", before), ("TRIAL", after)):
        text = "".join(f"{word:04x}" for word in reversed(code))
        lines.append(f"localparam [511:0] {key} = 512'h{text};")
    return "\n".join(lines) + "\n"


def run(chip, work):
    for name in ("mimic_sm.v", "mimic_regs.vh"):
        shutil.copyfile(chip / "src" / name, work / name)
    for name in ("saved.v", "saved.sby"):
        shutil.copyfile(HERE / name, work / name)
    (work / "images.vh").write_text(images(chip))
    number, = [i for i, line in enumerate((work / "saved.v").read_text().splitlines(), 1)
               if "assert(osr[1][0] == good)" in line]
    for task, pattern in (
        ("same", "successful proof by k-induction"),
        ("free", r"Reached cover statement in step [0-9]+ "),
        ("wrong", rf"failed assertion .* at saved[.]v:{number}[.].* step [0-9]+\b"),
    ):
        expected = "FAIL" if task == "wrong" else "PASS"
        result = subprocess.run(["sby", "-f", "saved.sby", task], cwd=work,
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (work / (task + ".log")).write_text(result.stdout)
        if result.returncode or f"DONE ({expected}," not in result.stdout or not re.search(pattern, result.stdout):
            raise RuntimeError(result.stdout[-2000:])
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
