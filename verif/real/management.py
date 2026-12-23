"""The module waits for its host in the middle of each request."""

from pathlib import Path
import sys
import numpy as np
from play import plan, read
from mimic.drivers.reserve_serial import Cfp
from mimic.store import MimicStore, StoreHost, StoreBus


def play(config, t, v):
    hz = config[0]
    lengths = np.minimum(100, np.diff((t * 40000000 + hz - 1) // hz))
    wave = np.repeat(v, lengths)
    log = []

    class Bus(StoreBus):
        def read(self, addr):
            x = super().read(addr)
            if addr == 0x27:
                log.append((self.model.cycle - start, x))
            return x

    chip = MimicStore()
    bus = Bus(chip, pads=lambda: 1)
    device = Cfp(StoreHost(bus))
    start = chip.cycle
    bus.pads = lambda: int(wave[min(chip.cycle - start, len(wave) - 1)])
    while chip.cycle - start < len(wave):
        device.poll()
    return f"40000000 {len(wave)}\n" + "".join(f"{n} {w}\n" for n, w in log)


if __name__ == "__main__":
    for n, row in enumerate(plan):
        if row["protocol"] == "mdio" and row["decision"] == "select":
            f = Path(sys.argv[1]) / "work" / f"{n}.npz"
            f.with_suffix(".rtl").write_text(play(*read(f)))
