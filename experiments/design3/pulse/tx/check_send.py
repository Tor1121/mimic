# SPDX-License-Identifier: Apache-2.0
"""Inputs come from five pins. Check the driven pads on every clock in RTL replay."""
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from driver import HZ, PULSE, READY, SLOT, bench, feed, install, message
from read_wire import check_value, parse

IDS = (55,22,62)


@pytest.mark.parametrize("changed",[False,True])
@pytest.mark.parametrize("identifier",IDS)
def test_frame(identifier,changed):
    chip=bench()
    programs=install(chip.host,change=changed)
    chip.run(768)
    start=len(chip.out)
    body=message(identifier)
    feed(chip,body)
    chip.run(222000)
    levels=bytes(chip.line(PULSE)[start:])
    scope=dict(clocks=len(chip.out),first_input=start,rate=HZ,
               words=[len(p.instructions) for p in programs.values()],
               model=identifier,changed=changed,source=body.hex(),wire=sha256(levels).hexdigest())
    dest=os.getenv("PULSE_TRIAL")
    name=str(identifier)+("-bad" if changed else "")
    if dest:
        with (Path(dest)/(name+".bin")).open("xb") as f:
            f.write(levels)
    item=parse(levels)
    assert set(chip.oe[start:])=={0xe0}
    assert chip.out[-1] & (1 << READY)
    assert not any(v & (1 << READY) for v in chip.out[start+32*SLOT:item["end"]+start-384])
    assert item["check"]==f"{check_value(body):04x}"
    assert item["valid"] is not changed
    if changed:
        assert item["body"]=="fedcba9876543210"*2
    else:
        assert item["body"]==body.hex() and item["model"]==identifier
        assert item["flags"]==[0]*3 and item["channels"]==[1024]*8
    if dest:
        with (Path(dest)/(name+".json")).open("x") as f:
            print(json.dumps(dict(scope,received=item),indent=2),file=f)
