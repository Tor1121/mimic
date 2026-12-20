#!/usr/bin/env python3
"""Run the usual replay executable and keep verified inputs, addressed by SHA-256."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    data = sys.stdin.buffer.read()
    sim = os.environ["CHECK_SIM"]
    result = subprocess.run([sim], input=data, stdout=subprocess.PIPE)
    sys.stdout.buffer.write(result.stdout)
    if result.returncode:
        return result.returncode
    n, rest = divmod(len(data), 16)
    if rest or result.stdout.strip() != f"{n} clocks identical".encode():
        return 1
    directory = Path(os.environ["CHECK_STREAMS"])
    digest = hashlib.sha256(data).hexdigest()
    path = directory / (digest + ".gz")
    if not path.exists():
        with gzip.open(path, "xb", compresslevel=1) as out:
            out.write(data)
    if gzip.decompress(path.read_bytes()) != data:
        raise ValueError("Saved clocks differ from simulator input")
    case, phase = os.environ["PYTEST_CURRENT_TEST"].rsplit(" ", 1)
    if phase not in ("(setup)", "(call)"):
        raise ValueError("Unexpected recording phase")
    with (directory / "cases.jsonl").open("a") as out:
        print(json.dumps([case, n, digest]), file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
