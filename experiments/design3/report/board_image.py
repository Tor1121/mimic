# SPDX-License-Identifier: Apache-2.0
"""Write a board image using the same calls as the desktop model."""
import argparse
from hashlib import sha256
from pathlib import Path
from struct import pack

from experiments.design2.startup.clear import clear_at_power_on
from mimic import regs
from mimic.sim import Sim

from load_report import IDLE, MAGIC, MAX_RECORDS, MODES, check, preflight
from relay import prepare
from repeat import arm


class Recorder:
    """Trace successful host calls, including returned data and wait times."""
    def __init__(self, bus):
        self.bus = bus
        self.records = bytearray()

    def write(self, reg, value):
        self.bus.write(reg, value)
        self.records.extend(pack("<BI", 128 | reg, value & 0xFFFFFFFF))

    def read(self, reg):
        value = self.bus.read(reg)
        assert reg < IDLE
        self.records.extend(pack("<BI", reg, value))
        return value

    def idle(self, ticks):
        self.bus.idle(ticks)
        self.records.extend(pack("<BI", IDLE, ticks))


def configure(host, mode):
    if mode not in MODES:
        raise ValueError("unknown report mode")
    # Confirm both match registers before clearing or enabling the store.
    host.pin_match({2: 1, 3: 1})
    host.pin_match({2: 0, 3: 0}, second=True)
    if host.bus.read(regs.PIN_MATCH) != 0x000C000C or host.bus.read(regs.PIN_MATCH_B) != 0x000C0000:
        raise ValueError("both comparators are required")
    clear_at_power_on(host)
    if mode == "single":
        prepare(host)
    elif mode == "recover":
        arm(host, cadence="sof", ack_retry=True, early_grant=True)
    else:
        arm(host, cadence=mode)


def image(mode="sof"):
    sim = Sim(pads=lambda: 8)
    preflight(sim.host.bus)
    sim.host.bus = trace = Recorder(sim.host.bus)
    configure(sim.host, mode)
    count, rest = divmod(len(trace.records), 5)
    assert not rest and 0 < count <= MAX_RECORDS
    body = MAGIC + pack("<BH", MODES.index(mode), count) + trace.records
    result = body + sha256(body).digest()
    assert check(result) == mode
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--mode", choices=MODES, default="sof")
    args = parser.parse_args()
    blob = image(args.mode)
    with args.path.open("xb") as f:
        f.write(blob)
    print(args.mode, len(blob), "bytes", sha256(blob).hexdigest())
