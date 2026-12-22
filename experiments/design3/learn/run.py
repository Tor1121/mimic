# SPDX-License-Identifier: Apache-2.0
"""Train with ordinary pin levels, query both phases, and read code back after service."""
from argparse import ArgumentParser
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
import subprocess
from zlib import compress

from mimic.store import MimicStore, StoreBus, StoreHost
from translator import COMMIT, IDLE, REARM, STROBE, install


class Port(StoreBus):
    def __init__(self):
        self.tape = bytearray()
        self.lines = IDLE
        super().__init__(MimicStore(), lambda: self.lines)

    def _step(self, bus):
        reply = super()._step(bus)
        flags, addr, payload = 0, 0, 0
        if bus is not None:
            addr = bus[1]
            flags, payload = (2, bus[2]) if bus[0] == "w" else (12, reply)
        assert self.model.pads_oe == 0
        self.tape.extend(pack("<HHBBIHB3x", self.lines, 0, flags, addr,
                              payload & 0xffffffff, self.model.pads_out, 0))
        return reply

    def drive(self, levels, count=1):
        self.lines = IDLE | levels
        self.idle(count)


def ordered():
    # Each ordered pair begins once at each parity, including repetitions.
    edges = [k for a in range(1,16) for b in range(1,16) for k in (a,b)]
    return edges + [7] + edges


def program(data, multiple=True):
    values = bytes.fromhex("0" + data)
    assert len(values) == 8 and len(data) == 15
    examples = [(i, int(data[i-1],16)) for i in range(1,16)]
    trials = [dict(pairs=examples, keys=ordered())]
    if multiple:
        # The two invalid training keys must leave slots zero and one intact.
        # A repeated key must use its last example. Only update a subset.
        trials.append(dict(pairs=[(0,8),(12,8),(6,0),(12,3),(0,15),(3,1)], keys=ordered()))
    return trials


def run(trials, fair=True, workers=True, quiet=70):
    bus = Port()
    host = StoreHost(bus)
    install(host, fair=fair, workers=workers)
    setup = len(bus.tape)//16
    bus.drive(0, quiet)
    for i, epoch in enumerate(trials):
        if i:
            bus.drive(REARM, 4)
            bus.drive(0, 410)
        for key, answer in epoch["pairs"]:
            assert 0 <= key <= 15 and 0 <= answer <= 15
            data = key | (answer << 4)
            bus.drive(data | STROBE, 16)
            bus.drive(data, 8)
        bus.drive(2 | STROBE | COMMIT, 10)
        bus.drive(2, 400)
        for key in epoch["keys"]:
            assert 1 <= key <= 15
            bus.drive(key << 1)
        bus.drive(2, 6)
    stop = len(bus.tape)//16
    # No access during the experiment above. Stop both workers as well and
    # drain their outstanding requests before reading back the code.
    host.set_enabled(15, False)
    bus.idle(410)
    memory = host.store_read(0, 32)
    fetched = [host.read_program(sm, 32) for sm in [2, 3]] if (fair or not workers) else []
    tape = bytes(bus.tape)
    return dict(setup=setup, stop=stop, clocks=len(tape)//16,
                sha256=sha256(tape).hexdigest(), memory=memory, fetched=fetched,
                tape=b64encode(compress(tape, 9)).decode("ascii"))


def replay(name, result, simulators):
    from zlib import decompress
    from base64 import b64decode
    raw = decompress(b64decode(result["tape"]))
    for simulator in simulators:
        got = subprocess.run([simulator],input=raw, capture_output=True)
        assert got.returncode == 0 and got.stdout == f"{len(raw)//16} clocks identical\n".encode(), (
            simulator, name, got.stdout, got.stderr)
    print(name, result["clocks"], result["sha256"], len(simulators), "external matches", flush=True)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p = ArgumentParser(description=__doc__)
    p.add_argument("destination", type=Path)
    p.add_argument("--sim", action="append", type=Path, default=[])
    p.add_argument("--parent", action="append", type=Path, default=[])
    p.add_argument("--table", default="4fb3128de60a95c", help="15 hexadecimal replies for 1..F")
    p.add_argument("--all", action="store_true", help="Also test legacy order and remove the background traffic")
    args = p.parse_args()
    args.destination.mkdir()
    options = [("fair", True, True)]
    if args.all:
        options.extend([("priority", False, True), ("alone", False, False)])
    for name, fair, workers in options:
        result = run(program(args.table, fair or not workers), fair=fair, workers=workers)
        with (args.destination / f"{name}.json").open("x") as f:
            print(json.dumps(result, indent=2), file=f)
        replay(name, result, args.sim + ([] if fair else args.parent))


if __name__ == "__main__":
    main()
