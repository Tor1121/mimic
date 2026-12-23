# SPDX-License-Identifier: Apache-2.0
"""Preserve the inputs of a live step and verify each byte after compression."""
from argparse import ArgumentParser
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
import tarfile


def paths(value):
    if isinstance(value, str):
        yield Path(value)
    elif isinstance(value, list):
        for item in value:
            yield from paths(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from paths(item)
    elif value is not None:
        raise ValueError(value)


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def checkpoint(work, step, out):
    run = work / "chip/runs/wokwi"
    target, = run.glob(f"{step:02d}-*")
    previous, = run.glob(f"{step-1:02d}-*")
    before, after = previous / "state_out.json", target / "state_in.json"
    if before.read_bytes() != after.read_bytes():
        raise ValueError("State transition does not match")
    data = json.loads(after.read_bytes())
    data.pop("metrics")
    files = {before, after, run / "resolved.json", target / "config.json",
             work / "evidence/identity.json", work / "evidence/source.sha256",
             work / "chip/src/config_merged.json", *paths(data)}
    manifest = {str(path.relative_to(work)): digest(path) for path in sorted(files)}
    out.mkdir()
    archive = out / "restart.tar.zst"
    subprocess.run(["tar", "--zstd", "-cf", archive, "-C", work, *manifest], check=True)
    with subprocess.Popen(["zstd", "-dc", archive], stdout=subprocess.PIPE) as proc:
        check = {}
        with tarfile.open(fileobj=proc.stdout, mode="r|") as tar:
            for obj in tar:
                with tar.extractfile(obj) as stream:
                    check[obj.name] = file_digest(stream, "sha256").hexdigest()
        proc.stdout.read()
    if proc.returncode or check != manifest:
        raise ValueError("Archive failed readback")
    receipt = dict(step=target.name, archive=digest(archive), files=manifest)
    (out / "manifest.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(target.name, len(files), "verified files", receipt["archive"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("step", type=int)
    parser.add_argument("out", type=Path)
    a = parser.parse_args()
    checkpoint(a.work.resolve(), a.step, a.out.resolve())
