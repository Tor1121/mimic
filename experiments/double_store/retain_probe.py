# SPDX-License-Identifier: Apache-2.0
"""Keep transient reports from one running layout, separated from final evidence.

Start inside the layout container at the build root. The repair step
removes its temporary route even on failure. Hard links preserve writes
to an open file without making a second copy of every growing log.
"""
import os
from pathlib import Path
import time


def retain(run, out):
    out.mkdir()
    seen = {}
    while True:
        repair = list(run.glob("*-project-repairrouting"))
        for step in repair:
            for scratch in step.glob("tmp*/runs/wokwi"):
                for src in scratch.rglob("*"):
                    if src.suffix not in {".log", ".rpt", ".json", ".txt", ".sdc"} or src.is_symlink():
                        continue
                    try:
                        if not src.is_file():
                            continue
                        inode = src.stat().st_ino
                        if seen.get(src) == inode:
                            continue
                        dst = out / src.relative_to(step)
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        if dst.exists():
                            dst = dst.with_name(f"{dst.name}.{inode}")
                        os.link(src, dst)
                        seen[src] = inode
                    except FileNotFoundError:
                        # Temporary files can disappear during the scan.
                        continue
        if (Path("exit.code").exists() or
                any((step / "state_out.json").exists() for step in repair)):
            break
        time.sleep(3)


if __name__ == "__main__":
    retain(Path("runs/wokwi"), Path("provisional-reports"))
