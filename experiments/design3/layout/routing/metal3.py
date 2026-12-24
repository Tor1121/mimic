# SPDX-License-Identifier: Apache-2.0
"""Render the first global route for each available local E1 trial offline."""
from argparse import ArgumentParser
from base64 import b64encode
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

if __package__:
    from . import cuts
else:
    import cuts

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import grt_read
import grt_profile
from restore import load, require

ORDER = ("ndr-none","iters5","iters10","original")
LABELS = ("Ordinary · 50","Half · 5","Half · 10","Default · 50")


def read_map(data):
    require(data["dbu"]==1000 and data["die"]==[0,0,1724160,710640] and
            data["sram"]==[3360,3780,240160,340240],"Unexpected geometry")
    for axis,n,end in (("x",239,1724160),("y",98,710640)):
        require(data[axis]==[i*7200 for i in range(n)]+[end],"Different grid")
    def values(key):
        rows=data[key]
        require(len(rows)==98 and all(len(row)==239 for row in rows),"Different array shape")
        flat=[n for row in rows for n in row]
        require(all(type(n) is int and 0<=n<=255 for n in flat),"Invalid grid value")
        return flat
    capacity,usage=values("capacity"),values("usage")
    diff=[max(0,b-a) for a,b in zip(capacity,usage)]
    return dict(excess=b64encode(bytes(diff)).decode(),peak=max(diff),
                positive=sum(v>0 for v in diff),sum=sum(diff),
                eight=sum(v>=8 for v in diff),ten=sum(v>=10 for v in diff))


def records(root=HERE):
    rows=[]
    placed=half=None
    start=load(root/"e1-49-spacing.json")["before_route"]["sha256"]
    for profile,label in zip(ORDER,LABELS):
        stem=root/("e1-49-"+profile)
        tiles=stem.with_name(stem.name+"-metal3.json.gz")
        report=stem.with_suffix(".json")
        if not tiles.exists() and not report.exists():
            continue
        d=load(report)
        require(d["requested"]==49 and d["version"]=="3.1.0.dev4" and
                d["src"]=="7239f6f45000627f9e97f9d0e987a4254d120329" and
                d["pdk"]=="89d42ee6d2fd9b50b86a1aada6fee6673c3e6008","Different circuit or kit")
        trial=d["trials"][profile]
        require(trial["config"]==grt_profile.DEFAULTS|grt_profile.OPTIONS[profile],"Different settings")
        log=gzip.decompress(stem.with_suffix(".log.gz").read_bytes())
        require(sha256(log).hexdigest()==trial["evidence"]["openroad-globalrouting.log"],
                "Wrong routing log")
        for key,val in grt_read.log_metrics(log.decode(),profile).items():
            require(val==trial[key],"Wrong measurement "+key)
        placed=placed or d["placed_sha256"]
        require(placed==d["placed_sha256"] and all(trial["input_sha256"][k]==start[k]
                for k in ("nl","sdc")),"Different placement")
        if profile!="ndr-none":
            half=half or trial["input_sha256"]
            require(half==trial["input_sha256"],"Different input for iteration comparison")
        data=json.loads(gzip.decompress(tiles.read_bytes()))
        require(data["odb"]==trial["output_sha256"]["odb"],"Different routed database")
        rules=load(stem.with_name(stem.name+"-rules.json"))
        require(rules["softened_in_router"]==len(trial["relaxed"]),"Different warnings")
        limit=trial.get("iteration_messages")
        rows.append(dict(id=profile,name=label,seconds=trial["router_seconds"],
                         step=trial["step_seconds"],cpu=trial["cpu_seconds"],
                         rounds=limit["sequences_at_least"] if limit else len(trial["rounds"]),
                         iterations=limit["starts_at_least"] if limit else trial["iterations"],
                         limited=bool(limit),
                         reduced=len(trial["relaxed"]),assigned=rules["assigned_after"],
                         m3=trial["layers"]["Metal3"]["overflow"],
                         total=trial["layers"]["Total"]["overflow"],
                         database=data["odb"],**read_map(data)))
    require(len(rows)>=2,"Need two measurements")
    return rows


