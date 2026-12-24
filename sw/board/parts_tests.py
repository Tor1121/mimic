"""Ordinary parts on a board that runs Mimic: wire one, run one command, read
PASS or FAIL. The wiring and what counts as a pass are in docs/parts-tests.md.

    >>> import parts_tests
    >>> parts_tests.run("dht11")

or from the computer, without a prompt:

    mpremote exec "import parts_tests; parts_tests.run('dht11')"

The FPGA must hold the 48 MHz image. sw/pc/parts_setup.py puts the files on
the Pico. Every test has a time limit, and a test that is cut short, breaks
off or finds no part prints FAIL.

No part has been connected yet: these scripts have only run on the model of
the chip, against models of the parts (sw/tests/test_parts.py).
"""
import gc

import mimic                                        # (gives MicroPython its TimeoutError)
from mimic import regs as R

import parts_lib as lib
import witness

LIBRARY = ("mimic/__init__.py", "mimic/host.py", "mimic/spi.py", "mimic/isa.py", "mimic/regs.py", "mimic/program.py",
           "pico_fpga.py", "witness.py", "parts_lib.py", "parts_tests.py")

# name: (module, function, limit in seconds, the files it needs besides LIBRARY and its module)
TESTS = {
    "display": ("parts_light", "display", 30, ("parts_programs.py", "pico_examples.py")),
    "strip": ("parts_light", "strip", 20, ("parts_programs.py", "pico_examples.py")),
    "dht11": ("parts_sensors", "dht11", 40, ("parts_programs.py", "mimic/drivers/dht11.py", "mimic/drivers/hx711.py")),
    "ds18b20": ("parts_sensors", "ds18b20", 20, (
        "parts_programs.py", "pico_examples.py", "programs.py", "parts_demo.py", "mimic/drivers/dht11.py",
        "mimic/drivers/hx711.py", "mimic/drivers/onewire_device.py", "mimic/drivers/onewire_search.py",
        "mimic/drivers/i2c_target.py")),
    "infrared": ("parts_infrared", "infrared", 15, ("pico_examples.py",)),
    "remote": ("parts_infrared", "remote", 60, ("pico_examples.py",)),
    "encoder": ("parts_sensors", "encoder", 90, (
        "parts_programs.py", "pico_examples.py", "mimic/drivers/dht11.py", "mimic/drivers/hx711.py")),
    "hx711": ("parts_sensors", "hx711", 130, ("parts_programs.py", "mimic/drivers/dht11.py", "mimic/drivers/hx711.py")),
    "can": ("parts_buses", "can", 30, ("parts_programs.py", "mimic/drivers/can.py", "mimic/drivers/modbus.py")),
    "rs485": ("parts_buses", "rs485", 20, ("programs.py", "mimic/drivers/dmx.py", "mimic/drivers/modbus.py")),
    "modbus": ("parts_buses", "modbus", 90, ("programs.py", "mimic/drivers/modbus.py")),
    "dmx": ("parts_buses", "dmx", 60, ("programs.py", "mimic/drivers/dmx.py", "mimic/drivers/modbus.py")),
    "sound": ("parts_extra", "sound", 60, ("parts_programs.py",)),
    "phy": ("parts_extra", "phy", 20, ("parts_programs.py", "mimic/drivers/mdio.py")),
    "text": ("parts_extra", "text", 20, ("parts_programs.py", "mimic/drivers/hd44780.py")),
    "apa102": ("parts_extra", "apa102", 20, ("parts_programs.py", "pico_examples.py")),
    "keyboard": ("parts_extra", "keyboard", 60, ("parts_programs.py", "programs.py", "mimic/drivers/ps2.py")),
    "video": ("parts_video", "video", 120, (
        "parts_light.py", "parts_sensors.py", "parts_programs.py", "pico_examples.py", "mimic/drivers/dht11.py",
        "mimic/drivers/hx711.py")),
}
PICTURE = ("display", "strip", "video")             # leave the pads as they are, there is something to look at
CLOCK_MS = 100


def files(name):
    """Every file the Pico needs for a test."""
    module, _, _, more = TESTS[name]
    package = ("mimic/drivers/__init__.py",) if any(f.startswith("mimic/drivers/") for f in more) else ()
    return LIBRARY + (module + ".py",) + package + more


def run(name, host=None, log=print, clk_hz=48000000, **options):
    """One test. The options are the test's own: leds=16 for a longer
    stick, turn=60 for another knob, grams=500 for known weights."""
    if name not in TESTS:
        log("choose one of: %s" % " ".join(sorted(TESTS)))
        return False
    module, function, seconds, _ = TESTS[name]
    bus, ok = None, False
    try:
        witness.files(files(name), log)
        if host is None:
            import pico_fpga
            host = pico_fpga.connect(clk_hz=clk_hz)
        bus = host.bus
        host.bus = lib.Limited(bus, seconds * 1000)
        ids = [host.bus.read(R.ID) for _ in range(3)]
        if ids != [R.ID_VALUE] * 3:
            log("The chip does not answer (%s): check the SPI wires, both grounds and that the FPGA is loaded."
                % " ".join("%08x" % v for v in ids))
        else:
            host.clear()
            measured = lib.clock_hz(host, CLOCK_MS)
            log("the chip answers, its clock is %.1f MHz" % (measured / 1000000))
            if abs(measured - clk_hz) > clk_hz // 20:
                log("This test needs %.1f MHz: load the right FPGA image." % (clk_hz / 1000000))
            else:
                gc.collect()
                ok = bool(getattr(__import__(module), function)(host, log, clk_hz, **options))
    except Exception as error:                      # whatever goes wrong is a FAIL that says why
        log("%s stopped: %s %s" % (name, type(error).__name__, error))
        ok = False
    finally:
        if bus is not None:
            host.bus = bus                          # without the limit, to leave the chip quiet
            if name in PICTURE:
                host.set_enabled(15, False)
            else:
                host.clear()
    log("%s: %s" % (name, "PASS" if ok else "FAIL"))
    return ok
