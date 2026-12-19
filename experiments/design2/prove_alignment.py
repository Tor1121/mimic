"""Check the receiver before and after restoring the original proof locations."""
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from combine import BASE, REPO, SPEC, git, stage


def step(name, enabled):
    return f"""
read_verilog -defer {name}.v
hierarchy -check -top mimic_mrx -chparam SUPPORT_48 {enabled}
proc
flatten
opt_clean
expose -evert-dff t:$adff t:$dff
opt_clean
check -assert
select -assert-none t:$*ff* t:$*latch*
rename mimic_mrx {name}
design -stash {name}
"""


def compare(work, enabled, invert):
    other = "wrong" if invert else "new"
    flag = "-falsify" if invert else "-verify"
    script = step("old", enabled) + step(other, enabled) + f"""
design -copy-from old old
design -copy-from {other} {other}
miter -equiv -flatten old {other} check
hierarchy -top check
opt
check -assert
sat {flag} -prove trigger 0 -show trigger
"""
    result = subprocess.run(["yosys", "-Q", "-p", script], cwd=work, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    marker = "model found: FAIL!" if invert else "no model found: SUCCESS!"
    if result.returncode or marker not in result.stdout:
        raise RuntimeError(result.stdout[-1800:])


def check(work):
    with patch.dict(os.environ, GIT_INDEX_FILE=str(work / "index")):
        git(REPO, "read-tree", BASE)
        stage(REPO)
    before, after = SPEC["before_locations"]["source"], SPEC["source"]
    for file in ("mimic_core.v", "mimic_mrx.v"):
        old, new = (git(REPO, "show", f"{src}:{file}") for src in (before, after))
        if file == "mimic_core.v":
            # Compare the words and punctuation, keeping boundaries between words.
            def tokens(text):
                return re.findall(r"\w+|[^\s\w]", re.sub(r"//[^\n]*", "", text))
            if tokens(old) != tokens(new):
                raise ValueError("Unexpected logic change in the core")
        else:
            if new.count("mid = edg & ~s_seen") != 1:
                raise ValueError("Missing control site")
            (work / "old.v").write_text(old)
            (work / "new.v").write_text(new)
            (work / "wrong.v").write_text(new.replace("mid = edg & ~s_seen", "mid = ~edg & ~s_seen"))
    for enabled in (0, 1):
        compare(work, enabled, False)
        compare(work, enabled, True)
        print("SUPPORT_48", enabled, "one-step comparison passed and inverted edge detected")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        check(Path(folder))
