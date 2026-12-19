"""Send the board script's SPI bytes through the FPGA wrapper."""
from pathlib import Path
import subprocess

from mimic.host import Host
from mimic.spi import SpiBus
from mimic.store import MimicStore, StoreBus

from test_vga import check, FRAME, LINE
import vga


def stimulus(file):
    # A register bus supplies expected read replies for the SPI testbench.
    bus = StoreBus(MimicStore())

    def exchange(tx):
        addr = tx[0] & 127
        if tx[0] & 128:
            bus.write(addr, int.from_bytes(tx[1:], "little"))
            reply = bytes(len(tx))
        else:
            reply = bytes(1) + bus.read(addr).to_bytes(4, "little")
        print(8 * len(tx), tx.hex(), reply.hex(), file=file)
        return reply

    host = Host(SpiBus(exchange))
    vga.show(host, vga.bars())
    print(0, hex(2 * FRAME + LINE)[2:], 0, file=file)
    vga.update(host, vga.picture())
    print(0, hex(3 * FRAME)[2:], 0, file=file)


if __name__ == "__main__":
    work = Path("sim_build")
    with (work / "spi.txt").open("w") as file:
        stimulus(file)
    subprocess.run(["./Vboard"], cwd=work, check=True)
    pins = (work / "pins.bin").read_bytes()
    check(pins)
    print(f"Checked {len(pins)} DAC samples including the live upload")
