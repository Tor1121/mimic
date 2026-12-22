"""Generate the build reference index in docs/final-chip.md from tracked text."""
import argparse
import re
import subprocess
from pathlib import Path

PAGE = Path("docs/final-chip.md")
BEGIN, END = "<!-- inventory -->", "<!-- end inventory -->"
# Numeric claims without a run link. Include rounded and rescaled spellings,
# as well as the underscored Python literals. Keep the old set until migration.
FIGURES = re.compile(
    r"(?<![\d.])(?:602[,_]?818|1[,_]?208[,_]?170|1[,_]?225[,_]?260|79[,_]?673\.7|"
    r"49\.90%|49\.20%|6\.59%|2[,_]?993[,_]?470|2\.99347\d*|115[,_]?239|"
    r"0\.8335\d+|0\.8336|0\.1771\d*|177\.135\d*|5\.10677\d*|5\.59259\d*|"
    r"1\.06648\d*|0\.51068\d*|20\.000|15\.727|63\.6 MHz|20\.833333|"
    r"2[,_]?931|2[,_]?559|5[,_]?572|19[,_]?265|535 distinct|2[,_]?566|"
    r"5 register bits|3 absent|13(?= \| Compare)|58(?= (?:routed|pin|tests|whole-chip|passes|passed|/ 58))|"
    r"90,588,066|5,323 chips|3\.1\.0rc1|0\.71(?=\b)|48000000)(?!\d)")
CONTEXT = re.compile(
    r"\b(?:gds|build|job|artifact|run)\b.{0,22}?\b\d{11,12}\b|/actions/runs/\d+|"
    r"(?:clock uncertainty|slowest path|supply stripes|macro.s outline|"
    r"placement density|LVS violations|setup / hold|current build|frozen layout|"
    r"routed (?:job|netlist|pin)|release candidate replay|December 17 build)", re.I)


def scan():
    guard = Path("sw/tests/test_build_of_record.py").read_text()
    anchors = re.findall(r'^(?:BUILD_RUN|BUILD_COMMIT|SOURCE_TREE) = "(\w+)"', guard, re.M)
    if len(anchors) != 3:
        raise ValueError("missing build constants")
    guide = Path("docs/check-it-yourself.md").read_text().split("### Routed circuit")[1]
    anchors.extend(re.findall(r"\b[a-f0-9]{40,64}\b", guide))
    pattern = re.compile("|".join(map(re.escape, anchors)) + r"|\b[1-9]\d{10,11}\b")
    for name in subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0"):
        path = Path(name)
        if not name or path == PAGE or not path.is_file() or name.startswith("verif/final/"):
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue
        lines = data.decode(errors="replace").splitlines()
        history = (name.startswith("flow/reports/") or name.endswith("-log.md")
                   or name.startswith(("docs/held-out", "sw/tests/test_heldout", "verif/heldout/"))
                   or name in ("docs/program-limits.md", "docs/eth-rx-notes.md", "docs/can-notes.md",
                               "sw/tests/test_macro_supply.py", "verif/replay/README.md"))
        for i, line in enumerate(lines, 1):
            matches = pattern.findall(line)
            direct = any(a in line for a in anchors)
            context = CONTEXT.search(line)
            guard = ("test_" in name and re.search(
                r"BUILD_RUN|BUILD_COMMIT|SOURCE_TREE|PL_TARGET_DENSITY|CLOCK_PERIOD|"
                r"memory-waiver|ERROR_ON_MAGIC_DRC|GDS_logs|gds_render|48 MHz|"
                r"the_chip_is_the_frozen_one|lef_sha256|whole_chip_tests|layout_marker_scope", line))
            if not direct and not context and not guard and not matches:
                if (path.suffix == ".py" and not FIGURES.search(line) or name.startswith(("flow/reports/", "verif/heldout/"))):
                    continue
            if not (direct or context or guard or FIGURES.search(line) or
                    (matches and ("test_" in name or "/job/" in line))):
                continue
            if not direct and path.suffix not in (".md", ".py", ".yaml", ".html", ".json", ".sh"):
                continue
            values = list(dict.fromkeys(matches + FIGURES.findall(line)))
            if not values and not (context or guard):
                continue
            if name in ("docs/timing-margins.md", "docs/memory-waiver.md", "STATUS.md") and values:
                values = list(dict.fromkeys(values + re.findall(
                    r"(?<![\d.])(?:\d+\.\d+|\d+%|\d+ °C)(?!\d)", line)))
            yield history, name, i, values, line


def inventory(verbose=False):
    sections = [{}, {}]
    for history, name, i, values, line in scan():
        if verbose:
            print(f"{name}:{i}: {line}")
        nums, tokens = sections[history].setdefault(name, ([], {}))
        nums.append(str(i))
        tokens.update(dict.fromkeys(values))
    result = [BEGIN]
    for title, groups in zip(("Review current claims and their guards", "Preserve dated evidence"), sections):
        result.extend(["", "### " + title, ""])
        for name, (nums, tokens) in sorted(groups.items()):
            text = ", ".join(tokens)
            result.append(f"- `{name}` lines {', '.join(nums)}" + (f" — {text}" if text else ""))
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
