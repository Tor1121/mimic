"""Save a single board run verbatim, including failures."""

import argparse
import time
from pathlib import Path

import results


def save(port, output):
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        line = port.readline()
        if not line:
            continue
        output.write(line)
        output.flush()
        print(line.decode("ascii", errors="replace").rstrip(), flush=True)
        if line.startswith(b"END PICO-DMA "):
            return
    raise TimeoutError("no final line within 15 minutes")


if __name__ == "__main__":
    import serial

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port")
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    with args.log.open("xb") as output, serial.Serial(args.port, 115200, timeout=2) as port:
        save(port, output)
    raise SystemExit(results.main([str(args.log)]))
