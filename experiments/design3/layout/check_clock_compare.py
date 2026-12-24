# SPDX-License-Identifier: Apache-2.0
"""Synthetic clock, extraction and router records, no physical measurements."""
import json
import pytest

from check_grt_profiles import LOG
import clock_compare as cc
import dev4
import grt_profile
import grt_read


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data,str) else json.dumps(data))


def build(root, profile="ndr-none", *, old=False):
    doc=dev4.load(dev4.HERE.parent/"identity.json")["variants"]["e1"]
    tools=dev4.identify()
    write(root/"stage.txt",f"tree {doc['tree']}\nsrc {doc['src']}\n")
    write(root/"toolchain.json",tools)
    write(root/"image.txt",tools["image"])
    write(root/"variant.txt","e1\n")
    write(root/"flow-inputs.json",{"example":"test"})
    raw = dict(PL_TARGET_DENSITY_PCT=49,CLOCK_PERIOD=20.833333,
               EXTEND_STRIPES_SRAM_ARRAY_EVERY_OTHER=True,ERROR_ON_PDN_VIOLATIONS=True,
               RUN_IRDROP_REPORT=True,RUN_LVS=True,ERROR_ON_ILLEGAL_OVERLAPS=False,
               MACROS={dev4.RAM:{"lef":["pdk_dir::"+dev4.LEF]}},
               meta={"flow":"Classic","substituting_steps":dev4.STEPS}) | grt_profile.OPTIONS[profile]
    cfg = grt_profile.DEFAULTS | raw | dict(
        PDK=dev4.PDK,PDK_ROOT="/pdk",
        MACROS={dev4.RAM:{"lef":[f"/pdk/{dev4.PDK}/{dev4.LEF}"]}},
        meta=raw["meta"]|dict(librelane_version=dev4.VERSION),
        RUN_ANTENNA_REPAIR=True, ERROR_ON_TR_DRC=True, RUN_MAGIC_DRC=True, ERROR_ON_LVS_ERROR=True)
    write(root/"resolved.json",cfg)
    write(root/"config_merged.json",raw)
    if not old:
        write(root/"router-inputs.json",dict(cts={k:"c"*64 for k in ("sdc","nl","odb")}))
    write(root/"timed-hashes.json",{k:"2"*64 for k in ("sdc","def","nl","odb")})
    write(root/"37-openroad-cts/config.json",cfg)
    grt = root/"41-openroad-globalrouting"
    write(grt/"config.json",cfg)
    write(grt/"runtime.txt","01:02:05.250")
    write(grt/"state_in.json",{})
    write(grt/"state_out.json",{})
    write(grt/"openroad-globalrouting.log",LOG)
    write(grt/"openroad-globalrouting.process_stats.json",
          dict(time=dict(runtime="01:02:05",cpu_time_user="01:01:02",cpu_time_system="00:00:03"),
               peak_resources={}))
    write(root/"start","2026-12-23T00:00:00Z\n")
    write(root/"end","2026-12-23T02:00:00Z\n")
    write(root/"exit.code","1\n")
    write(root/"48-openroad-detailedrouting/runtime.txt","00:25:55")
    write(root/"48-openroad-detailedrouting/state_out.json",{})
    data = dict(spef={"nom_*":"a.spef"},def_view="b",sdc="c",odb="d",nl="e",metrics={"route__drc_errors":0})
    data["def"]=data.pop("def_view")
    write(root/"58-openroad-rcx/state_out.json",data)
    sta = root/"59-openroad-stapostpnr"
    write(sta/"state_in.json",data)
    for i,corner in enumerate(cc.CORNERS):
        for arc,mode,sign in (("hold","min",-1),("setup","max",1)):
            change = 0 if profile=="original" else .125
            slack = (0.5+i if sign==1 else 2.25-i)+change
            skew = (1.25-i*.25)*sign
            data["metrics"][f"timing__{arc}__ws__corner:{corner}"] = slack
            data["metrics"][f"clock__skew__worst_{arc}__corner:{corner}"] = skew
            write(sta/corner/f"ws.{mode}.rpt",f"Worst Slack ({arc.title()})\n{corner}: {slack}\n")
            if not old:
                write(sta/corner/f"skew.{mode}.rpt",
                      f"Clock Skew ({arc.title()})\n=== {corner} Corner ===\nClock clk\n"
                      f"{3+skew-sign*.25} source latency a\n-3.0 target latency b\n"
                      f"{sign*.25} clock uncertainty\n0.0 CRPR\n-----\n{skew} {arc} skew\n")
    write(sta/"state_out.json",data)
    return sta


