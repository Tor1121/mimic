"""Collect one completed gds run. Run at repository root with full git history."""
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

TOP = "tt_um_tor1121_mimic"
HERE = Path(__file__).resolve().parent
CASES = (HERE / "order.txt").read_text().split()
CORNERS = ("slow_1p08V_125C", "typ_1p20V_25C", "fast_1p32V_m40C")


def check(value, why):
    if not value:
        raise ValueError(why)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def capture(pattern, text):
    match = re.search(pattern, text, re.M)
    check(match, "missing evidence for " + pattern)
    return match[1]


def identity(run, repo, number):
    check(run["id"] == number and run["repository"]["full_name"] == repo
          and run["path"] == ".github/workflows/gds.yaml"
          and run["head_repository"]["full_name"] == repo
          and run["status"] == "completed" and run["conclusion"] == "success",
          "expected a successful gds run in this repository")
    sha = run["head_sha"]
    check(re.fullmatch("[0-9a-f]{40}", sha), "invalid build SHA")
    check(not git("ls-files", "--others", "--exclude-standard", "src", "test"), "untracked design inputs")
    tree = git("rev-parse", sha + ":src")
    check(tree == git("rev-parse", "HEAD:src"), "different src trees")
    subprocess.run(["git", "diff", "--exit-code", "--quiet", sha, "--", "src",
                    "info.yaml", "test", "librelane_plugin*.py", "odb_stripes.py"],
                   check=True)
    return dict(run=number, attempt=run["run_attempt"], number=run["run_number"],
                commit=sha, src=tree, sw=git("rev-parse", "HEAD:sw"), verifier=git("rev-parse", "HEAD"),
                evidence=os.getenv("GITHUB_RUN_ID", "local"),
                iteration=os.getenv("GITHUB_RUN_ATTEMPT", "1"))


def verify_zip(a, data, key):
    owner = a["workflow_run"]
    check(not a["expired"] and owner["id"] == key["run"]
          and owner["head_sha"] == key["commit"]
          and a["digest"] == "sha256:" + digest(data), "wrong or damaged artifact")
    return zipfile.ZipFile(io.BytesIO(data))


def unpack(z, dest, repo, key):
    names = z.namelist()
    check(len(names) == len(set(names)), "duplicate archive member")
    for path in git("ls-files", "src", "info.yaml").splitlines():
        check(Path(path).read_bytes() == z.read(path), "different source " + path)
    dest.mkdir()
    for name in ("commit_id.json", "resolved.json", "pdk.json", TOP + ".gds",
                 TOP + ".v", TOP + ".nom.spef", "stats/metrics.csv"):
        p = dest / name
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(z.read("tt_submission/" + name))
    build = json.loads((dest / "commit_id.json").read_text())
    url = f"https://github.com/{repo}"
    check(build["repo"] == url and build["commit"] == key["commit"]
          and build["workflow_url"] == f"{url}/actions/runs/{key['run']}",
          "submission identifies another build")
    pdk = json.loads((dest / "pdk.json").read_text())
    resolved = json.loads((dest / "resolved.json").read_text())
    check(pdk["PDK"] == "ihp-sg13cmos5l" and re.fullmatch("[0-9a-f]{40}", pdk["PDK_VERSION"])
          and set(re.findall(r"versions/([a-f0-9]{40})", json.dumps(resolved))) == {pdk["PDK_VERSION"]},
          "missing or inconsistent PDK revision")
    check(set(resolved["STA_CORNERS"]) == {"nom_" + c for c in CORNERS}
          and resolved["CLOCK_PERIOD"] == 20.833333, "review corners or clock")
    spef = (dest / (TOP + ".nom.spef")).read_text()
    check(f'*DESIGN "{TOP}"' in spef and spef.count("\n*D_NET ") > 0, "missing parasitics")
    for corner in CORNERS:
        for prefix, suffix in (("sg13cmos5l_stdcell", corner),
                               ("RM_IHPSG13_1P_1024x32_c2_bm_bist", corner.replace("m40C", "m55C"))):
            check(f"/{prefix}_{suffix}.lib" in json.dumps(resolved), "different timing library")
    key.update(pdk=pdk["PDK_VERSION"], flow=pdk["FLOW_VERSION"],
               files={p.name: digest(p.read_bytes()) for p in dest.rglob("*") if p.is_file()})


