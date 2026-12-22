"""Short pin and FIFO transactions. All addresses in the program stay absolute."""
from mimic.host import SMConfig


def bits(n, count=8):
    return [(n >> i) & 1 for i in range(count)]


def clock(data):
    return [v for b in data for v in (b, b | 2)]


UART = (0, 1, 8, [1, 0] + bits(0x96) + [1, 1])
CLOCK = (0, 2, 8, clock(bits(0xa6) * 2))
BYTE = (0x96000000, 0x3c000000)
PAIR = (0, 2, 8, [2, 2, 1, 2, 1, 1, 2, 1, 2, 2, 1, 2, 1, 2, 3, 3])


# A real flag consumer. WAIT clears the flag, SET makes it visible on GP6.
def report(flag):
    return [0x20c0 | flag, 0xe001, 0xe000]


def part(words, cfg, pc=0, init=(), tx=(), offset=0):
    config = [cfg.execctrl, cfg.shiftctrl, cfg.pinctrl, cfg.extctrl, cfg.wdt_limit]
    return [words, offset, pc, config, init, tx]


def vector(p, name, local, *, tx=(), drive=0, initial=0, out=1, setpins=(0, 1),
           side=0, inp=0, jmp=0, pull=0, push=0, left=False, in_left=False,
           init=(), pc=0, stim=None, peer=None, irq=0, flags=0, status=None,
           invert=0, threshold=32, ticks=256, watchdog=None, crc=False, coder=None, join="none"):
    c = SMConfig.for_program(p)
    c.set_out_pins(0, out).set_set_pins(*setpins).set_sideset_pins(side)
    c.set_in_pins(inp).set_jmp_pin(jmp)
    c.set_out_shift(not left, bool(pull), pull or threshold)
    c.set_in_shift(not in_left, bool(push), push or 32).set_fifo_join(join)
    if status:
        c.set_mov_status(*status)
    if watchdog:
        c.set_watchdog_ticks(p.public[watchdog[0]], watchdog[1])
    if crc:
        c.set_crc()
    if coder:
        c.set_coder()
    if isinstance(pc, str):
        pc = p.public[pc]
    assert p.origin in (-1, 0) and len(p.instructions) <= 32 and pc < len(p.instructions)
    assert len(tx) <= (8 if join == "tx" else 4)
    machines = [part(p.instructions, c, pc, init, tx)]
    flip = 0
    free = 32

    def helper(words, cfg, preload=()):
        nonlocal free
        free -= len(words)
        assert local or free >= len(p.instructions)
        cfg.set_wrap(free, free + len(words) - 1)
        machines.append(part(words, cfg, free, tx=preload, offset=free))

    if not local and len(p.instructions) == 32:
        assert p.instructions[8] == 0xa031  # MOV X, ::X with side 0
        flip = 128
        # The marker reuses an identical word in shared PIO memory.
        cfg = SMConfig().set_sideset(1).set_sideset_pins(7).set_wrap(8, 8)
        machines.append(part([p.instructions[8]], cfg, 8, offset=8))
    else:
        helper([0xe001], SMConfig().set_set_pins(7, 1))
    stim_mask = 0
    if stim:
        base, width, hold, values = stim
        assert width in (1, 2, 4) and 1 <= hold <= 32 and base + width <= 7
        field = ((1 << width) - 1) << base
        assert not (field & drive)
        stim_mask = field
        drive |= field
        initial = (initial & ~field) | (values[0] << base)
        # OUT PINS at regular intervals. Pad with the idle symbol, then
        # a stalled OUT holds it for the remainder of the run.
        n = 32 // width
        assert len(values) <= n * 8 and max(values) < 1 << width
        values = list(values) + [values[-1]] * (-len(values) % n)
        data = [sum(v << (i * width) for i, v in enumerate(values[j:j+n]))
                for j in range(0, len(values), n)]
        cfg = SMConfig().set_out_pins(base, width).set_out_shift(True, True, 32)
        helper([0x6000 | width | ((hold - 1) << 8)], cfg.set_fifo_join("tx"), data)
    if peer:
        assert not (drive & 64)
        drive |= 64
        helper(peer, SMConfig().set_set_pins(6, 1))
    assert 0 < ticks <= 2000 and ticks % 4 == 0 and drive < 128 and initial < 128
    assert all(0 <= value < 2**32 for value in tx)
    assert len(machines) <= 4 and out <= 7
    assert side >= 24 or side + p.sideset_size - int(p.sideset_opt) <= 7
    assert setpins[0] >= 24 or sum(setpins) <= 7
    row = dict(name=name, local=local, machines=machines, initial=initial, drive=drive,
               irq=irq, flags=flags, ticks=ticks, invert=invert, flip=flip, crc=crc, stimulus=stim_mask)
    if coder:
        row["coder"] = coder
    return row


