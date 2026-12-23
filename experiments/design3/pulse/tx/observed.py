# SPDX-License-Identifier: Apache-2.0
"""Check annotations as a separate observation from the pulse measurements."""
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import PIPE, run

from read_pins import HELLO, PERIOD, compare_core, inspect, sources
from read_wire import need, parse

EVIDENCE = Path(__file__).resolve().parent/"evidence"
CORE = EVIDENCE/"core"
SAMPLES = tuple(str(model)+tail for model in HELLO for tail in ("","-bad"))


def annotate(exe, stream):
    """Start a new unmodified adapter process per wire record."""
    base = exe.resolve().parent
    decoders = base/"dsview/libsigrokdecode4DSL/decoders"
    need(decoders.is_dir(),"Decoder path")
    task = run([str(exe.resolve()),str(decoders),"pxx1","pxx1","48000000"],
               input=stream,check=True,stdout=PIPE)
    need(task.stdout,"Empty decoder output")
    return task.stdout


def fields(record, start=0, stop=None):
    rows = []
    for line in record.decode("ascii").splitlines():
        a,b,k,name = line.split("\t",3)
        if int(a)>=start and (stop is None or int(a)<stop):
            rows.append((int(a)-start,int(b)-start,int(k),name))
    return rows


def reading(rows):
    ids = [(a,b,v) for a,b,k,v in rows if k==4]
    need(len(ids)==1,"Expected one model annotation")
    match = re.fullmatch(r"Model ID: (\d+)",ids[0][-1])
    need(match is not None, "ID format")
    return int(match[1])


def require_model(rows, requested):
    actual = reading(rows)
    need(actual==requested,f"Model ID {actual} differs from {requested}")


def check_fields(rows, item):
    """The last pulse may have no next edge to delimit it for the external reader."""
    a = item["first"]
    need([r for r in rows if r[2:]==(3,"Start Header")]==[(a,a+8448,3,"Start Header")],
         "Opening flag")
    need([r[0] for r in rows if r[2]==4]==[a+8448],"Model not in first field")
    require_model(rows,item["model"])
    need([v for _,_,k,v in rows if k==19]==["CRC: 0x"+item["check"].upper()],
         "Different check bytes")
    if item["valid"]:
        channels = [v for _,_,k,v in rows if k==11]
        need(len(channels)==1 and channels[0].startswith("Channels (1-8): [") and channels[0].endswith("]"),
             "Channels field")
        need([int(n) for n in channels[0].split("[")[1][:-1].split()]==item["channels"],
             "Different channels")
    # The reference stuffs after a fifth one even at the end of the CRC.
    # Keep the decoder disagreement, including the raw byte it reported.
    final = item["pulses"]-9 in item["inserted"]
    headers = [v for _,_,k,v in rows if k==3][1:]
    if final:
        need(headers==["Header error"] and
             (item["end"]-9216,item["end"]-768,0,"3F") in rows,"Final-bit disagreement changed")
    else:
        need(headers in ([],["Stop Header"]),"Unexpected closing annotation")
    return headers


def core(key):
    raw = decompress((CORE/(key+".bin.gz")).read_bytes())
    meta = json.loads((CORE/(key+".json")).read_bytes())
    need(len(raw)+meta["first_input"]==meta["clocks"] and meta["rate"]==48000000,
         "Core length or frequency")
    need(meta["wire"]==sha256(raw).hexdigest(),"Core hash")
    item = parse(raw)
    need(meta["received"]==item and meta["changed"]!=item["valid"],"Core capture")
    return raw,meta


def package(name):
    path = EVIDENCE/name
    raw,description = sources(path)
    plan = json.loads(description)
    report,wave = inspect(raw,plan)
    need(report==json.loads((path/"receipt.json").read_bytes()),"Receipt")
    if name in ("clean","changed"):
        compare_core(CORE,report["frames"],wave,name=="changed")
    need(len(wave)==len(report["frames"])*PERIOD, "Period")
    return wave,plan,report
