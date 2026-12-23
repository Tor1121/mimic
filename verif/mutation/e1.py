"""Check a directed fault in every changed RTL file against a fresh clean run."""
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
CASES = (
    ("two_matches", "mimic_core.v", "match_b_q <= (pin_match_b", "match_b_q <= !(pin_match_b"),
    ("mrx48", "mimic_mrx.v", "&& rate48[0]", "&& !rate48[0]"),
    ("measured_lockstep", "mimic_sm.v", "&& pio_options[2];", "&& !pio_options[2];"),
    ("measured_lockstep", "mimic_sm.v", "wait_index <= 3'd0", "wait_index <= 3'd1"),
    ("order_lockstep", "mimic_store.v", "prefer_higher = fair_pages", "prefer_higher = !fair_pages"),
    ("mrx_track", "mimic_regs.vh", "A_MRX_CLOCK = 7'h69", "A_MRX_CLOCK = 7'h68"),
)


def check(work, module, name, before, after):
    src = work / "src"
    src.mkdir()
    for p in (ROOT / "src").glob("*.v*"):
        shutil.copy(p, src)
    for mutate in (False, True):
        if mutate:
            data = (src / name).read_text()
            if data.count(before) != 1:
                raise ValueError(name)
            (src / name).write_text(data.replace(before, after))
        out = work / ("fault" if mutate else "clean")
        xml = out / "results.xml"
        result = subprocess.run(["make", "-C", ROOT / "verif/lockstep", f"SRC={src}",
                                 f"SIM_BUILD={out}", f"COCOTB_RESULTS_FILE={xml}",
                                 f"COCOTB_TEST_MODULES={module}"])
        case, = ElementTree.parse(xml).findall(".//testcase")
        failure = case.find("failure")
        if case.find("skipped") is not None or case.get("classname") != module:
            raise ValueError("Wrong test")
        if mutate:
            if not result.returncode or failure is None or failure.get("error_type") != "AssertionError":
                raise ValueError(f"Unconfirmed detection in {name}: {ElementTree.tostring(case)}")
        elif result.returncode or failure is not None:
            raise ValueError(f"Failed control for {name}")
    print("Detected", name, module, flush=True)


if __name__ == "__main__":
    for case in CASES:
        with TemporaryDirectory() as directory:
            check(Path(directory), *case)
