# SPDX-License-Identifier: Apache-2.0
"""Vary both payloads, then isolate each checksum at every offset."""
import pytest
from check_live import DUAL, run


@pytest.mark.parametrize("start", range(25, 507))
@pytest.mark.parametrize("fault", ["clean", "eth", "usb"])
def test_variable(fault, start):
    assert DUAL
    run(start, "" if fault == "clean" else fault, varying=True)
