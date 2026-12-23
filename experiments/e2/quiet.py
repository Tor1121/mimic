# SPDX-License-Identifier: Apache-2.0
"""Check the two captured jobs through the SPI interface and the archived fault monitor."""
from argparse import ArgumentParser
import contextlib
import gzip
import importlib.util
import io
import json
from pathlib import Path

from legacy import digest, disconnect, load, need, OLD, verify


def review(work, paired):
    if not __debug__:
        raise ValueError("Run the frozen monitor with assertions enabled")
    chip = work / "base"
    measured = work / "legacy-quiet"
    rtl = verify("quiet", chip, measured)
    reference = load(OLD / "after.json")
    monitor = OLD / "disconnect.cpp"
    need(digest(monitor) == reference["monitor"], "Different monitor")
    build = work / "quiet-build"
    probe = work / "quiet-probe/probe"
    recorded = load(OLD.parent / "bridge/e1-spi.json")["compiled_sha256"]
    files = {}
    for line in (build/"sources.sha256").read_text().splitlines():
        sha, raw = line.split("  ", 1)
        path = Path(raw)
        folder = OLD.parent/"bridge" if path.name.startswith("switch") else chip/"src"
        need(path == folder / path.name and path.name not in files and digest(path) == sha, raw)
        files[path.name] = sha
    changed = {k for k in recorded if recorded[k] != files[k]}
    need(recorded.keys() == files.keys() and changed == {"mimic_regs.vh", "mimic_crc.v", "mimic_core.v"},
         "Different SPI build inputs")
    spec = importlib.util.spec_from_file_location("audit", measured/"chip/sw/no_host/audit.py")
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    if paired:
        control = work / "legacy-e1-quiet"
        need("7 passed in " in (control/"model.log").read_text() and
             "TESTS=2 PASS=2 FAIL=0 SKIP=0" in (control/"chip.log").read_text(), "E1 control")
    results = {}
    for key in ("ethernet", "i2c"):
        trace = Path(f"measured/{key}.csv.gz")
        if paired:
            need(gzip.decompress((control/trace).read_bytes()) == gzip.decompress((measured/trace).read_bytes()),
                 "Pin trace differs from the fresh E1 run")
        with contextlib.redirect_stdout(io.StringIO()):
            bus = audit.audit(measured / trace)
        result = disconnect.run(probe, key)
        need(result == reference["examples"][key], f"Different SPI replay or fault verdicts for {key}")
        need(len(bus) == result["transactions"] and not {cmd[0] & 127 for cmd, _ in bus} & {0x63, 0x64},
             "Unexpected access to E2 option")
        results[key] = result
    return dict(tree=rtl["tree"], src=rtl["src"], live_e1_match=paired, csv_sha256=rtl["csv_sha256"],
                compiled_sha256=files, probe_sha256=digest(probe), monitor_sha256=digest(monitor),
                examples=results)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("--paired", action="store_true")
    args = p.parse_args()
    print(json.dumps(review(args.work.resolve(), args.paired), indent=2))
