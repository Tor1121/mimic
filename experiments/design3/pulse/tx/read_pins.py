# SPDX-License-Identifier: Apache-2.0
"""Check the captured package with no PIO assembler, model or driver."""
from argparse import ArgumentParser
from gzip import compress, decompress
from hashlib import sha256
import json
from pathlib import Path
import re

from read_wire import check_value, need, parse

PERIOD = 432000
HELLO = (55,22,62)


def line(data, bit):
    return data.translate(bytes((x>>bit)&1 for x in range(256)))


def serial(ui, uo):
    """Reassemble SPI in both directions, including idle and response timing."""
    need(set(ui) <= {0,1,2,4,6} and ui[:12]==b"\1"*12, "Port values")
    commands = []
    ready = 12
    for region in re.finditer(b"[^\x01]+", ui):
        a,b = region.span()
        need(a>=ready and (b-a)%64==0, "SPI byte count or quiet interval")
        tx,rx = bytearray(),bytearray()
        for start in range(a,b,64):
            x,y = 0,0
            for i in range(start,start+64,8):
                data = ui[i]&4
                need(ui[i:i+8]==bytes([data])*4+bytes([data+2])*4,"SCK or MOSI")
                x = (x<<1)|(data>>2)
                y = (y<<1)|((uo[i+4]>>3)&1)
            tx.append(x)
            rx.append(y)
        need(len(tx)==(3 if tx[0]==0x90 else 5),"SPI transaction size")
        need(tx[0]>=128 or not any(tx[1:]),"Read transaction")
        commands.append([a,tx.hex(),rx.hex()])
        ready = b+16
    need(commands and ready==len(ui), "SPI cutoff")
    return commands


def check_table(commands):
    pointer = [i for i,(_,tx,_) in enumerate(commands) if tx[:2]=="9b"]
    need(len(pointer)==1 and commands[pointer[0]][1]=="9b00000000","Store origin")
    rows = [(i,int.from_bytes(bytes.fromhex(tx[2:]),"little"))
            for i,(_,tx,_) in enumerate(commands) if tx[:2]=="9c"]
    need(len(rows)==512, "Table length")
    packed = bytearray()
    for n,(i,word) in enumerate(rows):
        need(i==pointer[0]+1+n,"Non-contiguous store write sequence")
        after,nibble = divmod(n,16)
        partial = (nibble<<(4*after)).to_bytes(16,"big")
        need(word==check_value(partial), f"Contribution {n}")
        packed += word.to_bytes(2,"little")
    return sha256(packed).hexdigest()


def strobe(pins):
    """Decode each positive strobe, checking the entire data setup and hold."""
    port = pins.translate(bytes(x&31 for x in range(256)))
    body = bytearray()
    for pos in range(32):
        a = pos*64
        nibble = port[a]&15
        need(port[a:a+64]==bytes([nibble])*8+bytes([16+nibble])*16+bytes([nibble])*40,
             f"Strobe {pos}")
        if pos%2:
            body[-1] |= nibble
        else:
            body.append(nibble<<4)
    need(not any(port[2048:]),"Input activity after message")
    return bytes(body)


def sources(folder):
    path = folder/"pins"
    if path.is_file():
        return path.read_bytes(),(folder/"plan.json").read_bytes()
    return tuple(decompress((folder/(name+".gz")).read_bytes()) for name in ("pins","plan.json"))


