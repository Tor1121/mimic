# SPDX-License-Identifier: Apache-2.0
"""Do not report an unfinished convergence pass as measured overflow or slack."""
from zipfile import ZipFile

import pytest

from check_clock_compare import build, write
from check_grt_profiles import LOG
import partial_grt as p


def test_truncated():
    prefix=LOG.split("Final congestion")[0]
    calls=p.scan(LOG+prefix,"iters5")
    assert len(calls)==2 and calls[0]["complete"] is True
    assert calls[0]["metal3"]["overflow"]==9 and calls[0]["total"]==13
    assert calls[1]["complete"] is False and calls[1]["rounds"]==[2,1]
    assert calls[1]["seconds"] is calls[1]["total"] is calls[1]["metal3"] is None
    assert calls[1]["relaxed"]==calls[1]["nets"]==1
    for broken in (prefix+LOG,prefix.replace("1/5","1/50"),prefix.replace("2/5","3/5")):
        with pytest.raises(ValueError):
            p.scan(broken,"iters5")
    with pytest.raises(ValueError):
        p.scan(prefix,"iters10")


def fixture(tmp_path,damage):
    reports = tmp_path/"reports/evidence"
    diagnostics = tmp_path/"diagnostics/chip"
    grt = diagnostics/"runs/wokwi/41-openroad-globalrouting"
    sta=build(reports,"iters5")
    # Keep only an intermediate estimate in the synthetic stopped job.
    sta.rename(reports/"40-openroad-stamidpnr-2")
    doc=p.load(p.dev4.HERE.parent/"identity.json")
    write(reports/"stage.txt",f"{doc['parent']}\n{doc['parent_src']}\n"+(reports/"stage.txt").read_text())
    write(reports/"collection.json",{"power":1})
    write(reports/"flow.log","same")
    write(diagnostics/"flow.log","other" if damage=="flow" else "same")
    write(diagnostics/"runs/wokwi/37-openroad-cts/openroad-cts.log",
          "+ clock_tree_synthesis -sink_clustering_enable -apply_ndr "+
          ("none" if damage=="clock" else "half")+"\n")
    log=LOG.split("Final congestion")[0] if damage=="truncated" else LOG
    write(grt/"openroad-globalrouting.log",log)
    write(grt.parent/"45-openroad-resizertimingpostgrt/openroad-resizertimingpostgrt.log",
          LOG+LOG.split("Final congestion")[0])
    rows=[]
    for i,path in enumerate((reports.parent,diagnostics.parent),1):
        name="d3-e1-49-"+path.name
        file=tmp_path/(name+".zip")
        with ZipFile(file,"w") as z:
            for entry in path.rglob("*"):
                if entry.is_file():
                    z.write(entry,entry.relative_to(path))
        rows.append(dict(run=1,id=i,folder=name,name=name,head="a"*40,bytes=file.stat().st_size,
                         sha256=p.digest(file)))
    return rows


def test_archive(tmp_path):
    rows=fixture(tmp_path,None)
    result=p.extract(rows,tmp_path,tmp_path,False)
    assert result["tool_exit"]==1 and result["profile"]=="iters5"
    assert result["steps"]["globalrouting"]["step_seconds"]==3725.25
    repair=result["steps"]["resizertimingpostgrt"]
    assert repair["step_seconds"] is None and [c["total"] for c in repair["calls"]]==[13,None]


@pytest.mark.parametrize("damage",["flow","clock","truncated","sha","run","missing"])
def test_wrong_pair(tmp_path,damage):
    rows=fixture(tmp_path,damage)
    if damage=="sha": rows[1]["sha256"]="e"*64
    if damage=="run": rows[1]["run"]=2
    if damage=="missing": rows.pop()
    with pytest.raises(ValueError):
        p.extract(rows,tmp_path,tmp_path,False)
