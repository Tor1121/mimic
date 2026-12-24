# SPDX-License-Identifier: Apache-2.0
"""Requires unshare --user --map-root-user --net and /dev/net/tun."""
import json
from random import Random

import pytest

from linux_reply import network


@pytest.mark.parametrize("phase,damage", [(0, False), (23, True), (11, False)])
def test_kernel(phase, damage):
    result = network(lambda: Random(48+phase).randbytes(8), phase=phase, damage_return=damage)
    print(json.dumps(result, sort_keys=True))
    assert result["socket_hex"] == result["source_hex"]
    assert result["rejected"] == damage
    assert result["acknowledged"] != damage
    if damage:
        assert result["USB_report_hex"] is None
    else:
        answer = int(result["socket_hex"], 16).to_bytes(8, "little")
        assert bytes.fromhex(result["USB_report_hex"]) == bytes(a ^ 165 for a in answer)
