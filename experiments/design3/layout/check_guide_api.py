# SPDX-License-Identifier: Apache-2.0
"""The dev4 guide adaptation must preserve the planner and every other input."""
import gzip
from hashlib import sha256
import re
import shutil
import subprocess

import pytest

import dev4
import grt_read


def prepare(tmp_path):
    chip=tmp_path/"build"
    meta=tmp_path/"evidence"
    meta.mkdir()
    for name in (*dev4.FILES,*dev4.UNCHANGED,"src/config.json",
                 "librelane_plugin_route.py","src/librelane_plugin_mimic_repair.py"):
        (chip/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(dev4.HERE.parents[2]/name,chip/name)
    # The candidate creates its planner at staging time in two changes.
    for patch in ("timing/edge.patch","combined/near-pins.patch"):
        path=dev4.HERE.parents[1]/"design2"/patch
        subprocess.run(["git","apply","--include="+dev4.GUIDE,str(path)],cwd=chip,check=True)
    dev4.adapt(chip,meta,classify=True)
    return chip,meta


def test_one_lookup(tmp_path):
    chip,meta=prepare(tmp_path)
    inputs=meta/"flow-inputs.json"
    old=inputs.read_bytes()
    state=dev4.load(inputs)
    source=(chip/dev4.GUIDE).read_bytes()
    dev4.adapt_guides(chip,meta)
    assert (meta/"flow-inputs-before-guides.json").read_bytes()==old
    assert dev4.load(inputs)==state|{dev4.GUIDE:dev4.GUIDE_DEV4}==dev4.fingerprint(chip)
    assert (chip/dev4.GUIDE).read_bytes()==source.replace(b"block.getDb().getTech()",b"block.getTech()")
    with pytest.raises(ValueError):
        dev4.adapt_guides(chip,meta)


@pytest.mark.parametrize("edit",["missing","earlier","manifest","other","later"])
def test_changed_guide(tmp_path,edit):
    chip,meta=prepare(tmp_path)
    path=chip/dev4.GUIDE
    if edit=="missing":
        path.rename(tmp_path/"missing")
    elif edit=="manifest":
        (meta/"flow-inputs.json").write_text("{}")
    elif edit=="other":
        (chip/"src/config.json").write_bytes(b"{}\n")
    else:
        if edit=="later":
            dev4.adapt_guides(chip,meta)
        path.write_bytes(path.read_bytes().replace(b"if not deep:",b"if deep:"))
    with pytest.raises((ValueError,FileNotFoundError)):
        if edit=="later":
            dev4.fingerprint(chip)
        else:
            dev4.adapt_guides(chip,meta)


def test_actual_guides_and_warnings():
    root=dev4.HERE/"routing"
    calls=dev4.load(root/"e1-49-ndr-none-repair.json")
    pins=dev4.load(root/"e1-49-ndr-none-guides.json")
    proof=dev4.load(root/"e1-49-avoid.json")
    raw=gzip.decompress((root/"e1-49-ndr-none-repair.log.gz").read_bytes())
    assert sha256(raw).hexdigest()==pins["log_sha256"]==calls["log_sha256"]
    assert calls["output_sha256"]["odb"]==pins["odb_sha256"]==proof["input_odb"]
    log=raw.decode()
    repair=grt_read.repair_log(log,"ndr-none",finished=True)
    assert all(calls[k]==v for k,v in repair.items())
    warnings=re.findall(r"Missing route to pin (\S+) in net (\S+)\.",log)
    assert len(warnings)==pins["warnings"]==1000 and pins["log_capped"]
    assert len({n for p,n in warnings})==pins["nets"]
    assert len({p for p,n in warnings})==pins["pins"]==pins["positive_area_by_layer"]["Metal1"]
    assert not pins["without_overlap"]
    assert proof["actual_odb"]==proof["original"]["odb"]==proof["adapted"]["odb"]
    assert proof["original"]["script"]==dev4.GUIDE_SOURCE
    assert proof["adapted"]["script"]==dev4.GUIDE_DEV4
    assert proof["original"]["actions"]==proof["adapted"]["actions"]
