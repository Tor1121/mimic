"""Index build references in tracked text. Run at the root before and after migration."""
import argparse
from pathlib import Path
import re
import subprocess

PAGE = Path("docs/final-chip.md")
BEGIN, END = "<!-- inventory -->", "<!-- end inventory -->"

# Search the entire tree for claims copied without a citation. Keep the old
# spellings, including Python literals, until the last migration diff is clean.
FIGURES = re.compile(
    r"(?<![\d.])(?:602[,_]?818|1[,_]?208[,_]?170|1[,_]?225[,_]?260|1\.22526|1,724 by 711|"
    r"79[,_]?673\.7|49\.90%|49\.20%|6\.59%|2[,_]?993[,_]?470|2\.99347\d*|115[,_]?239|"
    r"0\.8335\d+|0\.8336|0\.1771\d*|177\.135\d*|5\.10677\d*|5\.59259\d*|"
    r"1\.06648\d*|0\.51068\d*|20\.000|15\.727|63\.6 MHz|20\.833333|"
    r"2[,_]?931|2[,_]?559|5[,_]?572|19[,_]?265|535 distinct|2[,_]?566|"
    r"5 register bits in 2 recoded states|3 absent|13(?= \| Compare)|"
    r"58(?= (?:routed|pin|tests|whole-chip|passes|passed|/ 58))|"
    r"666[,_]?224|140[,_]?183|55\.14%|54\.37%|11\.60%|3[,_]?212[,_]?410|3\.21241\d*|229[,_]?420|"
    r"671[,_]?190|55\.55%|54\.78%|3[,_]?461[,_]?884|3\.46188\d*|229[,_]?422|20\.308|15\.221|65\.7 MHz|2[,_]?823|6[,_]?083|21[,_]?075|"
    r"20\.046|15\.351|65\.1 MHz|3[,_]?161|2[,_]?819|6[,_]?079|21[,_]?059|571 distinct|4 absent|"
    r"66(?= (?:routed|pin|tests|whole-chip|passes|passed|/ 66))|128,049,506|8,150 chips|"
    r"90,588,066|5,323 chips|43 exclusions|3\.1\.0rc1|(?<=Yosys )0\.71|"
    r"3\.36, 3\.78|240\.16, 340\.24|40%(?= (?:placement|requested))|"
    r"0\.25(?:0+)?(?= ns (?:of )?clock)|48 MHz build)(?!\d)")
CONTEXT = re.compile(
    r"clock uncertainty|slowest path|current build|frozen layout|current design \(December|"
    r"setup / hold|slew / capacitance|LVS, antenna|placement density|supply stripes|"
    r"routed (?:job|netlist|pin)|release candidate replay|build of this source|"
    r"automatic stop is disabled globally|precheck log|gds_render|the build requests", re.I)
GUARDS = re.compile(
    r"BUILD_RUN|BUILD_COMMIT|SOURCE_TREE|PL_TARGET_DENSITY_PCT|CLOCK_PERIOD|clock_choice_explained|"
    r"memory-waiver|ERROR_ON_MAGIC_DRC|GDS_logs|gds_render|lef_sha256|whole_chip_tests|"
    r"layout_marker_scope|the_chip_is_the_frozen_one|area_percentages|clock_hz|48000000")
IDENTIFIER = re.compile(r"\b[1-9]\d{10,11}\b")
LINK = re.compile(r"actions/runs/|/job/|\b(?:artifact|run|job|build|gds)\b", re.I)


def measurements():
    """Find uncited copies even after the guards and timing table move on."""
    numeric = set()
    check = Path("sw/tests/test_fresh_reader_2.py").read_text()
    areas = re.search(r"cells, core, die = ([0-9_, ]+)", check)
    cells, core, die = map(int, areas[1].split(","))
    numeric.update((f"{cells/core:.2%}", f"{cells/die:.2%}"))
    for n in (cells, core, die):
        numeric.update((str(n), f"{n:,}", f"{n:_}"))
    table = Path("docs/timing-margins.md").read_text()
    rows = re.findall(r"^\| (?:Slow|Typical|Fast) .*?\| ([-+]?[0-9.]+) \| ([-+]?[0-9.]+) \|", table, re.M)
    if len(rows) != 3:
        raise ValueError("timing table changed")
    for row in rows:
        for slack in map(float, row):
            numeric.update((f"{slack:.6f}", f"{slack:.4f}", f"{slack*1000:.3f} ps"))
    return re.compile(r"(?<![\d.])(?:" + "|".join(map(re.escape, sorted(numeric))) + r")(?!\d)")


