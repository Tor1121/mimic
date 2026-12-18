"""Judge device outputs, including failures of the available decoders."""
import pytest

import reserve_i2c_pins
import reserve_serial_pins
import reserve_spi_pins
import sigrok
from test_device_protocols import pinned

BUS = {name: module for module in (reserve_i2c_pins, reserve_spi_pins, reserve_serial_pins)
       for name in module.CASES}

# Require a device field that changes when we damage only the chip's reply.
READINGS = {
    "MXC6225XU": ("mxc6225xu", "YOUT: 54", "YOUT: 55"),
    "XFP": ("xfp", "Signal Conditioner Control: 02", "Signal Conditioner Control: 03"),
    "PAN1321": ("pan1321", "Device acknowledged last command", "Device sent an unknown reply: OJ"),
    "Amulet ASCII": ("amulet_ascii", "Value: Z43", "Value: Z42"),
    "CFP": ("cfp", "Module identifier: CFP", "Module identifier: CXP (TBD)"),
}
CONTEXT = {
    "MXC6225XU": "XOUT: 37",
    "XFP": "Module identifier: XFP",
    "PAN1321": "Auto-accept new connections",
    "Amulet ASCII": "Command: Get string variable reply (GSVR)",
    "CFP": "CFP NVR 1: Basic ID register",
}
# These reproduce limitations. None counts as an independent reading.
DIAGNOSTICS = {"MLX90614": "mlx90614", "AD7908": "ad79x0", "LTC2422 diagnostic": "ltc242x"}


@pytest.mark.parametrize("name", BUS)
def test_reserve_pins(name):
    good, damaged, _, _ = BUS[name].capture(name)
    BUS[name].check(name, good)
    with pytest.raises(AssertionError):
        BUS[name].check(name, damaged)


@pytest.mark.parametrize("name", [*READINGS, *DIAGNOSTICS])
def test_reserve_sigrok(name, pinned, monkeypatch):
    monkeypatch.setenv("SIGROKDECODE_DIR", pinned)
    good, damaged, rate, stack = BUS[name].capture(name)
    BUS[name].check(name, good)
    decoder = DIAGNOSTICS[name] if name in DIAGNOSTICS else READINGS[name][0]

    def decode(pins):
        return sigrok.decode(sigrok.pack(*pins), rate, stack + "," + decoder,
                             annotations=decoder, channels=len(pins))

    before, after = decode(good), decode(damaged)
    if name == "MLX90614":
        # Waits for DATA WRITE. A real SMBus read supplies DATA READ.
        assert before == after == []
    elif name == "AD7908":
        # AD7910/20 format misreads channel 3 as part of the sample, far
        # above the decoder's 1.5 V reference even with a doubled range.
        assert before[-1] == "5.643956V" and after[-1] == "5.638095V"
    elif name == "LTC2422 diagnostic":
        # Related part only. This is not evidence for LTC2420.
        assert before == ["0.883542V"] and after == ["0.883543V"]
    else:
        _, field, changed = READINGS[name]
        assert before.count(field) == after.count(changed) == 1
        assert changed not in before and field not in after
        assert before.index(CONTEXT[name]) < before.index(field) == after.index(changed)
        assert not any(line.startswith("Warning") for line in before)
