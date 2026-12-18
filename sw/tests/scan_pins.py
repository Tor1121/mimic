"""Drive standard scans, then recover them from TCK, TMS, TDI and TDO."""
from device_pins import RATE, edges
from mimic.drivers.scan_registers import ScanTarget
from mimic.sim import Sim


def capture(name):
    wave = [0]*128

    def pulse(tms, tdi=0):
        pair = tms*2 + tdi
        wave.extend([pair]*40 + [pair+4]*40)

    def scan(path, bits, value):
        for t in path:
            pulse(int(t))
        for k in range(bits):
            pulse(k == bits-1, (value >> k) & 1)
        pulse(1)
        pulse(0)

    for t in "1111110":
        pulse(int(t))
    if name == "STM32 JTAG-DP":
        scan("1100", 9, 31 << 4 | 14)
        scan("100", 33, 0)
    else:
        scan("1100", 5, 10)
        scan("100", 32, 0x8000)
        scan("100", 32, 0)
        # The pinned JTAG decoder emits UPDATE before DR TDO. EJTAG
        # therefore annotates the preceding scan at each update.
        scan("100", 32, 0)
    wave.extend([0]*128)
    stream = iter(())
    b = Sim(pads=lambda: next(stream, 0))
    target = ScanTarget(b.host, name)
    start = len(b.oe)
    stream = iter(wave)
    while len(b.oe)-start < len(wave):
        target.poll()
    span = slice(start, start+len(wave))
    pins = [b.line(i)[span] for i in (0, 1, 2, 3)]
    ticks = [i for i in edges(pins[2]) if pins[2][i]]
    assert set(b.oe[span]) == {0, 8}
    width = 33 if name == "STM32 JTAG-DP" else 32
    end = len(ticks) - (2 if width == 33 else 39)
    shift = ticks[end-width:end]
    assert all(b.oe[start+t] == 8 for t in shift)
    assert not b.oe[start+ticks[end]]
    t = shift[12 if name == "STM32 JTAG-DP" else 15]
    bad = pins[-1].copy()
    bad[t-28:t+32] = [1-bad[t]]*60
    return pins, pins[:-1]+[bad], RATE, "jtag:tdi=0:tms=1:tck=2:tdo=3"


def check(name, pins):
    tdi, tms, clk, tdo = pins
    ticks = [t for t in edges(clk) if clk[t]]
    assert all(a+80 == b for a,b in zip(ticks,ticks[1:]))
    assert all(line[t-1] == line[t] == line[t+1] for line in (tdi,tms,tdo) for t in ticks)
    controls = "".join(str(tms[t]) for t in ticks)
    assert controls.startswith("1111110")  # Test-Logic-Reset then Run-Test/Idle
    at = 7

    def scan(ir, width):
        nonlocal at
        path = ("1100" if ir else "100") + "0"*(width-1) + "110"
        assert controls[at:at+len(path)] == path
        at += len(path)
        shift = ticks[at-2-width:at-2]
        return tuple(sum(line[t] << i for i,t in enumerate(shift)) for line in (tdi, tdo))

    if name == "STM32 JTAG-DP":
        instruction, capture_ir = scan(True, 9)
        assert instruction >> 4 == 31 and instruction & 15 == 14
        assert capture_ir & 0x33 == 0x11
        dummy, reply = scan(False, 33)
        assert reply >> 32 == 0 and reply == 0x3ba00477
    else:
        assert scan(True, 5)[0] == 10
        write, previous = scan(False, 32)
        clear, reply = scan(False, 32)
        assert previous == clear == 0 and write == reply == 1 << 15
        assert scan(False, 32) == (0, 0)  # read after clearing PROBEN
    assert at == len(ticks)
