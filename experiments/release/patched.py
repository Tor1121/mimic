# SPDX-License-Identifier: Apache-2.0
"""Assemble the circuits that are kept as patches. Run in a checkout of the branch.

    patched.py fifth OUT BASIS     main at BASIS with a fifth machine
    patched.py double OUT          C2 with the 1,024 x 32 memory
    patched.py e2 OUT fifth        E2 with a fifth machine
    patched.py e2 OUT double       E2 with the 1,024 x 32 memory
    patched.py double-config OUT CHIP
                                   the memory's settings in a copy of main
"""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys


def git(path, *args):
    subprocess.run(["git", *args], cwd=path, check=True)


def fifth(out, basis):
    lab = Path("experiments").resolve()
    git(".", "worktree", "add", "-q", "--detach", str(out), basis)
    for line in (lab / "fifth/patches.sha256").read_text().splitlines():
        digest, name = line.split()
        if name.endswith("design2/fifth.patch"):
            data = Path(name).read_bytes()
            assert hashlib.sha256(data).hexdigest() == digest, "changed patch"
            git(out, "apply", "--index", str(Path(name).resolve()))
            return
    raise SystemExit("the fifth machine's patch is not listed")


def double(out):
    lab = Path("experiments").resolve()
    subprocess.run([sys.executable, "-B", str(lab / "design3/stage.py"), "--variant", "c2", str(out)], check=True)
    git(out, "apply", "--index", "--whitespace=error", str(lab / "double_store/banks.patch"))


def e2(out, extra):
    lab = Path("experiments").resolve()
    subprocess.run([sys.executable, "-B", str(lab / "e2/stage.py"), str(out)], check=True)
    git(out, "apply", "--index", str(Path(__file__).resolve().parent / f"e2{extra}.patch"))


def double_config(out, chip):
    """Only what names or measures the memory. Every other setting is main's."""
    old, new = "RM_IHPSG13_1P_1024x16_c2_bm_bist", "RM_IHPSG13_1P_1024x32_c2_bm_bist"
    p = chip / "src/config.json"
    text = p.read_text()
    assert text.count(old) == 7, text.count(old)
    assert text.count(" 240.16 340.24") == 3
    text = text.replace(old, new).replace(" 240.16 340.24", " 420.00 340.24")
    p.write_text(text)
    theirs = (out / "src/config.json").read_text()
    names = [x.strip() for x in theirs.splitlines() if new in x or "420.00 340.24" in x]
    assert names == [x.strip() for x in text.splitlines() if new in x or "420.00 340.24" in x], "other memory settings"
    shutil.copy(out / f"src/{new}.v", chip / "src")
    (chip / f"verif/layout/{old}.supply.json").unlink()
    shutil.copy(out / f"verif/layout/{new}.supply.json", chip / "verif/layout")
    shutil.copy(out / "info.yaml", chip)


if __name__ == "__main__":
    what, *rest = sys.argv[1:]
    if what == "fifth":
        fifth(Path(rest[0]).resolve(), rest[1])
    elif what == "double":
        double(Path(rest[0]).resolve())
    elif what == "e2":
        e2(Path(rest[0]).resolve(), rest[1])
    else:
        double_config(*(Path(x).resolve() for x in rest))
