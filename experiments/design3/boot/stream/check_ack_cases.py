# SPDX-License-Identifier: Apache-2.0
"""Reject changes to setup, clocks, payloads, affected ACK or output frames."""
import pytest

from ack_cases import HERE, check_events, compare, read


OLD = HERE.parent/"clocks/evidence/slower"
NEW = HERE/"evidence/slower"


def test_matched_control():
    compare(read(OLD/"repeat.json"),read(NEW/"run.json"))
    first,retry = check_events(read(NEW/"timing.json"),read(OLD/"timing.json"))
    assert retry["packet"]==first["packet"]+4


@pytest.mark.parametrize("key",["phase","source","offset","armed","slots","gpio6","binary",
                                "host_cycles","device_cycles","reports","accesses","delay_ps","host_idle"])
def test_campaign_mixed(key):
    old,new = read(OLD/"repeat.json"),read(NEW/"run.json")
    new[key] = None
    with pytest.raises(ValueError,match="Changed"):
        compare(old,new)


@pytest.mark.parametrize("kind",["earlier","packet","ACK","different","erasure","extra","missing","IP","service"])
def test_effect_mixed(kind):
    a,b = read(NEW/"timing.json"),read(OLD/"timing.json")
    if kind=="earlier":
        b["send"][0]["tx"][0] -= 1
    elif kind=="packet":
        b["packets"] -= 1
    elif kind=="ACK":
        b["ack"].pop()
    elif kind=="different":
        b["ack"][1]["report"] = b["ack"][2]["report"]
    elif kind=="erasure":
        b["missing"][1] += 1
    elif kind=="extra":
        b["send"].append(b["send"][0])
    elif kind=="missing":
        b["send"].pop()
    elif kind=="IP":
        b["receive"][0]["id"] = "ffff"
    else:
        b["service"]["control_slack"][0] += 1
    with pytest.raises(ValueError):
        check_events(a,b)
