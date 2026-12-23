# SPDX-License-Identifier: Apache-2.0
"""Rebuild each row of the fixed-coordinate comparison from all the saved cuts."""
import json
from pathlib import Path


def test_cuts_in_the_recorded_placement():
    root=Path(__file__).parent/"routing"
    def read(name):
        return json.loads((root/("e1-49-"+name+".json")).read_bytes())
    row=read("ndr-none")
    trial=row["trials"]["ndr-none"]
    frame=read("ndr-none-cuts")
    history=read("cut-history")
    steps=history["positions"]
    assert history["frame_sha256"]==trial["output_sha256"]["odb"]==frame["odb_sha256"]
    assert steps["detailedplacement"]["odb_sha256"]==row["placed_sha256"]["odb"]
    assert steps["resizertimingpostcts"]["odb_sha256"]==trial["input_sha256"]["odb"]
    assert steps["resizertimingpostcts"]["crossings"]==frame["crossings"]
    extra=read("resized-cuts")
    assert extra["odb_sha256"]==read("ndr-none-repair")["output_sha256"]["odb"]
    assert frame["x"]==extra["x"] and frame["dbu"]==extra["dbu"]==1000
    index=frame["x"].index(568800)
    steps["resizertimingpostgrt"]=extra
    assert list(steps)==["globalplacement","detailedplacement","cts","resizertimingpostcts","resizertimingpostgrt"]
    docs=(root/"README.md").read_text()
    for rec in steps.values():
        clock=rec["crossings"]["CLOCK"]
        signal=rec["crossings"]["SIGNAL"]
        assert len(signal)==len(clock)==len(frame["x"])==238
        combined=[s+c for s,c in zip(signal,clock)]
        assert rec["peak"]==max(combined)
        assert rec["at"]==[x for x,c in zip(frame["x"],combined) if c==max(combined)]
        values=(signal[index],clock[index],combined[index],max(combined),
                sum(c>1100 for c in combined),sum(combined))
        assert docs.count("| "+" | ".join(f"{v:,}" for v in values)+" |")==1
