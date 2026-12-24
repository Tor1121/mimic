# SPDX-License-Identifier: Apache-2.0
"""Play the original 92 D3Y operations with the same profile used for rows.tsv."""
import followup
from replay_pico import port, save


def test_d3y():
    # Reuse the checked source identity, register adapter, compatibility
    # settings and recorder of the earlier 944 rows. No board values or
    # predictions are used as input. Each launch runs until the next read.
    bus, rows = port(), []
    for operation in (followup.irq_side, followup.movements, followup.widths):
        operation(bus, lambda label, value: rows.append((label, value)))
    assert len(rows) == 92
    save("D3Y", rows)
