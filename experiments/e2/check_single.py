# SPDX-License-Identifier: Apache-2.0
"""Use the one-unit program on E2 too, without ever writing the route mask."""
import pytest
from check_live import DUAL, run


@pytest.mark.parametrize("start", range(25, 507))
def test_single(start):
    assert DUAL
    run(start, dual=False)
