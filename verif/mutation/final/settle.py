# SPDX-License-Identifier: Apache-2.0
"""Proves for every fault in raw.tsv that no check noticed that it changes nothing.

    MUTATE_YOSYS=yosys PDK_SRAM=DIRECTORY python3 verif/mutation/final/settle.py

Each fault is planted alone in a copy of the frozen chip. The questions are those of the
earlier campaigns, asked again about this chip:

step     The part with the fault and the part without it start in the same state, any state,
         and get the same inputs, any inputs. They give the same outputs and go to the same
         next state, with the same reset values. (unnoticed/step.py)
window   The two give the same outputs from reset on, for ever. (window/prove.py)
reset    The fault changes only what a register holds after reset. With any value in it the
         whole chip gives the same outputs and is in the same state a clock later.
         (e2double/after_reset.py)
held     The same for the held output of a machine, which does not matter as long as
         held_valid is 0. (newlines/prove.py)
memory   A test input of the memory. The memory gets the same signals. (unnoticed/prove.py)
gone     The whole circuit is the same with and without the fault, cell for cell: the fault
         is in a signal that only the build with flip-flops uses.
latch    A setting kept in a latch or in a flip-flop shows the same word on every clock. The
         chip has latches. (verif/formal/cfg.sby)

A fault that is in the text for the memory macro is never asked as a "step", because that
text is not compiled there and the answer would mean nothing.

The commands of the earlier campaigns also ask each question about a fault that does matter
and expect the opposite answer. Here that is done once for each kind of question."""
import importlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import mutate
from window.prove import compare, prove


def load(folder, name, *others):
    """Three folders have a file prove.py, and each script means the one beside it."""
    sys.modules.pop("prove", None)
    places = [str(HERE.parent / f) for f in (folder, *others)]
    sys.path[:0] = places
    try:
        return importlib.import_module(name)
    finally:
        del sys.path[:len(places)]


step = load("unnoticed", "step")
insert = sys.modules["prove"].insert
after_reset = load("e2double", "after_reset")
stays_inside = load("newlines", "newlines.prove", "e2double").stays_inside

SM = after_reset.SM
RESET = {                                   # place: (register, bits)
    "mimic_core.v:146:34": (r"(u_core\.)?match_b_q", 1),
    "mimic_core.v:621:36": (r"(u_core\.)?input_stage", 16),
    "mimic_core.v:629:29": (r"u_core\.g_output_mode\[\d\]\.mode", 28),
    "mimic_sm.v:684:27": (SM + "held_valid", 4),
    "mimic_mrx.v:161:25": (r"u_core\.u_mrx\.phase_hi", 3),
}
GONE = {"mimic_core.v:414:35"}              # .setup of mimic_cfg, which a latch does not use
HELD = {"mimic_sm.v:685:26", "mimic_sm.v:686:25", "mimic_sm.v:687:25"}
WINDOW = {"mimic_spi.v", "mimic_seq.v"}     # these have no "step", or start-up matters
MACRO = "`ifdef MIMIC_SRAM_MACRO"


def survivors():
    rows = [line.split("\t") for line in (HERE / "raw.tsv").read_text().splitlines()]
    return [edit for _, edit, verdict in rows if verdict == "survived"]


def variant(edit):
    fault, = [m for m in mutate.all_candidates([edit.split(":")[0]]) if m[4] == edit]
    with tempfile.TemporaryDirectory() as tmp:
        return (mutate.planted(fault, tmp) / fault[0]).read_text()


def in_macro(edit):
    """The line is compiled only with the memory macro."""
    file, line = edit.split(":")[:2]
    inside = False
    for text in (mutate.SRC / file).read_text().splitlines()[:int(line)]:
        if text.startswith(MACRO):
            inside = True
        elif text.startswith(("`else", "`endif")):
            inside = False
    return inside


def memory(edit):
    folder = Path(os.environ["PDK_SRAM"])
    model, wrapper = [(folder / f).read_text() for f in mutate.SRAM_FILES]
    prove(edit, {"store.v": variant(edit), "wrapper.v": wrapper,
                 "model.v": insert(model, "bist.vh")},
          "read_verilog -DMIMIC_SRAM_MACRO store.v\nread_verilog -DFUNCTIONAL wrapper.v\n"
          "read_verilog -formal model.v", "mimic_store")


def same(edit):
    try:
        step.compare(edit.split(":")[0][6:-2], variant(edit), False)
        return True
    except RuntimeError as error:
        if "proof did fail" not in str(error) and "model found: FAIL!" not in str(error):
            raise
        return False


def circuit(edit=None):
    """The chip's logic with latches, flat, without what nothing reads."""
    with tempfile.TemporaryDirectory() as tmp:
        for file in mutate.SRC.iterdir():
            if file.is_file():
                (Path(tmp) / file.name).write_bytes(file.read_bytes())
        if edit:
            (Path(tmp) / edit.split(":")[0]).write_text(variant(edit))
        files = " ".join(sorted(f.name for f in Path(tmp).glob("mimic_*.v") if f.name != "mimic_spi.v"))
        subprocess.run([os.environ.get("MUTATE_YOSYS", "yosys"), "-q", "-p",
                        ("read_verilog -I. " + files + "; hierarchy -top mimic_core; proc; flatten; "
                         "opt_clean -purge; write_verilog -noattr -noexpr out.v")], cwd=tmp, check=True)
        names = {}                          # the tool numbers its own names, so number them again
        return re.sub(r"\\?\$[^\s;,()]+|_\d+_", lambda m: names.setdefault(m[0], f"n{len(names)}"),
                      (Path(tmp) / "out.v").read_text())


def gone(edit):
    whole = circuit()
    return circuit(edit) == whole and circuit("mimic_core.v:415:32 & -> |") != whole


def held():
    with tempfile.TemporaryDirectory() as tmp:
        ports, names, _ = after_reset.open_up(Path(tmp))
        return stays_inside(Path(tmp), ports, names) and \
            not stays_inside(Path(tmp), ports, names, only_if_invalid=False)


def settle(edit):
    """The question that settles this fault. It raises an error if the answer is no."""
    file, place = edit.split(":")[0], edit.split()[0]
    if "if (LATCH)" in edit:
        subprocess.run(["sby", "-f", "cfg.sby"], cwd=HERE.parents[1] / "formal", check=True,
                       stdout=subprocess.DEVNULL)
        return "latch"
    if in_macro(edit):
        memory(edit)
        return "memory"
    if place in RESET:
        pattern, bits = RESET[place]
        with tempfile.TemporaryDirectory() as tmp:
            if not after_reset.unseen(Path(tmp), *after_reset.open_up(Path(tmp)), pattern, bits):
                raise SystemExit("something sees the reset value: " + edit)
        return "reset"
    if place in GONE:
        if not gone(edit):
            raise SystemExit("the circuit is another one: " + edit)
        return "gone"
    if place in HELD:
        if not held():
            raise SystemExit("a held output that is not valid gets out")
        return "held"
    if file not in WINDOW and same(edit):
        return "step"
    compare(file[6:-2], place.split(":", 1)[1])
    return "window"


if __name__ == "__main__":
    out = HERE / "proofs.tsv"
    known = dict(line.split("\t") for line in out.read_text().splitlines()) if out.exists() else {}
    for edit in survivors():
        if edit not in known:
            known[edit] = settle(edit)
            print("PASS", known[edit], edit, sep="\t", flush=True)
            out.write_text("".join(f"{e}\t{k}\n" for e, k in known.items()))
