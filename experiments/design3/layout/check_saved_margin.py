# SPDX-License-Identifier: Apache-2.0
"""Compare the two command windows and check the area difference in sites."""
from decimal import Decimal
from hashlib import sha256
import json
import gzip

from guide_margin import sample
from routing import budget, repair_cells


def test_hosted_margin():
    name = budget.HERE/(budget.TAG+"hold.json")
    report = json.loads(name.read_bytes())
    assert report["run"]==51484321464 and report["job"]==159104321227
    assert report["sha256"]=="f27989466cdb9ba5754b312e76a1e4697cc56a797f3499cdfbaccd6d3aca5121"
    control,raised = report["estimates"]
    odb = json.loads((budget.HERE/(budget.TAG+"views.json")).read_bytes())["state_in"]["odb"]
    assert control["odb"]==raised["odb"]==odb
    assert control["profile"]==raised["profile"]=="groups8-m1-s7"
    native = gzip.decompress((budget.HERE/(budget.TAG+"budget-3.2.log.gz")).read_bytes())
    assert control["log_sha256"]==sha256(native).hexdigest()
    assert control["before"]==raised["before"]==sample(native.decode(),"before")
    assert control["after"]==sample(native.decode(),"after")
    assert raised["log_sha256"]=="e568844a15c45d808e177e7ac2e8690f370e615a27154c0e6bcc56d75f6bd632"
    assert control["setup_target_ns"]==raised["setup_target_ns"]==3.2
    assert [r["hold_target_ns"] for r in (control,raised)]==[0.25,0.35]
    a,b = control["after"],raised["after"]
    assert b["max"]==3.252955 and b["min"]==0.350066
    assert a["fanout_cap_slew"]==b["fanout_cap_slew"]==[1,0,0]
    assert (a["under_0.30"],b["under_0.30"])==(304,0)
    count=b["delays"]-a["delays"]
    assert count==b["cells"]-a["cells"]==499
    delta=Decimal(raised["added_area_um2"])-Decimal(control["added_area_um2"])
    assert delta==count*9*repair_cells.SITE==Decimal("8148.4704")