def resized(rows,root=HERE):
    """Check the last router call against its own log and database."""
    result=[]
    for row in rows:
        profile=row["id"]
        base="e1-49-"+profile
        tiles=root/(base+"-resized-metal3.json.gz")
        if not tiles.exists():
            continue
        repair=load(root/(base+"-repair.json"))
        log=gzip.decompress((root/(base+"-repair.log.gz")).read_bytes())
        require(sha256(log).hexdigest()==repair["log_sha256"],"Wrong repair log")
        rule="signal-m1" if profile=="groups-floor" else profile
        observed=grt_read.repair_log(log.decode(),rule,finished=True)
        require(all(repair[k]==v for k,v in observed.items()),"Different repair route")
        earlier=json.loads(gzip.decompress((root/(base+"-metal3.json.gz")).read_bytes()))
        later=json.loads(gzip.decompress(tiles.read_bytes()))
        require(earlier["odb"]==row["database"] and
                later["odb"]==repair["output_sha256"]["odb"]!=earlier["odb"],"Wrong repair database")
        require(earlier["capacity"]==later["capacity"],"Metal3 capacity changed")
        route=observed["completed"][-1]
        result.append(dict(id=profile+"-resized",name=row["name"]+" · resized",
                           seconds=route["router_seconds"],m1=route["layers"]["Metal1"]["overflow"],
                           m3=route["layers"]["Metal3"]["overflow"],
                           total=route["layers"]["Total"]["overflow"],database=later["odb"],
                           **read_map(later)))
    return result


def projections(root=HERE):
    prefix = "e1-49-ndr-none"
    trial = load(root/(prefix+".json"))["trials"]["ndr-none"]
    guides = load(root/(prefix+"-guides.json"))
    repair = load(root/(prefix+"-repair.json"))
    require(guides["log_sha256"]==repair["log_sha256"], "Different timing repair")
    stages = []
    for name,db,n in (("ndr-none",trial["output_sha256"]["odb"],trial["nets"]),
                      ("resized",guides["odb_sha256"],repair["completed"][-1]["nets"])):
        rec=load(root/("e1-49-"+name+"-cuts.json"))
        require(rec["odb_sha256"]==db and rec["ignored"]==["ena"] and
                sum(rec["nets"].values())==n and rec["top_pins"]==42, "Different database or nets")
        x = rec["x"]
        require(x==[7200*i for i in range(1,239)] and rec["dbu"]==1000,"Different vertical cuts")
        capacity=rec["tracks_per_row"]
        require(len(capacity)==98 and sum(capacity)==1691, "Different track pattern")
        counts=rec["crossings"]
        for k in ("SIGNAL","CLOCK"):
            require(len(counts[k])==len(x) and all(type(t) is int and 0<=t<=rec["nets"][k]
                    for t in counts[k]), "Invalid crossing count")
        total = [a+b for a,b in zip(counts["SIGNAL"],counts["CLOCK"])]
        values = cuts.assess(x,total,capacity)
        require(all(rec[k]==v for k,v in values.items()), "Inconsistent crossing summary")
        stages.append(dict(x=x,signals=counts["SIGNAL"],clocks=counts["CLOCK"],total=total,**values))
    return stages


def branch_stats(stage,record,db):
    require(record["odb_sha256"]==db,"Different database for branch counts")
    keys=("endpoints","repeat","local","inside","physical","instruction_q","pc_q","register_q")
    result={k:[0]*len(stage["x"]) for k in keys}
    for kind,series in (("SIGNAL","signals"),("CLOCK","clocks")):
        data=record["counts"][kind]
        require(set(data)==set(keys) and data["physical"]==stage[series],"Different branches")
        for k,values in data.items():
            require(len(values)==len(stage["x"]) and all(type(v) is int and v>=0 for v in values),
                    "Bad branch series")
            for i,v in enumerate(values):
                result[k][i]+=v
        for i,total in enumerate(stage[series]):
            require(data["inside"][i]<=data["endpoints"][i] and total==data["endpoints"][i]
                    +data["repeat"][i]+data["local"][i]-data["inside"][i],"Incorrect sum")
            require(sum(data[k][i] for k in ("pc_q","instruction_q","register_q"))<=total,
                    "Too many labelled sources")
    return result


