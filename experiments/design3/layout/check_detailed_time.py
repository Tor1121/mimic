# SPDX-License-Identifier: Apache-2.0
"""Read costs only for completed detailed-routing iterations."""
import gzip
from pathlib import Path

import pytest

from review_saved import details

BASE = Path(__file__).resolve().parent/"routing"


def test_partial_pass():
    log = gzip.decompress((BASE/"e1-49-ndr-none-probe2.log.gz").read_bytes()).decode()
    row, = details(log)
    assert row["last"]==36658 and row["completed"]==3 and row["open_iteration"]==3
    assert row["mode_seconds"]=={"optimization":8033}
    assert sum(row["elapsed_seconds"])==row["elapsed"]==8033
    assert row["tail"][-2]["layers"]["Metal3"]==8203
    assert "elapsed" not in row["tail"][-1]
    with pytest.raises(ValueError):
        details(log.replace("Number of violations = 68369.","Number of violations = 68368.",1))


def test_separate_antenna_calls():
    start = "[INFO DRT-0195] Start 0th optimization iteration.\n"
    body = ("[INFO DRT-0199] Number of violations = 0.\n"
            "[INFO DRT-0267] cpu time = 00:01:00, elapsed time = 00:00:12,\n")
    first,second = details(start+body+start)
    assert first["elapsed"]==12 and first["last"]==0
    assert second["elapsed"]==0 and second["last"] is None
    assert second["open_iteration"]==0
