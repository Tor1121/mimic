# SPDX-License-Identifier: Apache-2.0
"""Exercise the staged CLI with the dev4 reader and a block without getDb."""
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"design3/layout/guides"))
import check as db
import runtime

db.guard = runtime
block = db.block(db.ordinary())
reader = SimpleNamespace(block=block, tech=block.getDb().getTech())
del block.getDb
odb = db.FakeODB()
modules = {"odb": odb, "click": SimpleNamespace(command=lambda: lambda fn: fn),
           "reader": SimpleNamespace(click_odb=lambda fn: lambda: fn(reader))}
with patch.dict(sys.modules, modules):
    runpy.run_path(sys.argv[1], run_name="__main__")
if not odb.edits:
    raise ValueError("Reader did not reroute guides")
