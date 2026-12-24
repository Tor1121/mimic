# SPDX-License-Identifier: Apache-2.0
"""Read all six dual-package trials and compare the actual serial streams to the lessons."""
from argparse import ArgumentParser
import json
from pathlib import Path
from random import Random

import chain
from observe import ORDER, digest, expect


def decoder(outputs):
    """Read each serial wire independently. No SPI times, addresses or expected data."""
    events=[]
    for lane in range(4):
        bits=[(v>>lane)&1 for v in outputs]
        expect(bits and bits[0] and bits[-1],"line not idle")
        i=0
        while i<len(bits):
            if bits[i]:
                i+=1
                continue
            frame=bits[i:i+40]
            expect(len(frame)==40 and frame[0]==0 and frame[-1]==1,"framing")
            expect(all(len(set(frame[j:j+4]))==1 for j in range(0,40,4)),"partial bit")
            data=sum(frame[4+4*bit]<<bit for bit in range(8))
            events.append([i,lane,data])
            i+=40
    return sorted(events)


def expected(mode):
    rng=Random(120 if mode=="new" else 119)
    payload={k:[rng.randrange(256) for _ in range((k-1)%3+1)] for k in range(1,16)}
    order=ORDER.copy()
    if mode=="key":
        order[order.index(7)]=3
    for j,k in enumerate(order):
        sent=payload[k].copy()
        if k==7:
            if mode=="lesson":
                sent[0]^=16
            if mode=="missing-clock":
                sent=[]
        received=sent.copy()
        if mode=="jumper" and j==ORDER.index(7):
            received[0]^=16
        yield k,(k-1)%4,sent,received


def verify(mode, result, observed):
    spec=list(expected(mode))
    expect(result["writes"]==[174,58] and result["clocks"]==55580 and result["plug"]==41264,
           "unexpected boot cost")
    expect(result["order"]==[k for k,*_ in spec],"wrong queries")
    serial=[]
    for order, (k,lane,payload,arrived) in enumerate(spec):
        for side,expected_data in (("sent",payload),("received",arrived)):
            packet=result[side][order]
            expect(packet[2]==0xa6+16*lane,"wrong serial destination")
            expect([byte for t,byte in packet[3]]==expected_data,"wrong SPI contents")
            expect(packet[4]==int(mode=="missing-clock" and k==7),"odd nibble")
        serial.extend([[lane,b] for b in arrived])
    frames=decoder(observed)
    expect([e[1:] for e in frames]==serial,"wrong serial contents")
    expect(frames==result["serial"],"wrong serial timing")
    return frames


def collect(folder,mode):
    seq=(folder/(mode+".hex")).read_bytes()
    trace=(folder/(mode+".trace")).read_bytes()
    checked=json.loads(json.dumps(chain.audit(seq,trace)))
    expect(checked==json.loads((folder/(mode+".json")).read_bytes()),"stale result")
    expect(seq==chain.stimulus(chain.setup(),mode),"different input")
    levels=bytes(int(row.split()[-1],16)>>12&15 for row in trace.splitlines()[checked["plug"]:-1])
    frames=verify(mode,checked,levels)
    record={k:v for k,v in checked.items()
            if k in ("input_sha256","trace_sha256","words_sha256","outputs_sha256","upload_sha256")}
    record.update(frames=frames,by_line=[sum(e[1]==i for e in frames) for i in range(4)],
                  serial_sha256=digest(levels))
    return record


def compare(folder):
    rows={mode:collect(folder,mode) for mode in chain.MODES}
    expect(len({r["input_sha256"] for r in rows.values()})==6,"repeated input")
    expect(len({r["serial_sha256"] for r in rows.values()})==6,"repeated result")
    expect(len({r["upload_sha256"] for r in rows.values()})==1,"different uploads")
    baseline=rows["clean"]
    for mode,r in rows.items():
        expect((r["words_sha256"]==baseline["words_sha256"])==(mode in ("clean","key","jumper")),
               "unintended recording change")
        expect((r["outputs_sha256"]==baseline["outputs_sha256"])==(mode in ("clean","jumper")),
               "fault went the wrong way")
    direct=json.loads((Path(__file__).parent/"records.json").read_bytes())["w5-d3"]
    expect(direct["words"]==baseline["words_sha256"] and direct["pins"]==baseline["outputs_sha256"],
           "wrong direct reference")
    return dict(clocks=55580,service=41250,plug=41264,writes=[174,58],trials=rows)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--independent",type=Path,help="folder of the independent clean run")
    args=p.parse_args()
    record=compare(args.out)
    if args.independent:
        expect(collect(args.independent,"clean")==record["trials"]["clean"],"four-state mismatch")
    print(json.dumps(record,indent=2))