def references():
    guard = Path("sw/tests/test_build_of_record.py").read_text()
    anchors = re.findall(r'^(?:BUILD_RUN|BUILD_COMMIT|SOURCE_TREE) = "(\w+)"', guard, re.M)
    if len(anchors) != 3:
        raise ValueError("missing build constants")
    guide = Path("docs/check-it-yourself.md").read_text().split("### Routed circuit")[1]
    anchors.extend(re.findall(r"\b[a-f0-9]{40,64}\b", guide))
    # Short tool and tree hashes occur in version guards. Match full IDs first.
    anchors += [a[:8] for a in anchors if len(a) >= 40]
    return re.compile("|".join(map(re.escape, anchors)))


def scan():
    anchors = references()
    measured = measurements()
    for name in subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0"):
        path = Path(name)
        if not name or path == PAGE or not path.is_file() or path.resolve() == Path(__file__).resolve():
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue
        archive = (name.startswith(("flow/reports/", "flow/fpga/", "docs/held-out", "sw/tests/test_heldout", "verif/heldout/"))
                   or name.endswith(("-log.md", "-notes.md"))
                   or name in ("docs/program-limits.md", "docs/store-study.md",
                               "sw/tests/test_macro_supply.py", "verif/replay/README.md"))
        # Per-run traces can identify the build only in the filename.
        if archive and path.suffix == ".csv" and IDENTIFIER.search(path.name):
            yield archive, name, None, IDENTIFIER.findall(path.name), path.name
        for i, line in enumerate(data.decode(errors="replace").splitlines(), 1):
            hits = anchors.findall(line)
            tests = "test_" in name or name in ("src/config.json", "info.yaml")
            guard = tests and GUARDS.search(line)
            ids = IDENTIFIER.findall(line) if LINK.search(line) or tests else []
            numbers = FIGURES.findall(line) + measured.findall(line)
            # Old logs contain hundreds of runs. Index only the selected
            # build and claims repeated from it in those historical records.
            if archive and not (hits or numbers or guard):
                continue
            if not (hits or ids or numbers or guard or (path.suffix == ".md" and CONTEXT.search(line))):
                continue
            if tests and guard:
                if "48000000" in line or "PL_TARGET_DENSITY_PCT" in line:
                    numbers.extend(re.findall(r"\b\d+\b", line))
            if name == "docs/timing-margins.md":
                numbers.extend(re.findall(r"[−+]?\d+(?:\.\d+)? (?:°C|V|ns)|40%", line))
            yield archive, name, i, hits + ids + numbers, line


def inventory(verbose=False):
    sections = [{}, {}]
    for history, name, i, values, line in scan():
        if verbose:
            print(f"{name}:{i}: {line}")
        nums, tokens = sections[history].setdefault(name, ([], {}))
        if i is not None:
            nums.append(str(i))
        tokens.update(dict.fromkeys(values))
    result = [BEGIN]
    for title, groups in zip(("Review current claims and their guards", "Preserve dated evidence"), sections):
        result.extend(["", "### " + title, ""])
        for name, (nums, tokens) in sorted(groups.items()):
            text = ", ".join(tokens)
            location = f"lines {', '.join(nums)}" if nums else "filename"
            result.append(f"- `{name}` {location}" + (f" — {text}" if text else ""))
    return "\n".join(result + ["", END])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--lines", action="store_true")
    args = parser.parse_args()
    old = PAGE.read_text()
    start, tail = old.split(BEGIN)
    _, end = tail.split(END)
    new = start + inventory(args.lines) + end
    if args.write:
        PAGE.write_text(new)
    elif old != new:
        raise SystemExit("stale inventory: run python3 verif/final/inventory.py --write")
