"""One DS18B20 and the Pico W's own I2C1 controller, at 48 MHz.

    >>> import pico_fpga, parts_demo
    >>> parts_demo.run(pico_fpga.connect(clk_hz=48000000))

Pico GP4, DS18B20 DQ and GPIO[10] share one wire (4.7 kOhm to 3.3 V).
Power the DS18B20 from 3.3 V. GP6 and GP7 go to GPIO[14] and GPIO[15]
(SDA, SCL), each with 2.2 kOhm to 3.3 V. See docs/bench-session.md.
Use parts=("search",) or parts=("stretch",) for one test alone.
"""
import programs
import witness
from mimic import isa, regs as R
from mimic.drivers.i2c_target import I2CTarget
from mimic.drivers.onewire_device import OneWireDevice, crc8, rom_code
from mimic.host import SMConfig
from mimic.program import Program

FILES = ("parts_demo.py", "programs.py", "pico_fpga.py", "witness.py", "mimic/host.py", "mimic/spi.py",
         "mimic/isa.py", "mimic/regs.py", "mimic/program.py",
         "mimic/drivers/onewire_device.py", "mimic/drivers/onewire_search.py", "mimic/drivers/i2c_target.py")
ROM = rom_code(1, 0x123456AB)
ADDRESS = 0x42

# mimic.drivers.onewire_search.programs(), assembled off the Pico.
SEARCH = {
    "rom_command": Program("rom_command", [
        0xc044, 0x20a0, 0xbec3, 0xfd81, 0xbd42, 0xbd42, 0xbd42, 0xe080, 0xe027, 0x20a0,
        0x00ca, 0xb942, 0x4001, 0x0049, 0xa026, 0xa047, 0x00b3, 0xc004, 0x0017, 0xe04f,
        0xa052, 0x00b7, 0xc005, 0x8000, 0x00d8, 0x20a0,
    ], wrap_target=24, wrap=25, public={'reset': 0, 'watch': 24}),
    "rom_read": Program("rom_read", [
        0x20c4, 0xa0e1, 0x20a0, 0x00c3, 0x7d81, 0xe080, 0x00e2, 0xa0e2, 0x20a0, 0x00c9,
        0x7d81, 0xe080, 0x00e8,
    ], wrap_target=0, wrap=12, public={'idle': 0}),
    "rom_search": Program("rom_search", [
        0x20c5, 0xc046, 0xa0e2, 0x6021, 0x20a0, 0x00c5, 0xbd69, 0xe080, 0x20a0, 0x00c9,
        0xbd61, 0xe080, 0x20a0, 0x00cd, 0xb942, 0x00d2, 0x0033, 0x0000, 0x0020, 0x00e3,
        0xa025, 0x0037, 0x0000, 0xc006, 0xa0e6, 0x0003,
    ], wrap_target=0, wrap=25, public={'idle': 0}),
}


def pico_wire():
    from machine import Pin
    from onewire import OneWire
    return OneWire(Pin(4))


def pico_i2c():
    from machine import I2C, Pin
    return I2C(1, sda=Pin(6), scl=Pin(7), freq=100000)


def search(host, log, wire, clk_hz):
    dev = OneWireDevice(host, 0, SEARCH, 0, clk_hz, ROM, search=True)
    codes = sorted(bytes(code) for code in wire.scan())
    commands = dev.commands()
    ok = (len(codes) == 2 and codes[0] == ROM and len(codes[1]) == 8
          and codes[1][0] == 0x28 and crc8(codes[1]) == 0 and commands == [0xF0, 0xF0])
    names = " ".join("".join("%02x" % b for b in code) for code in codes)
    log("1-Wire (Mimic + DS18B20): %s, commands %s: %s" %
        (names, " ".join("%02x" % b for b in commands), "correct" if ok else "WRONG"))
    return ok


def stretch(host, log, port):
    # The Pico blocks in readfrom. SM2 watches the same SEND flag as
    # SM3 without clearing it, then counts 32 x 32 clocks (~21 us).
    # Only then does it pass the inverted data byte to SM3's empty TX
    # FIFO. The normal low half of a 100 kHz clock is only 5 us.
    progs = {"i2c_watch": programs.i2c_watch, "i2c_target": programs.i2c_target,
             "i2c_answer": programs.i2c_answer}
    target = I2CTarget(host, progs, 4, ADDRESS, sms=(0, 1, 3), stretch=True)
    ext = R.sm_reg(3, R.SM_EXTCTRL)
    host.bus.write(ext, host.bus.read(ext) | (1 << R.EXTCTRL_TXLINK_LSB))
    host.load_program([
        isa.encode_pull(),
        isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_OSR),
        isa.encode_wait(1, isa.WAIT_GPIO, R.VPIN_IRQ_LSB + target.SEND),
        isa.encode_set(isa.SET_X, 31),
        isa.encode_jmp(isa.JMP_X_DEC, 4, 31),
        isa.encode_push(),
        isa.encode_jmp(isa.JMP_ALWAYS, 6),
    ], 2)
    host.sm_init(2, SMConfig())
    host.put(2, (0x53 ^ 255) << 24)
    host.set_enabled(4)
    data = port.readfrom(ADDRESS, 1)
    stalled = (host.bus.read(R.FDEBUG) >> (R.FDEBUG_TXSTALL_LSB + 3)) & 1
    stop = int(target.stopped())
    ok = data == b"\x53" and stalled == stop == 1
    log("Pico I2C stretch 0x42: read %02x, TX stall %d, STOP %d: %s" %
        (data[0], stalled, stop, "correct" if ok else "WRONG"))
    return ok


def run(host, log=print, parts=("search", "stretch"), wire=pico_wire, i2c=pico_i2c, clk_hz=48000000):
    witness.files(FILES, log)
    ok = True
    for part in parts:
        host.clear()
        try:
            if part == "search":
                ok = search(host, log, wire(), clk_hz) and ok
            elif part == "stretch":
                ok = stretch(host, log, i2c()) and ok
            else:
                raise ValueError("unknown part")
        except OSError as error:
            log("%s: bus error %s" % (part, error))
            ok = False
        finally:
            host.clear()
    return ok
