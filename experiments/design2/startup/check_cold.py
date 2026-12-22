"""Prove the store initialization sequence, including pauses of arbitrary length."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def commands(chip):
    sys.path.insert(0, str(chip / "sw"))
    from clear import clear_at_power_on
    from mimic import regs as R
    from mimic.store import StoreHost

    actions, writes = [], []

    class HostBus:
        # Report busy once per stream. Make sure the driver asks again.
        replies = iter([0x82000003, 0x02000200, 0x800002f0, 0])

        def write(self, addr, data):
            writes.append((addr, data))
            if R.STORE_PTR <= addr <= R.STREAM_RX:
                if addr != R.STREAM_RX:
                    raise ValueError("other store command during cold start")
                actions.append(data)

        def read(self, addr):
            if addr != R.STREAM_RX:
                raise ValueError("other poll")
            actions.append(None)
            return next(self.replies)

        def idle(self, clocks):
            pass

    clear_at_power_on(StoreHost(HostBus()))
    if actions != [0x82000000, None, None, 0x80000200, None, None, 0]:
        raise ValueError(actions)
    if writes[:7] != [(R.IMEM_PTR, 0x100), (R.IMEM_DATA, 0x8020),
                     (R.sm_reg(0, R.SM_EXECCTRL), 0), (R.STREAM_RX, actions[0]),
                     (R.CTRL, 1), (R.STREAM_RX, actions[3]), (R.STREAM_RX, 0)]:
        raise ValueError(writes)
    registers = dict(PROGRAM=writes[1][1], WRAP=writes[2][1],
                     FIRST=actions[0], SECOND=actions[3], STOP=actions[6])
    return "".join(f"localparam [31:0] {name} = 32'h{data:08x};\n"
                   for name, data in registers.items())


def run(chip, work):
    for name in ("mimic_store.v", "mimic_regs.vh", "mimic_sm.v", "mimic_fifo.v"):
        shutil.copyfile(chip / "src" / name, work / name)
    for name in ("cold.v", "cold.sby", "zeros.v", "zeros.sby"):
        shutil.copyfile(HERE / name, work / name)
    (work / "cold-words.vh").write_text(commands(chip))

    # Reject an unrelated failure in any of the three negative controls.
    def assertion(part, step, name="cold"):
        code = (work / (name + ".v")).read_text().splitlines()
        number, = [i for i, line in enumerate(code, 1) if part in line]
        return rf"failed assertion .* at {name}[.]v:{number}[.].* step {step}\b"

    require = {
        "words": "returned PASS",
        "full": "Reached cover statement in step 7 ",
        "wrong": assertion("assert(head == 0)", 3, "zeros"),
        "order": "successful proof by k-induction",
        "finish": "property 0 reachable at bound k = 1034 SATISFIABLE",
        "early": assertion("assert(!wr && !refreshed", 3),
        "noise": assertion("assert({ahead, page, tx, answer}", 7),
    }
    for task, witness in require.items():
        expected = "FAIL" if task in ("early", "noise", "wrong") else "PASS"
        source = "zeros" if task in ("words", "full", "wrong") else "cold"
        result = subprocess.run(["sby", "-f", source + ".sby", task], cwd=work, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        text = result.stdout
        (work / (task + ".log")).write_text(text)
        if result.returncode or f"DONE ({expected}," not in text or not re.search(witness, text):
            raise RuntimeError(text[-2500:])
        for line in text.splitlines():
            if re.search(witness, line) or "DONE (" in line:
                print(line, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chip", type=Path)
    parser.add_argument("--keep", type=Path, help="new directory for the solver logs and traces")
    args = parser.parse_args()
    if args.keep:
        args.keep.mkdir()
        run(args.chip.resolve(), args.keep)
    else:
        with TemporaryDirectory() as d:
            run(args.chip.resolve(), Path(d))
