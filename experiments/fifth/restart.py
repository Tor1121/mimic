# SPDX-License-Identifier: Apache-2.0
"""Reuse only the completed pre-CTS steps of an identical fresh build."""
import json
import os
from pathlib import Path
import shutil
import sys

old, new = (Path(s).resolve() for s in sys.argv[1:])
run = Path("runs/wokwi")
dest = new / run
if any(dest.iterdir()) or old == new:
    raise ValueError("Expected a fresh run directory")
for path in ("source.sha256", "src/config_merged.json", "verif/layout/repair.py"):
    if (old/path).read_bytes() != (new/path).read_bytes():
        raise ValueError(f"Different inputs at {path}")
for path in (old/run).glob("[0-9]*-*"):
    if int(path.name.split("-")[0]) > 36:
        continue
    shutil.copytree(path, dest/path.name, copy_function=os.link)
    for f in (dest/path.name).glob("*.json"):
        if f.name not in ("state_in.json", "state_out.json", "config.json"):
            continue
        text = f.read_text().replace(str(old)+"/", str(new)+"/")
        tmp = f.with_suffix(".new")
        tmp.write_text(text)
        tmp.replace(f)
state = dest/"36-openroad-detailedplacement/state_out.json"
for key, path in json.loads(state.read_bytes()).items():
    if key == "metrics":
        continue
    for ref in path.values() if isinstance(path, dict) else [path]:
        if not Path(ref).is_file():
            raise ValueError(ref)
