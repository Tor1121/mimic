"""The code that will run on the board next to the chip (sw/board/)."""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

from mimic import regs as R
from mimic.asm import assemble
from mimic.sim import Sim

SW = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SW / "board"))

import programs      # noqa: E402
import selftest      # noqa: E402


def test_programs_module_is_current():
    """sw/board/programs.py is what the assembler makes of sw/examples today."""
    built = {}
    for line in (SW / "board" / "Makefile").read_text().splitlines():
        if line.startswith("EXAMPLES ="):
            for example in line.split("=")[1].split():      # one file may hold several programs
                built.update(assemble((SW / "examples" / f"{example}.pio").read_text()))
    names = [n for n in dir(programs) if not n.startswith("_") and n != "Program"]
    assert sorted(names) == sorted(built), "run make -C sw/board programs.py"
    for name in names:
        assert getattr(programs, name) == built[name], f"{name}: run make -C sw/board programs.py"


def recorded_selftest():
    sim = Sim(spi=True)
    log = []
    inner = sim.bus.xfer

    def xfer(tx):
        rx = inner(tx)
        log.append([bytes(tx).hex(), bytes(rx).hex()])
        return rx
    sim.bus.xfer = xfer
    lines = []
    ok = selftest.run(sim.host, lines.append)
    return ok, lines, log, sim


def test_selftest_passes_on_the_model():
    ok, lines, log, sim = recorded_selftest()
    assert ok, lines
    assert "all correct" in lines[-1]
    assert sim.model.sm_enable == 0                      # leaves the chip quiet


def test_selftest_notices_a_broken_chip():
    """The self-test is only worth running if it can fail."""
    for breakage in ("id", "loopback"):
        sim = Sim(spi=True)
        inner = sim.bus.xfer
        if breakage == "id":
            sim.bus.xfer = lambda tx: bytes(len(tx))                 # MISO stuck low
        else:
            def xfer(tx, inner=inner):                               # SYSCFG writes lost
                return inner(tx) if tx[0] != 0x80 | selftest.R.SYSCFG else bytes(len(tx))
            sim.bus.xfer = xfer
        lines = []
        try:
            result = selftest.run(sim.host, lines.append, timeout=300)
        except TimeoutError:
            result = False
            lines.append("no byte arrived")
        assert result is False, (breakage, lines)