def metrics(path):
    with path.open() as f:
        rows = list(csv.reader(f))[1:]
    values = dict(rows)
    check(len(rows) == len(values), "duplicate metric")

    def get(name):
        x = float(values[name])
        check(math.isfinite(x), name)
        return x

    result = {}
    for corner in CORNERS:
        suffix = "__corner:nom_" + corner
        for kind in ("setup", "hold"):
            slack = get("timing__" + kind + "__ws" + suffix)
            violations = get("timing__" + kind + "_vio__count" + suffix)
            result[corner + " " + kind] = [slack >= 0 and violations == 0,
                                           f"{slack:+.7f} ns, {violations:g} violations"]
        checks = [get("design__max_" + name + "_violation__count" + suffix)
                  for name in ("slew", "cap", "fanout")]
        result[corner + " slew / cap / fanout"] = [not any(checks), " / ".join(map(str, checks))]
    core, die = get("design__core__area"), get("design__die__area")
    cells, ram = get("design__instance__area__stdcell"), get("design__instance__area__macros")
    check(0 < cells + ram <= core <= die, "invalid areas")
    result["Core / die area"] = [True, f"{core:,.0f} / {die:,.0f} µm²"]
    result["Occupancy"] = [True, f"cells {cells/core:.2%} of core, {cells/die:.2%} of die, "
                           f"SRAM {ram/core:.2%} of core"]
    for label, metric, unit in (("Cell area", "design__instance__area__stdcell", "µm²"),
                                ("Memory area", "design__instance__area__macros", "µm²"),
                                ("Detailed wire", "route__wirelength", "µm")):
        x = get(metric)
        result[label] = [x > 0, f"{x:,} {unit}"]
    for label, metric in (("Routing", "route__drc_errors"), ("Antenna", "route__antenna_violation__count"),
                          ("Flow LVS", "design__lvs_error__count"), ("Power grid", "design__power_grid_violation__count")):
        n = get(metric)
        result[label] = [n == 0, f"{n:g} violations"]
    return result, get("magic__illegal_overlap__count")


