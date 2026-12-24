# SPDX-License-Identifier: Apache-2.0
"""Explicit integration tests requiring the external native adapter and decoder."""
import os
from pathlib import Path

import pytest

from observed import CORE, EVIDENCE, HELLO, PERIOD, SAMPLES, annotate, check_fields, core, fields, package, reading, require_model


@pytest.mark.parametrize("key",SAMPLES)
def test_native_reading(key):
    wave,meta = core(key)
    record = annotate(Path(os.environ["PULSE_CAPTURE"]),wave)
    assert record==(CORE/(key+".txt")).read_bytes()
    rows = fields(record)
    check_fields(rows,meta["received"])
    if meta["changed"]:
        assert reading(rows)==254
        with pytest.raises(ValueError,match="Model ID 254 differs"):
            require_model(rows,meta["model"])
    else:
        require_model(rows,meta["model"])


@pytest.mark.parametrize("name",["clean","changed"])
def test_native_run(name):
    wave,plan,report = package(name)
    record = annotate(Path(os.environ["PULSE_CAPTURE"]),wave)
    assert record==(EVIDENCE/name/"native.txt").read_bytes()
    for i,(expected,item) in enumerate(zip(HELLO,report["frames"],strict=True)):
        rows = fields(record,i*PERIOD,(i+1)*PERIOD)
        check_fields(rows,item)
        if plan["changed"]:
            assert reading(rows)==254
            with pytest.raises(ValueError,match="Model ID 254 differs"):
                require_model(rows,expected)
        else:
            require_model(rows,expected)