def placement_profiles(root=HERE):
    """Show cuts at matching stages only. Never add Metal1 capacity to the 1,100."""
    frame=load(root/"e1-49-ndr-none-cuts.json")
    base=load(root/"e1-49-place-base.json")
    stages=load(root/"e1-49-cut-history.json")["positions"]
    require(stages["globalplacement"]==base["placement"],"Different placement baseline")
    series={}
    for key in ("place-base","groups8","init257","signal-m1","strips8","groups8-m1"):
        doc=load(root/f"e1-49-{key}.json")
        require(all(doc[k]==base[k] for k in ("src","pdk","grid","requested","previous","version"))
                and doc["grid"]==frame["odb_sha256"],"Different starting design")
        past=root/f"e1-49-{key}-cuts.json"
        values=stages if key=="place-base" else dict(globalplacement=doc["placement"])
        if past.exists() and key!="place-base":
            data=load(past)
            require(set(data)==set(stages)-{"globalplacement"},"Missing placement stage")
            values.update(data)
        if key=="groups8-m1":
            require(doc["profile"]==key and doc["overrides"]==grt_profile.OPTIONS[key] and
                    doc["seed_positions"]==load(root/"e1-49-seeds.json"),"Different grouped inputs")
            require(set(values)==set(stages)==set(doc["outputs"]) and
                    all(v["odb_sha256"]==doc["outputs"][s]["odb"] for s,v in values.items()),
                    "Wrong grouped placement database")
        series[key]={}
        for name,row in values.items():
            pair=row["crossings"]
            totals=[a+b for a,b in zip(pair["SIGNAL"],pair["CLOCK"],strict=True)]
            require(len(totals)==238 and all(type(n) is int and 0<=n<=1800 for n in totals),
                    "Unexpected cut count")
            stats=cuts.assess(frame["x"],totals,frame["tracks_per_row"])
            require(stats["peak"]==row["peak"] and stats["at"]==row["at"] and
                    stats["ideal"][0]["tracks"]==1100,"Inconsistent placement measurements")
            series[key][name]=dict(nets=totals,peak=max(totals),over=sum(n>1100 for n in totals),
                                excess=sum(max(0,n-1100) for n in totals))
    return series


def placed_routes(root=HERE):
    """Keep different placements outside the table of shared-input clock trials."""
    reference=json.loads(gzip.decompress((root/"e1-49-ndr-none-metal3.json.gz").read_bytes()))
    rows=[]
    for key,name in (("groups8","Connected groups"),("strips8","Strips by area"),
                     ("signal-m1","Metal1 available"),
                     ("init257","257-pin cutoff")):
        tiles = root/f"e1-49-{key}-metal3.json.gz"
        if not tiles.exists():
            continue
        report = load(root/f"e1-49-{key}-route.json")
        if key=="init257":
            require(report["initial_pins"]==257,"Wrong initial solver")
        else:
            require(report["placement"]==key,"Wrong start")
        route = report["global_route"]
        raw = gzip.decompress((root/f"e1-49-{key}-route.log.gz").read_bytes())
        require(sha256(raw).hexdigest()==route["evidence"]["openroad-globalrouting.log"],
                "Different placement route log")
        rule = "signal-m1" if key=="signal-m1" else "ndr-none"
        for field,value in grt_read.log_metrics(raw.decode(),rule).items():
            require(route[field]==value,"Bad route field "+field)
        placement = load(root/f"e1-49-{key}-cuts.json")["resizertimingpostcts"]
        require(report["input_sha256"]["odb"]==placement["odb_sha256"],"Different timing repair")
        data = json.loads(gzip.decompress(tiles.read_bytes()))
        require(report["output_sha256"]["odb"]==data["odb"] and
                data["capacity"]==reference["capacity"],"Wrong routing grid")
        layers = route["layers"]
        rows.append(dict(id=key, name=name, changed=True, seconds=route["router_seconds"],
                         m3=layers["Metal3"]["overflow"],total=layers["Total"]["overflow"],
                         m1=layers["Metal1"]["overflow"],database=data["odb"],**read_map(data)))
    return rows


