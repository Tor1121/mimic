# SPDX-License-Identifier: Apache-2.0
"""A dated working sheet for the 49% trials. Never select a layout from this file."""
from argparse import ArgumentParser
from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path

from compare import CURRENT, INPUTS, MAIN, TAG, assess, baseline, current_measurements, group, require
from page import Page, fonts, L, R, H, INK, MUTED, RULE, MINT, ACCENT, BRASS, PALE, CLOUD
from routing import iterations, metal3
import clock_local


def hosted_metal1():
    """Keep the pre-repair probe independent of the common placement."""
    prefix="e1-49-hosted-signal-m1-logs"
    meta=metal3.load(metal3.HERE/(prefix+".json"))
    require(meta["version"]==CURRENT and meta["profile"]=="signal-m1-logs"
            and meta["requested"]==49 and meta["tool_exit"]==1 and
            meta["source"]==assess.IDENTITY["variants"]["e1"]["src"] and
            meta["last_step"]=="47-project-repairrouting","Unexpected hosted Metal1 trial")
    raw=gzip.decompress((metal3.HERE/(prefix+"-trial-metrics.json.gz")).read_bytes())
    require(sha256(raw).hexdigest()=="50b2608bfe0e426ff202513218321d2f7f0b09ed317e0c64ca797e6c199f0e14",
            "Different Metal1 timing")
    metrics=json.loads(raw)
    clocks=clock_local.clock_compare
    return dict(limits=clocks.limiting(clocks.corner_metrics(metrics)),
                violations=metrics["timing__setup_vio__count"])


def snapshot(work=None,probe=False):
    refs=[group(n,baseline(n)) for n in INPUTS]
    require(all(g["historical"] and g["checked"] for g in refs),"Need archived references")
    first=metal3.records()
    repair={r["id"].removesuffix("-resized"):r for r in metal3.resized(first)}
    trials={r["id"]:r for r in first}
    timings={}
    for name in ("ndr-none","original"):
        if not work:
            continue
        post=work/"chip/runs"/(name+"-post")
        needed="*-project-repairrouting/trial-metrics.json" if probe else "*-openroad-stapostpnr/state_out.json"
        if not list(post.glob(needed)):
            continue
        row=clock_local.read(work,name,probe=probe,reports=probe and post.with_suffix(".probe").exists())
        require(name in trials and row["version"]==CURRENT,"Unknown local trial")
        timings[name]=row
    if len(timings)==2:
        clock_local.clock_compare.compare(timings["original"],timings["ndr-none"])
    ordinary=metal3.load(metal3.HERE/"e1-49-hosted-ndr-none.json")
    default=metal3.load(metal3.HERE/"e1-49-hosted-default.json")
    logs=(metal3.HERE/"e1-49-hosted-ndr-none-drt.log.gz").read_bytes()
    completed,=iterations.read(gzip.decompress(logs).decode())
    stopped=iterations.totals(completed)
    grouped=metal3.combined_routes()
    native,=[r for r in grouped if r["id"]=="groups8-m1"]
    repair.update({r["pair"]:r for r in grouped if r["id"].endswith("-resized")})
    require(default["last_step"].endswith("-resizertimingpostgrt") and
            default["version"]==ordinary["version"]==CURRENT and
            ordinary["exit_code"] is None and stopped["open_iteration"] is not None,
            "Need the stopped 49% pilots")
    stopped["global_seconds"]=int(ordinary["completed_router_seconds"])
    return dict(preview=True,reference=TAG,main=MAIN,board=current_measurements(),
                groups=refs+[dict(name="E1",rows=[],checked=False,eligible=False)],
                stops=stopped, placements=metal3.placed_routes()+[native], fixed=metal3.fixed_routes(),
                trials=trials,repair=repair,timings=timings,probe=probe,metal1=hosted_metal1())


