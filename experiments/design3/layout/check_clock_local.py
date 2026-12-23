# SPDX-License-Identifier: Apache-2.0
"""A continuation must use the exact outputs of its own global routing step."""
import pytest
from check_clock_compare import write
from clock_local import join


@pytest.mark.parametrize("problem",["none","missing","repeat","state","corner","first","truncated"])
def test_handover(tmp_path,problem):
    route=tmp_path/"globalrouting"
    post=tmp_path/"post"
    names=["checkantennas","resizertimingpostgrt","detailedrouting","rcx","stapostpnr"]
    after=dict(odb="placed.odb",nl="before.nl",metrics=dict(count=30))
    write(route/"state_out.json",after)
    for i,step in enumerate(names,1):
        if problem=="missing" and i==2:
            continue
        p=post/f"{i:02d}-openroad-{step}"
        before=after
        if problem=="state" and i==1:
            before=before|dict(odb="swapped.odb")
        if problem=="corner" and i==5:
            before=before|dict(spef={"nom_*":"other.spef"})
        write(p/"state_in.json",before)
        after=before|dict(odb=f"{step}.odb",metrics=dict(count=30+i))
        if i==4:
            after["spef"]={"nom_*":"timed.spef"}
        write(p/"state_out.json",after)
    if problem=="repeat":
        (post/"02-other").mkdir()
    if problem=="truncated":
        p=post/"06-other"
    if problem=="first":
        (post/"01-openroad-checkantennas").rename(post/"01-other")
    if problem=="none":
        join(route,post,p)
    else:
        with pytest.raises((ValueError,FileNotFoundError)):
            join(route,post,p)