def build_checks(sub, key, logs, xml):
    result, overlaps = metrics(sub / "stats/metrics.csv")
    cfg = json.loads((sub / "resolved.json").read_text())
    period = cfg["CLOCK_PERIOD"]
    uncertainty = cfg["CLOCK_UNCERTAINTY_CONSTRAINT"]
    density = cfg["PL_TARGET_DENSITY_PCT"]
    result["Clock / placement"] = [period == 20.833333 and uncertainty >= 0 and 0 < density <= 100,
                                   f"{period} ns, {uncertainty} ns uncertainty, {density}% target"]
    tool = capture(r"Yosys (\S+) \(git sha1", logs["gds"])
    result["Synthesis"] = [True, f"Yosys {tool}"]
    cases = ET.fromstring(xml).findall(".//testcase")
    result["Precheck"] = [len(cases) >= 10 and all(not len(c) for c in cases)
                          and any("SG13CMOS5L DRC" in c.get("name") for c in cases),
                          f"{len(cases)} checks including process DRC"]
    supply = logs["supply"]
    stripes = capture(r"(\d+) supply stripes on its columns", supply)
    result["SRAM supply"] = ["map is what the process's files say" in supply and int(stripes) > 0,
                             f"{stripes} stripes on columns, {capture(r'([0-9]+) stretches of stripe over empty space', supply)} over gaps"]
    # Magic's check has a job of its own, on the finished layout.
    magic = logs["magic"]
    report = capture(r"Magic's report: (.*)", magic)
    boxes = int(capture(r"\[INFO\] COUNT: (\d+)", magic))
    counts = list(map(int, re.findall(r"\d+", report)))
    result["SRAM DRC containment"] = [len(counts) == 4 and counts[0] == boxes == counts[2]
                                      and counts[3] == 0, report]
    entries = capture(r"(\d+) overlap entries,", supply)
    result["SRAM overlap"] = [int(entries) == overlaps, entries + " checked"]
    equiv = logs["equiv"]
    sha = capture(r"([0-9a-f]{64}) +\S*/final/nl/\S+\.nl\.v", equiv)
    check(sha == key["files"][TOP + ".v"], "proof on another netlist")
    release = capture(r"version: (\d{4}-\d\d-\d\d)", equiv)
    cut = capture(r"ports with the same names on both sides: (\d+ inputs, \d+ outputs)", equiv)
    regs = capture(r"the netlist: (\d+ flip-flops cut, .*)", equiv).replace(";", ",")
    result["Routed vs RTL"] = [equiv.count("Networks are equivalent.") == 2
                               and bool(re.search("Verification failed|are NOT EQUIVALENT", equiv)),
                              f"both undefined fills, changed gate rejected, suite {release}. {cut}, {regs}"]
    n = capture(r"(\d+) latches$", logs["latches"])
    k = capture(r"(\d+) distinct enables", logs["latches"])
    result["Latch enables"] = [" PASS" in logs["latches"] and int(n) > 0 and int(k) > 0,
                               f"{n} latches, {k} enables"]
    gl = logs["gl_test"]
    passed = re.findall(r"\*\* +(\w+\.\w+) +PASS +\d", gl)
    v = capture("Running on Icarus Verilog version ([^ ]+)", gl)
    c = capture("Initialized cocotb v([^ ]+)", gl)
    result["Routed pins"] = [sorted(passed) == sorted(CASES)
                             and f"TESTS={len(CASES)} PASS={len(CASES)} FAIL=0 SKIP=0" in gl,
                             f"{len(passed)}/{len(CASES)}, Icarus {v}, cocotb {c}"]
    return result


def collect(number, repo, out, fetch):
    run = json.loads(fetch("run.json", ""))
    key = identity(run, repo, number)
    jobs = json.loads(fetch("jobs.json", "/jobs"))["jobs"]
    for name in ("gds", "precheck", "gl_test", "supply", "magic", "equiv", "latches"):
        job, = [j for j in jobs if j["name"] == name]
        check(job["conclusion"] == "success" and job["run_id"] == number
              and job["head_sha"] == key["commit"] and job["run_attempt"] == key["attempt"], name)
        key.setdefault("jobs", {})[name] = job["id"]
    artifacts = json.loads(fetch("artifacts.json", "/artifacts"))["artifacts"]

    def archive(name):
        a, = [a for a in artifacts if a["name"] == name]
        key.setdefault("archives", {})[name] = [a["id"], a["digest"]]
        return verify_zip(a, fetch(name + ".zip", f"artifacts/{a['id']}/zip"), key)

    unpack(archive("tt_submission"), out / "sub", repo, key)
    xml = archive("precheck_reports").read("results.xml")
    (out / "precheck.xml").write_bytes(xml)
    logs = {name: fetch(f"{i}.log", f"jobs/{i}/logs").decode(errors="replace").replace("\r", "")
            for name, i in key["jobs"].items() if name != "precheck"}
    rows = build_checks(out / "sub", key, logs, xml)
    (out / "record.json").write_text(json.dumps(dict(key=key, rows=rows), indent=2))


if __name__ == "__main__":
    repo = os.environ["GITHUB_REPOSITORY"]
    number = int(sys.argv[1])

    def download(filename, path):
        if not path or path.startswith("/"):
            path = f"runs/{number}" + path
        # Since late 2026 gh refuses a job log with colour codes unless told otherwise.
        # The log goes into a file and never to a terminal.
        colours = ["--allow-escape-sequences"] if path.endswith("/logs") else []
        return subprocess.check_output(["gh", "api", *colours, f"repos/{repo}/actions/" + path])

    collect(number, repo, Path(sys.argv[2]), download)
