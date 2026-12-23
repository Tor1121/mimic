# SPDX-License-Identifier: Apache-2.0
"""Move a complete tracking job through all starting positions."""
import pytest

from check_tracking import command


@pytest.mark.parametrize("offset", range(25, 507))
def test_start(offset):
    command(offset)
