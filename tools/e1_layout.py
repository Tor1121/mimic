"""Fill the E1 physical record from an authenticated GDS_logs zip. Read-only API calls."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "945759f056e7526925df7302ee953326daeafea7"
PLACEHOLDER = "**E1 LAYOUT PENDING — no physical results for this source.**"
CORNERS = ("nom_slow_1p08V_125C", "nom_typ_1p20V_25C", "nom_fast_1p32V_m40C")
ZERO = ("timing__setup_vio__count", "timing__hold_vio__count",
        "design__max_slew_violation__count", "design__max_cap_violation__count",
        "design__max_fanout_violation__count", "route__drc_errors",
        "antenna__violating__nets", "antenna__violating__pins",
        "design__lvs_error__count", "design__power_grid_violation__count",
        "design__critical_disconnected_pin__count", "flow__errors__count")


def api(path):
    return json.loads(subprocess.check_output(
        ["gh", "api", "repos/{owner}/{repo}/actions/" + path], cwd=ROOT))


def tree(commit):
    return subprocess.check_output(["git", "rev-parse", "--verify", commit + ":src"],
                                   cwd=ROOT, text=True).strip()


def verify(artifact_id, digest):
    artifact = api(f"artifacts/{artifact_id}")
    if artifact["name"] != "GDS_logs" or artifact["digest"] != "sha256:" + digest:
        raise ValueError("Wrong artifact or digest")
    ref = artifact["workflow_run"]
    run = api(f"runs/{ref['id']}")
    if (run["id"] != ref["id"] or run["path"] != ".github/workflows/gds.yaml" or run["conclusion"] != "success"
            or run["status"] != "completed" or run["head_sha"] != ref["head_sha"]
            or run["head_repository"]["id"] != run["repository"]["id"]):
        raise ValueError("Expected a successful build from this repository")
    if tree(run["head_sha"]) != SOURCE or tree("HEAD") != SOURCE:
        raise ValueError("Wrong src tree")
    subprocess.run(["git", "diff", "--exit-code", "HEAD", "--", "src"], cwd=ROOT, check=True)
    return run


def submission(run):
    """Verify the submitted source bytes, netlist digest, checks and jobs as well."""
    if Path.cwd().resolve() != ROOT:
        raise ValueError("Run at repository root")
    sys.path.insert(0, str(ROOT / "verif/final"))
    try:
        import record
    finally:
        sys.path.pop(0)

    def download(filename, path):
        if not path or path.startswith("/"):
            path = f"runs/{run['id']}" + path
        return subprocess.check_output(["gh", "api", "repos/{owner}/{repo}/actions/" + path])

    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        record.collect(run["id"], run["repository"]["full_name"], out, download)
        evidence = json.loads((out / "record.json").read_text())
        return evidence, json.loads((out / "sub/resolved.json").read_text())


def render(metrics, config):
    if config["meta"]["librelane_version"] != "3.1.0.dev4" or config["CLOCK_PERIOD"] != 20.833333:
        raise ValueError("Unexpected flow or clock")

    def number(key, positive=False):
        n = metrics[key]
        if type(n) not in (int, float) or not math.isfinite(n) or n < 0 or (positive and not n):
            raise ValueError(key)
        return n

    for key in ZERO:
        if number(key):
            raise ValueError(key)
    lines = ["| Corner | Setup slack (ns) | Hold slack (ns) |", "| --- | ---: | ---: |"]
    for corner in CORNERS:
        setup, hold = (number(f"timing__{kind}__ws__corner:{corner}") for kind in ("setup", "hold"))
        lines.append(f"| {corner} | {setup:+.6f} | {hold:+.6f} |")
    cell = number("design__instance__area__stdcell", True)
    macro = number("design__instance__area__macros", True)
    core = number("design__core__area", True)
    die = number("design__die__area", True)
    if not cell + macro <= core <= die:
        raise ValueError("Invalid areas")
    wire = number("route__wirelength", True) / 1e6
    boxes, overlaps = (number(f"magic__{k}__count") for k in ("drc_error", "illegal_overlap"))
    lines.extend(["", f"Standard cells occupy {cell:,} µm² ({cell/core:.2%} of core, {cell/die:.2%} of die). "
                  f"Memory occupies {macro:,} µm² ({macro/core:.2%} of core). Routed wire totals {wire:.6f} m.",
                  "", f"Raw rule markers {boxes:,}, raw extraction overlaps {overlaps:,}. "
                  "See the supply job for their disposition. Timing, electrical, router, antenna, "
                  "connectivity and LVS violation counts checked here are zero."])
    return "\n".join(lines)


def fill(artifact_id, archive, page):
    original = page.read_text()
    if original.count(PLACEHOLDER) != 1:
        raise ValueError("Expected one unfilled layout record")
    with archive.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
        run = verify(artifact_id, digest)
        with ZipFile(file) as z:
            entries = z.namelist()
            path, = [n for n in entries if n.endswith("runs/wokwi/final/metrics.json")]
            config = path.removesuffix("final/metrics.json") + "resolved.json"
            if entries.count(config) != 1:
                raise ValueError("Expected one resolved configuration")
            resolved = json.loads(z.read(config))
            values = render(json.loads(z.read(path)), resolved)
    evidence, submitted = submission(run)
    key = evidence["key"]
    if (key["src"] != SOURCE or key["commit"] != run["head_sha"] or key["run"] != run["id"]
            or key["attempt"] != run["run_attempt"] or submitted != resolved):
        raise ValueError("Different build or configuration")
    rows = evidence["rows"]
    if not rows or not all(ok is True for ok, detail in rows.values()):
        raise ValueError("Failed submission check")
    details = ["| Submission check | Report |", "| --- | --- |"]
    for name, (_, detail) in rows.items():
        if "|" in detail or "\n" in detail:
            raise ValueError("Invalid report field")
        details.append(f"| {name} | {detail} |")
    receipt = (f"[Build {run['id']}]({run['html_url']}) at `{run['head_sha']}`, "
               f"artifact {artifact_id}, SHA-256 `{digest}`.\n\n")
    page.write_text(original.replace(PLACEHOLDER, receipt + values + "\n\n" + "\n".join(details)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact_id", type=int)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    fill(args.artifact_id, args.archive, ROOT / "docs/adopting-e1.md")
