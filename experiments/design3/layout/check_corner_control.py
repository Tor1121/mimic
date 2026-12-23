# SPDX-License-Identifier: Apache-2.0
"""Read the sizing replay on the imported C2 DEF. This is a tool check only."""
import re

import dev4


DIRECTORY=dev4.HERE/"feedback_cases/c2-supply-control"
CONTROL=dev4.load(DIRECTORY/"corner.json")


def test_dev4_replay_inputs():
    source=dev4.load(DIRECTORY/"control.json")
    old=dev4.load(dev4.HERE/"evidence/c2-40.json")["reported_views"]
    assert CONTROL["config"]==dict(librelane_version=dev4.VERSION,step="OpenROAD.STAPostPNR")
    assert CONTROL["pdk"]==source["pdk"]==dev4.identify()["pdk"]
    assert CONTROL["hook"]==dev4.corner_receipt()
    assert CONTROL["inputs"]==dict(nl=old["nl"],sdc=old["sdc"],odb=source["odb_sha256"],
                                   spef=source["spef_sha256"]["nom_*"],**{"def":old["def"]})


def test_all_corner_commands():
    corners=CONTROL["corners"]
    assert set(corners)=={"nom_fast_1p32V_m40C","nom_slow_1p08V_125C","nom_typ_1p20V_25C"}
    assert CONTROL["clock_period"]==20.833333
    # Exclude the four-line write_sdc timestamp header only.
    assert {row["sdc_body_sha256"] for row in corners.values()}=={
        "f0badb941382d8ce4ad0e7683d7b9a6274b8f1d4e7ab89047dbd8c6258a48cdb"}
    for name,row in corners.items():
        assert row["clock"]==["create_clock -name clk -period 20.8333 [get_ports {clk}]",
                              "set_clock_uncertainty 0.2500 clk",
                              "set_propagated_clock [get_clocks {clk}]"]
        speed=name.split("_")[1]
        cells,pads,ram=row["libs"]
        for item,prefix in zip((cells,pads,ram),("sg13cmos5l_stdcell","sg13cmos5l_io",dev4.RAM),strict=True):
            assert item["file"].startswith(prefix+"_"+speed+"_")
            assert re.fullmatch("[a-f0-9]{64}",item["sha256"])
        assert row["commands"]==[
            "define_corners "+name,
            "set_cmd_units -time ns -capacitance pF -current mA -voltage V -resistance kOhm -distance um",
            *["read_liberty -corner "+name+" "+lib["file"] for lib in row["libs"]]]


def test_sizing_reference_and_selection():
    head,*edits,last=CONTROL["search"]
    assert CONTROL["follow"] and head.startswith("Reference ") and last.startswith("Estimate ")
    assert abs(float(head.split()[1])-CONTROL["slow_setup_ns"])<=.0002
    assert len(edits)==4
    assert float(last.split()[1])>float(head.split()[1])
    assert all(row.startswith("Strengthen ") for row in edits)
    assert CONTROL["selection"]=={i:[old,new] for _,i,old,new in (row.split() for row in edits)}
    assert CONTROL["independent_selection_sha256"]==CONTROL["selection_sha256"]
