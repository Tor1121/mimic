# SPDX-License-Identifier: Apache-2.0
"""Check the final wide layout from its build directory with PYTHONPATH=."""
import json
from hashlib import sha256
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "design2"))
from reserve.completion import count
from verif.layout.macro_supply import check, magic_drc, overlaps
from waiver_controls import NAME, exercise
from dev4 import resolved

run = Path("runs/wokwi")
final = run / "final"


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


config = resolved(run)
require(list(config["MACROS"]) == [NAME], "Unexpected memory")
require(config["RUN_MAGIC_DRC"] and config["MAGIC_DRC_USE_GDS"], "Require stream DRC")
maps = [read(Path(f"verif/layout/{NAME}.supply.json"))]
placement, = (final / "def").glob("*.def")
gds, = (final / "gds").glob("*.gds")
design = placement.read_text()
exercise(design, maps)
step, = run.glob("*-magic-drc")
require(digest(Path(read(step / "state_in.json")["gds"])) == digest(gds), "Wrong DRC input")
report = (step / "reports/drc.magic.rpt").read_text()
log = (step / "magic-drc.log").read_text()
field = "magic__drc_error__count"
metrics = read(final / "metrics.json")
n = count(log, report, read(step / "state_out.json")["metrics"][field], metrics[field])
feedback, = run.glob("*-magic-spiceextraction/feedback.txt")
for test, args, expected in [
    (check, (), "38 supply stripes on its columns, 17 stretches"),
    (overlaps, (feedback.read_text(),), "0 overlap entries,"),
    (magic_drc, (report,), f"{n} inside a macro's outline, 0 outside"),
]:
    failures, rows = test(design, maps, *args)
    print(*rows, sep="\n")
    require(not failures, failures[:10])
    require(len(rows) > 0 and expected in rows[0], expected)
for key in ("design__lvs_error__count", "magic__illegal_overlap__count",
            "route__drc_errors", "antenna__violating__pins", "antenna__violating__nets"):
    require(metrics[key] == 0, (key, metrics[key]))
for path in (placement, gds, feedback, step / "reports/drc.magic.rpt", step / "magic-drc.log"):
    print(digest(path), path)
