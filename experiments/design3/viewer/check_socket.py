# SPDX-License-Identifier: Apache-2.0
"""Keep the actual socket exchange distinguishable from the fixed-ID examples."""
from copy import deepcopy
import pytest

from decode_turn import datagram, socket_capture, trace


@pytest.fixture(scope="module")
def recorded():
    return socket_capture()


def test_kernel(recorded):
    assert recorded["kernel"]["ip_id"] == 0x5f4a
    assert recorded["request"] == "7fc3ff018000a601"
    assert recorded["reply"] == "a403a525a45a66da"
    assert recorded["overlap"] == [[578, 656]]
    assert recorded["usb"][-1]["stop"] == 8632
    assert recorded["replay_clocks"] == 12523


def test_fixed_id_still_checked(recorded):
    frame = bytes.fromhex(recorded["rx"]["bytes"])
    with pytest.raises(ValueError, match="IPv4 header"):
        datagram(frame, True)


@pytest.mark.parametrize("key", ["ip_id", "socket", "answer", "response", "counters"])
def test_falsified_socket_observation(recorded, key):
    changed = deepcopy(recorded)
    changed["kernel"][key] = 1
    with pytest.raises(ValueError):
        trace(changed)
