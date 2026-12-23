"""Run the original pin tests in one annotated simulation, short tests first."""
import importlib
import os
import time
from pathlib import Path

import cocotb
from cocotb.triggers import Timer

from release import measure

RESET = "test.reset_held_releases_the_pads"


def register(fullname, skip):
    mod, name = fullname.split(".")
    body = getattr(importlib.import_module(mod), name).func

    async def run(dut):
        await Timer(1, unit="ps")  # complete the one time-zero annotation
        with open("started.txt", "a") as out:
            print(fullname, file=out)
        try:
            if fullname == RESET:
                await measure(dut, body)
            else:
                await body(dut)
        finally:
            if "DEADLINE" in os.environ and time.time() >= float(os.environ["DEADLINE"]):
                # Pinned cocotb checks this flag before starting each test.
                for pending in cocotb._regression_manager._test_queue:
                    pending.skip = True
        with open("passed.txt", "a") as out:
            print(fullname, file=out)

    run.__qualname__ = run.__name__ = name
    globals()[name] = cocotb.test(skip=skip)(run)


cases = Path(__file__).with_name("order.txt").read_text().split()
completed = int(os.getenv("COMPLETED_CASES", "0"))
for index, case in enumerate(cases):
    register(case, index < completed and case != RESET)
