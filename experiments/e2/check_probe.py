# SPDX-License-Identifier: Apache-2.0
"""Named jobs captured one at a time by tracking_probes.sh."""
import os

from check_tracking import SINGLE, command


def test_record():
    fault = os.environ["E2_FAULT"]
    phase = int(os.environ["E2_PHASE"])
    rate = int(os.environ["E2_RATE"])
    assert fault in ("clean", "eth", "usb", "both") and not SINGLE
    assert (phase, rate) in ((23, -2500), (1, 0), (9, 2500))
    command(333, phase=phase, ppm=rate, fault=fault)