class Progress(Page):
    def section(self,left,right):
        self.top+=14
        self.text(L,self.top,left,11.5,True)
        self.text(R,self.top,right,10.5,True,MUTED,"right")

    def clocks(self):
        self.top+=4
        self.section("E1   /   LibreLane "+CURRENT+"   /   49%   /   one shared placement",
                     "First global route and timing repair     ·     local measurements")
        self.top+=7
        columns=[("Clock spacing",153),("Cap",48),("Router time",85),("Metal3",76),("All layers",83),
                 ("Metal3 after repair",115),("Timing stage",112),("Setup ns",82),("Hold ns",80),
                 ("Setup skew ns",103),("Hold skew ns",103)]
        def line(items,color,header=False):
            require(len(items)==len(columns),"Missing trial field")
            self.bar(L,self.top,R-L,14.5,color)
            x=L
            total=sum(w for _,w in columns)
            for i,((_,units),value) in enumerate(zip(columns,items)):
                w=units*(R-L)/total
                self.text(x+w/2 if i else x+5,self.top+10.7,value,9.7,
                          header or not i,MUTED if header or value=="—" else INK,
                          "center" if i else "left",w-6)
                x+=w
            self.top+=14.5
        line([t for t,_ in columns],PALE,True)
        for k,label,cap in (("original","Default · half",50),("ndr-none","Ordinary · none",50),
                            ("iters5","Half",5),("iters10","Half",10)):
            r=self.doc["trials"].get(k)
            if r:
                t=int(r["seconds"])
                first=[f"{t//3600}:{t//60%60:02}:{t%60:02}",f'{r["m3"]:,}',f'{r["total"]:,}']
            else:
                first=["—"]*3
            later=self.doc["repair"].get(k)
            timed=self.doc["timings"].get(k)
            stage="Pending" if k in ("original","ndr-none") else "Global only"
            values=["—"]*4
            if timed:
                stage="First DRT" if self.doc["probe"] else "Post-route"
                values=[f'{timed["limiting"][field]["value"]:+.6f}' for field in
                        ("setup_ns","hold_ns","setup_skew_ns","hold_skew_ns")]
            line([label,str(cap),*first,f'{later["m3"]:,}' if later else "—",stage,*values],
                 MINT if k=="ndr-none" else CLOUD if k=="iters10" else "#ffffff")
        self.bar(L,self.top,R-L,.65,RULE)
        row=self.doc["stops"]
        minutes,seconds=divmod(row["global_seconds"],60)
        self.text(L,self.top+12,
                  "Hosted at 49%   /   Both clock trials hit 337 min. Default stopped in global routing. "
                  f"Ordinary finished all three calls in {minutes} min {seconds} s and left "
                  f'{row["last"]:,} markers after {row["completed"]} detailed routing iterations.',
                  9.8,False,MUTED,limit=R-L)
        trial=self.doc["metal1"]
        s,h,ss,hs=(trial["limits"][k]["value"] for k in clock_local.clock_compare.FIELDS)
        self.text(L,self.top+25,
                  f'Hosted at 49% with Metal1   /   First DRT    Setup {s:+.6f} ns    Hold {h:+.6f} ns'
                  f'    Skew {ss:+.6f} / {hs:+.6f} ns    ·    {trial["violations"]} setup violations.'
                  ' A reader error stopped repair.',9.8,True,BRASS,limit=R-L)
        self.top+=13
        other="   ·   ".join(f'{p["name"]}  {p["m3"]:,} / {p["total"]:,}'
                            for p in self.doc["placements"])
        self.text(L,self.top+25,"Placement trials   /   Metal3 and total overflow      "+other,
                  9.8,True,INK,limit=R-L)
        fixed="    ·    ".join(f'{p["label"]}   {p["m3"]:,} / {p["total"]:,}'
                               for p in self.doc["fixed"])
        repaired="    ·    ".join(f'{label}  {self.doc["repair"][key]["m3"]:,}'
                                  for key,label in (("groups-floor","Late"),("groups8-m1","Early"))
                                  if key in self.doc["repair"])
        if repaired:
            fixed+="        Groups after repair   /   Metal3 overflow      "+repaired
        self.text(L,self.top+38,"Metal1 added after clock synthesis   /   Metal3 and total overflow      "+fixed,
                  9.8,True,INK,limit=R-L)
        self.top+=38

    def draw(self,asof):
        self.bar(L,19,37,4,ACCENT)
        self.text(L,40,"48 MHz    /    20.833333 ns    /    "+asof.strftime("%d %b %Y").upper(),10,True,MUTED)
        self.text(L,73,"mimic",30,True)
        self.text(L+118,72,"E1 leads on compatibility",20,True,ACCENT)
        self.text(R,41,"Submission on hold",19,True,BRASS,"right")
        self.text(R,69,"E1 still needs three qualifying dev4 layouts. C2 remains the fallback.",11.7,False,INK,"right")
        self.bar(L,84,R-L,1,INK)
        self.top=85
        self.functions()
        self.clocks()
        self.top+=1
        self.section("Historical layouts   /   LibreLane 3.1.0rc1","Setup (S) and hold (H) in ns     ·     original repair deltas below")
        self.measures()
        y=self.top+13
        lines=[
            "A submission requires every check at three starts, at least +0.50 ns setup and +0.15 ns hold. The preferred hold margin is +0.30 ns. Historical results cannot qualify.",
            "Router time excludes later calls. First DRT uses extracted delays before repairs. Skew uses the largest setup and smallest hold values. A dash means unmeasured.",
            "Slow, typical and fast use 1.08 V at 125 °C, 1.20 V at 25 °C and 1.32 V at -40 °C. Best % is density at minimum congestion. Repair counts include antenna diodes.",
            "The 1,036 comparisons include 300 inferred matches. Without host intervention, IRQ WAIT asserts side-set once on the Pico and E1. A repeat can override a shared pin.",
            "All options start off. A prior host duplicate can take 496 clocks. USB ACK overlaps Ethernet TX for 78 clocks. The count of lost issues on restart and timing on silicon remain open."
        ]
        for j,line in enumerate(lines):
            self.text(L,y+j*12,line,10,False,MUTED,limit=R-L)
        require(y+12*(len(lines)-1)<H-34,"Text reaches footer")
        self.bar(L,H-31,R-L,.7,RULE)
        src=assess.IDENTITY["variants"]["e1"]["src"]
        self.text(L,H-16,"main "+MAIN[:8]+"     /     candidate-A "+TAG[:8]+"     /     E1 source "+src[:8],9.2,True,MUTED)
        self.text(R,H-16,"INTERIM REVIEW     /     1 OF 1",9.2,True,BRASS,"right")
        self.cv.showPage()
        self.cv.save()


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("pdf",type=Path)
    p.add_argument("--as-of",type=date.fromisoformat,required=True)
    p.add_argument("--work",type=Path,help="Local E1 experiment with the same router receipts")
    p.add_argument("--probe",action="store_true",help="Use only the first detailed route for timing")
    args=p.parse_args()
    fonts()
    Progress(args.pdf,snapshot(args.work,args.probe)).draw(args.as_of)
