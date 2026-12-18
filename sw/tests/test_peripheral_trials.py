"""The same observed transaction must pass both pin and upper-layer judges."""
import pytest

import memory_slots
import peripheral_spi
import report_pins
import scan_pins
import sigrok
from test_device_protocols import pinned

# Each last pair is a field driven by the chip, before and after damage.
CASES = {
    "DS28EA00": (memory_slots, "ds28ea00", "Scratchpad data: 0xef", "Scratchpad data: 0x6f"),
    "DS2408": (memory_slots, "ds2408", "Data: 0x21", "Data: 0xa1"),
    "DS2433": (memory_slots, "ds243x", "Data: 0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80",
               "Data: 0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x00"),
    "ADE7758": (peripheral_spi, "ade77xx", "SAGLVL: 0x65", "SAGLVL: 0x64"),
    "ADNS-5020": (peripheral_spi, "adns5020", "Mouse_Control: 1", "Mouse_Control: 0"),
    "X2444": (peripheral_spi, "x2444m", "READ: 0x5 => 0x6593", "READ: 0x5 => 0x6592"),
    "RFM12": (peripheral_spi, "rfm12", "Data: 9E", "Data: 9F"),
    "NES pad": (report_pins, "nes_gamepad", "A + Start + East", "A + Start"),
    "Nunchuk": (report_pins, "nunchuk",
                "Analog stick: 85/179, accelerometer: 541/401/458, Z: pressed, C: not pressed",
                "Analog stick: 85/179, accelerometer: 541/401/456, Z: pressed, C: not pressed"),
    "ATSHA204A": (report_pins, "atsha204a", "CRC: 63 A8", "CRC: 63 28"),
    "STM32 JTAG-DP": (scan_pins, "jtag_stm32", "IDCODE: 0x3ba00477 (ARM Ltd.: JTAG-DP/JTAG-DP)",
                      "IDCODE: 0x3ba01477 (ARM Ltd.: JTAG-DP/UNKNOWN)"),
    "EJTAG": (scan_pins, "jtag_ejtag", "Probe will service processor accesses",
              "Probe will not serve processor accesses"),
    "ADF4351": (peripheral_spi, "adf435x", "FRAC: 21", "FRAC: 20"),
    "AD5626": (peripheral_spi, "ad5626", "2.933V", "2.932V"),
    "LTC2607": (report_pins, "ltc26x7", "0.900000V", "0.897070V"),
}


@pytest.mark.parametrize("name", CASES)
def test_peripheral_pins(name):
    bus = CASES[name][0]
    pins, damaged, _, _ = bus.capture(name)
    bus.check(name, pins)
    with pytest.raises(AssertionError):
        bus.check(name, damaged)


@pytest.mark.parametrize("name", CASES)
def test_peripheral_sigrok(name, pinned, monkeypatch):
    monkeypatch.setenv("SIGROKDECODE_DIR", pinned)
    bus, decoder, good, bad = CASES[name]
    pins, damaged, rate, stack = bus.capture(name)
    bus.check(name, pins)

    def read(signals):
        return sigrok.decode(sigrok.pack(*signals), rate, stack + "," + decoder,
                             annotations=decoder, channels=len(signals))

    clean, changed = read(pins), read(damaged)
    # A write can already contain the expected data. Require the
    # annotation for the reply itself to change at the same position.
    assert len(clean) == len(changed)
    assert [(a, b) for a, b in zip(clean, changed) if a == good and b != a] == [(good, bad)]
    assert not any(s.startswith(("Warning", "Error")) for s in clean)
    if name == "Nunchuk":
        # The decoder treats every write as initialization, even a poll.
        assert clean[:2] == ["Nunchuk write: 0x00", "Init sequence was 1 bytes long (2 expected)"]
    elif name == "ATSHA204A":
        assert "Data: 00 02 00 08" in clean
    elif name == "DS28EA00":
        assert "Scratchpad data: 0x34" in clean and "Scratchpad data: 0xf6" in clean
