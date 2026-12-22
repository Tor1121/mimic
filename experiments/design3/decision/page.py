# SPDX-License-Identifier: Apache-2.0
"""Make the comparison from checked reports. Print a warning on every preliminary page."""
from argparse import ArgumentParser
from pathlib import Path
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from compare import build, require

W,H=landscape(A3)
INK="#172c36"
MUTED="#405764"
RULE="#d3dde0"
MINT="#e4f5ee"
ACCENT="#00664f"
BRASS="#945003"
PALE="#f0f4f5"
CLOUD="#f8fafb"
SHADE=["#425965","#245470","#036751"]
L,R=31,W-31
DATA=263
GW=(R-DATA)/3
DW=GW/3


def fonts():
    for tag,face in [("normal","Regular"),("bold","Bold")]:
        pdfmetrics.registerFont(TTFont(tag,"/usr/share/fonts/truetype/noto/NotoSans-"+face+".ttf"))


def show(v, fmt, suffix=""):
    return "-" if v is None else format(v,fmt)+suffix


class Page:
    def __init__(self,path,document):
        self.doc=document
        self.groups=document["groups"]
        self.rows=[r for g in self.groups for r in g["rows"]]
        self.preview=document["preview"]
        self.new=self.groups[-1]["name"]
        self.cv=Canvas(str(path),pagesize=(W,H),invariant=1,pageCompression=1)
        self.cv.setAuthor("")
        self.cv.setTitle("mimic at 48 MHz")
        self.cv.setSubject("Chip selection and measurements")

    def text(self,x,y,string,size=10.5,b=False,color=INK,align="left",limit=None):
        c=self.cv
        font="bold" if b else "normal"
        width=pdfmetrics.stringWidth(string,font,size)
        require(limit is None or width<=limit, f"Text too long ({width:.1f}) {string}")
        start={"left":x,"right":x-width,"center":x-width/2}[align]
        require(L-.01<=start and start+width<=R+.01 and y<=H-9,f"Outside page {string}")
        c.setFont(font,size)
        c.setFillColor(HexColor(color))
        c.drawString(start,H-y,string)

    def bar(self,x,y,w,h,color):
        c=self.cv
        c.setFillColor(HexColor(color))
        c.rect(x,H-y-h,w,h,fill=1,stroke=0)

    def title(self,recommend):
        winner=self.groups[1] if recommend=="candidate-A" else self.groups[2]
        require(winner["checked"] and winner["name"]==recommend,"Recommendation requires checks")
        request=next(r["request"] for r in winner["rows"] if r["initial"]==winner["recommended_initial"])
        self.bar(L,21,36,4,ACCENT)
        self.text(L,44,"DESIGN REVIEW     /     48 MHz     /     20.833333 ns",10,True,MUTED)
        self.text(L,80,"mimic",33,True)
        self.text(L+131,78,"Chip selection",21,False,MUTED)
        title=f"Submit {recommend} at the {request:g}% setting"
        if self.preview:
            title=f"Keep candidate-A while {self.new} checks run"
            reason="The new layouts have timing results. Their final gate and physical checks are pending."
        elif recommend=="candidate-A":
            reason="It meets the preferred hold margin at all three densities. Keep the new functions in evaluation."
        else:
            reason="The same silicon supports transparent layers, bounded page loads and programs taught through the pins."
        self.text(R,49,title,21,True,BRASS if self.preview else ACCENT,"right",R-431)
        self.text(R,72,reason,11.3,False,INK,"right",R-403)
        self.bar(L,95,R-L,1.15,INK)

    def headers(self):
        self.text(L,121,"Three distinct starting densities",12,True)
        self.text(L,139,"Smallest slack over all nine corner runs",9.8,False,MUTED)
        for i,group in enumerate(self.groups):
            x=DATA+i*GW
            self.bar(x,104,GW-1,45,SHADE[i])
            self.text(x+11,122,group["name"],13.5,True,"#ffffff")
            self.text(x+GW-12,121,"source "+group["rows"][0]["src"][:8],9,False,"#ffffff","right")
            status="Timing only" if not group["checked"] else "Checked"
            self.text(x+11,141,f'Setup {group["smallest_setup_ns"]:+.6f}    Hold {group["smallest_hold_ns"]:+.6f}',10.2,True,"#ffffff")
            self.text(x+GW-12,141,status,9.4,False,"#ffffff","right")
        self.top=149

    def row(self,label,values,index,bold=False,wide=False,height=14.5):
        n=3 if wide else 9
        dx=GW if wide else DW
        require(len(values)==n,"columns")
        self.bar(L,self.top,R-L,height,PALE if bold else ("#ffffff" if index%2 else CLOUD))
        self.bar(DATA+2*GW,self.top,GW,height,MINT if bold else ("#f6fcf9" if index%2 else "#eef8f4"))
        for j in range(3):
            self.bar(DATA+GW*j,self.top,.55,height,RULE)
        y=self.top+height*.5+3.45
        self.text(L+5,y,label,10.25,bold,limit=DATA-L-12)
        for j,v in enumerate(values):
            color=BRASS if v=="Pending" else (ACCENT if bold and j>=2*n//3 else INK)
            self.text(DATA+dx*(j+.5),y,v,10.35,bold,color,"center",dx-7)
        self.top+=height

    def measures(self):
        def val(name,fmt=",.0f"):
            return lambda r:show(r[name],fmt)
        def cost(k,fmt):
            return lambda r:show(r["cost"][k],fmt) if "cost" in r else "Not applied"
        def pair(a,b):
            return lambda r:f"{r[a]:g}  /  {r[b]:g}"
        def gates(r):
            return "Pending" if "checks" not in r else f'{r["checks"]["routed_gate"]}  /  {r["checks"]["precheck"]}'
        rows=[
          ("Requested / initial density (%)",pair("request","initial")),
          ("Lowest congestion at density (%)",val("least_congested",".2f")),
        ]
        for i,title in enumerate(("Slow   ·   1.08 V, 125 °C","Typical   ·   1.20 V, 25 °C","Fast   ·   1.32 V, -40 °C")):
            for j,k in enumerate(("Setup","Hold")):
                rows.append((f"{k} (ns)    {title}",lambda r,i=i,j=j:show(r["corner_ns"][i][j],"+.6f")))
        rows+=[
          ("Standard cells",val("cells")),
          ("Cell area (µm²)",val("area_um2")),
          ("Memory area (µm²)",val("macro_um2",",.1f")),
          ("Wire length (µm)",val("wire_um")),
          ("Supply drop (mV)",val("VPWR_mV",".6f")),
          ("Ground rise (mV)",val("VGND_mV",".6f")),
          ("Net cells from hold repair",cost("cells","+,d")),
          ("Net area from repair (µm²)",cost("area_um2","+,d")),
          ("Net wire from repair (µm)",cost("wire_um","+,d")),
          ("Setup change from repair (ns)",cost("setup_ns","+.6f")),
          ("Hold change from repair (ns)",cost("hold_ns","+.6f")),
          ("Unused clock outputs",val("unused_clocks")),
          ("Rule markers inside memory",val("magic__drc_error__count")),
          ("Rule markers outside memory",lambda r:show(r["checks"]["magic_outside"],"d") if "checks" in r else "Pending"),
          ("Supply stripes / overlaps",lambda r:"22  /  0" if "checks" in r else "Pending"),
          ("Gate cases / prechecks",gates),
        ]
        for n,(label,get) in enumerate(rows):
            self.row(label,[get(r) for r in self.rows],n,bold=n in (0,2,7,9,23))
        self.bar(L,self.top,R-L,.75,RULE)

    def functions(self):
        self.top+=21
        self.text(L,self.top,"What changes for a program",11.4,True)
        for i,g in enumerate(self.groups):
            self.text(DATA+GW*(i+.5),self.top,g["name"],11.4,True,SHADE[i],"center")
        self.top+=7
        samples=[self.doc["board"]["profiles"][g["name"]] for g in self.groups]
        rows=[
          ("Latches",["2,931","2,963","2,963"]),
          ("Masked matches per machine",["1","2","2"]),
          ("Ethernet receive clocks",["40 MHz","40 or 48 MHz","40 or 48 MHz"]),
          ("USB with Ethernet TX and RX",["No 48 MHz RX setting","476 clocks · preloaded reply","476 clocks · preloaded reply"]),
          ("USB report via UDP and back",["No 48 MHz RX setting","8 bytes each way","8 bytes each way"]),
          ("Inline output enable",["Ignored","Ignored","OUT and MOV PINS" if self.new=="E1" else "OUT only"]),
          ("Sticky output",["Ignored","Ignored","Selectable per machine"]),
          ("Pin feedback, bypass / synced",["1 / 3 clocks","1 / 3 clocks","2 / 4 clocks available"]),
          ("Forced instruction issue",["One clock later","One clock later",
                                         "Same bus edge available" if self.new=="D2" else "One clock later"]),
          ("New load, host idle (clocks)",["Can starve","Can starve","Grant by 298, release by 397"]),
          ("Pin-trained replay under load",["Can starve","Can starve","15 recordings, 31 samples each"]),
          ("RP2040 rows matched / different",[f'{c["matched"]} / {c["different"]}' for c in samples]),
          ("Interruptions / feedback matched",[f'{c["interruptions"]} of 62   /   {c["feedback"]} of 72' for c in samples]),
          ("Differences in unattended use",[str(c["unattended"]) for c in samples]),
        ]
        for n,(label,values) in enumerate(rows):
            self.row(label,values,n,wide=True,height=14.7,bold=n in (9,11))
        self.bar(L,self.top,R-L,1,INK)

    def notes(self):
        y=self.top+20
        lines=[
            "The timing floor is +0.50 ns setup and +0.15 ns hold on every layout. Preferred hold is +0.30 ns. The choice uses unrounded slacks and favors hold, then setup.",
            "The unused enable is the only disconnected pin. Gate cases count the original 58 plus six inherited cases where applicable. Repair costs include antenna diodes.",
            "All new options start off. A prior host duplicate can extend fair service to 496 clocks. The round trip has 78 clocks with USB ACK and Ethernet TX enabled together.",
            "RP2040 counts exclude 300 inferred results. Unattended counts include only supported programs, excluding reserved words, excessive widths and host-only differences.",
        ]
        if self.preview:
            lines[1]="Pending layouts have routing and timing figures only. The gate cases count the original 58 plus six inherited cases where applicable. Hold costs include antenna repair."
        for j,line in enumerate(lines):
            self.text(L,y+j*14,line,10.25,False,MUTED,limit=R-L)
        self.text(L,y+56,"Each placement has zero routing, critical connectivity, antenna, timing, slew, capacitance, fanout, supply-grid and layout mismatch errors. The memory markers are counted separately." if not self.preview else "The reference layouts include hold repair. The preliminary layouts show the original routes. No pad timing or board behavior is inferred.",10.25,False,MUTED,limit=R-L)
        self.text(L,H-19,"mimic    /    main "+self.doc["main"][:8]+"    /    candidate-A "+self.doc["reference"][:8]+"    /    figures rounded after selection",9.1,True,MUTED)
        self.text(R,H-19,"PRELIMINARY   /   TIMING ONLY" if self.preview else "48 MHz   /   1 OF 1",9,True,BRASS if self.preview else ACCENT,"right")
        require(y+4*14 < H-31,"Notes reach footer")

    def save(self,recommend):
        self.title(recommend)
        self.headers()
        self.measures()
        self.functions()
        self.notes()
        self.cv.showPage()
        self.cv.save()


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("pdf",type=Path)
    p.add_argument("reports",nargs="+",type=Path)
    p.add_argument("--preview",action="store_true")
    p.add_argument("--recommend",choices=("candidate-A","C2","D2","E1"),required=True)
    args=p.parse_args()
    fonts()
    Page(args.pdf,build(args.reports,args.preview)).save(args.recommend)
