"""Check tracking reception for every starting phase and payload, one sampled edge at a time."""
from collections import deque
from functools import lru_cache
from itertools import product
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from mimic import model
from mimic.model import MRX_IDLE, MRX_PRE, MRX_DATA, mrx_sample


# All times below are in units of 1/19,200 ns. The receiving clock is 48 MHz.
SAMPLE = 200000                    # one rising or falling edge
HALF = 960000                      # one half of a 10 Mbit/s bit
DRIFT = 97                         # round the extreme half-bit times outwards
JITTER = 139584                    # 7.27 ns in either direction

# Evaluate the actual Verilog function. Inputs are the upper three phase
# bits, eleven state bits and one sample. Only MRX_CLOCK = 2 is selected.
BENCH = """
module compare;
    mimic_mrx #(.SUPPORT_48(1)) dut();
    integer i;
    initial for (i = 0; i < 32768; i = i + 1)
        $display("%04x", dut.sample(i[11:1], i[0], 1'b0, 1'b1, i[14:12]));
endmodule
"""


def encode(state):
    prev, mode, phase, seen, alt, last = state
    return ((phase >> 3) << 11 | prev << 10 | mode << 8 | (phase & 7) << 5 |
            seen << 4 | alt << 1 | last)


def compare_rtl():
    src = Path(model.__file__).resolve().parents[2] / "src/mimic_mrx.v"
    with TemporaryDirectory() as work:
        (Path(work) / "compare.v").write_text(BENCH)
        subprocess.run(["iverilog", "-g2005", "-s", "compare", "-o", "sim", src, "compare.v"],
                       check=True, cwd=work)
        table = subprocess.check_output(["vvp", "sim"], text=True, cwd=work).splitlines()
    assert len(table) == 32768
    checked = 0
    bit = (0, 1)
    for state in product(bit, (MRX_IDLE, MRX_PRE, MRX_DATA), range(48), bit, range(8), bit):
        for level in bit:
            actual = int(table[2 * encode(state) + level], 16)
            future, event, _ = mrx_sample(state, level, 2)
            assert future[2] in range(48)
            assert event in (None, "start", "end", ("bit", level))
            assert (event == "end") == (state[1] == MRX_DATA and future[1] == MRX_IDLE)
            flags = (event == "start") << 12 | (event == ("bit", level)) << 11
            word = encode(future)
            wanted = (word >> 11) << 13 | flags | word & 2047
            assert actual == wanted, (state, level, future, event, actual, wanted)
            checked += 1
    return checked


@lru_cache(None)
def sample_edge(state, count):
    """The previous level lasts until the last sample. Only that sample changes."""
    events = []
    old = state[0]
    for i in range(1, count + 1):
        state, event, _ = mrx_sample(state, old ^ (i == count), 2)
        if event is not None:
            events.append((i, event))
    return state, tuple(events)


def include(states, state, interval):
    """Keep the enclosing interval. Filling any gaps can only add cases to check."""
    if state in states:
        lo, hi = states[state]
        interval = min(lo, interval[0]), max(hi, interval[1])
        if states[state] == interval:
            return False
    states[state] = interval
    return True


