# SPDX-License-Identifier: Apache-2.0
"""Run under dev4 openroad -python. Compare both planners to the real step output."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile

import odb


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


class OriginalAccess:
    """Supply the old database accessor only in this independent reference run."""
    def __init__(self,block,db):
        self.block,self.database=block,db

    def getDb(self):
        return self.database

    def __getattr__(self,name):
        return getattr(self.block,name)


def check(directory):
    before=Path(json.loads((directory/"state_in.json").read_text())["odb"])
    after=Path(json.loads((directory/"state_out.json").read_text())["odb"])
    data=dict(input_odb=sha(before),actual_odb=sha(after))
    for tag,expected in [("original","9da3023ce52425440c76007128e79e48a0826af9dc2309d220415d3052b40065"),
                         ("adapted","bd8c1270abc131885a434e77f1e3709062c1809b6357392772737893671ad89d")]:
        source=Path(os.environ[tag.upper()+"_PLANNER"])
        if sha(source)!=expected:
            raise ValueError("Different planner "+tag)
        module={"__name__":"check_"+tag}
        exec(compile(source.read_bytes(),str(source),"exec"),module)
        db=odb.dbDatabase.create()
        odb.read_db(db,str(before))
        block=db.getChip().getBlock()
        if block.getTech().this!=db.getTech().this:
            raise ValueError("Different technology objects")
        target=OriginalAccess(block,db) if tag=="original" else block
        log=io.StringIO()
        with contextlib.redirect_stdout(log):
            module["detour"](target)
        with tempfile.TemporaryDirectory() as tmp:
            result=Path(tmp)/"review.odb"
            odb.write_db(db,str(result))
            data[tag]=dict(script=expected,odb=sha(result),actions=log.getvalue().splitlines())
        odb.dbDatabase.destroy(db)
        if data[tag]["odb"]!=data["actual_odb"]:
            raise ValueError("Guide database differs for "+tag)
    if data["original"]["actions"]!=data["adapted"]["actions"]:
        raise ValueError("Planner log differs")
    return data


print(json.dumps(check(Path(os.environ["GUIDE_STEP"])),indent=2))
