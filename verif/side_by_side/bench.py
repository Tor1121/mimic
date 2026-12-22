"""RP2040 only. Use a clean boot, both PIO blocks dedicated to this test."""
import machine
import rp2
import time
from machine import Pin, mem32

import compare
import pico_fpga
from mimic import regs as R
from mimic.host import Host

PIO0 = 0x50200000
GPIO_CTRL = 0x40014004


class Native:
    """Translate the subset of Host's bus used by setup to RP2040 PIO0.
    Write the actual instructions at zero, without a relocating loader.
    """
    common = {R.CTRL: 0, R.FSTAT: 4, R.FDEBUG: 8, R.IRQ: 0x30,
              R.IRQ_FORCE: 0x34, R.INPUT_SYNC_BYPASS: 0x38}

    def address(self, reg):
        if reg in self.common:
            return PIO0 + self.common[reg]
        sm, index = divmod(reg - R.SM_BASE, R.SM_STRIDE)
        if 0 <= sm < 4:
            if index <= R.SM_PINCTRL:
                return PIO0 + 0xc8 + 24 * sm + 4 * index
            if index in (R.SM_TXF, R.SM_RXF):
                return PIO0 + (0x10 if index == R.SM_TXF else 0x20) + 4 * sm
        raise ValueError("unsupported register %x" % reg)

    def read(self, reg):
        return mem32[self.address(reg)] & 0xffffffff

    def write(self, reg, value):
        if reg == R.IMEM_PTR:
            self.index = value & 31
        elif reg == R.IMEM_DATA:
            mem32[PIO0 + 0x48 + 4 * self.index] = value
            self.index += 1
        elif reg in (R.PAD_OE_INV, R.PAD_OUT_INV):
            shift = 12 if reg == R.PAD_OE_INV else 8
            for n in range(8):
                addr = GPIO_CTRL + 8 * n
                mem32[addr] = (mem32[addr] & ~(3 << shift)) | ((value >> n & 1) << shift)
        elif reg in (R.SYSCFG, R.INTE, R.PAD_IN_INV, R.CODER_CTRL, R.CRC_CTRL, R.PIN_MATCH) or (
                reg >= R.SM_BASE and (reg - R.SM_BASE) % R.SM_STRIDE == R.SM_EXTCTRL):
            if value:
                raise ValueError("Mimic extension on Pico")
        else:
            mem32[self.address(reg)] = value


@rp2.asm_pio(in_shiftdir=rp2.PIO.SHIFT_RIGHT, autopush=True, push_thresh=32,
             fifo_join=rp2.PIO.JOIN_RX)
def sample():
    wait(1, gpio, 7)[2]
    wrap_target()
    in_(pins, 8)[7]
    wrap()


def capture(host, mask, row):
    # SM4 reads the same pads on both passes, including PIO0-driven pads.
    # Four successive snapshots per little-endian DMA word.
    hz = machine.freq() if isinstance(host.bus, Native) else 24000000
    buf = bytearray(row["ticks"])
    sm = rp2.StateMachine(4, sample, freq=8 * hz // compare.DIV)
    dma = rp2.DMA()
    try:
        if Pin(7).value():
            raise ValueError("sync already high before " + row["name"])
        ctrl = dma.pack_ctrl(size=2, inc_read=False, inc_write=True, treq_sel=12)
        dma.config(read=sm, write=buf, count=len(buf) // 4, ctrl=ctrl, trigger=True)
        sm.active(1)
        host.enable_in_sync(mask)
        start = time.ticks_ms()
        while dma.active():
            if time.ticks_diff(time.ticks_ms(), start) > 1000:
                raise OSError(row["name"] + " capture timeout, check GP7 and SPI")
        return buf
    finally:
        sm.active(0)
        dma.active(0)
        dma.close()


def release():
    mem32[PIO0] = 0
    for n in range(8):
        Pin(n, Pin.IN, None if n < 2 else Pin.PULL_DOWN)
        # Also undo any pad overrides left by an interrupted run.
        mem32[GPIO_CTRL + n * 8] = 5


def main(path="cases.jsonl", expected_count=145):
    if tuple(sample[0]) != (0x2287, 0x4708):
        raise ValueError("unexpected sampler words")
    old = machine.freq()
    release()
    try:
        machine.freq(120000000)
        fpga = pico_fpga.connect()
        if fpga.bus.read(R.ID) != R.ID_VALUE:
            raise OSError("wrong SPI ID")
        fpga.clear()
        native = Host(Native())

        def measure(row, pico):
            if not pico:
                return compare.collect(fpga, row, capture)
            if fpga.bus.read(R.DBG_PADOE) & 255:
                raise OSError("FPGA still driving")
            try:
                native.clear()
                for n in range(8):
                    mem32[GPIO_CTRL + 8 * n] = 6  # FUNCSEL PIO0
                return compare.collect(native, row, capture)
            finally:
                release()

        if compare.run(path, measure, expected_count=expected_count):
            raise ValueError("comparison failed")
    finally:
        release()
        machine.freq(old)