def fixed_routes(root=HERE):
    """Reroute the exact same positions, netlist and constraints with a lower signal layer."""
    rows = []
    for key,base,label in (("signal-floor","ndr-none","Original"),
                           ("groups-floor","groups8","Connected groups")):
        tiles = root/f"e1-49-{key}-metal3.json.gz"
        if not tiles.exists():
            continue
        baseline = base if base=="ndr-none" else base+"-route"
        old = load(root/f"e1-49-{baseline}.json")
        if base=="ndr-none":
            old = old["trials"][base]
        control = old.get("global_route",old)
        doc = load(root/f"e1-49-{key}.json")
        route = doc["global_route"]
        require(doc["version"]=="3.1.0.dev4" and doc["requested"]==49 and
                doc["overrides"]==grt_profile.FLOOR and control["profile"]=="ndr-none" and
                route["config"]==control["config"]|grt_profile.FLOOR,"Unexpected layer change")
        require(doc["input_sha256"]==old["input_sha256"] and route["nets"]==control["nets"] and
                all(doc["output_sha256"][k]==old["output_sha256"][k] for k in ("nl","sdc")),
                "Different placement or netlist")
        log = gzip.decompress((root/f"e1-49-{key}.log.gz").read_bytes())
        require(sha256(log).hexdigest()==route["evidence"]["openroad-globalrouting.log"] and
                all(route[k]==v for k,v in grt_read.log_metrics(log.decode(),"signal-m1").items()),
                "Wrong routing log")
        reference = json.loads(gzip.decompress((root/f"e1-49-{base}-metal3.json.gz").read_bytes()))
        data = json.loads(gzip.decompress(tiles.read_bytes()))
        clocks = json.loads(gzip.decompress((root/f"e1-49-{key}-layers.json.gz").read_bytes()))
        require(old["output_sha256"]["odb"]==reference["odb"] and
                doc["output_sha256"]["odb"]==data["odb"]==clocks["odb"] and
                data["capacity"]==reference["capacity"] and
                clocks["layers"]==dict(CLOCK=[2,4],SIGNAL=[1,4]),"Wrong database or capacity")
        affected = sum(item["first"]>0 for item in clocks["clocks"].values())
        require(affected==clocks["guides"]["CLOCK"]["Metal1_nets"],"Inconsistent leaf coverage")
        layers = route["layers"]
        rows.append(dict(id=key, base=base, label=label, name=label+" · add Metal1 at route",
                         seconds=route["router_seconds"], clock_nets=len(clocks["clocks"]),
                         affected=affected, changed=True, m1=layers["Metal1"]["overflow"],
                         m3=layers["Metal3"]["overflow"], total=layers["Total"]["overflow"],
                         database=data["odb"], **read_map(data)))
    return rows


