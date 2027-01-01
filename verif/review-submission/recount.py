"""Run with Python 3.10+ using python3 -B verif/review-submission/recount.py on the reviewed tree."""
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def rows(path, delim="\t"):
    with (ROOT / path).open(encoding="utf8") as f:
        return list(csv.reader(f, delimiter=delim))


def read(path):
    return (ROOT / path).read_text(encoding="utf8")


def table(path):
    for n, line in enumerate(read(path).splitlines(), 1):
        if line.startswith("|"):
            yield n, [s.strip() for s in line.strip("|").split("|")]


# Reports are fixed to the review commit. These are source table line numbers,
# not headings or totals. Join repeated roles under a single name.
p = dict(table("docs/protocols.md"))
wires, devices, early, last, invented = {}, {}, {}, {}, {}
groups = dict(wire=wires, device=devices, early=early, last=last, invented=invented)
for lo, hi in [(66, 80), (186, 192), (433, 439)]:
    for i in range(lo, hi+1):
        wires[p[i][0]] = (f"protocols.md:{i}", p[i][1])

aliases = {484:"SPI", 490:"Modbus", 491:"RC5", 492:"HDLC", 494:"LIN",
           496:"DALI", 498:"MDIO", 499:"DHT sensors", 501:"Wiegand",
           508:"HX711", 509:"ST7920", 510:"DMX512", 514:"USB, full speed",
           515:"Ethernet", 517:"CAN", 547:"WS2812", 548:"APA102", 550:"NEC",
           553:"Quadrature", 554:"HUB75", 555:"ST7789", 571:"SWD",
           573:"I2S", 574:"S/PDIF"}
for i in sorted(set(aliases) | {482,486,489,500,502,504,506,513,551,552,556}):
    wires[aliases.get(i, p[i][0])] = (f"protocols.md:{i}", p[i][1 if i < 530 else -1 if i < 570 else 3])
for i in range(433,440):
    wires[p[i][0]] = (f"protocols.md:{i}",p[i][1]+". "+p[i][3])
for i,scope in {
    482:"TX/RX, start, eight bits and stop",
    484:"Controller modes 0–3 (545), mode 0 target (485)",
    486:"Single controller 100/400 kHz, target, listener and stand-in (487–488)",
    490:"RTU TX, RX and device functions 3, 6, 16 and 22 (493)",
    494:"Header, listen and node reply (495)",
    496:"Lamp and controller, timed frames and queries (497), host commissioning",
    498:"Station, clauses 22 and 45, no PHY or read increment",
    499:"DHT22 sensor, DHT11 host (507)",
    500:"Repeating tag bits, no radio",
    501:"Reader and controller, explicit length",
    502:"Controller and small TAP with IDCODE, user register and BYPASS (503)",
    504:"Computer RX and keyboard TX (505)",
    506:"Master (549), DS2401 presence and READ ROM as device",
    508:"Host, 24-bit read and channel/gain selection",
    510:"TX and RX, also bridge to LED strip (511–512)",
    513:"Control endpoint zero only, computer simulated",
    514:"Same USB device program at another rate, keyboard option, misses some timings",
    515:"10 Mbit/s, limited buffering, host builds general ping replies",
    517:"Classical, separate programs for mixed IDs and partial error handling, no FD (518–519)"
}.items():
    name = aliases.get(i,p[i][0])
    assert name in wires
    wires[name] = (wires[name][0],scope)
for lo, hi in [(115,119), (211,225), (274,292)]:
    for i in range(lo, hi+1):
        name, bus, role, decoder, check = p[i]
        devices[name] = (f"protocols.md:{i}", f"{bus}, {role}. {check}")
replayed = set()
for prefix in ("targets","peripherals","reserves","devices"):
    for path in (ROOT/"verif/replay").glob(prefix+"-*.tsv"):
        for test, chips, clocks, verdict in rows(path):
            if verdict == "identical" and int(clocks):
                replayed.update(re.findall(r"\[([^\]]+)\]",test))
print("Device names in replay test parameters", len(devices.keys() & replayed))
# Independent reading of the decoder table. Ignore the logic analyser
# (it captures a UART), coalesce repeated controller and target rows.
sig = set()
for i in range(602,634):
    if i == 621:
        continue
    s = p[i][0]
    sig.add("RC5" if "RC5" in s else "NEC" if "NEC" in s else
            "SWD" if "Serial Wire" in s else s.split()[0].rstrip(","))
print("Decoded wire groups", len(sig))

h = Path("verif/heldout")
trace = rows(h/"final/replay.tsv")
assert len(set(t for t,*_ in trace)) == len(trace)
assert all(x[-1] == "identical" for x in trace)
print("Replay tests, instances, clocks, zero-clock rows",len(trace),
      sum(int(x[1]) for x in trace),sum(int(x[2]) for x in trace),
      sum(int(x[2]) == 0 for x in trace))
