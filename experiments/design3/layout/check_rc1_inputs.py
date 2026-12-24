# SPDX-License-Identifier: Apache-2.0
"""Fail closed if any trial override leaks into the one rc1 input."""
import json
import pytest
from rc1 import inputs


def base():
    return dict(inputs.FIXED, meta=dict(flow="Classic", substituting_steps=inputs.STEPS.copy()),
                PL_TARGET_DENSITY_PCT=40, RUN_CTS=1)


def test_only_change_the_density():
    cfg = base()
    result = inputs.configure(json.dumps(cfg))
    assert json.loads(result) == dict(cfg, PL_TARGET_DENSITY_PCT=49)
    with pytest.raises(ValueError):
        inputs.configure(result)


@pytest.mark.parametrize("key", inputs.UNSET)
def test_keep_defaults_even_if_the_value_looks_right(key):
    with pytest.raises(ValueError, match="Unexpected setting"):
        inputs.configure(json.dumps(base() | {key: None}))


@pytest.mark.parametrize("key", inputs.STEPS)
def test_keep_every_layout_step(key):
    cfg = base()
    del cfg["meta"]["substituting_steps"][key]
    with pytest.raises(ValueError):
        inputs.configure(json.dumps(cfg))


@pytest.mark.parametrize("key", inputs.FIXED)
def test_refuse_a_short_trial(key):
    cfg = base()
    cfg[key] = 0
    with pytest.raises(ValueError):
        inputs.configure(json.dumps(cfg))
