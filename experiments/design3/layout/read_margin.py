# SPDX-License-Identifier: Apache-2.0
"""Bind a guide estimate to both native logs and the verified input archives."""
from argparse import ArgumentParser
from decimal import Decimal
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from guide_margin import sample, records
from reopen import archives
from restore import digest, load, one, require
from routing import budget, mid, repair_cells


def verify(receipt, manifest, cache, fetch):
    profile = load(receipt)
    name = "d3-guide-estimate"
    keys = ("run","job","id","head","sha256","bytes")
    row = {k:profile[k] for k in keys}
    row.update(name=name,folder=name)
    with TemporaryDirectory() as root:
        stage = Path(root)/"check"
        archives.restore([row],stage,[],cache,fetch)
        folder = one(stage,"inputs.json").parent
        require(records(load(folder/"inputs.json"))==records(load(manifest)),"Different guide inputs")
        require(digest(folder/"query.tcl")==budget.QUERIES["3.2"],"Different resizer commands")
        cases = profile["estimates"]
        require(len(cases)==2 and cases[0]["before"]==cases[1]["before"] and
                cases[0]["odb"]==cases[1]["odb"] and cases[0]["profile"]==cases[1]["profile"],
                "Different control input")
        changes = []
        for goal,entry in zip(("0.25","0.35"),cases,strict=True):
            require(load(folder/(goal+".json"))==entry and
                    (entry["setup_target_ns"],entry["hold_target_ns"])==(3.2,float(goal)),
                    "Different target")
            data = gzip.decompress((folder/(goal+".log.gz")).read_bytes())
            require(mid.digest(data)==entry["log_sha256"],"Changed log")
            for phase in ("before","after"):
                require(entry[phase]==sample(data.decode(),phase),"Changed sample")
            _,after = [line.split()[1:] for line in data.decode().splitlines() if line.startswith("Cells ")]
            changes.append({k:int(n) for k,n in zip(after[::2],after[1::2],strict=True)})
        old,new = changes
        total = {k:new.get(k,0)-old.get(k,0) for k in set(old)|set(new)}
        total = {k:v for k,v in total.items() if v}
        count = cases[1]["after"]["delays"]-cases[0]["after"]["delays"]
        require(total=={repair_cells.HOLD:count},"Additional gate changes")
        area = Decimal(cases[1]["added_area_um2"])-Decimal(cases[0]["added_area_um2"])
        require(area==count*9*repair_cells.SITE,"Different delay cell area")
        print("Verified both logs, 16000 sampled slacks per case and additional delays",count,area)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("receipt",type=Path)
    p.add_argument("manifest",type=Path)
    p.add_argument("--cache",type=Path,default=Path.cwd())
    p.add_argument("--fetch",action="store_true")
    a=p.parse_args()
    verify(a.receipt,a.manifest,a.cache,a.fetch)