@pytest.mark.skipif(shutil.which("micropython") is None, reason="micropython not installed")
def test_selftest_under_micropython(tmp_path):
    """The host library, the SPI bus and the self-test run under MicroPython
    and put byte for byte the same traffic on the wire as under CPython."""
    ok, lines, log, sim = recorded_selftest()
    path = tmp_path / "traffic.json"
    path.write_text(json.dumps(log))
    r = subprocess.run(["micropython", str(SW / "tests" / "upy_replay.py"), str(path), str(SW)],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"{len(log)} transactions identical" in r.stdout


def recorded_la_demo(spoil=None, timeout=10000):
    import la_demo
    sim = Sim(spi=True)
    log = []
    inner = sim.bus.xfer

    def xfer(tx):
        rx = inner(tx)
        log.append([bytes(tx).hex(), bytes(rx).hex()])
        return rx
    sim.bus.xfer = xfer
    if spoil:
        spoil(sim)
    lines = []
    ok = la_demo.run(sim.host, lines.append, timeout=timeout)
    return ok, lines, log, sim


def test_la_demo_reads_back_what_the_chip_sent():
    """sw/board/la_demo.py on the model behind its SPI port: a UART machine
    sends eight bytes, the chip records its own pad, and the script's own
    decoder reads the bytes from the recording."""
    import la_demo
    ok, lines, log, sim = recorded_la_demo()
    assert ok, lines
    assert lines[0].startswith("896 samples")
    assert [l[-2] for l in lines[2:10]] == list(la_demo.TEXT.decode())       # a line a byte, in order
    assert lines[2].startswith("________--____--__--")                       # 'H' = 0x48, least significant bit first
    assert sim.model.sm_enable == 0 and sim.model.syscfg & 1 == 0            # leaves the chip quiet


def test_la_demo_notices_a_recording_that_is_wrong():
    """It is only worth running if it can fail: with the loopback stuck off
    the pad never falls and nothing is recorded; with a UART machine at the
    wrong speed the recording does not read as the text."""
    import la_demo

    def no_loopback(sim):
        write = sim.model_bus.write
        sim.model_bus.write = lambda addr, data: write(addr, 0 if addr == R.SYSCFG else data)
    ok, lines, log, sim = recorded_la_demo(no_loopback, timeout=200)
    assert ok is False and "never started" in lines[-1], lines

    tick = la_demo.TICK
    try:
        la_demo.PER_BIT = 6                 # the decoder told a wrong bit length
        ok, lines, log, sim = recorded_la_demo()
    finally:
        la_demo.PER_BIT = tick
    assert ok is False and "the recording reads" in lines[-1], lines


def test_la_demo_writes_a_vcd(tmp_path):
    import la_demo
    sim = Sim(spi=True)
    out = tmp_path / "la.vcd"
    assert la_demo.run(sim.host, lambda *a: None, save=str(out))
    text = out.read_text()
    assert "$var wire 1 ! uart $end" in text and text.count("\n1!") >= 16


@pytest.mark.skipif(shutil.which("micropython") is None, reason="micropython not installed")
def test_la_demo_under_micropython(tmp_path):
    """The logic analyser's driver and the demo run under MicroPython and
    put the same traffic on the wire as under CPython."""
    ok, lines, log, sim = recorded_la_demo()
    path = tmp_path / "traffic.json"
    path.write_text(json.dumps(log))
    r = subprocess.run(["micropython", str(SW / "tests" / "upy_replay.py"), str(path), str(SW), "la_demo"],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"{len(log)} transactions identical" in r.stdout
    assert "what was sent" in r.stdout


def recorded_talk_demo(spoil=None, **how):
    import talk_demo
    sim = Sim(spi=True)
    log = []
    inner = sim.bus.xfer

    def xfer(tx):
        rx = inner(tx)
        log.append([bytes(tx).hex(), bytes(rx).hex()])
        return rx
    sim.bus.xfer = xfer
    if spoil:
        spoil(sim)
    lines = []
    ok = talk_demo.run(sim.host, lines.append, **how)
    return ok, lines, log, sim


QUICK = {"dali_bps": 19200}                 # DALI sixteen times its speed: the model is slow


def test_talk_demo_three_buses_on_one_chip():
    """sw/board/talk_demo.py on the model behind its SPI port: the chip
    plays both ends of SPI, DMX512 and DALI through its loopback."""
    ok, lines, log, sim = recorded_talk_demo(**QUICK)
    assert ok, lines
    assert [l.split(":")[0] for l in lines] == ["SPI", "DMX512", "DALI"] and all(l.endswith("correct") for l in lines)
    assert "answered [77, 200, 0]" in lines[2]
    assert sim.model.sm_enable == 0 and sim.model.syscfg & 1 == 0            # leaves the chip quiet


def test_talk_demo_notices_what_is_wrong():
    """It is only worth running if it can fail. A lamp with another address
    does not answer; with the loopback stuck off nothing arrives anywhere."""
    import talk_demo
    try:
        talk_demo.LAMP = 63
        def deaf(sim):                      # the lamp is given address 62 whatever the script says
            from mimic.drivers import dali as d
            init = d.DaliLamp.__init__
            deaf.undo = lambda: setattr(d.DaliLamp, "__init__", init)
            d.DaliLamp.__init__ = lambda self, *a, **k: init(self, *a, **dict(k, address=62))
        ok, lines, log, sim = recorded_talk_demo(deaf, **QUICK)
    finally:
        talk_demo.LAMP = 9
        deaf.undo()
    assert ok is False and lines[2].startswith("DALI: the lamp was set to [77, 200, 0] and answered [None, None, None]"), lines
    assert lines[0].endswith("correct") and lines[1].endswith("correct")     # the other two are not blamed

    def no_loopback(sim):
        write = sim.model_bus.write
        sim.model_bus.write = lambda addr, data: write(addr, 0 if addr == R.SYSCFG else data)
    ok, lines, log, sim = recorded_talk_demo(no_loopback, timeout=100, tries=100, **QUICK)
    assert ok is False and not any(l.endswith("correct") for l in lines), lines


@pytest.mark.skipif(shutil.which("micropython") is None, reason="micropython not installed")
def test_talk_demo_under_micropython(tmp_path):
    """The drivers of the three buses run under MicroPython and put the
    same traffic on the wire as under CPython."""
    ok, lines, log, sim = recorded_talk_demo(**QUICK)
    path = tmp_path / "traffic.json"
    path.write_text(json.dumps(log))
    r = subprocess.run(["micropython", str(SW / "tests" / "upy_replay.py"), str(path), str(SW), "talk_demo",
                        json.dumps(QUICK)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"{len(log)} transactions identical" in r.stdout
    assert r.stdout.count("correct") == 3


def test_the_usb_demo_sets_the_device_up_and_switches_the_pull_up_on():
    """sw/board/usb_demo.py up to its loop: the four machines run, and the
    pad named as `attach` drives 1 (it feeds the pull-up resistor that tells
    a computer a device is there) until it is switched off again."""
    import usb_demo
    sim = Sim()
    usb_demo._sleep_ms = lambda ms: None
    said = []
    usb_demo.run(sim.host, seconds=0, attach=6, log=said.append)
    sim.run(4)
    assert sim.model.pads_oe >> 6 & 1 and sim.model.pads_out >> 6 & 1
    assert sim.model.sm_enable == 0b1111 and said == ["waiting for the computer"]
    usb_demo.pull_up(sim.host, 6, False)
    sim.run(4)
    assert not sim.model.pads_oe >> 6 & 1


# ---- one script after another, as on a real board ---------------------------------

def settings(sim):
    """Everything a script can have set that the next one could trip over."""
    bus, m = sim.host.bus, sim.model
    shared = [bus.read(r) for r in (R.CTRL, R.SYSCFG, R.INTE, R.INPUT_SYNC_BYPASS, R.PAD_OUT_INV, R.PAD_OE_INV,
                                    R.PAD_IN_INV, R.CODER_CTRL, R.IRQ, R.FLEVEL)]
    shared.append(bus.read(R.CRC_CTRL) & R.CRC_CTRL_WMASK)
    each = [[bus.read(R.sm_reg(sm, r)) for r in (R.SM_CLKDIV, R.SM_EXECCTRL, R.SM_SHIFTCTRL, R.SM_PINCTRL, R.SM_EXTCTRL)]
            for sm in range(4)]
    return shared, each, m.pads_oe, m.pads_out


def test_clear_puts_back_what_a_script_has_set():
    """After la_demo.py (FIFOs joined and linked, a pad driven high, the
    loopback), after usb_demo.py (the line coder, the CRC unit, a pad made
    a supply, all four machines running) and after a few settings by hand,
    `host.clear()` leaves the chip as it is after reset."""
    import la_demo
    import usb_demo
    fresh = Sim(spi=True)
    fresh.host.clear()
    fresh.run(4)
    want = settings(fresh)
    assert want[2] == 0 and want[0][:5] == [0, 0, 0, 0, 0]

    sim = Sim(spi=True)
    assert la_demo.run(sim.host, log=lambda *a: None) is True
    usb_demo._sleep_ms = lambda ms: None
    usb_demo.run(sim.host, seconds=0, attach=6, log=lambda *a: None)
    for reg, value in ((R.INTE, 0x00FF), (R.INPUT_SYNC_BYPASS, 0xFFFF), (R.PAD_IN_INV, 0x0030), (R.IRQ_FORCE, 0xA5)):
        sim.host.bus.write(reg, value)
    sim.run(4)
    assert settings(sim) != want
    sim.host.clear()
    sim.run(4)
    assert settings(sim) == want


def test_the_scripts_run_one_after_another():
    """As somebody at a board runs them: one prompt, one `host`, script
    after script. la_demo.py leaves machine 2's TX FIFO fed from machine
    1's RX FIFO; talk_demo.py's SPI controller is machine 1, so whatever it
    received went down that link and the script waited for ever. Every
    simulated test had started from a reset chip; the project's owner found
    this on the real board on December 8."""
    import la_demo
    import talk_demo
    sim = Sim(spi=True)
    assert la_demo.run(sim.host, log=lambda *a: None) is True
    lines = []
    assert talk_demo.run(sim.host, log=lambda *a: lines.append(" ".join(map(str, a))), dali_bps=19200) is True, lines
    assert len(lines) == 3 and all(line.endswith("correct") for line in lines), lines
    assert selftest.run(sim.host, log=lambda *a: None) is True
    assert la_demo.run(sim.host, log=lambda *a: None) is True


@pytest.mark.skipif(shutil.which("micropython") is None, reason="micropython not installed")
def test_a_timeout_under_micropython_is_a_timeout():
    """MicroPython has no TimeoutError. The library and the scripts raise
    and catch one; on the board that was a NameError the first time
    something really timed out."""
    code = ("import sys; sys.path.insert(0, %r)\n"
            "from mimic.host import Host\n"
            "class Bus:\n"
            "    def read(self, addr): return 0xFFFFFFFF\n"
            "    def write(self, addr, data): pass\n"
            "try:\n"
            "    Host(Bus()).get_blocking(0, timeout=3)\n"
            "except TimeoutError as e:\n"
            "    print('caught:', e)\n" % str(SW))
    r = subprocess.run(["micropython", "-c", code], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "caught: RX FIFO stayed empty" in r.stdout, r.stdout + r.stderr


def test_wire_test_finds_nothing_wrong_on_the_model():
    """sw/board/wire_test.py on the model behind its SPI port: every count is
    zero, the divider it borrows is put back, and the table has one row for
    each speed."""
    import wire_test
    sims = []

    def connect(spi_hz):
        sims.append(Sim(spi=True))
        sims[-1].host.bus.write(R.sm_reg(0, R.SM_CLKDIV), 0x00030000)
        return sims[-1].host
    lines = []
    assert wire_test.run(connect, "the model", speeds=(100000, 3000000), n=60, log=lines.append) is True
    lines[:1] = lines[0].split("\n")                    # the table's two heading lines
    assert len(set(line.count("|") for line in lines)) == 1, lines
    lines = lines[1:]
    assert lines[1] == "| the model | 100 kHz | 0 of 10 | 0 of 10 | 0 of 10 | 0 of 60 |", lines[1]
    assert lines[2].startswith("| the model | 3 MHz | 0 of 10 |")
    for sim in sims:
        assert sim.host.bus.read(R.sm_reg(0, R.SM_CLKDIV)) == 0x00030000
        assert sim.model.sm_enable == 0


def test_wire_test_tells_busy_values_from_quiet_ones():
    """The fault of the first board session, planted: a write whose data has
    many changes of level arrives shifted by one bit, as after one clock edge
    too many. The script must report the quiet values and the identity as
    right, the busy ones as wrong, and show what it read."""
    import wire_test
    sim = Sim(spi=True)
    inner = sim.bus.xfer

    def edges(data):
        bits = "".join("{:08b}".format(b) for b in data)
        return sum(a != b for a, b in zip(bits, bits[1:]))

    def xfer(tx):
        tx = bytes(tx)
        if tx[0] & 0x80 and edges(tx[1:]) > 8:
            shifted = (int.from_bytes(tx[1:], "big") >> 1).to_bytes(len(tx) - 1, "big")
            return inner(tx[:1] + shifted)
        return inner(tx)
    sim.bus.xfer = xfer
    counts, examples = wire_test.count(sim.host, n=120)
    assert counts["identity"] == (0, 20)
    assert counts["few"] == (0, 20)
    assert counts["many"] == (20, 20)
    assert counts["random"][0] > 100 and counts["random"][1] == 120
    assert examples and examples[0][0] == "many" and examples[0][1] != examples[0][2]
    lines = []
    assert wire_test.run(lambda spi_hz: sim.host, "planted", speeds=(1000000,), n=12, log=lines.append) is False
    assert any("wrote 0x12345600, read 0x" in line for line in lines), lines


@pytest.mark.skipif(shutil.which("micropython") is None, reason="micropython not installed")
def test_wire_test_under_micropython(tmp_path):
    """The wiring test runs under MicroPython and puts the same bytes on the
    wires as under CPython (the same "random" values among them)."""
    import wire_test
    sim = Sim(spi=True)
    log = []
    inner = sim.bus.xfer

    def xfer(tx):
        rx = inner(tx)
        log.append([bytes(tx).hex(), bytes(rx).hex()])
        return rx
    sim.bus.xfer = xfer
    counts, examples = wire_test.count(sim.host, n=60)
    assert not examples
    (tmp_path / "traffic.json").write_text(json.dumps(log))
    (tmp_path / "wire_replay.py").write_text(
        "import wire_test\n"
        "def run(host, log, n=60):\n"
        "    counts, examples = wire_test.count(host, n)\n"
        "    log(wire_test.header())\n"
        "    log(wire_test.row('replay', 1000000, counts))\n"
        "    return not examples\n")
    # Resolve the interpreter before giving the replay its isolated environment.
    r = subprocess.run([shutil.which("micropython"), str(SW / "tests" / "upy_replay.py"),
                        str(tmp_path / "traffic.json"), str(SW), "wire_replay"],
                       capture_output=True, text=True, timeout=120,
                       env={"MICROPYPATH": str(tmp_path) + ":.frozen", "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "| replay | 1 MHz | 0 of 10 | 0 of 10 | 0 of 10 | 0 of 60 |" in r.stdout
    assert f"{len(log)} transactions identical" in r.stdout

