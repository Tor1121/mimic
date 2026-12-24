#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Capture unchanged page programs on the parent. Replay exactly those clocks both ways."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

TESTS = [
    "test_store.py::test_a_program_goes_on_in_another_page_by_itself",
    "test_store.py::test_the_other_machines_do_not_notice_a_swap",
    "test_store.py::test_the_host_swaps_a_page_and_keeps_its_own_place_in_the_program_memories",
    "test_host_write_waits.py::test_no_write_is_lost_while_a_machine_swaps_pages",
    "test_together.py::test_paged_usb",
    "test_together.py::test_paged_can",
    "test_store_demo.py::test_other_contents_and_other_addresses",
]
ACCESS = struct.Struct("<HHBBIHBxxx")


def simulator(chip):
    return chip / "verif/replay/obj_dir/Vreplay_top"


def tee():
    # Act only as a tee. The recorder receives the actual parent's stdout
    # and exit status. No answer is generated or rewritten here.
    with tempfile.NamedTemporaryFile(mode="w+b", dir=os.environ["D3_CAPTURE"],
                                     suffix=".bus", delete=False) as f:
        shutil.copyfileobj(sys.stdin.buffer, f)
        f.seek(0)
        return subprocess.call([os.environ["D3_GOLD"]], stdin=f)


def capture(chip, out):
    out.mkdir(exist_ok=False)
    sw = chip / "sw"
    d = chip / "verif/replay"
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, [sw, sw / "tests", d])),
               REPLAY_SIM=str(Path(__file__).resolve()), REPLAY_LOG=str(out / "original.tsv"),
               D3_CAPTURE=str(out), D3_GOLD=str(simulator(chip)), PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([sys.executable, "-B", "-m", "pytest", "-v", "-p", "recorder",
                    "-p", "no:cacheprovider", *("tests/"+t for t in TESTS)],
                   cwd=sw, env=env, check=True)
    print(summary(out), flush=True)


def summary(out):
    results = (out / "original.tsv").read_text().splitlines()
    models, clocks = 0, 0
    for row in results:
        key, m, n, verdict = row.split("\t")
        assert verdict == "identical" and int(n) > 0 and int(m) > 0, key
        models += int(m)
        clocks += int(n)
    files = list(out.glob("*.bus"))
    assert len(results) == 12 and len(files) == models
    assert sum(p.stat().st_size for p in files) == clocks * ACCESS.size
    assert all(p.stat().st_size > 0 and p.stat().st_size % ACCESS.size == 0 for p in files)
    return dict(tests=len(results), models=models, clocks=clocks)


def prefix(value, expect):
    # Ordinary bus write and read before the first captured clock.
    return (ACCESS.pack(0, 0, 2, 0x6b, value, 0, 0) +
            ACCESS.pack(0, 0, 4 | 8, 0x6b, expect, 0, 0))


def replay(chip, out):
    sim = simulator(chip)
    info = summary(out)
    info["replay_sha256"] = sha256(sim.read_bytes()).hexdigest()
    # Require an incorrect readback to fail on the exact read cycle.
    wrong = subprocess.run([sim], input=prefix(1, 0), stdout=subprocess.PIPE)
    assert wrong.returncode == 1 and wrong.stdout.startswith(b"clock 1: read of 0x6b:")
    traces = []
    for p in sorted(out.glob("*.bus")):
        data = p.read_bytes()
        assert not any(f & 6 and addr == 0x6b for _, _, f, addr, *_ in ACCESS.iter_unpack(data))
        n = len(data) // ACCESS.size
        for config in (b"", prefix(0, 0), prefix(1, 1)):
            output = subprocess.check_output([sim], input=config + data)
            assert output == f"{n + len(config)//ACCESS.size} clocks identical\n".encode()
        traces.append((n, sha256(data).hexdigest()))
    info["trace_set_sha256"] = sha256(json.dumps(sorted(traces)).encode()).hexdigest()
    info["policies"] = ["reset", "write 0, read 0", "write 1, read 1"]
    info["extra_clocks_per_model"] = [0, 2, 2]
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use an interpreter with assertions")
    if os.environ.get("D3_CAPTURE"):
        sys.exit(tee())
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("capture", "replay"))
    p.add_argument("chip", type=Path)
    p.add_argument("folder", type=Path)
    a = p.parse_args()
    (capture if a.mode == "capture" else replay)(a.chip.resolve(), a.folder.resolve())
