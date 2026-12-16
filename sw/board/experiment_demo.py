"""Five checks through the host link alone. Leave GPIO[28:29] free.

    >>> import pico_fpga, experiment_demo
    >>> experiment_demo.run(pico_fpga.connect(clk_hz=48000000))

SM1 makes a marker and a watchdog pulse on pads 13 and 12. Sample
both in loopback, at one sample per SM1 tick. The other checks use
a stopped machine's instruction port or the internal store and CRC.
"""
import witness
from mimic import isa, regs as R
from mimic.drivers.logic_analyser import StoreAnalyser
from mimic.host import SMConfig

FILES = ("experiment_demo.py", "pico_fpga.py", "witness.py", "mimic/host.py", "mimic/spi.py",
         "mimic/isa.py", "mimic/regs.py", "mimic/program.py", "mimic/drivers/logic_analyser.py")


def history(host, log):
    bus = host.bus
    bus.write(R.SYSCFG, 1 << R.SYSCFG_LOOPBACK_LSB)
    host.load_program([
        # Let the 1024-sample ring wrap even on the fastest host.
        isa.encode_set(isa.SET_X, 31),
        isa.encode_jmp(isa.JMP_X_DEC, 1, 31),
        isa.encode_set(isa.SET_PINS, 2, 3),    # marker, four ticks
        isa.encode_set(isa.SET_PINS, 1),       # trigger
        isa.encode_wait(1, isa.WAIT_IRQ, 0),   # nobody raises flag 0
        isa.encode_jmp(isa.JMP_ALWAYS, 5),     # should never get here
        isa.encode_set(isa.SET_PINS, 0),       # watchdog vector
        isa.encode_jmp(isa.JMP_ALWAYS, 7),
    ], 1)
    cfg = SMConfig().set_set_pins(12, 2).set_clkdiv_int_frac(5).set_watchdog_ticks(6, 37)
    host.sm_init(1, cfg)
    scope = StoreAnalyser(host)
    scope.arm({12: 1}, after=41)
    host.set_enabled(2)
    bus.idle(5500)                             # advance the model before polling
    for _ in range(100):
        if scope.done():
            break
    else:
        scope.stop()
        log("history: no trigger")
        return False
    samples, at = scope.read()
    host.set_enabled(2, False)
    bus.write(R.SYSCFG, 0)
    trace = [(v >> 12) & 3 for v in samples]
    before = trace[:at]
    ok = at == 982 and before == [0] * (at - 4) + [2] * 4 and trace[at] == 1
    log("history: trigger index %d, %d marker samples before, %d samples after: %s" %
        (at, before.count(2), len(trace) - at - 1, verdict(ok)))
    # One SET tick precedes the 37 stalled ticks. A timeout one tick
    # early or late changes the pulse width even if the flag is right.
    pulse = trace[at:]
    flag = (bus.read(R.FDEBUG) >> (R.FDEBUG_WDT_LSB + 1)) & 1
    exact = flag and pulse == [1] * 38 + [0] * 4
    log("watchdog: %d stalled ticks, flag %d: %s" % (pulse.count(1) - 1, flag, verdict(exact)))
    return ok and exact


def verdict(ok):
    return "correct" if ok else "WRONG"


def peek(host, log):
    host.sm_init(0, SMConfig().set_tx_peek())
    host.put(0, 0x89ABCDEF)
    got, levels = [], []
    for instruction in (isa.encode_peek(), isa.encode_peek(), isa.encode_pull()):
        host.sm_exec(0, instruction)
        host.bus.idle(2)
        got.append(host.bus.read(R.sm_reg(0, R.SM_DBG_OSR)))
        levels.append(host.tx_level(0))
        host.sm_exec(0, isa.encode_mov(isa.MOVD_OSR, 0, isa.SRC_NULL))
    ok = got == [0x89ABCDEF] * 3 and levels == [1, 1, 0]
    log("peek: %08x %08x %08x, levels %d %d %d: %s" % tuple(got + levels + [verdict(ok)]))
    return ok


def wide(host, log):
    # pico_fpga supplies a plain Host. Write the native halves, low first.
    bus = host.bus
    words = [0x89ABCDEF, 0x01234567, 0x80000001]
    bus.write(R.STORE_PTR, 1023)
    for w in words:
        bus.write(R.STORE_DATA, w & 65535)
        bus.write(R.STORE_DATA, w >> 16)
    host.load_program([isa.encode_pull(), isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_OSR),
                       isa.encode_push()], 0)
    host.sm_init(0, SMConfig().set_wrap(0, 2))
    host.set_enabled(1)
    bus.write(R.STREAM_TX, (1 << 31) | (1 << R.STREAM_WIDE_LSB) | (5 << 16) | 1023)
    bus.idle(40)
    host.set_enabled(1, False)
    got = [host.get(0) for _ in range(host.rx_level(0))]
    ok = got == words and not (bus.read(R.STREAM_TX) >> 31) and host.tx_empty(0)
    log("wide TX: %s: %s" % (" ".join("%08x" % w for w in got), verdict(ok)))
    return ok


def crc(host, log):
    for bank, seed in enumerate((0xFEDCBA, 0xABCDEF)):
        host.crc_config(bank, 24, 0x5D6DCB, init=seed)
    got = []
    for bank in (0, 1):
        host.load_program([isa.encode_set(isa.SET_PINS, 1 | (bank << 2)),
                           isa.encode_out(isa.OUT_X, 1)], 0)
        cfg = SMConfig().set_wrap(1, 1).set_set_pins(R.VPIN_CRC_LSB, 3).set_crc()
        host.sm_init(0, cfg.set_out_shift(False, True, 8).set_host_width(8))
        host.set_enabled(1)
        for byte in b"123456789":
            host.put_blocking(0, byte, timeout=100)
        host.bus.idle(100)
        got.append(host.crc_value(24))
        host.set_enabled(1, False)
        host.sm_exec(0, isa.encode_set(isa.SET_PINS, 0))
    ok = got == [0x7979BD, 0x1F23B8]           # CRC-24/FLEXRAY-A and -B
    log("CRC-24: fedcba -> %06x, abcdef -> %06x: %s" % (got[0], got[1], verdict(ok)))
    return ok


def run(host, log=print):
    witness.files(FILES, log)
    host.clear()
    try:
        return all([history(host, log), peek(host, log), wide(host, log), crc(host, log)])
    finally:
        host.bus.write(R.STREAM_RX, 0)
        host.bus.write(R.STREAM_TX, 0)
        host.clear()
