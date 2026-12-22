# SPDX-License-Identifier: Apache-2.0
"""Emit an offline reading table using the same source as the selection page."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re

from compare import LAB, current_measurements, measurements, require

LEDGER=LAB/"pico/measured/rows.tsv"
CURRENT=LEDGER.with_name("all.tsv")


def render(*, current=False):
    source=CURRENT if current else LEDGER
    counts=current_measurements() if current else measurements(source)
    data=source.read_bytes()
    require(counts["sha256"]==sha256(data).hexdigest(),"Ledger changed while reading")
    text=data.decode()
    lines=text.splitlines()
    require(lines[0].split("\t")==["source","probe","row","prior","alternative","pico",
                                   "main","candidate-A","C2","E1","D2","different",
                                   "host_idle","evidence"],"Changed columns")
    for line in lines[1:]:
        row=line.split("\t")
        require(len(row)==14 and row[6]==row[7],"Reference values differ")
    table=Path(__file__).with_name("board.html.in").read_text()
    table=re.sub(r"@@D3Y@@(.*?)@@END@@", r"\1" if current else "", table, flags=re.S)
    values=dict(TOTAL=counts["total"], OBS=counts["observations"], FILE=source.name,
                PRINTED=sum(row.endswith("\tprintout") for row in lines[1:]),
                SIZE=623+counts["followup"], NUMBER="three" if current else "two",
                GROUP="Three" if current else "Two")
    for key,value in values.items():
        table=table.replace("@@"+key+"@@",str(value))
    require(table.count("@@TABLE@@")==table.count("@@SHA@@")==1,"Template")
    require(table.count("@@")==4,"Unknown placeholder")
    return table.replace("@@SHA@@",counts["sha256"]).replace(
        "@@TABLE@@",json.dumps(text,ensure_ascii=True).replace("<",r"\u003c"))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--current",action="store_true",help="Include all 92 follow-up observations")
    a=p.parse_args()
    a.output.write_text(render(current=a.current))
