# SPDX-License-Identifier: Apache-2.0
"""The final comparison must use the same tested circuit at every density."""
from hashlib import sha256
import json

import pytest

import qualify as q


@pytest.fixture(params=["c2", "d2"])
def evidence(request, monkeypatch):
    variant = request.param
    design = q.dossier.VARIANTS[variant]
    digital = dict(variant=variant, tree=design["tree"], src=design["src"], complete=True,
                   checks={v: {} for v in q.dossier.PLAN})
    suites = json.loads((q.compare.LAB/"layout/post-suites.json").read_bytes())
    layouts = [dict(variant=variant, src=design["src"], staged_tree=design["tree"],
                    post_suites=sorted(suites), initial=i) for i in (48, 49, 50)]
    verdict = dict(physical_bar=True, recommended=2, minimum_hold_ns=.3, minimum_setup_ns=.5)
    monkeypatch.setattr(q.compare.assess, "decide", lambda rows: verdict)
    return digital, layouts, verdict


def test_combined(evidence, monkeypatch):
    digital, layouts, verdict = evidence
    variant = digital["variant"]
    monkeypatch.setattr(q.dossier, "run", lambda *args: digital)
    monkeypatch.setattr(q.certify, "certify", lambda i: layouts[i])
    def compare(files):
        assert [json.loads(p.read_bytes()) for p in files] == layouts
        return {"groups": [dict(checked=True, name=variant.upper(), recommended_initial=50,
                                smallest_hold_ns=.3, smallest_setup_ns=.5)]}
    monkeypatch.setattr(q.compare, "build", compare)
    out = q.rebuild(None, variant, None, range(3))
    answer = json.loads(out.pop("decision.json"))
    assert answer["files"] == {key: sha256(data).hexdigest() for key, data in out.items()}
    assert json.loads(out[answer["recommended"]]) == layouts[-1]
    verdict["recommended"] = 1
    with pytest.raises(ValueError, match="Inconsistent comparison"):
        q.rebuild(None, variant, None, range(3))


@pytest.mark.parametrize("change", [
    "variant", "tree", "src", "complete", "missing", "suite", "count",
    "staged_tree", "source", "chip", "duplicate", "unverified", "timing"
])
def test_reject(evidence, change):
    digital, layouts, verdict = evidence
    if change in ("variant", "tree", "src", "complete"):
        digital[change] = None
    elif change == "missing":
        digital["checks"].pop("links")
    elif change == "suite":
        layouts[0]["post_suites"].pop()
    elif change == "count":
        layouts.pop()
    elif change == "duplicate":
        layouts[1]["post_suites"].append("links")
    elif change == "timing":
        verdict["physical_bar"] = False
    else:
        key = {"source": "src", "chip": "variant"}.get(change, change)
        layouts[-1][key] = "changed"
    with pytest.raises(ValueError):
        q.join(digital, layouts)