def external():
    """Keyed by program, distinguishing the second probe by its side-set."""
    cases = {
        "addition": dict(tx=(7, 19, 11, 4)),
        "apa102_mini": dict(tx=BYTE, drive=3, side=1, pull=32, left=True),
        "apa102_rgb555": dict(tx=(0x03e07c00,), drive=3, setpins=(1, 1),
                              init=(0xe05f,), ticks=1200),
        "blink": dict(tx=(9,), drive=1),
        "clocked_input": dict(stim=CLOCK, push=8, in_left=True, ticks=300),
        "hello": dict(tx=(1, 0, 1, 0), drive=1),
        "hub75_row": dict(tx=(3 | 7 << 5, 21 | 9 << 5), out=5, side=5, drive=127, pull=32),
        "hub75_data_rgb888": dict(tx=(0x010001, 0x000100, 0x010100, 0x010001),
                                  drive=127, out=6, side=6, pull=24, in_left=True),
        "i2c": dict(pc="entry_point", pull=16, push=8, left=True, in_left=True,
                    tx=(0x034b034b,), drive=3, invert=3, side=1, ticks=352),
        "set_scl_sda": dict(side=1, drive=2, invert=1),
        "nec_carrier_burst": dict(irq=128, drive=1),
        "nec_carrier_control": dict(tx=(0x35aacc12,), peer=report(7)),
        "nec_receive": dict(stim=(0, 1, 12, [1, 0, 1, 0, 1, 1, 1] * 5), push=8, ticks=480),
        "manchester_tx": dict(tx=(0x96a5,), pull=32, drive=1, pc="start", ticks=416),
        "differential_manchester_tx": dict(tx=(0x96a5,), pull=32, drive=1, ticks=544),
        "manchester_rx": dict(init=(0xe021,), stim=(0, 1, 6, [1, 0, 0, 1] * 9), push=8),
        "differential_manchester_rx": dict(init=(0xe021,), stim=(0, 1, 8, [1, 0] * 14), push=8),
        "onewire": dict(tx=(0x96,), pc="fetch_bit", pull=8, push=8, ticks=600),
        "pwm": dict(init=(0xe034, 0xa0c1), tx=(5,), drive=1),
        "quadrature_encoder": dict(stim=(0, 2, 12, [0, 2, 3, 1, 0]), in_left=True),
        "quadrature_encoder_substep": dict(inp=0, in_left=True, push=32,
                                            status=(True, 2), init=(0xe05c, 0xa0e2, 0xe042)),
        "st7789_lcd": dict(tx=BYTE, drive=3, side=1, pull=8, left=True),
        "uart_rx": dict(stim=UART),
        "uart_rx_mini": dict(stim=UART, push=8),
        "uart_tx": dict(tx=(0x96, 0x3c), drive=1, initial=1),
        "ws2812": dict(tx=(0x96a55a00,), drive=1, pull=24, left=True),
        "ws2812_parallel": dict(tx=(5, 2, 7, 0), drive=7, out=3, pull=32),
        "autobaud": dict(stim=UART),
        "probe": dict(pc="get_next_cmd", tx=(0x107, 0xa5), side=1, drive=3),
        "probe_oen": dict(pc="get_next_cmd", tx=(0x907, 0xa5), side=1, drive=7),
        "audio_spdif": dict(tx=(0x35aacc12,), drive=1, pull=32),
        "sd_clk": dict(drive=1),
        "sd_cmd_or_dat": dict(pc="state_send_bits", drive=1, out=1, pull=32,
                              tx=(15 | 0xa536 << 16, 0x00020002)),
        "video_htiming": dict(tx=(0x6004c000, 0xa003c001), out=3, side=3, drive=15, pull=32),
        "video_htiming_states": dict(flags=3, peer=report(4)),
    }
    for suffix in ("", "_wrap", "_fast"):
        cases["squarewave" + suffix] = {}
    for phase in ("0", "1"):
        common = dict(side=1, tx=BYTE, pull=8, push=8, left=True, in_left=True)
        cases["spi_cpha" + phase] = dict(common, drive=3)
        cases["spi_cpha" + phase + "_cs"] = dict(
            common, drive=7, initial=4, pc="entry_point", init=(0xe026, 0xe046))
    for suffix in ("", "_debug"):
        debug = 4 if suffix else 0
        cases["usb_edge_detector" + suffix] = dict(
            pc=1, side=2, drive=debug, jmp=1, stim=PAIR, peer=report(4), flags=12)
        cases["usb_nrzi_decoder" + suffix] = dict(
            side=2, drive=debug, stim=PAIR, init=(0xa0eb,), push=8, peer=[0xc704], ticks=416)
    for order in ("dpdm", "dmdp"):
        for pre in ("", "pre_"):
            cases["usb_tx_" + pre + order] = dict(
                pc=4, setpins=(0, 2), pull=8, left=True, tx=(0xdd000000, 0x08000000), flags=1)
    for suffix in ("", "_swapped"):
        cases["audio_i2s" + suffix] = dict(
            pc="entry_point", pull=32, left=True, tx=BYTE, drive=7, side=1)
    for width, entry in (("one", 7), ("two", 9)):
        cases["pwm_" + width + "_bit_dither"] = dict(
            pc=entry, tx=(0x25600000 | 4 | 6 << 7,), drive=1)
    for kind in ("default", "raw1p_2cycle"):
        # Enter the variant-specific instruction at 14. One consumes a
        # whole pixel word, the other takes the next command from its top.
        tail = (0x2a, 1) if kind == "default" else (0x2a | 11 << 16, 0x35 | 1 << 16)
        cases["video_24mhz_composable_" + kind] = dict(
            pc="entry_point", irq=16, drive=127, out=7, pull=32,
            tx=(3 | 0x55 << 16, 4 | 14 << 16) + tail)
    return cases


