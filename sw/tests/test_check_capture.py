"""Model pins -> a PulseView session -> the board checker -> sigrok-cli."""
import hashlib
import pathlib
import subprocess
import sys
import zipfile

import pytest

import sigrok
from mimic.drivers.dmx import DmxTx
from mimic.sim import Sim
from util import example, start

CHECK = pathlib.Path(__file__).resolve().parents[2] / "verif/board/check_capture.py"
needs_sigrok = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")


def session(tmp_path, samples, rate="24 MHz", labels=None):
    """Write version 2 logic chunks in reverse order, with a byte per sample."""
    path = tmp_path / "board capture.sr"
    labels = labels or {}
    probes = "".join(f"probe{i + 1}={labels.get(i, 'D' + str(i))}\n" for i in range(8))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("version", "2")
        archive.writestr("metadata", "[global]\nsigrok version=0.5.2\n\n[device 1]\n"
                         f"capturefile=logic-1\ntotal probes=8\nsamplerate={rate}\ntotal analog=0\n"
                         + probes + "unitsize=1\n")
        step = max(1, len(samples) // 12)
        for i in reversed(range(0, len(samples), step)):
            archive.writestr(f"logic-1-{i // step + 1}", bytes(samples[i:i + step]))
    return path


def check(path, protocol, channels, *args, status=0):
    cmd = [sys.executable, str(CHECK), str(path), "--protocol", protocol, "--channels", channels, *args]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    out = result.stdout + result.stderr
    assert result.returncode == status, out
    assert "Traceback" not in out
    if status == 0:
        assert "MATCH" in out.splitlines()
    return out


@needs_sigrok
def test_uart_and_one_wrong_bit(tmp_path):
    sim = Sim()
    sim.pads_in = 1 << 4
    start(sim, example("uart_tx"), out_pins=(4, 1), sideset_pins=(4,), out_shift=(True, False, 32),
          clkdiv_int_frac=(8,))
    sim.host.sm_set_pindirs(0, 1 << 4, 1 << 4)
    sim.run(100)
    for byte in b"\xa5\x00\xff":
        sim.host.put(0, byte)
    sim.run(2200)
    args = ("UART", "rx=chip TX", "--rate", "375000")
    # A short low pulse during pin setup causes a framing error before the bytes.
    path = session(tmp_path, [v << 7 for v in sim.line(4)], labels={7: "chip TX"})
    assert "Frame error" in check(path, *args, "--expect", "A500ff", status=2)
    wave = sim.line(4)[100:]  # arm after setup, while idle high
    samples = [v << 7 for v in wave]
    path = session(tmp_path, samples, labels={7: "chip TX"})
    out = check(path, *args, "--expect", "A500ff")
    assert hashlib.sha256(path.read_bytes()).hexdigest() in out
    assert "24000000 Hz" in out and "chip TX (bit 7)" in out
    assert "10 Mbit/s Ethernet" in out and "12 Mbit/s USB" in out
    assert "Decoded: A5 00 FF" in check(path, *args, status=1)

    # Invert the first data bit for all 64 samples. Leave the expectation alone.
    first = wave.index(0) + 64
    for i in range(first, first + 64):
        samples[i] ^= 1 << 7
    path = session(tmp_path, samples, labels={7: "chip TX"})
    out = check(path, *args, "--expect", "A5 00 FF", status=1)
    assert "Decoded: A4 00 FF" in out and "MISMATCH" in out


@needs_sigrok
def test_i2c_both_directions(tmp_path):
    from test_i2c_target import ADDR, Wires
    b = Wires()
    b.target.queue(b"\x5a")
    b.master.write_blocking(ADDR, b"\x10\x20")
    b.master.read_blocking(ADDR, 1)
    b.run(200)
    path = session(tmp_path, sigrok.pack(b.sda, b.scl))
    out = check(path, "I2C", "scl=D1,sda=D0", "--rate", "375000", "--expect", "10 20 5A")
    assert "Address write: 3A" in out and "Data read: 5A" in out and "NACK" in out


@needs_sigrok
def test_spi_both_directions(tmp_path):
    from test_spi_target import CS, MISO, MOSI, SCK, bench
    b, controller, target = bench()
    target.queue(b"\x81\x00\xff\x5a")
    controller.transfer(b"\x12\x34\xab\xcd")
    path = session(tmp_path, sigrok.pack(b.line(CS), b.line(SCK), b.line(MOSI), b.line(MISO)))
    check(path, "spi", "1,2,0", "--rate", "2000000", "--expect", "1234abcd")
    check(path, "spi", "clk=D1,miso=D3,cs=D0", "--rate", "2000000", "--expect", "8100ff5a")


@needs_sigrok
def test_can(tmp_path):
    from test_can import BIT, RXD, send_all, transmitter
    bus, tx = transmitter()
    tx.send(0x123, b"\x0f\x00\xff")
    send_all(bus, tx, BIT * 170)
    wave = bus.sim.line(RXD)
    path = session(tmp_path, wave, rate="24000 kHz")
    out = check(path, "CAN", "D0", "--expect", "0F00FF")
    assert "Identifier: 291" in out and "ACK slot: ACK" in out
    # All three bytes are visible, but the capture stops just after the ACK.
    path = session(tmp_path, wave[:len(wave) - wave[::-1].index(0) + BIT])
    out = check(path, "CAN", "D0", "--expect", "0F00FF", status=2)
    assert "Data byte 2" in out and "incomplete CAN frame" in out


@needs_sigrok
def test_onewire(tmp_path):
    from test_onewire_device import ROM, Wire
    wire = Wire()
    assert wire.reset()
    wire.send(0x33)
    wire.read(8)
    assert wire.reset()
    wire.send(0xCC)
    wire.send(0xBE)
    path = session(tmp_path, wire.level, rate="1000000 Hz")
    out = check(path, "1-Wire", "0", "--expect", "33" + ROM.hex() + "ccbe")
    assert "Reset/presence: true" in out and "Skip ROM" in out


@needs_sigrok
def test_dmx512(tmp_path):
    sim = Sim()
    sim.pads_in = 1 << 4
    desk = DmxTx(sim.host, 3, example("dmx_tx"), 4, clk_hz=24e6)
    sim.run(3000)  # longer than a break, but idle high
    desk.send([10, 128, 255, 0])
    sim.run(15000)
    desk.send([0, 255, 170], start_code=0x17)
    sim.run(15000)
    path = session(tmp_path, sim.line(4))
    out = check(path, "DMX512", "D0", "--expect", "00 0A 80 FF 00 17 00 FF AA")
    assert "Break, start code 00, 4 slots" in out and "Break, start code 17, 3 slots" in out


@pytest.mark.parametrize("protocol", ["UART", "I2C", "SPI", "CAN", "onewire", "dmx512"])
def test_undersampled(tmp_path, protocol):
    path = session(tmp_path, [0] * 100, rate="100 kHz")
    assert "sample rate too low" in check(path, protocol, "D0", status=2)


@pytest.mark.parametrize("protocol", ["Ethernet", "USB"])
def test_too_fast_for_the_analyser(tmp_path, protocol):
    path = session(tmp_path, [0] * 100)
    out = check(path, protocol, "D0,D1", status=2)
    assert "Too few samples" in out and protocol in out


def test_bad_input(tmp_path):
    path = session(tmp_path, [0] * 100)
    assert "unknown" in check(path, "uart", "absent", status=2)
    assert "reused" in check(path, "i2c", "D0,D0", status=2)
    assert "--expect" in check(path, "uart", "D0", "--expect", "", status=2)
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr("logic-1-99", b"\x00")
    assert "missing or duplicate" in check(path, "uart", "D0", status=2)
    path.write_bytes(b"not a session")
    assert "zip" in check(path, "uart", "D0", status=2)