seen = {t.split("/")[3] for t,_,cycles,_ in trace if t.startswith("verif/heldout/") and int(cycles)}
titles = dict(zip(
    "tdm_audio mcs48 sda2506 t55xx maple_bus ieee488 flexray dcf77 avr_pdi ac97 caliper cec dsi em4305 ir_rc6 ir_sirc microwire miller morse pjdl qi rc_encode sae_j1850_vpw sdq seven_segment sle44xx stepper_motor swim tlc5620 usb_power_delivery epson xiaomi xmp humax_4phase iec mipi_rffe fsi pxx1".split(),
    "TDM audio|Intel 8048 bus|Siemens memory|T55xx radio tag|Sega Dreamcast|GPIB|FlexRay|DCF77 time|AVR PDI|AC’97 audio|Caliper|HDMI CEC|DSI lighting|EM4305 radio tag|Philips RC6|Sony SIRC|Microwire|Miller code|Morse|PJON|Qi charging|PT2262 remote|J1850 VPW|TI SDQ|7-segment|Chip card|Stepper motor|STM8 SWIM|TLC5620 DAC|USB-C power|Epson remote|Xiaomi remote|XMP remote|Humax remote|Commodore IEC|MIPI RFFE|FSI|PXX1 radio".split("|")))
scope_by_code = dict(zip(titles, """Clock, TX and RX, 1–8 channels
Processor-side program-memory fetch
Memory controller read, erase and write
Fixed length reader downlink only
Maple packets both ways and reset
Controller and talker, including polls
Frame TX, one channel, host header CRC, no bus scheduling
One minute, logic level only
Programmer, replies from model
Two instances for codec and controller
Converted positions only, original scale still wrong
Initiator and acknowledging follower
One brightness byte TX
Reader command modulation, no RF
Carrier and envelope TX
12/15/20-bit TX with hold
Controller only
TX, decoder lacks first edge
Keyed text TX
Fast PJDL mode, both ends
Switched load packets only, no power
Encoder symbols TX
TX with short and long headers
Host and memory, no EPROM pulse
Closed 9 passes, tutorial open 9 gives q
SLE 4432/4442 reader
Logic steps, direction and mode
Tool side, entry, memory and reset
DAC command words
Capabilities and GoodCRC, no power switching
IR TX, regrouped press and release
IR TX, regrouped frames
IR TX, toggle and check digits
IR TX, regrouped toggle frames
LISTEN, SECOND, three bytes with EOI
One slave and register
Established link, absolute byte write
Normal eight-channel TX, closing flag warning for ID 62""".splitlines(), strict=True))
for suffix in ("","-2","-3","-4","-4b"):
    file = f"held-out{suffix}.md"
    full = 0
    for i,r in table("docs/"+file):
        if suffix.startswith("-4"):
            match = re.search(r"runs4b?/([^/]+)/REPORT.md",r[0])
        else:
            match = re.fullmatch(r"\x60([a-z0-9_-]+)\x60",r[0])
        if not match or not any("**" in c for c in r[1:3]):
            continue
        code = match[1]
        blind = "**Speaks it**" in r[1:3]
        full += blind
        if code in ("am230x","em4100"):  # already in wire table
            continue
        if blind or code in ("seven_segment","caliper","epson","xiaomi","humax_4phase","pxx1"):
            assert code in seen
            early[titles[code]] = (f"{file}:{i}", code + (" blind" if blind else " retry")
                                   + ". "+scope_by_code[code])
    print(file, "blind full",full)

def records(path):
    return {x["name"]:x for x in map(json.loads,read(h/path).splitlines())}


first = records("results5.jsonl")
second = records("second5/results5_second.jsonl")
# Key splitting for regency_fan was disallowed. See review5/regency.txt.
for direction in ("send","receive"):
    print("Blind",direction,sum(row[direction+"_strict"] and name!="regency_fan"
                               for name,row in first.items()))
labels = "Acurite|Alecto V1|Ambient Weather|Bresser|Companion WTR001|Cotech 36-7959|Esperanza EWS|Esun EN2053|Fine Offset WH2|Funkbus|GT-WT-02|LaCrosse TX|Martec MPLCD|Maverick ET-73x|Missil ML0757|Opus XT300|Philips AJ3650|PowerSmart|Prologue|Regency|Rubicson|WL-TH6R|Springfield|TFA Twin Plus|Thermor|TR-502MSV|TS-FT002|Vion C6500|Hyundai WS|WT0124|WT450".split("|")
for i,label in enumerate(labels,498):
    k = dict(table("docs/held-out-5.md"))[i][0].strip(chr(96))
    rec = second.get(k,first[k])
    for d in ("send","receive"):
        assert rec[d+"_strict"] and len(rec[d])==3
        assert all(t["program"]["strict"] and not t["control"]["strict"] for t in rec[d])
    last[label] = (f"held-out-5.md:{i}",k+(" retry" if k in second else " blind")
                   + (", short pulse removed" if k in {"acurite_th","gt_wt_02","esun_en2053"} else ""))
