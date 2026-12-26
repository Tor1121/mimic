"""The tracking decoder must be requested explicitly on either host bus."""
import pytest

from mimic import regs as R
from util import Bench


@pytest.mark.parametrize("spi", [False, True])
def test_only_the_exact_word_two_requests_tracking(spi):
    b = Bench(spi=spi)
    # The first 48 MHz receiver used bit zero. Keep that convention
    # for every word except the one specifically requesting tracking.
    for word in [2, 0xFFFFFFFE, 0xFFFFFFFF, 0, 3, 1, 2] + [
            2 | (1 << bit) for bit in range(2, 32)]:
        b.bus.write(R.MRX_CLOCK, word)
        assert b.bus.read(R.MRX_CLOCK) == (2 if word == 2 else word & 1)
