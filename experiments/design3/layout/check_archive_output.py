# SPDX-License-Identifier: Apache-2.0
"""Run the joined output path of the stopped-build reader on a small fixture."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import review_saved as reader


def test_build_and_iteration_summary(tmp_path,monkeypatch,capsys):
    log=Path(__file__).resolve().parent/"routing/e1-49-ndr-none-probe2.log.gz"
    raw=gzip.decompress(log.read_bytes())
    rows=[]
    for i,part in enumerate(("reports","diagnostics"),1):
        name="d3-e1-49-"+part
        archive=tmp_path/(name+".zip")
        with ZipFile(archive,"x") as z:
            z.writestr("stage.txt","fixture\n")
            z.writestr("flow.log",raw)
        rows.append(dict(folder=name,name=name,id=i,run=1,head="a"*40,
                         bytes=archive.stat().st_size,sha256=sha256(archive.read_bytes()).hexdigest()))
    # The existing full-input readers have their own tests. Here keep a real
    # pair of ZIPs and test their handover into the two output summaries.
    monkeypatch.setattr(reader.partial_grt,"read",lambda a,b:dict(version="fixture"))
    monkeypatch.setattr(reader.explore,"inspect_reports",lambda p:dict(requested=49))
    checked=[]
    monkeypatch.setattr(reader,"check_physical_progress",lambda p:checked.append(p.name))
    reader.inspect({"archives":rows},tmp_path,False)
    records={line.split(" ",1)[0]:line.split(" ",1)[1] for line in capsys.readouterr().out.splitlines()}
    assert json.loads(records["BUILD"])=={"requested":49}
    assert json.loads(records["ROUTER"])==dict(archives=rows,version="fixture")
    step,=json.loads(records["ITERATIONS"])
    assert step["completed"]==3 and step["last"]==36658 and step["elapsed"]==8033
    assert checked==["d3-e1-49-reports"]
