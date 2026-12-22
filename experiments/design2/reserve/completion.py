"""Require Magic to finish and locate every box in its original report."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


def count(log, report, step, final):
    """The unchanged SRAM has many internal findings in this layout kit."""
    counts = r"^\[INFO\] COUNT: (\d+)$"
    values = re.findall(counts, log, re.M)
    reported = re.findall(counts, report, re.M)
    if (len(values) != 1 or values != reported or int(values[0]) <= 0
            or not int(values[0]) == step == final):
        raise ValueError("Missing or inconsistent design rule count")
    positions = []
    for marker in ("COUNT:", "DRC Checking DONE", "Saved"):
        pos, = [i for i, line in enumerate(log.splitlines()) if line.startswith("[INFO] " + marker)]
        positions.append(pos)
    if positions != sorted(positions):
        raise ValueError("Incomplete design rule log")
    return int(values[0])


def read(path):
    if path.is_file():
        return path.read_bytes()
    with gzip.open(str(path) + ".gz") as data:
        return data.read()


def inspect(run):
    """Accept either the uncompressed build or a lossless archive of its views."""
    layout = Path(__file__).resolve().parents[3] / "verif/layout"
    sys.path.insert(0, str(layout))
    try:
        from macro_supply import magic_drc
    finally:
        sys.path.pop(0)
    folder, = run.glob("[0-9]*-magic-drc")
    log = read(folder / "magic-drc.log")
    report = read(folder / "reports/drc.magic.rpt")
    field = "magic__drc_error__count"
    n = count(log.decode(), report.decode(),
              json.loads(read(folder / "state_out.json"))["metrics"][field],
              json.loads(read(run / "final/metrics.json"))[field])
    path, = (run / "final/def").glob("*.def*")
    data = read(path.with_suffix("") if path.suffix == ".gz" else path)
    maps = [json.loads(p.read_bytes()) for p in sorted(layout.glob("*.supply.json"))]
    bad, summaries = magic_drc(data.decode(), maps, report.decode())
    if bad or not re.search(rf" {n} inside a macro's outline, 0 outside$", summaries[0]):
        raise ValueError((bad[:5], summaries[0]))
    return dict(boxes=n, def_sha256=sha256(data).hexdigest(),
                log_sha256=sha256(log).hexdigest(), report_sha256=sha256(report).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    print(json.dumps(inspect(parser.parse_args().run), indent=2))
