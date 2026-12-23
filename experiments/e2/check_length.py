# SPDX-License-Identifier: Apache-2.0
"""A valid FCS alone must not authorize a command for a different frame size."""
import pytest
from check_forward import DUAL, release


@pytest.mark.parametrize("size", [64, 65, 67, 68, 69, 80, 1518])
@pytest.mark.parametrize("offset", [25, 333])
def test_bound(size, offset):
    sent = release(offset, "clean", size, exact=True)
    assert sent == (size == 68 and DUAL)


@pytest.mark.parametrize("fault", ["usb", "eth", "both"])
def test_bad(fault):
    assert not release(333, fault, exact=True)


@pytest.mark.parametrize("size", [67, 69])
def test_control(size):
    # The original job checked the FCS and accepted both valid neighbours.
    assert release(333, "clean", size) == DUAL
