# SPDX-License-Identifier: Apache-2.0
"""Read any remaining periodic DRT reports from the exact build image after a stop."""
from argparse import ArgumentParser
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import stat
import sys
import tarfile


NAME = re.compile(r"([A-Za-z0-9_]+)\.drc-([1-9]\d*)\.rpt")


def folders(root, pattern):
    for child in sorted(root.iterdir()):
        if re.fullmatch(pattern, child.name):
            if not stat.S_ISDIR(child.lstat().st_mode):
                raise ValueError("Not a build directory")
            yield child


def routes(root):
    for project in folders(root, r"\d+-project-repairrouting"):
        for scratch in folders(project, r"tmp[a-zA-Z0-9_-]+"):
            for runs in folders(scratch, "runs"):
                for trial in folders(runs, "wokwi"):
                    for step in folders(trial, "01-openroad-detailedrouting"):
                        yield "probe", step
    for step in folders(root, r"\d+-openroad-detailedrouting"):
        yield "outer", step


def add(archive, name, data):
    item = tarfile.TarInfo(name)
    item.size = len(data)
    archive.addfile(item, io.BytesIO(data))


def save(root, output):
    """Copy raw diagnostics. A stop can leave an incomplete last file."""
    result = {}
    with tarfile.open(fileobj=output, mode="w|gz") as archive:
        for stage, step in routes(root):
            for attempt in folders(step, r"drt-run-\d+"):
                for path in sorted(attempt.iterdir()):
                    m = NAME.fullmatch(path.name)
                    if not m:
                        continue
                    if not stat.S_ISREG(path.lstat().st_mode):
                        raise ValueError("Not an iteration report file")
                    key = f"{stage}/{attempt.name}/{path.name}"
                    if key in result:
                        raise ValueError("More than one input for "+key)
                    data = path.read_bytes()
                    result[key] = dict(source=path.relative_to(root).as_posix(),
                                       iteration=int(m[2]), size=len(data),
                                       sha256=sha256(data).hexdigest())
                    add(archive, key, data)
        add(archive, "index.json", (json.dumps(result, indent=2)+"\n").encode())
    return result


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path, help="Only the run's own runs/wokwi directory")
    reports = save(p.parse_args().root, sys.stdout.buffer)
    print("Periodic reports still present", len(reports), file=sys.stderr)