assert {s[1].split()[0] for s in last.values()} == first.keys()

rule = {r[0][1:3]:r[1] for _,r in table("verif/invented/review/REVIEW.md")
        if r[0].startswith("[") and r[1] in ("KEEPS","BREAKS","UNCLEAR")}
reason = {r[0][1:3]:r[3] for _,r in table("verif/invented/review/REVIEW.md")
          if r[0].startswith("[") and r[1] in ("BREAKS","UNCLEAR")}
extra = {n for n,run,mode,result in rows("verif/invented/extra.tsv")
         if mode=="as delivered" and result!="pass"}
runs = rows("verif/invented/results.tsv")
for n,name,level,score,host,*batch in runs:
    assert score=="PASS" and batch==["pass"]*5
    assert name in read("docs/invented.md").split("## The forty")[1].split("##")[0]
    invented[name] = ("results.tsv #"+n, host+" "+rule[n]+(" IRQ setup fails" if n in extra else "")
                      + (" — "+reason[n] if n in reason else ""))
print("Scored runs, requests, autonomous", sum(r.count("pass") for r in runs),
      40*sum(r.count("pass") for r in runs),sum(r[4]=="alone" for r in runs))
print("Processor review",Counter(rule.values()),"IRQ failures",sorted(extra))

catalogue = read("docs/everything.md").split("\n## ")[1:]
with (HERE/"inventory.tsv").open("w",encoding="utf8") as out:
    writer = csv.writer(out,delimiter="\t",lineterminator="\n")
    writer.writerow(["group","rank","name","sample","source","scope or result","count"])
    assert len(groups)==len(catalogue)
    for (g,group),part in zip(groups.items(),catalogue):
        public = re.findall(r"^\| \[(.*?)\]\(",part,re.M)
        assert Counter(public)==Counter(group.keys()),(g,set(public)^set(group))
        print(g,len(group))
        for idx,name in enumerate(sorted(group,key=str.casefold)):
            source,scope=group[name]
            keep = name not in {"Caliper","7-segment","USB, full speed"}
            if g=="invented":
                keep = "KEEPS" in scope and "IRQ" not in scope
            writer.writerow([g,idx+1,name,"yes" if idx%10==0 else "",source,
                             re.sub(r"\[(.*?)\]\(.*?\)",r"\1",scope),int(keep)])
counts = rows(HERE/"inventory.tsv")[1:]
items = json.loads(read("web/front/protocols.json"))["items"]
assert Counter(x["name"] for x in items)==Counter(row[2] for row in counts)
print("Catalogue, narrower count",len(counts),sum(int(r[-1]) for r in counts))

m = Path("verif/mutation/final")
results = rows(m/"results.tsv")[1:]
verdicts = {edit:v for edit,v,by in results}
sys.path.insert(0,str(ROOT/m))
import batches
groups = batches.batches()
assert Counter(e for group in groups for e in group)==Counter(verdicts.keys())
proofs = dict(rows(m/"proofs.tsv"))
raw = rows(m/"raw.tsv")
assert set(groups[0])==verdicts.keys()-{edit for _,edit,_ in raw}
print("First batch",Counter(v for e,v,by in results if e in groups[0]))
assert len(verdicts)==len(results) and len({edit for _,edit,_ in raw})==len(raw)
for _,edit,status in raw:
    expect = ("does not build" if status.startswith("invalid") else
              "harmless, proven" if status=="survived" else "caught")
    assert verdicts[edit]==expect
    assert (edit in proofs)==(status=="survived")
print("Raw, separate first batch, proofs in raw",len(raw),len(results)-len(raw),len(proofs))
print("Final",Counter("caught" if v.startswith("caught") else v for v in verdicts.values()))
print("Recording results",Counter(r[5] for r in rows("verif/real/followup/comparison.tsv")[1:] if r[3]=="hardware"))
print("SDF passes by corner", [sum(r[i]=="PASS" for r in rows(
    "flow/reports/final-chip-52417529541-pins.csv",",")[1:]) for i in (1,2,3)])
silicon = ROOT/"verif/silicon"
total=0
for glob in ("machines-20*", "second-202*", "third-20*", "pio_refill-20*", "*/readings-20*"):
    for path in sorted(silicon.glob(glob)):
        cases=defaultdict(list)
        for line in path.read_text().splitlines():
            if re.match(r"^\d+ [01] ",line):
                key,run,value=line.split(" ",2)
                cases[key].append(value)
        assert all(len(a)==2 for a in cases.values())
        print("  different raw repeats",sum(a[0]!=a[1] for a in cases.values()))
        print(path.relative_to(silicon),len(cases))
        total+=len(cases)
print("Paired readings, controls excluded",total)
