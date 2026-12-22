# SPDX-License-Identifier: Apache-2.0
"""Emit an offline reading table using the same source as the selection page."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

from compare import LAB, measurements, require

LEDGER=LAB/"pico/measured/rows.tsv"


def render():
    counts=measurements(LEDGER)
    data=LEDGER.read_bytes()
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
    require(table.count("@@TABLE@@")==table.count("@@SHA@@")==1,"Template")
    return table.replace("@@SHA@@",counts["sha256"]).replace(
        "@@TABLE@@",json.dumps(text,ensure_ascii=True).replace("<",r"\u003c"))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.parse_args().output.write_text(render())
