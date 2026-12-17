# SPDX-License-Identifier: Apache-2.0
"""The store through the chip's pins (a study: docs/store-study.md; branch
hw/store-rtl, not in main). The host is the SPI master of test.py and the
library's own bus class; everything the store does here it does on the
whole chip, behind the SPI port, with the store's registers reached like
any others."""
import random

import cocotb
from cocotb.triggers import ClockCycles, RisingEdge

import test as chip
from mimic import regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.store import EXTCTRL_PAGES_LSB, StoreHost

FIRST = assemble_one(".program first\n set x, 2\nagain:\n mov pins, !null\n mov pins, null\n jmp x-- again\n set pins, 5\n")
SECOND = assemble_one(".program second\n.wrap_target\n mov pins, !null [2]\n mov pins, null [2]\n.wrap\n")


@cocotb.test()
async def wide_stream_through_the_pins(dut):
    """Read the pairs back through a machine and both four-entry FIFOs."""
    _, bus, _ = await chip.start(dut)
    host = StoreHost(bus)
    words = [0x0011FFEE, 0xABCD1234, 0x00008001, 0x80000000, 0xFFFFFFFF]

    def body():
        prog = assemble_one(".program echo\n pull\n mov isr, osr\n push\n")
        host.load_program(prog, 1)
        host.sm_init(1, SMConfig.for_program(prog))
        host.store_write(1021, words, wide=True)
        host.stream_tx(1, 1021, len(words), wide=True)
        assert host.stream_left() == (1, True)  # fifth entry waiting for room
        host.set_enabled(2)
        assert [host.get_blocking(1, timeout=50) for _ in words] == words
        assert host.stream_left() == (0, False)
        assert bus.read(R.FDEBUG) & (1 << (R.FDEBUG_TXOVER_LSB + 1)) == 0
    await chip.bridge(body)()


@cocotb.test()
async def store_through_the_pins(dut):
    """Words written and read back over SPI; a UART that sends twelve bytes
    out of the store; a program that goes on in another page by itself."""
    spi, bus, _ = await chip.start(dut)
    host = StoreHost(bus)
    uart, paged = [], []
    cocotb.start_soon(chip.record(dut, 4, uart))        # pad 12
    cocotb.start_soon(chip.record(dut, 5, paged))       # pad 13
    rnd = random.Random(5)
    words = [rnd.getrandbits(16) for _ in range(48)]
    text = b"Hello, store"
    got = {}

    def body():
        host.store_write(1000, words)                   # over the end of the memory, on purpose
        got["words"] = host.store_read(1000, len(words))
        got["ptr"] = bus.read(0x1B)

        prog = chip.example("uart_tx")
        host.load_program(prog, 0)
        c = SMConfig.for_program(prog)
        c.set_out_shift(True, False, 32).set_out_pins(chip.UART_TX_PIN, 1)
        c.set_sideset_pins(chip.UART_TX_PIN).set_clkdiv_int_frac(2)
        host.sm_init(0, c)
        host.sm_set_pins(0, 1 << chip.UART_TX_PIN, 1 << chip.UART_TX_PIN)
        host.set_enabled(0b01)
        bus.idle(20)
        host.store_write(200, list(text))
        host.stream_tx(0, 200, len(text))
        bus.idle(len(text) * 10 * 8 * 2 + 300)
        got["left"] = host.stream_left()

        host.load_program(FIRST, 1)
        c = SMConfig.for_program(FIRST)
        c.set_out_pins(13, 1).set_set_pins(27, 5).set_wrap(0, 31)
        c._field("extctrl", EXTCTRL_PAGES_LSB, 1, 1)
        host.sm_init(1, c)
        host.store_page(5, SECOND)
        got["start"] = len(paged)
        host.set_enabled(0b11)
        bus.idle(400)
        got["busy"] = host.page_busy()
    await chip.bridge(body)()

    assert got["words"] == words and got["ptr"] == (1000 + len(words)) % 1024
    assert bytes(chip.decode_uart(uart, 16)) == text and got["left"] == (0, False)
    wave = "".join(map(str, paged[got["start"]:]))
    first = wave.index("1001001")                       # FIRST: three pulses ...
    gap = wave.index("1110000", first)                  # ... then, after the swap, SECOND
    assert gap - first == 6 + 3 + 100, (first, gap)     # the last pulse, its two instructions, `set pins, 5`, the swap
    assert "1" not in wave[first + 7:gap]
    assert wave[gap:gap + 70] == "1110000" * 10 and got["busy"] == 0