@pytest.mark.parametrize("old",[True,False])
def test_postroute(tmp_path,old):
    a,b = tmp_path/"a",tmp_path/"b"
    build(a,"original",old=old)
    build(b)
    x,y = cc.read(a),cc.read(b)
    delta=cc.compare(x,y)
    assert delta["placement_hashes_compared"]!=old
    assert x["setup_ns"]==.5 and y["hold_ns"]==.375
    assert delta["setup_delta_ns"]==delta["hold_delta_ns"]==.125
    assert y["terms_ns"][cc.CORNERS[0]]["hold"]["latency_difference"]==-1
    assert delta["none_minus_half_ns"][cc.CORNERS[2]]["hold_skew_ns"]==0


@pytest.mark.parametrize("item",["missing","skew","corner","setup","target","clock","drc","rcx","netlist"])
def test_reject_incomplete_or_mixed(tmp_path,item):
    sta=build(tmp_path)
    hold=sta/cc.CORNERS[1]/"skew.min.rpt"
    if item=="missing":
        hold.rename(hold.with_suffix(".old"))
    elif item in ("skew","corner","target","clock"):
        a,b={"skew":("-1.0 hold","1.0 hold"),"corner":(cc.CORNERS[1],cc.CORNERS[0]),
             "target":("-3.0","-3.5"),"clock":("Clock clk","Clock external")}[item]
        write(hold,hold.read_text().replace(a,b))
    else:
        path=sta/("state_in.json" if item=="rcx" else "state_out.json")
        data=dev4.load(path)
        if item=="drc": data["metrics"]["route__drc_errors"]=10
        if item=="netlist": data["nl"]="other"
        if item=="rcx": data["spef"]["nom_*"]="other.spef"
        if item=="setup": data["metrics"][f"timing__setup__ws__corner:{cc.CORNERS[2]}"]+=.01
        write(path,data)
    with pytest.raises((ValueError,FileNotFoundError)):
        cc.read(tmp_path)


@pytest.mark.parametrize("key",["merged","resolved","placed_sha256","version","requested","src","profile"])
def test_require_same_inputs(tmp_path,key):
    a,b = tmp_path/"a",tmp_path/"b"
    build(a,"original")
    build(b)
    x,y = cc.read(a),cc.read(b)
    if type(y[key]) is dict: y[key]["extra"]=1
    else: y[key]="different"
    with pytest.raises(ValueError):
        cc.compare(x,y)


def test_router_survives_later_stop(tmp_path):
    build(tmp_path,"iters5")
    row=grt_read.archived(tmp_path)
    assert row["exit_code"]==1 and row["flow_seconds"]==7200
    assert row["route"]["router_seconds"]==3723 and row["route"]["step_seconds"]==3725.25
    assert row["route"]["layers"]["Metal3"]["overflow"]==9
    write(tmp_path/"37-openroad-cts/config.json",dict(CTS_APPLY_NDR="none"))
    with pytest.raises(ValueError,match="Changed CTS"):
        grt_read.archived(tmp_path)


def test_all_global_route_calls(tmp_path):
    build(tmp_path,"iters5")
    cfg=dev4.load(tmp_path/"resolved.json")
    cfg.update(RUN_POST_GRT_RESIZER_TIMING=True,GRT_RESIZER_RUN_GRT=True)
    write(tmp_path/"resolved.json",cfg)
    write(tmp_path/"exit.code","0\n")
    write(tmp_path/"end","2026-12-23T04:00:00Z\n")
    folder=tmp_path/"45-openroad-resizertimingpostgrt"
    log=folder/"openroad-resizertimingpostgrt.log"
    write(log,LOG+"+ repair_timing -hold\n"+LOG.replace("01:02:03","01:00:00"))
    write(folder/"runtime.txt","02:05:01")
    write(folder/"state_out.json",{})
    record=grt_read.archived(tmp_path)
    assert record["completed_router_seconds"]==3723*2+3600
    assert record["repair"]["step_seconds"]==7501
    write(folder/"runtime.txt","00:00:12")
    with pytest.raises(ValueError,match="longer"):
        grt_read.archived(tmp_path)


def test_incomplete_repair():
    text=LOG+LOG.split("Final congestion report")[0]
    partial=grt_read.repair_log(text,"iters5",finished=False)
    assert partial["started"]==2 and len(partial["completed"])==1
    for other in (text,LOG+LOG+LOG,LOG):
        with pytest.raises(ValueError):
            grt_read.repair_log(other,"iters5",finished=True)
