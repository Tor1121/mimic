"""Run each proof on three separate RTL copies. Keep shortest failing traces."""

from pathlib import Path
import re
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / "src"
FAULTS = {
    "cfg": [
        ("mask", "if (!MASK[i])", "if (MASK[i])"),
        ("reset", "r <= RESET[i];", "r <= 1'b0;"),
        ("polarity", "assign q[i] = l ^ RESET[i];", "assign q[i] = l;"),
    ],
    "crc": [
        ("priority", "m = 0; m < N_SM; m = m + 1", "m = N_SM-1; m >= 0; m = m - 1"),
        ("feedback", "now[31] ^ data_bit", "now[30] ^ data_bit"),
        ("listener", "sent[owner] : step[owner]", "sent[owner] : |step"),
    ],
    "mrx": [
        ("short", "s_alt >= 3'd6", "s_alt >= 3'd5"),
        ("drop", "valid & ~take & ~start", "1'b0"),
        ("timeout", "if (!s_seen)", "if (1'b0)"),
    ],
    "sm": [
        ("wrap", "? wrap_bottom : pc +", "? 5'd0 : pc +"),
        ("delay", "delay - 5'd1", "delay - 5'd2"),
        ("decrement", "if (!jmp_hold) load_x = 1'b1;", "if (!jmp_hold && scr_nz) load_x = 1'b1;"),
    ],
}


def run(job, task):
    result = subprocess.run(["sby", "-f", job.name, task], cwd=job.parent,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (job.parent / f"{task}.log").write_text(result.stdout)
    return result.stdout


def check(root, unit, name, old, new):
    case = root / f"{unit}-{name}"
    work = case / "verif/formal"
    work.mkdir(parents=True)
    src = case / "src"
    src.mkdir()
    job = work / f"{unit}.sby"
    shutil.copy(HERE / job.name, job)
    shutil.copy(HERE / f"{unit}_props.v", work)
    for path in job.read_text().split("[files]")[1].split():
        if path.startswith("../../src/"):
            shutil.copy(SRC / Path(path).name, src)
    rtl = src / f"mimic_{unit}.v"
    original = rtl.read_text()
    if original.count(old) != 1:
        raise ValueError(f"Expected one match for {old} in {rtl}")
    rtl.write_text(original.replace(old, new))
    log = run(job, "prove")
    if "DONE (PASS" in log:
        return "missed"
    if "DONE (UNKNOWN" in log:
        # A failed induction step alone is no evidence of a reachable bug.
        # Search from reset with the same assertions and a longer base case.
        (work / "prove.log").rename(work / "induction.log")
        bmc = job.read_text().replace("prove: mode prove", "prove: mode bmc")
        bmc = re.sub(r"prove: depth \d+", "prove: depth 100", bmc)
        bmc = bmc.replace("prove: smtbmc yices", "prove: abc bmc3")
        job.write_text(bmc)
        log = run(job, "prove")
    step = re.search(r"summary: .*failed assertion .* step (\d+)", log)
    if "DONE (FAIL" not in log or not step:
        raise RuntimeError(f"Check {work}/prove.log")
    return f"caught at step {step[1]}"


if __name__ == "__main__":
    directory = Path(tempfile.mkdtemp(prefix="mimic-faults-"))
    print(directory, flush=True)
    for module, faults in FAULTS.items():
        for fault in faults:
            print(module, fault[0], check(directory, module, *fault), flush=True)
