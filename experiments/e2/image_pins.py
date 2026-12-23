# SPDX-License-Identifier: Apache-2.0
"""Cold start, real SPI loader, no host traffic until the serial job ends."""
from hashlib import sha256
from pathlib import Path
import cocotb
from mimic import regs
from mimic.asm import assemble
from mimic.drivers import e2_command
from check_forward import ACK, expected, stimulus
from forward_pins import wires
from overlap_pins import start_dut
import test as chip

IMAGE = assemble((Path(regs.__file__).resolve().parents[1] / "examples/e2_command.pio").read_text())


async def one(dut, size, fault):
    offset = 333
    traffic, payload, usb = stimulus(offset, fault, size)
    host, wait = await start_dut(dut)
    await chip.bridge(e2_command.arm)(host, IMAGE)
    await wait(24)
    ack, serial = await wires(dut, traffic, usb, offset)
    got = await chip.bridge(e2_command.accepted_frame)(host)
    assert got == (traffic.rx if size == 68 and fault != "eth" else None)
    reference = list(enumerate([2] + [x for x in ACK for _ in range(4)], offset + len(usb) + 3))
    assert ack == (reference if fault != "usb" else [])
    first = None
    if size == 68 and fault == "clean":
        first = serial.index(0)
        # SM0 takes JMP !X at PC 26 before raising IRQ3 at PC 28.
        # This adds one clock to the original FCS-only path.
        assert first == 2965 + 1
        assert sha256(bytes(serial)).hexdigest() == (
            "018ee9f03ebd0662af7c7d8d8d7f063d370b1fb341d4f0cdb37c7ac6d0f2f9f2"
        )
        full = [1]*len(serial)
        for i, byte in enumerate(payload):
            idx = first + 81*i + 2*(i//4)
            full[idx:idx+80] = expected([byte])
        assert serial == full
        assert await chip.bridge(lambda: (host.tx_level(3), host.rx_level(2)))() == (0, 0)
    else:
        assert all(serial)
    dut._log.info("COMMAND size=%d fault=%s silent=%d accepted=%d ack=%d uart=%s sha256=%s",
                  size, fault, len(serial), got is not None, len(ack), first,
                  sha256(bytes(serial)).hexdigest())


@cocotb.test()
async def command(dut):
    await one(dut, 68, "clean")


@cocotb.test()
async def wrong_length(dut):
    await one(dut, 67, "clean")


@cocotb.test()
async def bad_ethernet(dut):
    await one(dut, 68, "eth")


@cocotb.test()
async def bad_usb(dut):
    await one(dut, 68, "usb")
