# SPDX-License-Identifier: Apache-2.0
"""Survey the later fourth-round sources without checking out another branch."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from survey import Inventory, ROOT, decode, require

REF="d369219d12dfeaa5d33544c8aad8f9f680310ed1"


def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT)


def read():
    files=git("ls-tree","--full-tree","-r","--name-only",REF,"--",
              "verif/heldout/runs4","verif/heldout/runs4b").decode().splitlines()
    inv=Inventory()
    with TemporaryDirectory() as tmp:
        for name in files:
            if name.endswith(".pio"):
                decode(Path(tmp)/"program.pio",inv,name,git("show",REF+":"+name))
    result=inv.result()
    require(result["files"]==result["double_checked_files"]==7,"Wrong assembled file count")
    require(result["programs"]==21 and result["instructions"]==409,"Different programs")
    require(result["side_programs"]==8 and result["waits"]==[],"Different IRQ WAIT census")
    return result


if __name__=="__main__":
    print(json.dumps(read(),indent=2))
