"""A divider of 0 means 65,536 clocks and takes no fraction, as on the RP2040."""
import pytest

from mimic.host import SMConfig


def test_zero_takes_no_fraction():
    assert SMConfig().set_clkdiv_int_frac(0).clkdiv == 0
    assert SMConfig().set_clkdiv(65536).clkdiv == 0
    assert SMConfig().set_clkdiv_int_frac(1, 255).clkdiv == 0x1FF00
    with pytest.raises(ValueError, match="takes no fraction"):
        SMConfig().set_clkdiv_int_frac(0, 1)
