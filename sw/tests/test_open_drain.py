"""Run with PIO_EXAMPLES set as for test_i2c. Use -s for all event ranges."""
from functools import lru_cache
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "verif"))
from pads.cases import CASES, run
from pads.check import I2C_TARGET_SETUP, I2C_TIMING_SETUP, check, ranges
from pads.timing import DELAYS, LIMITS, Wire, measure


class PadViolation(AssertionError):
    """Only known electrical findings qualify for xfail."""


def setup_reason(expected):
    return f"I2C controller setup drives SDA and SCL high on clocks {ranges(expected)}"


GPIB = "GPIB control outputs 8–15 need external open-collector drivers"
CAN = "TXD drives recessive bits high into the CAN transceiver"
# Trace index, expected high clocks and rationale. Unexpected counts,
# co-transitions, import failures and protocol assertions still fail.
KNOWN = {
    ("target", 1): (len(I2C_TARGET_SETUP), setup_reason(I2C_TARGET_SETUP)),
    ("gpib-link", 0): (266, GPIB),
    ("gpib-poll", 0): (866, GPIB),
    ("gpib-device", 0): (1763, GPIB),
    ("sda2506", 1): (121860, "controller shifts ones onto D while enabled"),
    ("lin", 0): (5236, "LIN master drives idle and data ones"),
    ("lin-node", 0): (14131, "LIN node UART drives idle and data ones"),
    ("dali", 0): (48026, "controller and lamp drive high between lows"),
    ("dali", 1): (733, "disconnected DALI controller drives high"),
    ("can", 0): (1000, CAN),
    ("can-extended", 0): (888, CAN),
    ("can-errors", 0): (720, CAN),
    ("vpw", 0): (19920, "VPW uses a dedicated active-high transceiver input"),
    ("pd", 0): (12592, "BMC transmitter sources high on CC"),
    ("mdio", 0): (1720, "station drives MDIO ones before turnaround"),
    ("wiegand", 0): (112232, "reader drives inactive D0 and D1 high"),
    ("pjdl", 0): (30980, "both PJDL endpoints source pulses on a pulled-down net"),
    ("cjtag", 0): (885, "probe and target drive ones on TMSC"),
    ("maple", 0): (7020, "Maple drives high and changes both signals at enable"),
    ("pdi", 0): (5752, "programmer drives ones on PDI_DATA"),
    ("pdi-device", 0): (960, "device drives ones on PDI_DATA"),
}


def parameter(name, i):
    key = name, i
    marks = []
    if key in KNOWN:
        marks.append(pytest.mark.xfail(reason=KNOWN[key][1], strict=True, raises=PadViolation))
    return pytest.param(name, i, id=f"{name}.{i}", marks=marks)


def report(name, result):
    print(f"\n{name} {result.clocks} {len(result.high)} {len(result.together)}")
    for kind, pin, clocks in result.details():
        print(f"{name} {kind} p{pin} {clocks}")


@lru_cache(maxsize=1)
def captures(name):
    return run(name)


@pytest.mark.parametrize("name,i", [parameter(name, i) for name, case in CASES.items()
                                    for i in range(len(case[-1]))])
def test_program(name, i):
    result = captures(name)[i]
    report(f"{name}.{i}", result)
    assert result.together == ({268: 3} if name == "maple" else {})
    if (name, i) == ("target", 1):
        assert result.high == I2C_TARGET_SETUP
    if name.startswith("gpib"):
        assert all(mask & 255 == 0 for mask in result.high.values())
    if result.high:
        assert len(result.high) == KNOWN.get((name, i), (0,))[0]
        raise PadViolation(f"{name} drives high on {len(result.high)} clocks")


@lru_cache(maxsize=8)
def experiment(mode, delay):
    bench, minima, outcome = measure(mode, delay)
    return check(bench.out, bench.oe, (2, 3)), minima, outcome


@pytest.mark.parametrize("mode", LIMITS)
@pytest.mark.parametrize("delay", DELAYS)
@pytest.mark.xfail(reason=setup_reason(I2C_TIMING_SETUP), strict=True, raises=PadViolation)
def test_controller_pads(mode, delay):
    result, _, _ = experiment(mode, delay)
    report(f"{mode}-{delay}", result)
    assert not result.together
    assert result.high == I2C_TIMING_SETUP
    raise PadViolation(setup_reason(I2C_TIMING_SETUP))


@pytest.mark.parametrize("mode", LIMITS)
@pytest.mark.parametrize("delay", DELAYS)
def test_bus_times(mode, delay):
    _, times, outcome = experiment(mode, delay)
    print(mode, delay, times, outcome)
    short = [key for key, t, limit in zip(("low", "high", "setup"), times, LIMITS[mode])
             if t < limit]
    if mode == "fast" and delay == 1000:
        # Outside specification: UM10204 Rev. 7.0, Table 11 limits Fast-mode
        # SDA and SCL rise time to 300 ns. Here the repeated START is missed.
        assert outcome == (0, None, [0xbe]) and short == ["high"]
        pytest.xfail("Out of spec at 1000 ns: missed repeated START and SCL high below 600 ns")
    assert outcome == (0, [0xad, 0xbe], [0])
    if mode == "fast" and delay in (0, 100):
        assert short == ["low"]
        pytest.xfail("fast-mode SCL low below 1300 ns")
    assert not short


def test_vectors():
    # Opposite transitions, including release with data going high.
    r = check([1, 0, 1, 2, 2], [0, 1, 0, 0, 2], [0, 1])
    assert r.together == {2: 1, 3: 1}
    assert r.high == {5: 2}
    # Pin 0 data and pin 1 OE do not make a same-pad hazard.
    r = check([1, 0x100], [2, 2], [0, 1, 8])
    assert not r.together and r.high == {2: 0x100}


def test_rise_cancelled_by_another_sink():
    wire = Wire(100)
    assert [wire.sample(low) for low in (0, 1, 0, 0, 1, 0, 0, 0, 0, 0)] == [
        1, 0, 0, 0, 0, 0, 0, 0, 0, 1]


def test_pad_overrides_in_trace():
    from mimic import regs
    from mimic.sim import Sim

    sim = Sim()
    sim.bus.write(regs.PAD_OUT_INV, 1)
    sim.bus.write(regs.PAD_OE_INV, 1)
    sim.run(3)
    sim.bus.write(regs.PAD_OUT_INV, 0)
    assert not sim.model.pad_oe and not sim.model.pad_out
    r = check(sim.out, sim.oe, [0])
    assert r.high and not r.together
    assert all(sim.out[k - 1] & sim.oe[k - 1] & 1 for k in r.high)
    assert not sim.out[-1] and sim.oe[-1] == 1
