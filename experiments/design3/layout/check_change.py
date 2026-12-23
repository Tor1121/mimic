# SPDX-License-Identifier: Apache-2.0
"""Do not attribute a placement, flow, or other RTL change to the requested feature."""
from copy import deepcopy

import pytest

import change


def records():
    docs = {}
    hashes = {name: "baseline" for name in ("mimic_store.v", "mimic_regs.vh", "mimic_core.v",
                                           "mimic_sm.v", "mimic_crc.v")}
    for i, variant in enumerate(("b2","c2","e1")):
        if i:
            pair = (("b2","c2"), ("c2","e1"))[i-1]
            for name in change.CHANGES[pair][1]:
                hashes[name] = variant
        docs[variant] = dict(variant=variant, src=change.IDENTITY["variants"][variant]["src"],
                             rtl=dict(hashes), toolchain=change.identify(), initial=50, requested=50,
                             settings=420, merged_sha256="fixed", resolved_sha256="same",
                             views=dict.fromkeys(("def","nl","gds"),variant),
                             values=dict(cells=40000-i*30, area_um2=600000+300*i, macro_um2=80000,
                                         sequential=5500+i, setup_ns=1.43-i*.1, hold_ns=.4-i*.01))
    return docs


@pytest.mark.parametrize("a,b", [("b2","c2"), ("c2","e1")])
def test_pair(a,b):
    r = records()
    effect = change.compare(r[a], r[b])
    assert effect["delta"]["cells"]==-30
    assert effect["delta"]["area_um2"]==300
    assert effect["delta"]["setup_ns"]==-.1
    assert effect["delta"]["hold_ns"]==-.01
    assert effect["changed_rtl"]==sorted(change.CHANGES[a,b][1])


@pytest.mark.parametrize("a,b", [("b2","e1"), ("c2","c2"), ("e1","c2")])
def test_different_changes(a,b):
    r = records()
    with pytest.raises(ValueError):
        change.compare(r[a], r[b])


@pytest.mark.parametrize("key", [
    "initial", "requested", "settings", "resolved_sha256", "merged_sha256", "src",
    "toolchain", "views", "rtl", "extra", "omitted", "wrong cell", "nan", "sram",
])
def test_unlike_pair(key):
    r = records()
    left, right = r["b2"], deepcopy(r["c2"])
    if key=="toolchain":
        right[key]["version"]="3.1.0rc1"
    elif key=="views":
        right[key]["gds"]=left[key]["gds"]
    elif key=="rtl":
        right[key]["mimic_store.v"]=left[key]["mimic_store.v"]
    elif key=="extra":
        right["rtl"]["another.v"]="new"
    elif key=="omitted":
        right["rtl"].pop("mimic_crc.v")
    elif key=="wrong cell":
        right["rtl"]["mimic_crc.v"]="other"
    elif key=="nan":
        right["values"]["hold_ns"]=float("nan")
    elif key=="sram":
        right["values"]["macro_um2"]+=1
    else:
        right[key]="different"
    with pytest.raises(ValueError):
        change.compare(left, right)