def transitions(states, halves):
    """Every possible next observed transition, including both choices on a sample boundary.

    The interval is the time of the ideal edge minus the time of its
    first changed sample. Advance the ideal time, then apply fresh jitter.
    The previous edge's displacement does not change the sender's clock.
    """
    for state, (a, b) in states.items():
        # Allow each half bit to have a different duration. These endpoints
        # include all frequencies between 9.999 and 10.001 Mbit/s.
        lo = a + halves * (HALF - DRIFT)
        hi = b + halves * (HALF + DRIFT)
        # Sample k sees the edge if the displaced time can be in
        # [(k-1)*SAMPLE, k*SAMPLE]. Round the lower limit up.
        first = -((JITTER - lo) // SAMPLE)
        last = (hi + JITTER) // SAMPLE + 1
        assert 1 <= first <= last
        for k in range(first, last + 1):
            low = max(lo - k * SAMPLE, -SAMPLE - JITTER)
            high = min(hi - k * SAMPLE, JITTER)
            assert low <= high
            new, events = sample_edge(state, k)
            yield new, (low, high), events, k


def boundary(states):
    """Between equal bits the extra transition must emit nothing."""
    result = {}
    for new, interval, events, _ in transitions(states, 1):
        assert not events
        include(result, new, interval)
    return result


def midpoint(states, bit, index):
    """Bits 0..62 alternate, bit 63 identifies the delimiter. Payload bits are free."""
    result = {}
    for state, interval in states.items():
        same = state[0] == bit
        before = {state: interval}
        if same:
            before = boundary(before)
        for new, bounds, events, k in transitions(before, 1 if same else 2):
            if index < 63:
                assert events == ()
            elif index == 63:
                assert events == ((k, "start"),)
            else:
                assert events == ((k, ("bit", bit)),)
            assert new[0] == bit and new[5] == bit
            assert new[1] == (MRX_PRE if index < 63 else MRX_DATA)
            assert new[3] == 1 and new[4] == min(index, 7)
            include(result, new, bounds)
    return result


def finish(states):
    """Three high bit times after the last data bit, then quiet."""
    for state, interval in states.items():
        high = {state: interval}
        if not state[0]:
            high = boundary(high)
        for future, _, events, _ in transitions(high, 7 if state[0] else 6):
            assert [event for _, event in events] == ["end"]
            for _ in range(20):
                future, event, _ = mrx_sample(future, 0, 2)
                assert event is None
            assert future[0] == 0 and future[1] == MRX_IDLE
            assert mrx_sample(future, 0, 2) == (future, None, None)
            assert mrx_sample(future, 1, 2) == mrx_sample((0, MRX_IDLE, 0, 0, 0, 0), 1, 2)


def prove():
    """Start with any phase. Close the set under either possible next bit."""
    assert (HALF - DRIFT) * 10001 <= HALF * 10000 <= (HALF + DRIFT) * 9999
    # Distinct data midpoints are at least eight and at most eleven
    # samples apart, even if the two edge displacements have opposite signs.
    assert 8 * SAMPLE < 2 * (HALF - DRIFT - JITTER)
    assert 2 * (HALF + DRIFT + JITTER) < 11 * SAMPLE
    first, event, _ = mrx_sample((0, MRX_IDLE, 0, 0, 0, 0), 1, 2)
    assert event is None and first[1] == MRX_PRE
    states = {first: (-SAMPLE - JITTER, JITTER)}
    for i in range(1, 64):
        states = midpoint(states, int(i % 2 == 0 or i == 63), i)

    pending = deque(states)
    while pending:
        state = pending.popleft()
        for bit in (0, 1):
            for new, bounds in midpoint({state: states[state]}, bit, 64).items():
                if include(states, new, bounds):
                    pending.append(new)
    # Check closure again independently of the work list.
    for bit in (0, 1):
        for state, (lo, hi) in midpoint(states, bit, 64).items():
            left, right = states[state]
            assert left <= lo <= hi <= right
    finish(states)
    return len(states)


def first_byte(hundredths):
    """One independent waveform at 9.999 Mbit/s. Use exact rational times."""
    from fractions import Fraction

    start = Fraction(508702, 1000)
    half = Fraction(500000, 9999)
    shift = Fraction(hundredths, 100)
    state = (0, MRX_IDLE, 0, 0, 0, 0)
    data = b"\x55" * 7 + b"\xd5\x02"
    old = 0
    received = []
    for n in range(2 * 72):
        bit = (data[n // 16] >> ((n // 2) % 8)) & 1
        level = bit if n % 2 else 1 - bit
        if level == state[0]:
            continue
        # Delay the edge at bit 69 and every edge after it.
        time = start + n * half + (-shift if n < 138 else shift)
        sample = -(-time * 19200 // SAMPLE)
        assert time * 19200 != sample * SAMPLE
        state, events = sample_edge(state, sample - old)
        old = sample
        received.extend(value for _, value in events)
    assert len(received) == 9 and received[0] == "start"
    assert all(item[0] == "bit" for item in received[1:])
    return sum(item[1] << i for i, item in enumerate(received[1:]))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    print(compare_rtl(), "state and input combinations matched the Verilog")
    print(prove(), "states at data midpoints cover every payload and ending")
    assert first_byte(727) == 0x02
    assert first_byte(728) == 0x22
    print("one 9.999 Mbit/s waveform fails at 7.28 ns")
