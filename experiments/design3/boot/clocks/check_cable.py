# SPDX-License-Identifier: Apache-2.0
"""Keep phase, data, controller timing and the Ethernet pins fixed in the delay comparison."""
import pytest

from cable import commands, samples, settings


def test_trial():
    old = dict(offset=-77, phase=1449331, binary="a", source="source", host="h", device="d",
               lost_ack=True, reports=["00017f80ff4bd25a", "ffffffffffffffff"])
    repeat = dict(old, binary="b", source="new", delay_ps=0)
    cable = dict(repeat, host="h2", device="d2", delay_ps=5000)
    settings(old, cable, repeat)
    for edit in (dict(delay_ps=0), dict(phase=0), dict(lost_ack=False), dict(host="h"),
                 dict(reports=old["reports"][::-1]), dict(binary="a"), dict(offset=77)):
        with pytest.raises(ValueError):
            settings(old, cable | edit, repeat)
    with pytest.raises(ValueError, match="zero-delay"):
        settings(old, cable, dict(repeat, host="other"))


def test_pins():
    original = bytes(6*12)
    delayed = bytearray(original)
    delayed[4] = 12
    delayed[11] = 4
    delayed[14] = 8
    assert samples(original, delayed, "device") == dict(falling=1, rising=1, drive=1, enable=0)
    for bit, field in ((4, 0), (1, 1), (16, 2), (32, 3), (64, 4), (64, 5)):
        damaged = delayed.copy()
        damaged[field] ^= bit
        with pytest.raises(ValueError, match="Changed"):
            samples(original, damaged, "device")


def test_commands():
    old = [[100, "d", 8, "4300000000", "f001000000"],
           [436, "d", 8, "0d00000000", "f00c000000"]]
    new = [[*old[0][:4], "f002000000"], [*old[1][:4], "f004000000"]]
    result = commands(old, new)
    assert [(x["register"],x["before"],x["after"]) for x in result] == [
        ("SM2_ADDR",1,2), ("PINS",12,4)]
    for field, value in enumerate((101, "h", 6, "4100000000", "f023000000")):
        damaged = new[0].copy()
        damaged[field] = value
        with pytest.raises(ValueError):
            commands(old, [damaged,new[1]])
    with pytest.raises(ValueError, match="MISO"):
        commands([[*old[0][:3], "4600000000", old[0][-1]]],
                 [[*old[0][:3], "4600000000", new[0][-1]]])
