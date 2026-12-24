# SPDX-License-Identifier: Apache-2.0
"""Check the comparison on frozen source measurements, including damaged records."""
import copy

import pytest

import compare


@pytest.fixture(scope="module")
def groups():
    return {label:compare.baseline(label) for label in compare.INPUTS}


def test_pinned(groups):
    m=compare.group("main",groups["main"])
    a=compare.group("candidate-A",groups["candidate-A"])
    assert (m["smallest_setup_ns"],m["smallest_hold_ns"])==pytest.approx((.613985,.311212),abs=5e-7)
    assert (a["smallest_setup_ns"],a["smallest_hold_ns"])==pytest.approx((.762844,.302820),abs=5e-7)
    assert (m["recommended_initial"],a["recommended_initial"])==(48,47)
    for group in (m,a):
        assert group["checked"] and [r["initial"] for r in group["rows"]]==[46,47,48]
        assert [r["cost"]["cells"]-r["delay_cells"] for r in group["rows"]]==[0,0,2]


@pytest.mark.parametrize("path,value",[
    (["initial"],47),(["src"],"different"),(["open"],1),(["grid"],1),(["disconnected"],0),
    (["VPWR_connected"],False),(["checks","equivalent_one"],False),
    (["checks","magic_outside"],1),(["checks","precheck"],9),(["checks","mutant_rejected"],False),
    (["checks","original_pin_list_sha256"],"different"),(["magic__drc_error__count"],0),
    (["gds_resume","restored_sha256","nl/<top>.nl.v"],"different"),
    (["gds_resume","restored_sha256","def/<top>.def"],"different"),(["gds_resume","stage"],"earlier"),
    (["change","cells"],1),(["diodes_after"],10000),(["compare","pins_checked"],1),
    (["corners",compare.assess.TYP,"unexplained"],1),
    (["corners",compare.assess.TYP,"setup_ns"],.49999999),
    (["corners",compare.assess.TYP,"hold_ns"],.14999999),
    (["corners",compare.assess.FAST,"hold_ns"],float("nan")),
    (["corners",compare.assess.SLOW,"setup_ns"],float("inf")),
    (["unverified"],True),
])
def test_corruption(groups,path,value):
    rows=copy.deepcopy(groups["main"])
    item=rows[0]
    for k in path[:-1]:
        item=item[k]
    item[path[-1]]=value
    with pytest.raises(ValueError):
        compare.group("main",rows)


def test_preliminary_is_separate():
    paths=[compare.LAB/f"layout/evidence/c2-{x}.json" for x in (50,40,49)]
    trial=compare.reviewed(paths,True)
    g=compare.group("C2",trial)
    assert [r["initial"] for r in g["rows"]]==[48,49,50]
    assert not g["checked"] and g["recommended_initial"] is None
    with pytest.raises((KeyError,ValueError)):
        compare.reviewed(paths,False)
    with pytest.raises(ValueError,match="Mixed"):
        compare.reviewed(paths[:2]+[compare.LAB/"layout/evidence/d2-50.json"],True)
    with pytest.raises(ValueError,match="Repeated"):
        compare.group("C2",trial[:2]+trial[:1])
