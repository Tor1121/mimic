# SPDX-License-Identifier: Apache-2.0
"""Negative controls for imported two-endpoint and live receiver evidence."""
import json

import pytest
from certify import LAB, inherited, load, verify_inherited


@pytest.mark.parametrize("variant", ["c2", "d2"])
@pytest.mark.parametrize("damage", ["reference", "variant", "state", "missing", "clock", "endpoint", "nl",
                                    "setup", "readback", "response", "packet", None])
def test_reject_other_workload(tmp_path, variant, damage):
    nl = "1"*64
    record = load(LAB/"checks/tagged.json")
    record.update(variant=variant, nl=nl)
    turn, address = record["switch"], record["address"]
    turn.update(nl=nl, state=inherited.PIN_COUNT[variant])
    address.update(nl=nl)
    if damage == "reference":
        record["reference"] = "1"*40
    elif damage == "variant":
        record["variant"] = "fair"
    elif damage == "state":
        turn["state"] = 5534
    elif damage == "missing":
        turn["injected_x"].pop()
    elif damage == "clock":
        turn["clocks"] -= 1
    elif damage == "endpoint":
        address["counts"]["endpoint_2_edge_5"] -= 1
    elif damage == "nl":
        address["nl"] = "0"*64
    elif damage == "setup":
        turn["commands_sha256"] = "2"*64
    elif damage == "readback":
        turn["readback"][7] ^= 1
    elif damage == "response":
        address["waveform_sha256"] = "3"*64
    elif damage == "packet":
        turn["packets"][0][1] = True
    (tmp_path/"inherited.json").write_text(json.dumps(record))
    if not damage:
        assert verify_inherited(tmp_path, variant, nl) == record
    else:
        with pytest.raises(ValueError):
            verify_inherited(tmp_path, variant, nl)