@cocotb.test()
async def full_size_ethernet_frame_from_the_store(dut):
    """The longest Ethernet frame there is, 1,514 bytes, sent by one state
    machine with the store behind it, through the chip's pins: TD+ on
    uio[4], TD- on uio[5], two clocks a bit, Manchester from the line coder
    and the CRC-32 from the unit. `main` sends at most 144 bytes and needs
    all four machines for it. The program is `ethernet_tx.pio` unchanged;
    it takes its words 16 bits at a time, which is one setting.

    The frame goes into the store over SPI, 763 words, which is most of the
    time this test takes; the stream then feeds the machine's queue faster
    than the line empties it."""
    import zlib
    from mimic import regs as R
    from mimic.asm import assemble
    spi, bus, _ = await chip.start(dut)
    host = StoreHost(bus)
    wave = []

    async def watch():
        while True:
            await RisingEdge(dut.clk)
            o, e = dut.uio_out.value, dut.uio_oe.value
            wave.append((int(o[4]), int(o[5]), int(e[4]) & int(e[5])))
    head = bytes.fromhex("ffffffffffff 02004d696d63 0800")
    frame = head + bytes((7 * i + 3) & 0xFF for i in range(1514 - len(head)))
    got = {}

    def body():
        p = assemble((chip.EXAMPLES / "ethernet_tx.pio").read_text())["ethernet_tx"]
        host.load_program(p, 2)
        c = SMConfig.for_program(p)
        c.set_out_pins(4, 2).set_set_pins(4, 2).set_sideset_pins(R.VPIN_CRC_LSB)
        c.set_out_shift(True, True, 16).set_clkdiv_int_frac(1)
        c.set_coder().set_crc()
        host.sm_init(2, c)
        for which in (0, 1):
            host.crc_config(which, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True, send_inverted=True)
        host.coder_config(nrzi=False, stuff=0, idle=0, manchester=True)
        host.set_enabled(0b0100)
        words = [62, len(frame) * 8 - 2, 0x5555, 0x5555, 0x5555, 0xD555]
        words += [int.from_bytes(frame[i:i + 2], "little") for i in range(0, len(frame), 2)]
        assert len(words) == 763                                          # three quarters of the store
        host.store_write(0, words)
        host.stream_tx(2, 0, len(words))
        bus.idle(30)
        got["start"] = len(wave)
        bus.write(R.IRQ_FORCE, 1 << 4)                                    # go
        bus.idle(2 * (64 + 8 * len(frame) + 32) + 400)
        got["left"] = host.stream_left()
        got["enabled"] = bus.read(R.CTRL) & 15
    watcher = cocotb.start_soon(watch())
    await chip.bridge(body)()
    watcher.cancel()

    line = wave[got["start"]:]
    first = next(i for i, (p, n, d) in enumerate(line) if d and p != n)
    nbits = 64 + 8 * len(frame) + 32
    halves = line[first:first + 2 * nbits]
    assert all(d and p != n for p, n, d in halves), "the burst has a gap or a clock with both pins alike"
    assert all(halves[2 * k][0] != halves[2 * k + 1][0] for k in range(nbits)), "a bit without its edge in the middle"
    bits = [halves[2 * k + 1][0] for k in range(nbits)]                  # a 1 is low, then high
    out = bytes(sum(bits[8 * i + j] << j for j in range(8)) for i in range(nbits // 8))
    assert out[:8] == bytes([0x55] * 7 + [0xD5])
    assert out[8:-4] == frame
    assert out[-4:] == zlib.crc32(frame).to_bytes(4, "little")
    assert line[first + 2 * nbits:first + 2 * nbits + 6] == [(1, 0, 1)] * 6    # the pulse that ends a frame
    assert got["left"] == (0, False) and got["enabled"] == 0b0100              # one machine did it


ROM = assemble_one("""
; The chip as a small memory chip: an address on pads 0..7, a strobe on
; input pad 15, the low four bits of the byte at that address on pads 12..15.
.program rom
.wrap_target
    wait 1 gpio 15
    in pins, 8
    push noblock            ; the address: the store looks it up
    pull block              ; and this waits for the byte
    out pins, 4
    wait 0 gpio 15
.wrap
""")
STROBE = 7                  # ui_in[7] is input pad 15


@cocotb.test()
async def a_program_looks_into_the_store(dut):
    """The store answers a machine's questions (STREAM_RX, LOOK and BYTES):
    the chip is a 256-byte memory for whoever is at its pins. Every address
    is asked once with the host silent, and the answer is on the pads
    within 12 clocks of the strobe; then every address again while the
    host reads registers over SPI the whole time."""
    spi, bus, _ = await chip.start(dut)
    host = StoreHost(bus)
    rnd = random.Random(11)
    table = [rnd.getrandbits(8) for _ in range(256)]

    def setup():
        host.store_write(0, [table[2 * i] | table[2 * i + 1] << 8 for i in range(128)])
        host.load_program(ROM, 2)
        c = SMConfig.for_program(ROM)
        c.set_in_pins(0).set_out_pins(12, 4)
        c.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
        host.sm_init(2, c)
        host.sm_set_pindirs(2, 0xF << 12, 0xF << 12)
        bus.write(R.STREAM_RX, 1 << 31 | 1 << R.STREAM_LOOK_LSB | 1 << R.STREAM_BYTES_LSB | 2 << 28)
        host.set_enabled(1 << 2)
    await chip.bridge(setup)()

    async def ask(addr, most):
        """The clocks from the strobe to the right answer on the pads."""
        dut.uio_in.value = addr
        spi._set(STROBE, 1)
        took = None
        for k in range(1, most + 1):
            await RisingEdge(dut.clk)
            if took is None and (int(dut.uo_out.value) >> 4) == table[addr] & 15:
                took = k
        spi._set(STROBE, 0)
        for _ in range(4):
            await RisingEdge(dut.clk)
        return took, int(dut.uo_out.value) >> 4

    order = list(range(256))
    rnd.shuffle(order)
    took = []
    for addr in order:
        k, final = await ask(addr, 12)
        assert final == table[addr] & 15, f"address {addr}: {final:x}, the store has {table[addr]:02x}"
        took.append(k)
    # an answer that happens to equal the one before is "there" at once; the others show the real time
    assert max(took) <= 12 and sorted(took)[len(took) // 2] >= 8, sorted(set(took))
    dut._log.info("clocks from the strobe to the answer on the pads: %s" % sorted(set(took)))

    busy = {"stop": False, "reads": 0}

    def reading():
        while not busy["stop"]:
            assert bus.read(R.ID) == R.ID_VALUE
            busy["reads"] += 1
    reader = cocotb.start_soon(chip.bridge(reading)())
    for addr in order:
        _, final = await ask(addr ^ 0x55, 16)
        assert final == table[addr ^ 0x55] & 15
    busy["stop"] = True
    await reader
    assert busy["reads"] >= 10


RELOAD = assemble_one(".program reload\n set pins, 0\n")          # asks for page 0 again, for ever
OTHER = assemble_one(".program other\n" + "".join(" set pins, %d\n" % (k % 32) for k in range(20)))


@cocotb.test()
async def host_writes_while_a_machine_swaps_pages(dut):
    """A page swap writes its 32 words through the same write sequencer as
    the host's writes to the configuration registers and the program
    memories, and the sequencer refuses a write in the two clocks after it
    has taken one. Machine 0 swaps to a page again and again, so the
    sequencer is busy in two clocks of every three, and the host writes a
    configuration register 30 times and loads a program of 20 words into
    another machine, over SPI, at SCK periods that are no multiple of the
    clock so that its writes arrive at every point of the sequencer's
    three clocks. Every write must be there when it is read back. (Before
    a refused write waited and was made again, a third of them were lost.)
    The swaps go on meanwhile."""
    spi, bus, _ = await chip.start(dut)
    host = StoreHost(bus)
    reg = R.sm_reg(2, R.SM_CLKDIV)

    def setup():
        host.set_enabled(15, False)
        host.store_page(0, RELOAD)
        host.load_program(RELOAD, 0)
        c = SMConfig.for_program(RELOAD)
        c.set_set_pins(27, 5)
        c._field("extctrl", EXTCTRL_PAGES_LSB, 1, 1)
        host.sm_init(0, c)
        host.set_enabled(1)
        return bus.read(R.PAGE_LOAD)
    await chip.bridge(setup)()

    busy = set()

    def work():
        lost = []
        for i in range(1, 31):
            value = (i << 16) | (i << 8)
            bus.write(reg, value)
            if bus.read(reg) != value:
                lost.append(i)
            busy.add(bus.read(R.PAGE_LOAD) & 1)                  # machine 0 waiting for a swap or in one
        host.load_program(OTHER, 3)
        back = host.read_program(3, len(OTHER.instructions))
        return lost, [k for k, (a, b) in enumerate(zip(back, OTHER.instructions)) if a != b]

    for half in (80, 83):
        spi.half = half
        lost, wrong = await chip.bridge(work)()
        assert not lost, f"SCK half period {half} ns: writes {lost} of 30 were lost"
        assert not wrong, f"SCK half period {half} ns: words {wrong} of the program for machine 3 are wrong"
    spi.half = 4 * chip.CLK_NS
    assert 1 in busy, "machine 0 was never seen swapping: the test did not test"
RAM = chip.example("store_ram")
WE = 6                      # ui_in[6] is input pad 14; STROBE, ui_in[7], is pad 15


@cocotb.test()
async def a_program_writes_the_store(dut):
    """The store written at an address a program names (STREAM_RX, LOOK
    with WRITES): the chip is a memory of 16 words of 4 bits that whoever
    is at its pins reads and writes (sw/examples/store_ram.pio), data on
    uio[3:0], address on uio[7:4]. 300 cycles at random against a list of
    what was written, with the host silent; a read is on the pads within
    15 clocks of the strobe and off them within 5 of its end. Then 300
    more while the host reads registers over SPI the whole time. At the
    end the host reads the 16 words out of the store over SPI and finds
    what the pins wrote."""
    spi, bus, _ = await chip.start(dut)
    host = StoreHost(bus)
    rnd = random.Random(13)
    ram = [rnd.randrange(16) for _ in range(16)]
    marks = [rnd.getrandbits(16) for _ in range(48)]    # in the 48 words after them: must be there at the end

    def setup():
        host.store_write(0, ram + marks)                # (the real memory starts with anything)
        host.load_program(RAM, 1)
        c = SMConfig.for_program(RAM)
        c.set_in_pins(0).set_out_pins(0, 4).set_set_pins(0, 4).set_jmp_pin(14)
        c.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
        host.sm_init(1, c)
        host.look_up(1, writes=True)
        host.set_enabled(1 << 1)
    await chip.bridge(setup)()

    async def write(addr, data):
        dut.uio_in.value = data | addr << 4
        spi._set(WE, 1)
        await RisingEdge(dut.clk)
        spi._set(STROBE, 1)
        for _ in range(5):
            await RisingEdge(dut.clk)
        spi._set(STROBE, 0)
        spi._set(WE, 0)
        dut.uio_in.value = 0
        for _ in range(13):
            await RisingEdge(dut.clk)

    async def read(addr):
        """The data, the clocks from the strobe until the chip drove it,
        and the clocks from the strobe's end until it let go."""
        dut.uio_in.value = addr << 4
        await RisingEdge(dut.clk)
        spi._set(STROBE, 1)
        took = None
        for k in range(1, 17):
            await RisingEdge(dut.clk)
            if took is None and int(dut.uio_oe.value) == 0x0F:
                took = k
        data = int(dut.uio_out.value) & 15
        spi._set(STROBE, 0)
        left = None
        for k in range(1, 8):
            await RisingEdge(dut.clk)
            if left is None and int(dut.uio_oe.value) == 0:
                left = k
        return data, took, left

    async def cycles(n):
        took, left, reads = set(), set(), 0
        for _ in range(n):
            addr = rnd.randrange(16)
            if rnd.random() < 0.5:
                ram[addr] = rnd.randrange(16)
                await write(addr, ram[addr])
            else:
                data, t, l = await read(addr)
                assert data == ram[addr], f"address {addr}: read {data:x}, written {ram[addr]:x}"
                took.add(t)
                left.add(l)
                reads += 1
        return took, left, reads

    took, left, reads = await cycles(300)
    assert reads > 100 and None not in took and max(took) <= 15 and None not in left and max(left) <= 5, (took, left)
    dut._log.info("clocks from the strobe to the data: %s; from its end to the pads released: %s" % (sorted(took), sorted(left)))

    busy = {"stop": False, "reads": 0}

    def reading():
        while not busy["stop"]:
            assert bus.read(R.ID) == R.ID_VALUE
            busy["reads"] += 1
    reader = cocotb.start_soon(chip.bridge(reading)())
    took, left, reads = await cycles(300)
    busy["stop"] = True
    await reader
    assert busy["reads"] >= 10 and reads > 100 and None not in took and None not in left, (took, left)

    def check():
        host.set_enabled(0)
        return host.store_read(0, 16), host.store_read(16, 48)
    words, beyond = await chip.bridge(check)()
    assert words == ram, "the host finds other words in the store than the pins wrote"
    assert beyond == marks, "a write went to an address beyond the sixteen"


# The two tests below were written by a second AI tool in its review of the
# branch that brought in writing at an address (docs/ai-usage-log.md,
# December 12), and are here with their assertions set to what the page says.

def _ram_on(host, sm):
    host.store_write(5, [3])
    host.load_program(RAM, sm)
    cfg = SMConfig.for_program(RAM)
    cfg.set_in_pins(0).set_out_pins(0, 4).set_set_pins(0, 4).set_jmp_pin(14)
    cfg.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    host.sm_init(sm, cfg)
    host.look_up(sm, writes=True)
    host.set_enabled(1 << sm)
    host.bus.write(R.STORE_PTR, 5)


@cocotb.test()
async def the_host_reads_what_the_pins_just_wrote(dut):
    """The host's pointer is at a word, and the store has read that word
    ahead for it. The pins then write the word, through machine 3. The
    host's next read of STORE_DATA must give the new word, not the one read
    ahead before the write. (It gave the old one until the store learned
    to read ahead again when a machine writes where the pointer is.)
    STREAM_RX shows the address the pins wrote."""
    spi, bus, _ = await chip.start(dut)
    host = StoreHost(bus)
    await chip.bridge(_ram_on)(host, 3)
    dut.uio_in.value = 0x5c                             # address 5, data 12
    spi.set_gpio_in(0x40, 0xc0)                         # write enable
    await ClockCycles(dut.clk, 1)
    spi.set_gpio_in(0xc0, 0xc0)                         # and the strobe
    await ClockCycles(dut.clk, 6)
    spi.set_gpio_in(0, 0xc0)
    dut.uio_in.value = 0
    await ClockCycles(dut.clk, 32)

    def read():
        return bus.read(R.STREAM_RX), bus.read(R.STORE_DATA), host.store_read(5, 1)[0]
    status, first, again = await chip.bridge(read)()
    assert status == 0xf4000005, hex(status)            # running, looking up, machine 3, writes; address 5
    assert (first, again) == (12, 12), (first, again)


@cocotb.test()
async def a_write_of_stream_rx_drops_a_word_in_transit(dut):
    """Writing STREAM_RX starts the store's dealings with a machine afresh,
    also when the value written is the one already there. A word the store
    took from the machine's queue in that very clock is dropped
    (docs/registers.md, "The store"): the rule for a host is to write the
    register while the machine is not pushing. Here the pins write a word
    while the host writes STREAM_RX over SPI, with the strobe moved a clock
    at a time across the clock in which the register is written: the pins'
    write is lost at one place of sixteen and arrives at the other fifteen."""
    spi, bus, _ = await chip.start(dut)
    host = StoreHost(bus)
    await chip.bridge(_ram_on)(host, 1)
    lost = []
    for phase in range(302, 318):
        await chip.bridge(host.store_write)(5, [3])
        dut.uio_in.value = 0x5c
        spi.set_gpio_in(0x40, 0xc0)
        transfer = cocotb.start_soon(spi.xfer(bytes.fromhex("9f 00 00 00 d4")))   # STREAM_RX: what is there already
        await ClockCycles(dut.clk, phase)
        spi.set_gpio_in(0xc0, 0xc0)
        await ClockCycles(dut.clk, 6)
        spi.set_gpio_in(0, 0xc0)
        await transfer
        await ClockCycles(dut.clk, 32)
        word, = await chip.bridge(host.store_read)(5, 1)
        if word != 12:
            lost.append((phase, word))
    assert len(lost) == 1 and lost[0][1] == 3, lost


@cocotb.test()
async def store_analyser_over_spi(dut):
    """A level combination triggers sampling of the same pins as the IN."""
    from mimic.drivers.logic_analyser import StoreAnalyser
    _, bus, host = await chip.start(dut)
    scope = StoreAnalyser(host, 2)
    dut.uio_in.value = 0x3F
    await chip.bridge(lambda: scope.arm({6: 1, 3: 0}, after=3))()
    await ClockCycles(dut.clk, 50)
    dut.uio_in.value = 0x77
    await ClockCycles(dut.clk, 10)
    dut.uio_in.value = 0x08
    await ClockCycles(dut.clk, 30)
    samples, trigger = await chip.bridge(scope.read)()
    # SPI also uses some of the high byte while configuring the chip.
    assert 9 <= trigger < 30
    assert [word & 255 for word in samples] == [0x3F] * trigger + [0x77] * 2 + [0x08] * 2


@cocotb.test()
async def jtag_target_over_spi(dut):
    """Set up the TAP once via SPI. No host access during the scans."""
    from mimic.drivers.jtag_store import JtagStoreTarget
    _, _, host = await chip.start(dut)
    code = 0xD02907B5
    await chip.bridge(lambda: JtagStoreTarget(host, 1, 0, 2, 3, code))()

    async def bits(tms, data=0, shift=False):
        got = 0
        for i, mode in enumerate(tms):
            levels = mode * 2 | (data >> i & 1)
            dut.uio_in.value = levels
            await ClockCycles(dut.clk, 25)
            assert int(dut.uio_oe.value) == (4 if shift else 0)
            got |= (int(dut.uio_out.value) >> 2 & 1) << i
            dut.uio_in.value = levels | 8
            await ClockCycles(dut.clk, 25)
        return got

    await bits([1] * 5 + [0, 1, 0, 0])
    assert await bits([0] * 31 + [1], shift=True) == code
    await bits([1, 0, 1, 1, 0, 0])
    assert await bits([0, 1], 3, True) == 1
    await bits([1, 0, 1, 0, 0])
    assert await bits([0] * 7 + [1], 0x59, True) == 0xB2
    await bits([1, 0])


@cocotb.test()
async def i2c_memory_over_spi(dut):
    """A remote writer changes a later read while the SPI host sleeps."""
    from mimic.drivers.i2c_memory import I2CMemory
    _, _, host = await chip.start(dut)
    wire = chip.I2CWires(dut, half=50)
    cocotb.start_soon(wire.run())
    await chip.bridge(lambda: I2CMemory(host, 0, 0x50))()
    await ClockCycles(dut.clk, 100)
    await wire.begin()
    data = bytes([13, 0, 255, 140, 7, 4])
    for byte in bytes([0xA0, 254]) + data:
        assert await wire.write(byte)
    await wire.end()
    await wire.begin()
    assert await wire.write(0xA0)
    assert await wire.write(254)
    await wire.end()
    await wire.begin()
    assert await wire.write(0xA1)
    assert bytes([await wire.read(i < 5) for i in range(6)]) == data
    await wire.end()


@cocotb.test()
async def z80_ram_on_the_shared_input_pads(dut):
    """A write, fetch and refresh with /MREQ also connected to SPI CS."""
    from mimic.drivers.z80_ram import Z80Ram
    spi, bus, host = await chip.start(dut)
    target = await chip.bridge(lambda: Z80Ram(host, bytes(32), sm=1))()

    async def pads(control, clocks):
        dut.ui_in.value = (31 << 3) | control
        await ClockCycles(dut.clk, clocks)

    await pads(7, 12)
    dut.uio_in.value = 0xB6
    await pads(6, 8)
    await pads(2, 8)
    await pads(7, 8)
    assert int(dut.uio_oe.value) == 0
    dut.uio_in.value = 0
    await pads(4, 10)
    assert int(dut.uio_oe.value) == 255
    assert int(dut.uio_out.value) == 0xB6
    await pads(4, 2)
    await pads(7, 4)
    await pads(6, 8)
    assert int(dut.uio_oe.value) == 0
    await pads(7, 8)
    dut.ui_in.value = spi.ui
    await ClockCycles(dut.clk, 8)
    await chip.bridge(target.stop)()
    assert int(dut.uio_oe.value) == 0
    bus_write = chip.bridge(bus.write)
    await bus_write(R.STORE_PTR, 31)
    assert await chip.bridge(bus.read)(R.STORE_DATA) & 255 == 0xB6


@cocotb.test()
async def sda2506_program_in_two_pages(dut):
    """Use two page swaps per programming pulse, with no host service."""
    from mimic.drivers.sda2506 import SDA2506
    _, _, host = await chip.start(dut)
    dut.uio_in.value = 5                     # pulled up D and CE, PHI low
    await chip.bridge(lambda: SDA2506(host, bytes(128)))()

    async def drive(pads, clocks):
        dut.uio_in.value = pads
        await ClockCycles(dut.clk, clocks)

    async def enter(word, bits, level):
        for i in range(bits):
            data = 4 | ((word >> i) & 1)
            await drive(data, 100)
            await drive(data | 2, 100)
            await drive(data, 100)
        await drive(4 | level, 200)
        await drive(level, 200)

    # Erase and write with a single control word, then program more zeros.
    for word, bits, level in [(0xFDBC, 16, 1), (0, 0, 0), (0xFD5A, 16, 0)]:
        await enter(word, bits, level)
        await drive(2 | level, 100)
        await drive(level, 400)
        await drive(4 | level, 200)
        assert int(dut.uio_oe.value) == 0
    await enter(125, 8, 1)
    value = 0
    for i in range(8):
        await drive(3, 100)
        await drive(1, 200)
        oe = int(dut.uio_oe.value)
        assert oe in (0, 1) and not (int(dut.uio_out.value) & oe)
        value |= (1 - oe) << i
    await drive(5, 100)
    assert int(dut.uio_oe.value) == 0
    assert value == (0xBC & 0x5A)


@cocotb.test()
async def dcf77_midnight(dut):
    """Clock across leap day without an SPI transaction after setup."""
    from mimic.drivers.dcf77 import Dcf77Clock
    _, _, host = await chip.start(dut)
    wire = []
    cocotb.start_soon(chip.record(dut, 4, wire))
    clock = await chip.bridge(lambda: Dcf77Clock(host, 12, 2024, 2, 28, 3, 23, 59, clk_hz=640))()
    await ClockCycles(dut.clk, 640 * 120 + 200)
    start = wire.index(1)
    for i, fields in enumerate([(0x59, 0x23, 0x28, 3), (0, 0, 0x29, 4)]):
        a = start + i * 60 * 640
        lengths = [sum(wire[k:k + 640]) for k in range(a, a + 60 * 640, 640)]
        assert lengths[59] == 0 and all(n in (64, 128) for n in lengths[:59])
        bits = [n // 64 - 1 for n in lengths[:59]]
        assert not any(sum(bits[l:h]) % 2 for l, h in [(21, 29), (29, 36), (36, 59)])
        assert tuple(sum(b << k for k, b in enumerate(bits[l:h]))
                     for l, h in [(21, 28), (29, 35), (36, 42), (42, 45)]) == fields
    await chip.bridge(clock.stop)()


@cocotb.test()
async def pdi_ram_on_pads(dut):
    """Store and fetch a byte at 4 MHz. The programmer samples on rises."""
    from mimic.drivers.pdi_ram import PdiRam
    _, _, host = await chip.start(dut)
    dut.uio_in.value = 3
    target = await chip.bridge(lambda: PdiRam(host, bytes(8)))()

    async def bit(level):
        dut.uio_in.value = level
        await ClockCycles(dut.clk, 5)
        oe = int(dut.uio_oe.value)
        value = int(dut.uio_out.value) & 1 if oe else level
        dut.uio_in.value = 2 | value
        await ClockCycles(dut.clk, 5)
        return value, oe

    for _ in range(20):
        await bit(1)
    for b in (0x44, 7, 0, 0xA7, 0x04, 7, 0):
        data = [(b >> i) & 1 for i in range(8)]
        for level in [0] + data + [sum(data) & 1, 1, 1]:
            assert await bit(level) == (level, 0)
    received = []
    for i in range(22):
        value, oe = await bit(1)
        if oe:
            assert oe == 1 and i >= 2
            received.append(value)
    assert received == [0, 1, 1, 1, 0, 0, 1, 0, 1, 1, 1, 1]
    assert int(dut.uio_oe.value) == 0
    await chip.bridge(target.stop)()