def library():
    """Exercise a transaction or a specified part of one, with no external device.
    A partner's wires, queued reply, flag or timeout can stand in for a stack.
    """
    can = dict(nrzi=False, levels=True, stuff=4, idle=1)
    usb = dict(nrzi=True, stuff=6, pair=0)
    ethernet = dict(nrzi=False, stuff=0, manchester=True)
    can_input = (1, 1, 8, [1, 0] + bits(0x5620, 16) + [0] * 6 + bits(0x96) + [1])
    bus = (1, 1, 24, [0, 1] * 10)
    slots = (1, 1, 24, [1, 0, 1] * 6)
    cases = {
        "adb_controller": dict(tx=(0x96,), ticks=1900),
        "adb_device": dict(stim=(1, 1, 32, [1, 0, 1] * 11), inp=1, in_left=True,
                           tx=(0x96ff,), ticks=1500),
        "address_match": dict(inp=26, stim=(1, 1, 8, [0, 1] * 5), drive=1),
        "am2302": dict(stim=(1, 1, 32, [1] + [0] * 33 + [1]), inp=1, jmp=1,
                       tx=(0x9655aaff, 0x96000027), ticks=1600),
        "uart_tx_top": dict(tx=BYTE, drive=1),
        "pack3": dict(tx=BYTE + (0xaa000000,)),
        "can_tx": dict(tx=(0x07960000,), pull=32, left=True, inp=1, jmp=1,
                       irq=128, coder=can, in_left=True),
        "can_checked_tx": dict(tx=(0x07960000,), pull=32, left=True, jmp=1,
                               irq=128, coder=can, in_left=True, ticks=320),
        "can_arb": dict(irq=16, drive=3, initial=1, in_left=True, peer=report(5)),
        "can_length": dict(pc="idle", stim=can_input, inp=1, in_left=True, flags=8, ticks=416),
        "can_runs": dict(pc="idle", inp=1, jmp=1, stim=(1, 1, 32, [1, 0, 0, 0, 1]),
                         init=(0xe021, 0xa0c1), flags=32),
        "can_finish": dict(irq=1, jmp=1, push=32, init=(0xe041,)),
        "can_recover": dict(irq=0, flags=8, peer=report(3)),
        "can_ack": dict(irq=1, jmp=1),
        "crc_send": dict(tx=(6, 0x96), drive=3, side=1, setpins=(24, 3), crc=True, pull=32),
        "crc_check": dict(tx=(7,), stim=UART, jmp=24, setpins=(24, 3), crc=True, flags=3),
        "dali_tx": dict(tx=(0x4b1c,), drive=1),
        "dali_rx": dict(pc="start", in_left=True, stim=(0, 1, 8, [1, 0] * 8 + [1]),
                        watchdog=("end", 16)),
        "dht11": dict(pc="start", tx=(2,), watchdog=("timeout", 32), in_left=True),
        "dmx_rx": dict(stim=(0, 1, 8, [0] * 14 + [1, 1, 0] + [0] * 8 + [1, 1, 0]
                             + bits(0x96) + [1, 1]), flags=16, ticks=360),
        "leds": dict(drive=1, tx=(0x96a55a00,), pull=24, left=True),
        "dmx_tx": dict(tx=(0, 0x96), drive=1),
        "em4100": dict(tx=(0x96a5a55a, 0x5a5a1234), drive=1),
        "relay": dict(tx=BYTE, pull=32),
        "ethernet_tx": dict(tx=(6 | 14 << 16, 0x96a555), pull=32, irq=16, side=24,
                            out=2, setpins=(0, 2), crc=True, coder=ethernet),
        "ethernet_tx_fcs": dict(tx=(15, 0x96a5), pull=32, irq=16,
                                out=2, setpins=(0, 2), coder=ethernet),
        "fall_period": dict(stim=UART),
        "lcd_host": dict(tx=(0x2a << 17 | 6, 0x10003), drive=112, out=6, side=6, setpins=(0, 4)),
        "lcd_status": dict(stim=(5, 2, 16, [1, 3, 1, 3, 1]), tx=(0xa5,), out=4, setpins=(0, 4)),
        "hdlc_tx": dict(tx=(14, 0xf9), drive=3, side=1, pull=32, setpins=(24, 3),
                        crc=True, coder=dict(nrzi=False, stuff=5)),
        "hdlc_rx": dict(stim=(0, 2, 12, clock(bits(0x7e) + bits(0x96) + bits(0x7e))),
                        push=8, setpins=(24, 3), crc=True, ticks=600),
        "hx711": dict(pc="start", tx=(1,), stim=(0, 1, 8, [0] + bits(0x9635aa, 24)), side=1, drive=2),
        "i2c_48_states": dict(side=1),
        "i2c_watch": dict(stim=(0, 2, 10, [3, 2, 0, 2, 3]), jmp=1, flags=17),
        "i2c_listen": dict(irq=16, stim=CLOCK, push=8, in_left=True, jmp=20, ticks=320),
        "i2c_target": dict(irq=16, stim=(1, 1, 12, [0, 1] * 10), jmp=20,
                           init=(0xe021, 0xa0e9, 0x6048), threshold=9, flags=32,
                           in_left=True, left=True, ticks=320),
        "i2c_answer": dict(irq=32, stim=bus, tx=BYTE, left=True, ticks=520),
        "i2c_answer_wait": dict(irq=32, inp=2, stim=(3, 1, 24, [0, 1] * 10),
                                side=1, tx=BYTE, left=True, ticks=520, flags=2),
        "joybus": dict(pc="poll", tx=(0x96,)),
        "jtag": dict(drive=7, out=2, side=2, tx=(0xa536,), pull=16, push=8),
        "tap": dict(peer=[0xc707], stim=UART, flags=127),
        "tap_route": dict(pc="clock", stim=(3, 1, 8, [0, 1] * 6), inp=16, irq=1, flags=255, push=5, in_left=True),
        "tap_registers": dict(tx=(25, 4, 6, 28), initial=1, pull=32, drive=1, stim=(3, 1, 8, [0, 1, 0, 1])),
        "lin_tx": dict(tx=(1, 0xaa, 0x12c), drive=1, ticks=320),
        "lin_rx": dict(pc="start", stim=UART, push=8, watchdog=("end", 256), ticks=400),
        "logic_analyser": dict(stim=UART, push=32, join="rx", ticks=300),
        "maple_tx": dict(tx=(0x30003, 0x96), pull=32, setpins=(0, 2)),
        "mdio": dict(tx=(0x56123456,), side=1, drive=2, left=True, in_left=True, ticks=600),
        "modbus_tx": dict(tx=(0, 0x96), drive=1, setpins=(24, 3), crc=True, ticks=320),
        "modbus_rx": dict(pc="start", stim=UART, jmp=24, push=8, setpins=(24, 3), crc=True,
                          watchdog=("end", 256), ticks=400),
        "onewire_rom": dict(irq=16, inp=1, jmp=20, init=(0xe035,), stim=slots, ticks=480),
        "onewire_search": dict(pc="idle", irq=32, inp=1, jmp=1, stim=slots, ticks=480),
        "ps2_rx": dict(stim=(0, 2, 8, clock([0] + bits(0x96) + [1, 1])), push=10),
        "ps2_tx": dict(tx=(0x2d5,), side=1),
        "pulse_pair": dict(tx=(7 | 12 << 16, 14 | 3 << 16), drive=1),
        "rc5_tx": dict(tx=(0xa5000000,), drive=1, left=True, ticks=512),
        "rc5_rx": dict(pc="start", stim=(0, 1, 8, [1, 0] * 16), push=13, in_left=True,
                       watchdog=("abort", 32), ticks=320),
        "seven_segment": dict(tx=(0x3f, 6, 0x5b), out=7, drive=127),
        "caliper_word": dict(tx=(0x9635aa,), side=1, drive=3),
        "sbus_rx": dict(stim=(0, 1, 8, [0, 1] + bits(0x296, 10) + [0])),
        "sbus_tx": dict(tx=(0x196,), drive=1),
        "spi_mode0": dict(tx=BYTE, drive=3, side=1, pull=8, push=8, left=True, in_left=True),
        "spi_target": dict(tx=(0x96,), inp=1, stim=(1, 2, 12, clock(bits(0x35))),
                           jmp=4, push=8, in_left=True),
        "square": {},
        "st7920": dict(tx=(3, 0x2955, 0x542a), drive=63, side=5, out=5),
        "store_ram": dict(inp=21, jmp=5, stim=(4, 1, 24, [0, 1, 0]), in_left=True,
                          tx=(10,), out=4, setpins=(0, 4)),
        "t0": dict(tx=(0x12d,)),
        "uart_rx": dict(stim=UART),
        "uart_tx": dict(tx=(0x96, 0x3c), drive=1, initial=1),
        "usb_token": dict(stim=(0, 2, 2, [2, 1, 2, 1, 2, 0]), jmp=27, coder=usb, flags=128),
        "usb_data": dict(stim=(0, 2, 2, [2, 1, 2] * 12 + [0]), jmp=27, tx=(0x96,), push=8,
                         side=24, crc=True, coder=usb, flags=19),
        "usb_in": dict(tx=(0xaaaa0000, 0x96a5, 0), pull=32, side=24, out=2, setpins=(0, 2),
                       crc=True, coder=usb),
        "usb_hs": dict(irq=1, init=(0xe055,), out=2, setpins=(0, 2), coder=usb),
        "wiegand_tx": dict(tx=(7, 0x96000000), drive=3, initial=3, pull=32, left=True,
                           setpins=(0, 2), ticks=360),
        "wiegand_rx": dict(stim=(0, 2, 12, [3, 2, 3, 1] * 4 + [3]), push=8, in_left=True),
    }
    for name in ("can_rx", "can_extended_rx", "can_dlc_rx"):
        start = dict(irq=8, tx=(3,)) if name == "can_dlc_rx" else dict(pc="idle")
        cases[name] = dict(start, stim=can_input, inp=1, jmp=24, side=24, crc=True,
                           push=32, in_left=True, coder=can, ticks=512)
    for name in ("ethernet_rx", "ethernet_burst_rx", "ethernet_store_rx"):
        # Feed already decoded levels. Model the receiver's valid line separately.
        cases[name] = dict(pc="idle", stim=(0, 2, 4, [0] * 4 + [2, 3] * 10 + [0]),
                           init=(0xe03f,), jmp=1, push=16, setpins=(24, 3), crc=True, watchdog=("end", 10))
    for name in ("i2c_48", "i2c_std48"):
        cases[name] = dict(pc="entry_point", pull=16, push=8, left=True, in_left=True,
                           tx=(0x02b402b4,), side=1, ticks=480)
    for name in ("onewire_cmd", "search_cmd", "rom_discovery"):
        cases[name] = dict(stim=(1, 1, 20, [1] * 6 + [0, 1, 1] * 8), inp=1, jmp=1, ticks=640)
    for phase in (0, 1, 3):
        cases["spi_write%d" % phase] = dict(tx=(1, 0x96, 0x35), drive=7, side=1)
    return cases
