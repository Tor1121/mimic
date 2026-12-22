# SPDX-License-Identifier: Apache-2.0
"""Run in an isolated network namespace with a fresh private TAP."""
import json
from random import Random

import pytest

from checked_linux import FAULTS, network


@pytest.mark.parametrize("i,fault", list(enumerate((None, *FAULTS, None))))
def test_real_reply(i, fault):
    result = network(lambda: Random(i+92).randbytes(8), phase=(i*7) % 24, fault=fault)
    print(json.dumps(result, sort_keys=True))
    assert result["socket_hex"] == result["source_hex"]
    if fault:
        assert result["USB_report_hex"] is None
        assert result["USB_replies"] == ["nak"] * 4
    else:
        source = bytes.fromhex(result["source_hex"])
        assert bytes.fromhex(result["USB_report_hex"]) == bytes(x ^ 165 for x in source[::-1])
        assert result["USB_replies"] == ["nak", "nak", "data", "nak"]


def test_fair_receiver():
    result = network(lambda: bytes.fromhex("7fc3ff018000a601"), phase=5, fair=True)
    print(json.dumps(result, sort_keys=True))
    assert result["USB_report_hex"] == "a403a525a45a66da"
