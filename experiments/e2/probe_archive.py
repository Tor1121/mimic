# SPDX-License-Identifier: Apache-2.0
"""Stream the temporary, pre-repair routing state before the flow removes it."""
from argparse import ArgumentParser
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile


def paths(value):
    if isinstance(value, str):
        yield Path(value)
    elif isinstance(value, list):
        for sub in value:
            yield from paths(sub)
    elif isinstance(value, dict):
        for sub in value.values():
            yield from paths(sub)
    elif value is not None:
        raise ValueError("Unexpected path field")


def digest(p):
    with p.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def capture(chip):
    run = chip/"runs/wokwi"
    folder, = run.glob("*-project-repairrouting")
    step, = folder.glob("tmp*/runs/wokwi/01-openroad-detailedrouting")
    initial = step/"state_in.json"
    state = step/"state_out.json"
    guide = folder/"guides/state_out.json"
    if initial.read_bytes() != guide.read_bytes():
        raise ValueError("Guide handoff mismatch")
    data = json.loads(state.read_bytes())
    data.pop("metrics")
    if not Path(data["odb"]).is_relative_to(step):
        raise ValueError("Missing provisional database")
    files = {initial, state, guide, step/"config.json", step/"openroad-detailedrouting.log",
             run/"resolved.json", chip/"src/config_merged.json", *paths(data)}
    # The outer route produces its own reports. Keep the probe's DRC locations
    # and guide coverage too, even for a nonzero preliminary count.
    files.update(path for path in step.rglob("*") if path.is_file() and
                 path.suffix in {".rpt", ".drc", ".csv"})
    manifest = {}
    for path in sorted(files):
        if path.is_symlink() or path.resolve() != path:
            raise ValueError(path)
        manifest[path.relative_to(chip).as_posix()] = digest(path)
    raw = json.dumps(manifest, sort_keys=True).encode()
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w|") as tar:
        tar.dereference = True
        entry = tarfile.TarInfo("files.json")
        entry.size = len(raw)
        tar.addfile(entry, io.BytesIO(raw))
        for name in manifest:
            tar.add(chip/name, arcname=name, recursive=False)


def verify(work, archive):
    entries, meta = {}, {}
    with subprocess.Popen(["zstd", "-dc", archive], stdout=subprocess.PIPE) as proc:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as tar:
            for member in tar:
                name = member.name
                if (not member.isfile() or Path(name).is_absolute() or ".." in Path(name).parts
                        or name in entries or name in meta):
                    raise ValueError(name)
                with tar.extractfile(member) as stream:
                    if name.endswith(".json"):
                        raw = stream.read()
                        meta[name] = json.loads(raw)
                        if name != "files.json":
                            entries[name] = hashlib.sha256(raw).hexdigest()
                    else:
                        entries[name] = hashlib.file_digest(stream, "sha256").hexdigest()
        proc.stdout.read()
        if proc.wait() or entries != meta["files.json"]:
            raise ValueError("Damaged probe archive")
    chip = work/"chip"
    result, = [name for name in meta if name.endswith("01-openroad-detailedrouting/state_out.json")]
    routed = meta[result]
    directory = chip/Path(result).parent
    for name, sha in entries.items():
        if not (chip/name).is_relative_to(directory) and digest(chip/name) != sha:
            raise ValueError("Different parent file " + name)
    db = Path(routed["odb"])
    if not db.is_relative_to(directory):
        raise ValueError("Wrong database")
    for path in paths({k: v for k, v in routed.items() if k != "metrics"}):
        if path.relative_to(chip).as_posix() not in entries:
            raise ValueError(path)
    handoff, = [key for key in meta if key.endswith("/guides/state_out.json")]
    if entries[handoff] != entries[result.replace("state_out", "state_in")]:
        raise ValueError("Altered guide handoff")
    config = meta["runs/wokwi/resolved.json"]
    return dict(stage="provisional", archive=digest(archive), density=config["PL_TARGET_DENSITY_PCT"],
                settings={k:config[k] for k in ("CTS_APPLY_NDR", "GRT_OVERFLOW_ITERS")},
                odb_sha256=entries[db.relative_to(chip).as_posix()], files=entries)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--capture", action="store_true")
    parser.add_argument("--verify", type=Path, nargs=2, metavar=("WORK", "ARCHIVE"))
    args = parser.parse_args()
    if args.capture and args.verify is None:
        capture(Path.cwd())
    elif args.verify and not args.capture:
        print(json.dumps(verify(*[p.resolve() for p in args.verify]), indent=2))
    else:
        parser.error("Choose --capture or --verify WORK ARCHIVE")
