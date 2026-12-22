# SPDX-License-Identifier: Apache-2.0
"""Run non-driving probes on a spare RP2040, or recheck saved data."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess
import sys

import check_edges as edges
import check_force as force
import check_latency as latency
import check_pico as main
import check_status as status

HERE = Path(__file__).resolve().parent
SCRIPTS = ("board.py", "on_pico.py", "on_pico_status.py", "edges.py", "on_pico_latency.py")
EXTRA = "interruptions.py"

# SYSINFO.CHIP_ID identifies the silicon revision, not a unique board.
BOARD = """import machine, os
device = os.uname()
if "RP2040" not in device.machine.upper():
    raise RuntimeError("RP2040 only")
chip = machine.mem32[0x40000000] & 0xffffffff
if (chip >> 12) & 65535 != 2:
    raise RuntimeError("unexpected SYSINFO part number")
print("D3I RP2040 1 %08x %d" % (chip, machine.freq()))
print("D3I " + device.machine)
print("D3I " + device.version)
"""


def scripts(interruptions):
    return (*SCRIPTS[:-1], EXTRA, SCRIPTS[-1]) if interruptions else SCRIPTS


def digest(folder):
    files = (*scripts((folder / EXTRA).is_file()), "raw.txt", "stderr.txt", "exit.txt")
    return "".join(f"{sha256((folder / name).read_bytes()).hexdigest()}  {name}\n" for name in files)


def capture(folder, port, interruptions=False):
    if port in ("", "+", "list", "auto") or port.startswith("-"):
        raise ValueError("specify the serial port of the selected spare board")
    executable = shutil.which("mpremote")
    if not executable:
        raise RuntimeError("install mpremote on this host")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    cmd = [executable, "connect", port]
    for name in scripts(interruptions):
        if name == "board.py":
            code = BOARD.encode()
        elif name == "edges.py":
            code = edges.emit().encode()
        elif name == EXTRA:
            code = force.emit().encode()
        else:
            code = (HERE / name).read_bytes()
        path = folder / name
        path.write_bytes(code)
        if name not in ("board.py", "on_pico.py"):
            cmd.extend(["+", "soft-reset"])
        cmd.extend(["+", "run", str(path.resolve())])
    print(f"Saving unedited streams and board scripts to {folder}", flush=True)
    outcome = "incomplete"
    try:
        with (folder / "raw.txt").open("xb") as out, (folder / "stderr.txt").open("xb") as err:
            result = subprocess.run(cmd, stdout=out, stderr=err, timeout=180)
            outcome = str(result.returncode)
    finally:
        (folder / "exit.txt").write_text(outcome + "\n")
        (folder / "SHA256SUMS").write_text(digest(folder))


def check(folder):
    if digest(folder) != (folder / "SHA256SUMS").read_text():
        raise ValueError("a saved file changed")
    lines = (folder / "raw.txt").read_text().splitlines()
    ident = re.fullmatch(r"D3I RP2040 1 ([0-9a-f]{8}) ([0-9]+)", lines[0] if lines else "")
    if (not ident or len(lines) < 3 or not all(s.startswith("D3I ") for s in lines[1:3])
            or "RP2040" not in lines[1].upper() or (int(ident[1], 16) >> 12) & 65535 != 2):
        raise ValueError("no confirmed RP2040 identity")
    print(f"{lines[1][4:]}, {lines[2][4:]}, CHIP_ID {ident[1]}, {ident[2]} Hz")
    pos = 3

    def take(n):
        nonlocal pos
        start = pos
        pos += n + 2
        return "\n".join(lines[start:pos])

    def show(v):
        return " ".join(f"{w:08x}" for w in (v if isinstance(v, tuple) else (v,)))

    def report(title, n, delta):
        print(f"{title}   {n} observations, {len(delta)} differences from design predictions")
        for key, (expected, observed) in delta.items():
            print(f"  {key}  predicted {show(expected)}  observed {show(observed)}")
        return len(delta)

    n = len(main.predictions())
    differences = report("Outputs and restart", n, main.check_log(take(n)))
    expected = status.predictions()
    rows = status.check_log(take(len(expected)))
    delta = {k: (v, rows[k]) for k, v in expected.items() if rows[k] != v}
    differences += report("STATUS, PULL and joins", len(rows), delta)
    print("IN source 5", status.classify(rows))
    expected = edges.predictions()
    delta = main.check_log(take(len(expected)), expected, "D3E")
    differences += report("IRQ, counts and aliases", len(expected), delta)
    if (folder / EXTRA).is_file():
        old, new = force.predictions(), force.predictions(True)
        block = take(len(old))
        late = main.check_log(block, old, "D3X")
        early = main.check_log(block, new, "D3X")
        print(f"Interruptions   {len(old)} observations. Differences from next-clock issue "
              f"{len(late)}, direct issue {len(early)}")
        if late and early:
            for key in old:
                if key in late or key in early:
                    _, value = late[key] if key in late else early[key]
                    print(f"  {key}  next {old[key]:08x}  direct {new[key]:08x}  observed {value:08x}")
            differences += min(len(late), len(early))
    gap = latency.check_log(take(16))
    if pos != len(lines) or (folder / "exit.txt").read_text() != "0\n":
        raise ValueError("extra output or unsuccessful transfer")
    message = "one clock after IRQ_FORCE" if gap else "at the same offset as IRQ_FORCE"
    print(f"16 stable timing rounds. SM0_INSTR released the counter {message}.")
    return 1 if differences else 0


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--port", help="serial port of an idle RP2040 with all of PIO0 free")
    mode.add_argument("--check", action="store_true", help="verify an existing capture offline")
    parser.add_argument("--interruptions", action="store_true", help="include the 62 additional EXEC rows")
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        if args.port is not None:
            capture(args.folder, args.port, args.interruptions)
        return check(args.folder)
    except FileExistsError:
        print("Capture folder exists. Choose a fresh name or use --check.", file=sys.stderr)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(f"Incomplete or invalid capture. {error}", file=sys.stderr)
        print("Keep the raw files. Check raw.txt and stderr.txt for board errors.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(cli())
