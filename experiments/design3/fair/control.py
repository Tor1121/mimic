# SPDX-License-Identifier: Apache-2.0
"""Extract the original 46% control's intermediate reports, without a rebuild."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import zipfile

RUN = 50691903293
ARTIFACT = 17411790100
CHECKSUM = "b718d957a9fd20f76c6a7c802dc3c63543dfd70a1904ba089efeb429d86f5fb5"
COMMIT = "33cdce2e3d9819edf98f3d61df03607b8c1d1d65"
SOURCE = "9ee3be291a15e3c1265f8ba729b41dde86263eca"
PLACED = "46-openroad-stamidpnr-3"
TRIAL = "47-project-repairrouting"
RUN_FILES = (
    "06-yosys-synthesis/state_out.json",
    "30-openroad-globalplacement/state_out.json",
    PLACED + "/state_out.json",
    TRIAL + "/state_in.json",
    TRIAL + "/trial-metrics.json",
    "final/metrics.json",
)
OPTIONAL = ("resolved.json", "config.json", "30-openroad-globalplacement/config.json",
            PLACED + "/config.json", TRIAL + "/config.json")


def filehash(f):
    h = sha256()
    while block := f.read(1024*512):
        h.update(block)
    return h.hexdigest()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def extract(archive, out):
    """Copy a fixed set of JSON entries. Never replay archive paths on disk."""
    hashes, paths = {}, {}
    with zipfile.ZipFile(archive) as z:
        for member in z.infolist():
            parts = PurePosixPath(member.filename).parts
            if len(parts) < 2:
                continue
            # Hash all source and run inputs. Keep only JSON.
            if parts[-2] == "src":
                name = "src/" + parts[-1]
                save = name == "src/config_merged.json"
                if not save and not name.endswith((".v", ".vh", ".tcl", ".sdc")):
                    continue
            elif "wokwi" in parts:
                name = "/".join(parts[parts.index("wokwi")+1:])
                save = name in RUN_FILES + OPTIONAL
                if not save and not (name.startswith("45-openroad-resizertimingpostgrt/")
                                     and name.endswith((".odb", ".nl.v", ".def"))):
                    continue
            else:
                continue
            require(name not in hashes, "Duplicate entry for " + name)
            paths[name] = member.filename
            with z.open(member) as f:
                if save:
                    require(member.file_size < 2**23, "Oversized report")
                    data = f.read()
                    require(isinstance(json.loads(data), dict), "Expected a JSON object")
                    dst = out / name
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    with dst.open("xb") as dest:
                        dest.write(data)
                    hashes[name] = sha256(data).hexdigest()
                else:
                    hashes[name] = filehash(f)
        missing = set(RUN_FILES) - hashes.keys()
        if missing:
            raise ValueError(f"Missing {sorted(missing)}, first entries {z.namelist()[:5]}")
    return {"digests": hashes, "entries": paths}


def thin(archive, out):
    with archive.open("rb") as f:
        require(filehash(f) == CHECKSUM, "Different input archive")
    out.mkdir()
    result = dict(run=RUN, artifact=ARTIFACT, checksum=CHECKSUM, commit=COMMIT, src=SOURCE,
                  **extract(archive, out))
    (out / "control.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    thin(args.archive, args.out)