def combined_routes(root=HERE):
    """Compare when the signal layer becomes available, then compare each repair to its input."""
    key="groups8-m1"
    first=load(root/("e1-49-"+key+".json"))
    doc=load(root/("e1-49-"+key+"-route.json"))
    route=doc["global_route"]
    require(doc["placement"]==first["profile"]==key and doc["step_count"]==42 and
            all(doc[k]==first[k] for k in ("version","pdk","src","requested")) and
            doc["grid"]==dict(grid=0,VPWR=0,VGND=0) and
            doc["seed_positions"]==sha256((root/"e1-49-seeds.json").read_bytes()).hexdigest(),
            "Different native run")
    require(doc["placement_outputs"]==first["outputs"]["globalplacement"] and
            doc["input_sha256"]==first["outputs"]["resizertimingpostcts"] and
            doc["placement_runtime"]["log_sha256"]==first["log_sha256"],
            "Different native placement")
    log=gzip.decompress((root/("e1-49-"+key+"-route.log.gz")).read_bytes())
    require(sha256(log).hexdigest()==route["evidence"]["openroad-globalrouting.log"] and
            all(route[k]==v for k,v in grt_read.log_metrics(log.decode(),key).items()),
            "Unexpected native routing log")
    tiles=json.loads(gzip.decompress((root/("e1-49-"+key+"-metal3.json.gz")).read_bytes()))
    clocks=json.loads(gzip.decompress((root/("e1-49-"+key+"-layers.json.gz")).read_bytes()))
    fixed=json.loads(gzip.decompress((root/"e1-49-groups-floor-metal3.json.gz").read_bytes()))
    require(tiles["odb"]==doc["output_sha256"]["odb"]==clocks["odb"]!=fixed["odb"] and
            tiles["capacity"]==fixed["capacity"] and
            clocks["layers"]==dict(CLOCK=[2,4],SIGNAL=[1,4]),"Different capacity or layer limits")
    affected=sum(c["first"]>0 for c in clocks["clocks"].values())
    require(affected==clocks["guides"]["CLOCK"]["Metal1_nets"] and
            sum(r["nets"] for r in clocks["guides"].values())==route["nets"],"Guide mismatch")
    layers=route["layers"]
    native=dict(id=key, name="Groups with Metal1", label="Metal1 at route or from the start",
                pair="groups-floor", changed=True, seconds=route["router_seconds"],
                affected=affected, clock_nets=len(clocks["clocks"]), database=tiles["odb"],
                total=layers["Total"]["overflow"],m3=layers["Metal3"]["overflow"],
                m1=layers["Metal1"]["overflow"], **read_map(tiles))
    grouped, = [r for r in fixed_routes(root) if r["id"]=="groups-floor"]
    rows=[native]
    for before,label in ((grouped,"Metal1 at route"),(native,"Metal1 throughout")):
        for after in resized([before],root):
            rows.append(dict(after, pair=before["id"], changed=True,
                             name=label+" · resized", label=label+" before and after repair"))
    return rows


def render(rows):
    payload=json.dumps(rows,separators=(",",":"),allow_nan=False)
    later=json.dumps(resized(rows),separators=(",",":"),allow_nan=False)
    data=projections()
    for stage,name in zip(data,("ndr-none","resized"),strict=True):
        db=load(HERE/f"e1-49-{name}-cuts.json")["odb_sha256"]
        stage["branches"]=branch_stats(stage,load(HERE/f"e1-49-{name}-branches.json"),db)
    profiles=json.dumps(data,separators=(",",":"),allow_nan=False)
    starts=json.dumps(placement_profiles(),separators=(",",":"),allow_nan=False)
    placed=json.dumps(placed_routes(),separators=(",",":"),allow_nan=False)
    fixed=json.dumps(fixed_routes(),separators=(",",":"),allow_nan=False)
    grouped=json.dumps(combined_routes(),separators=(",",":"),allow_nan=False)
    require("<" not in payload+profiles+later+starts+placed+fixed+grouped,"Unexpected input")
    return ((HERE/"metal3.html.in").read_text().replace("%%DATA%%",payload)
            .replace("%%PLACED%%",placed)
            .replace("%%FIXED%%",fixed)
            .replace("%%GROUPED%%",grouped)
            .replace("%%STARTS%%",starts)
            .replace("%%CUTS%%",profiles).replace("%%RESIZED%%",later))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    rows=records()
    a.output.write_text(render(rows))
    for row in rows:
        print(row["name"],{k:row[k] for k in ("m3","sum","positive","eight","ten","peak")})