def inspect(raw, plan):
    need(type(plan["changed"]) is bool and type(plan["sweep"]) is bool
         and not (plan["sweep"] and plan["changed"]),"Mode")
    ids = tuple(range(1,64)) if plan["sweep"] else HELLO
    start,disconnect = plan["start"],plan["disconnected"]
    need(len(raw)==5*(start+PERIOD*len(ids)) and start==disconnect+768,"Clock count")
    pre = raw[:5*start]
    ui,uo,pins,data,oe = (pre[i::5] for i in range(5))
    cmds = serial(ui[:disconnect],uo)
    need(ui[disconnect:]==b"\1"*768 and cmds==plan["commands"],"SPI capture")
    need(cmds[0][1:]==["0c00000000","f000000000"] and cmds[-1][1]=="8007070000",
         "Expected filtered SPI and synchronous enable")
    table = check_table(cmds)
    edge = oe.find(224)
    need(edge>0 and not any(oe[:edge]) and oe[edge:]==bytes([224])*(start-edge),"Startup direction")
    need(pins[:edge]==bytes([32])*edge and pins[edge:]==data[edge:]
         and set(pins[edge:]) <= {32,96,160,224}, "Startup pulse or feedback")
    ready = line(uo,4)
    need(re.fullmatch(b"\0+\1+",ready) is not None,"Initial READY")
    front = []
    waves = bytearray()
    frames = []
    for j,(model,request) in enumerate(zip(ids,plan["frames"],strict=True)):
        offset = start+j*PERIOD
        section = raw[5*offset:5*(offset+PERIOD)]
        ui,uo,pins,data,oe = (section[i::5] for i in range(5))
        need(ui==b"\1"*PERIOD and oe==bytes([224])*PERIOD, "Port access or direction")
        need(pins.translate(bytes(x&224 for x in range(256)))==data, "Pad readback")
        source = strobe(pins)
        need(source.hex()==request and source[0]==model and not any(source[n] for n in (1,2,15)),
             "Source bytes")
        values = int.from_bytes(source[3:15],"little")
        channels = [(values>>(12*n))&4095 for n in range(8)]
        need(all(1<=x<=2046 for x in channels) if plan["sweep"] else channels==[1024]*8,
             "Input channels")
        wave = line(pins,5)
        item = parse(wave)
        need(item["check"]==f"{check_value(source):04x}","Check word on wire")
        need(item["valid"]!=plan["changed"], "Expected validity")
        want = "fedcba9876543210"*2 if plan["changed"] else request
        need(item["body"]==want,"Payload on wire")
        a,b = item["first"],item["end"]
        busy = line(uo,4)
        need(re.fullmatch(b"\1+\0+\1+",busy) is not None and
             2008<=busy.find(0)<=2048 and b-384<=busy.rfind(0)+1<=b, "READY interval")
        front.append(a)
        frames.append(item)
        waves.extend(wave)
    need(len(set(front))==1,"Off-period pulse train")
    if plan["sweep"]:
        need(frames[-1]["inserted"][-1]==frames[-1]["pulses"]-9,"Missing final stuffed bit")
    receipt = dict(cycles=len(raw)//5,rate=48000000,pins=sha256(raw).hexdigest(),
                   accesses=len(cmds),disconnected=disconnect,first_input=start,
                   first_enable=edge,first_ready=ready.index(1),table=table,
                   pulse=sha256(waves).hexdigest(),period=PERIOD,frames=frames)
    return receipt,bytes(waves)


def compare_core(folder, items, pulses, changed):
    """Compare every interval from first falling edge to the end of the last high."""
    need(len(items)==3, "Three original IDs")
    for j,(entry,model) in enumerate(zip(items,HELLO,strict=True)):
        stem = str(model)+("-bad" if changed else "")
        path = folder/(stem+".bin")
        original = path.read_bytes() if path.exists() else decompress((folder/(stem+".bin.gz")).read_bytes())
        info = parse(original)
        a,b = entry["first"],entry["end"]
        need(original[info["first"]:info["end"]]==pulses[j*PERIOD+a:j*PERIOD+b], "Core mismatch")


def write(path, data):
    with path.open("xb") as f:
        f.write(data)


def run(folder, saved=None, core=None, wire=None):
    raw,meta = sources(folder)
    plan = json.loads(meta)
    report,wave = inspect(raw,plan)
    if core:
        compare_core(core,report["frames"],wave,plan["changed"])
    if saved:
        saved.mkdir()
        for name,data in (("pins",raw),("plan.json",meta)):
            write(saved/(name+".gz"),compress(data,compresslevel=6,mtime=0))
        write(saved/"receipt.json",(json.dumps(report,indent=2)+"\n").encode())
    elif (folder/"receipt.json").exists():
        need(json.loads((folder/"receipt.json").read_bytes())==report,"Receipt changed")
    if wire:
        write(wire.with_suffix(".bin"),wave)
        write(wire.with_suffix(".json"),(json.dumps(report["frames"],indent=2)+"\n").encode())
    print({k:v for k,v in report.items() if k!="frames"})
    print(len(report["frames"]), "frames. First pulse at",report["frames"][0]["first"])


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--save",type=Path)
    p.add_argument("--core",type=Path)
    p.add_argument("--wire",type=Path)
    a=p.parse_args()
    run(a.folder,a.save,a.core,a.wire)
