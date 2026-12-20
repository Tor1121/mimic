"""Show the failure just beyond each strobe timing limit."""
import pytest

from addresses import Recorder, Trace
from util import Bench


@pytest.mark.parametrize("low,high,last", [(2, 6, 3), (1, 6, 0), (2, 5, 0)])
def test_first_record_after_a_push(low, high, last):
    now = 128
    b = Bench(pads=lambda: now)
    log = Recorder(b.host)
    log.arm()
    for _ in range(16):
        now = 0
        b.run(2)
        now = 128
        b.run(high)
    now = 12
    b.run(low)
    now = 128
    assert log.stop() == Trace((0,) * 16 + (last,), False)
