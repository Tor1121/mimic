# SPDX-License-Identifier: Apache-2.0
"""Make the comparison from checked reports. Print a warning on every preliminary page."""
from argparse import ArgumentParser
from pathlib import Path
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from compare import CURRENT, build, require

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


def fonts():
    for tag,face in [("normal","Regular"),("bold","Bold")]:
        pdfmetrics.registerFont(TTFont(tag,"/usr/share/fonts/truetype/noto/NotoSans-"+face+".ttf"))


def show(v, fmt, suffix=""):
    return "-" if v is None else format(v,fmt)+suffix


class Page:
    def __init__(self,path,document):
        self.doc=document
        self.groups=document["groups"]
        self.preview=document["preview"]
        self.new=self.groups[-1]["name"]
        self.cv=Canvas(str(path),pagesize=(W,H),invariant=1,pageCompression=1)
        self.cv.setAuthor("")
        self.cv.setTitle("mimic at 48 MHz")
        self.cv.setSubject("Chip selection and measurements")

    def text(self,x,y,string,size=10.5,b=False,color=INK,align="left",limit=None):
        c=self.cv
        font="bold" if b else "normal"
        glyphs=pdfmetrics.getFont(font).face.charWidths
        require(all(ord(ch) in glyphs for ch in string),f"Unavailable glyph in {string}")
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
        self.bar(L,18,36,4,ACCENT)
        self.text(L,39,"DESIGN REVIEW     /     48 MHz     /     20.833333 ns",10,True,MUTED)
        self.text(L,71,"mimic",31,True)
        self.text(L+124,70,"Chip selection",20,False,MUTED)
        if self.preview:
            title=f"{self.new} timing preview"
            reason="No final selection. The rc1 figures are historical. Only a checked dev4 build can qualify."
        else:
            winner,=[g for g in self.groups if g["name"]==recommend]
            require(winner["checked"] and winner["eligible"] and winner["toolchain_version"]==CURRENT,
                    "Recommendation requires a checked dev4 group")
            request=next(r["request"] for r in winner["rows"] if r["initial"]==winner["recommended_initial"])
            title=f"Submit {recommend} at the {request:g}% setting"
            reason="It clears the timing floor and gate checks at three distinct dev4 placements. The rc1 figures are historical."
        self.text(R,43,title,21,True,BRASS if self.preview else ACCENT,"right",R-431)
        self.text(R,68,reason,11.3,False,INK,"right",R-403)
        self.bar(L,81,R-L,1.15,INK)

    @staticmethod
    def version(group):
        return "rc1 archive" if group["historical"] else "dev4"

    def headers(self):
        self.top=89
        for i,g in enumerate(self.groups):
            # One physical record per row, even where the designs differ by flow version.
            require(all(r["toolchain_version"]==g["toolchain_version"] and
                        r["historical"]==g["historical"] for r in g["rows"]),"Mixed timing row")
            self.bar(L,self.top,R-L,16.7,SHADE[i])
            y=self.top+12
            status="Timing only" if not g["checked"] else ("Historical" if g["historical"] else "Checked")
            for x,string in ((9,g["name"]),(154,g["toolchain_version"]),(297,"Source "+g["rows"][0]["src"][:8]),
                             (454,"3 placements   ·   3 corners"),
                             (661,f'Min. setup {g["smallest_setup_ns"]:+.6f} ns'),
                             (845,f'Min. hold {g["smallest_hold_ns"]:+.6f} ns')):
                self.text(L+x,y,string,10.2,True,"#ffffff")
            self.text(R-9,y,status,10.2,True,"#ffffff","right")
            self.top+=17.4

    def row(self,label,values,index,bold=False):
        h=14.2
        require(len(values)==3,"columns")
        self.bar(L,self.top,R-L,h,PALE if bold else ("#ffffff" if index%2 else CLOUD))
        self.bar(DATA+2*GW,self.top,GW,h,MINT if bold else ("#f6fcf9" if index%2 else "#eef8f4"))
        y=self.top+h*.5+3.45
        self.text(L+5,y,label,10.1,bold,limit=DATA-L-12)
        for j,v in enumerate(values):
            self.bar(DATA+GW*j,self.top,.55,h,RULE)
            self.text(DATA+GW*(j+.5),y,v,10.1,bold,ACCENT if bold and j==2 else INK,"center",GW-7)
        self.top+=h

    def placements(self,columns,columns_for):
        self.top+=7
        scale=(R-L)/sum(w for _,w in columns)

        def cells(values,headline=False,focus=False):
            require(len(values)==len(columns),"Layout columns")
            h=16.5 if headline else 14.2
            x=L
            if headline:
                self.bar(L,self.top,R-L,h,PALE)
            for j,(value,(_,width)) in enumerate(zip(values,columns)):
                w=width*scale
                color=ACCENT if focus and j==0 else (MUTED if headline else INK)
                if value=="Pending":
                    color=BRASS
                self.text(x+5 if not j else x+w/2,self.top+h*.5+3.35,value,
                          9.2 if headline else 9.7,headline or not j,color,"center" if j else "left",w-6)
                x+=w
            self.top+=h

        cells([k for k,_ in columns],headline=True)
        for i,g in enumerate(self.groups):
            for j,row in enumerate(g["rows"]):
                focus=not g["historical"]
                if j==0:
                    self.bar(L,self.top,R-L,.65,RULE)
                if focus or j==1:
                    self.bar(L,self.top+.5,R-L,13.7,MINT if focus else CLOUD)
                cells([f'{g["name"]} · {self.version(g)}',*columns_for(row)],focus=focus)
        self.bar(L,self.top,R-L,.75,RULE)

    def measures(self):
        def timing(r):
            values=[show(r["corner_ns"][k][j],"+.6f") for j in (0,1) for k in range(3)]
            return [f'{r["request"]:g} / {r["initial"]:g}',show(r["least_congested"],".2f"),
                    *values,show(r["cells"],",d"),show(r["area_um2"],",.0f"),show(r["macro_um2"],",.1f"),
                    show(r["wire_um"],",.0f"),show(r["VPWR_mV"],".6f"),show(r["VGND_mV"],".6f")]

        def repair(r):
            changes=[show(r.get("cost",{}).get(k),fmt) for k,fmt in
                     (("cells","+,d"),("area_um2","+,d"),("wire_um","+,d"),
                      ("setup_ns","+.6f"),("hold_ns","+.6f"))]
            outside="Pending"
            stripes=gates="Pending"
            if "checks" in r:
                c=r["checks"]
                outside=show(c["magic_outside"],"d")
                stripes=f'{c["supply_stripes"]} / {c["overlap_entries"]}'
                gates=f'{c["routed_gate"]} / {c["precheck"]}'
            return [f'{r["initial"]:g}',*changes,show(r.get("delay_cells"),",d"),show(r.get("taps"),",d"),
                    str(r["unused_clocks"]),f'{r["magic__drc_error__count"]:,} / {outside}',stripes,gates]

        self.placements([
            ("Build · flow",143),("Set / start %",77),("Best %",53),
            ("Slow S",66),("Typ. S",66),("Fast S",66),("Slow H",66),("Typ. H",66),("Fast H",66),
            ("Cells",61),("Area µm²",75),("SRAM µm²",72),("Wire µm",75),("Supply mV",72),("Ground mV",72)
        ],timing)
        self.placements([
            ("Build · flow",143),("Start %",57),("Δ cells",58),("Δ area µm²",75),("Δ wire µm",72),
            ("Δ setup ns",80),("Δ hold ns",80),("Delay cells",64),("Pins",53),("Idle clocks",74),
            ("DRC total / outside",124),("Stripes / overlaps",107),("Gates / prechecks",109)
        ],repair)

    def functions(self):
        self.top+=21
        self.text(L,self.top,"What changes for a program",11.4,True)
        for i,g in enumerate(self.groups):
            self.text(DATA+GW*(i+.5),self.top,g["name"],11.4,True,SHADE[i],"center")
        self.top+=7
        board=self.doc["board"]
        samples=[board["profiles"][g["name"]] for g in self.groups]
        totals=[board["all_profiles"][g["name"]] for g in self.groups]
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
          (f'RP2040 total ({board["total"]:,}) matched / different',[f'{c["matched"]:,} / {c["different"]}' for c in totals]),
          (f'Observed ({board["observations"]}) matched / different',[f'{c["matched"]} / {c["different"]}' for c in samples]),
          ("Interruptions / feedback matched",[f'{c["interruptions"]} of 62   /   {c["feedback"]} of 72' for c in samples]),
          ("Follow-up matched / different",[f'{c["followup"]} / {board["followup"]-c["followup"]}' for c in samples]),
          ("Differences in unattended use",[str(c["unattended"]) for c in samples]),
          ("Host only / reserved / oversized",[f'{c["host_only"]} / {c["reserved"]} / {c["oversized"]}' for c in samples]),
        ]
        for n,(label,values) in enumerate(rows):
            self.row(label,values,n,bold=n in (9,11,15))
        self.bar(L,self.top,R-L,1,INK)

    def notes(self):
        y=self.top+17
        board=self.doc["board"]
        mismatch=board["followup"]-board["profiles"][self.new]["followup"]
        follow=(f"All {mismatch} E1 follow-up differences use unsupported side-set counts 6 and 7."
                if self.new=="E1" else f"{self.new} differs on {mismatch} of {board['followup']} follow-up rows.")
        lines=[
            "Setup (S) and hold (H) are in ns. Slow, typical and fast use 1.08 V at 125 °C, 1.20 V at 25 °C and 1.32 V at -40 °C. Best % gives the density at minimum congestion.",
            "A dev4 submission needs +0.50 ns setup and +0.15 ns hold throughout. Preferred hold is +0.30 ns. Repair deltas include antenna diodes. A dash means no recorded value.",
            "All options start off. A prior host duplicate can extend fair service to 496 clocks. USB ACK overlaps Ethernet TX for 78 clocks on the round trip.",
            f'The {board["total"]:,} rows include {board["excluded"]} inferred matches. Unattended counts omit host intervention, reserved words and invalid widths. The 16 counter comparisons use timing offsets.',
            follow+f" The Pico shifted data up one or two bits at counts 6 and 7 and kept lower bits. {self.new} clips the width.",
            "Two restart readings show an odd number of lost issues. The exact number, package timing at the pads and operation on fabricated silicon remain untested."
        ]
        for j,line in enumerate(lines):
            self.text(L,y+j*13.5,line,10.15,False,MUTED,limit=R-L)
        self.text(L,H-19,"mimic    /    main "+self.doc["main"][:8]+"    /    candidate-A "+self.doc["reference"][:8]+"    /    figures rounded after selection",9.1,True,MUTED)
        self.text(R,H-19,"PRELIMINARY   /   TIMING ONLY" if self.preview else "48 MHz   /   1 OF 1",9,True,BRASS if self.preview else ACCENT,"right")
        require(y+(len(lines)-1)*13.5 < H-31,"Notes reach footer")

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
