# SPDX-License-Identifier: Apache-2.0
"""Run the two pinned RP2040 timing probes together or recheck a saved capture."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess
import sys

from probe import BOARD


REPO = Path(__file__).resolve().parents[3]
COMMIT = "21c88f7e7f1ed4f8cab09aa5172944507686d4cf"
HASHES = {
    "pio_restart_edge.py": "929bf1c19ec6f5aea24a83a904da5df471af49af46075392db3addaee8e6c255",
    "pio_inject_delay.py": "388667723436aa90fa630b37b7dcd0497c4647aeebad4af2a033f31bbb20c05e",
}
LABELS = (
    "neither restarted, must be 0",
    "deliberate PC offset, must be 1",
    "only SM0 restarted, 0 means both advanced",
    "only SM1 restarted, 0 means both advanced",
    "delay held, must be 0",
    "delay cleared, must be 1",
    "NOP during delay, 1 means discarded",
)
# Hand predictions independent of the model, RTL and unmeasured device.
DIRECT = (0, 1, 0, 0, 0, 1, 0)
QUEUED = (0, 1, 0, 0, 0, 1, 1)


def sources(directory=None):
    files = {"board.py": BOARD.encode()}
    for name, digest in HASHES.items():
        if directory is None:
            target = f"{COMMIT}:verif/silicon/{name}"
            try:
                data = subprocess.check_output(["git", "show", target], cwd=REPO)
            except subprocess.CalledProcessError as e:
                raise ValueError(f"missing {target}. Supply the two pinned files with --sources") from e
        else:
            data = (directory / name).read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"{name} differs from {COMMIT}")
        files[name] = data
    return files


def manifest(folder):
    names = ("board.py", *HASHES, "raw.txt", "stderr.txt", "exit.txt")
    return "".join(f"{sha256((folder / name).read_bytes()).hexdigest()}  {name}\n" for name in names)


def capture(folder, port, directory=None):
    if port in ("", "auto", "list", "+") or port.startswith("-"):
        raise ValueError("select the serial port of a spare RP2040")
    if folder.exists():
        raise FileExistsError(folder)
    files = sources(directory)
    executable = shutil.which("mpremote")
    if not executable:
        raise RuntimeError("install mpremote on the host")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    command = [executable, "connect", port]
    for name, data in files.items():
        path = folder / name
        path.write_bytes(data)
        if name == "pio_inject_delay.py":
            command.extend(["+", "soft-reset"])
        command.extend(["+", "run", str(path.resolve())])
    print(f"Saving both unedited streams and the exact scripts in {folder}", flush=True)
    status = "incomplete"
    try:
        with (folder / "raw.txt").open("xb") as out, (folder / "stderr.txt").open("xb") as err:
            status = str(subprocess.run(command, stdout=out, stderr=err, timeout=90).returncode)
    finally:
        (folder / "exit.txt").write_text(status + "\n")
        (folder / "SHA256SUMS").write_text(manifest(folder))


def parse(text):
    lines = text.splitlines()
    ident = re.fullmatch(r"D3I RP2040 1 ([0-9a-f]{8}) ([1-9][0-9]*)", lines[0] if lines else "")
    if (not ident or (int(ident[1], 16) >> 12) & 65535 != 2 or len(lines) != 3 + len(LABELS)
            or not all(line.startswith("D3I ") and line[4:] for line in lines[1:3])
            or "RP2040" not in lines[1].upper()):
        raise ValueError("missing RP2040 identity or incomplete capture")
    values = []
    for label, line in zip(LABELS, lines[3:]):
        if line not in (label + " 0", label + " 1"):
            raise ValueError(f"bad or missing observation {label!r}")
        values.append(int(line[-1]))
    for n in (0, 1, 4, 5):
        if values[n] != DIRECT[n]:
            raise ValueError(f"failed calibration {LABELS[n]!r}")
    return tuple(values)


def check(folder):
    if (folder / "SHA256SUMS").read_text() != manifest(folder):
        raise ValueError("saved input changed")
    sources(folder)
    if (folder / "board.py").read_bytes() != BOARD.encode() or (folder / "exit.txt").read_text() != "0\n":
        raise ValueError("wrong board query or incomplete transfer")
    raw = (folder / "raw.txt").read_text()
    got = parse(raw)
    print("\n".join(raw.splitlines()[:3]))
    print("Both zero and one controls passed in each experiment.")
    for i in (0, 1):
        print(f"SM{i} restart, stopped PCs " + ("differ" if got[i + 2] else "agree"))
    print("NOP left the PC " + ("at the loop start" if got[6] else "at the second word"))
    print("Direct prediction", *DIRECT)
    print("Queued prediction", *QUEUED)
    print("Captured values  ", *got)
    return int(got != DIRECT)


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--port", help="selected serial port with all PIO0 unused")
    action.add_argument("--check", action="store_true", help="read only an existing capture")
    parser.add_argument("--sources", type=Path, help="folder with the two exact files if Git lacks the object")
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.check and args.sources:
        parser.error("--check uses the files in the capture")
    try:
        if args.port is not None:
            capture(args.folder, args.port, args.sources)
        return check(args.folder)
    except FileExistsError:
        print("Capture exists. Use --check or choose a new folder.", file=sys.stderr)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as e:
        print(f"No timing conclusion. {e}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(cli())
