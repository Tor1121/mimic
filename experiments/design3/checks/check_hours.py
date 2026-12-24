# SPDX-License-Identifier: Apache-2.0
"""The UTC hour changes format after 09:59. The exact outcome is still required."""
import pytest

from check_dossier import d, proof_log


@pytest.mark.parametrize("hour", [f"{n:2d}" for n in range(24)])
def test_hour(hour):
    raw = proof_log(None)
    new = raw.replace("SBY 17:", f"SBY {hour}:")
    assert d.proofs(new) == d.proofs(raw)
    with pytest.raises(ValueError):
        d.proofs(new.replace("PASS", "FAIL", 1))


@pytest.mark.parametrize("wrong", ["0:13:37", "  0:13:37", " 0:63:00", " 0:00:60",
                                    "24:00:00", "00:00:", "12:34:56 ", "05::50"])
def test_bad_stamp(wrong):
    with pytest.raises(ValueError):
        d.proofs(proof_log(None).replace("17:21:04", wrong, 1))
