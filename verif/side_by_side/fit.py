"""Unix MicroPython, from the staged directory. Allocation check only."""
import gc
import sys

sys.path.insert(0, ".")


class Hardware:
    PIO = Pin = SPI = object
    mem32 = {}

    @staticmethod
    def asm_pio(**kw):
        return lambda f: f


Hardware.PIO = type("PIO", (), {"SHIFT_RIGHT": 1, "JOIN_RX": 2})
sys.modules["machine"] = Hardware
sys.modules["rp2"] = Hardware

import bench
from mimic.host import Host


class Bus:
    def write(self, reg, value):
        pass

    def read(self, reg):
        return 0


host = Host(Bus())
low = gc.mem_free()


def allocate(row, native):
    global low
    bench.compare.setup(host, row)
    # Exercise allocation of two recordings and the stored reference.
    samples = bytearray(bytes.fromhex(row["pins"]))
    low = min(low, gc.mem_free())
    return samples, list(row["rx"]), row["irq_end"]


if bench.compare.run("cases.jsonl", allocate, lambda line: None):
    raise ValueError("comparison failed")
print("Loaded the staged modules and all rows, least free at checkpoints", low)
