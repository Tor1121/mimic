# SPDX-License-Identifier: Apache-2.0
"""An altered collection cannot set its own standard for publication."""
import json

import pytest

import assess


def test_current_plan():
    record = dict(post_suites=sorted(assess.PLAN))
    assert len(record["post_suites"]) == 12
    assert assess.submission(record) == record


@pytest.mark.parametrize("name", assess.PLAN)
def test_plan_even_when_all_archives_agree(name, monkeypatch, tmp_path):
    altered = [p for p in assess.PLAN if p != name]
    if name.startswith("timed"):
        altered = [p for p in altered if not p.startswith("timed")]
    record = dict(post_suites=sorted(altered))
    with pytest.raises(ValueError, match="Incomplete"):
        assess.submission(record)
    monkeypatch.setattr(assess, "LAB", tmp_path)
    (tmp_path/"layout").mkdir()
    (tmp_path/"layout/post-suites.json").write_text(json.dumps(altered))
    with pytest.raises(ValueError, match="Changed"):
        assess.submission(record)


def test_unrecorded_or_duplicate_suite():
    for record in ({}, dict(post_suites=sorted(assess.PLAN + ("timed-slow",)))):
        with pytest.raises(ValueError, match="Incomplete"):
            assess.submission(record)
