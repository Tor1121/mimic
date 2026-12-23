# SPDX-License-Identifier: Apache-2.0
"""Read the archived DEF control independently of either E1 timing measurement."""
from pathlib import Path
import re

import dev4
import grid

ROOT=Path(__file__).parent
CONTROL=ROOT/"feedback_cases/c2-supply-control"


def test_imported_def():
    old=dev4.load(ROOT/"evidence/c2-40.json")["reported_views"]
    tool=dev4.identify()
    rec=dev4.load(CONTROL/"control.json")
    assert rec["original_layout"].endswith("3.1.0rc1")
    assert rec["verification"]==tool["version"] and rec["pdk"]==tool["pdk"]
    assert rec["lef"]==tool["lef_sha256"]
    for k in ("def","sdc"):
        assert rec[k+"_sha256"]==old[k]
    assert rec["odb_sha256"]!=old["odb"]
    assert rec["spef_sha256"]["nom_*"]!=old["spef"]
    for f in ("mimic-readarchiveddef.log","rcx.log"):
        log=(CONTROL/f).read_text()
        assert log.count("Reading macro LEF file at")==1
        assert "/"+rec["pdk"]+"/"+dev4.PDK+"/"+dev4.LEF in log
        assert not any(w in log for w in grid.REJECT)
        assert "Created 104229 components" in log and "Created 2 special nets" in log
    assert "43772 nets finished" in (CONTROL/"rcx.log").read_text()
    pins=dev4.load(CONTROL/"pins.json")
    assert pins["def_sha256"]==rec["def_sha256"] and pins["version"]==rec["verification"]
    assert pins["spef_sha256"]==rec["spef_sha256"]["nom_*"]
    assert (pins["nets"],pins["terminals"],pins["resistors"])==(43771,144529,270084)


def test_both_rails():
    rec=dev4.load(CONTROL/"control.json")
    assert rec["grid"]=={"grid":0,"VPWR":0,"VGND":0}
    log=(CONTROL/"mimic-checkpowergrid.log").read_text()
    report=CONTROL/"irdrop.rpt"
    assert rec["ir_sha256"]==dev4.digest(report)
    header,*sections=report.read_text().split("+ analyze_power_grid -net ")
    assert not header.strip() and len(sections)==2
    for net,part,drop in zip(("VPWR","VGND"),sections,(0.000193,0.000175),strict=True):
        grid.rail(log,net)
        assert log.count("Mimic.CheckPowerGrid finished "+net)==1
        assert part.startswith(net+" ")
        grid.rail(part,net)
        assert re.findall(r"^Net\s+: (\S+)",part,re.M)==[net]
        assert re.findall(r"^Corner\s+: (\S+)",part,re.M)==["nom_typ_1p20V_25C"]
        value,=re.findall(r"^Worstcase IR drop: (\S+) V",part,re.M)
        assert float(value)==drop
    assert "'VSRC_LOC_FILES' was not given a value" in (CONTROL/"warning.log").read_text()
