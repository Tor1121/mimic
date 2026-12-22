# SPDX-License-Identifier: Apache-2.0
"""Challenge the memory marker checker using a real DEF and synthetic reports."""
import json
from pathlib import Path
import sys

from verif.layout.macro_supply import magic_drc, overlaps, placed_macros

NAME = "RM_IHPSG13_1P_1024x32_c2_bm_bist"


def report(box, rule="Metal2 spacing", total=1):
    coords = " ".join(f"{v:.3f}um" for v in box)
    return f"{rule}\n--------\n{coords}\n[INFO] COUNT: {total}\n"


def challenge_feedback(design, maps):
    # Magic units are 5 nm. The first VPWR stripe spans x=7.62..10.43 um
    # and crosses an empty band at y=294.775..301.415 um after mirroring.
    kind = "Illegal overlap between obsm4 and metal4 (types do not connect)"

    def entry(box, text=kind):
        return f'box {box}\nfeedback add "{text}" medium\n'

    box = "1524 59000 1800 60000"
    valid = entry(box) + entry("1800 59000 2086 60000")
    bad, rows = overlaps(design, maps, valid)
    if bad or not rows[0].startswith("2 overlap entries, on 1 stretches"):
        raise ValueError((bad, rows))
    print("Accepted two pieces of one empty crossing")
    for extra, reason in [
        (entry(box, kind.replace("obsm4", "metal3")), "another kind"),
        (entry("1524 68047 1800 68049"), "outside every macro"),
        (entry("1523 59000 1800 60000"), "not inside one supply stripe"),
        (entry("1524 58954 1800 60000"), "on a real shape"),
        (entry("1524 58955 1800 60000"), "on a real shape"),
        (entry("missing coordinates"), "3 entries in the feedback file, 2 of them read"),
    ]:
        failures, _ = overlaps(design, maps, valid + extra)
        if len(failures) != 1 or reason not in failures[0]:
            raise ValueError((extra, failures))
        print("Rejected", extra.splitlines()[0], reason)


def exercise(design, maps):
    macros, unknown = placed_macros(design, maps)
    expected = [("u_core.u_store.u_sram", maps[0], (3.36, 3.78), "FS")]
    if unknown or macros != expected or maps[0]["macro"] != NAME:
        raise ValueError("Expected one fixed wide store at the original placement")
    if maps[0]["size"] != [416.64, 336.46] or maps[0]["layer"] != "Metal4":
        raise ValueError("Wrong wide memory map")
    challenge_feedback(design, maps)
    # Independent coordinates in micrometres. The right-hand edge of the
    # original narrow macro would miss this legitimate internal rectangle.
    inside = (419.9, 340.14, 420.0, 340.24)
    failures, rows = magic_drc(design, maps, report(inside))
    if failures or "1 inside a macro's outline, 0 outside" not in rows[0]:
        raise ValueError((failures, rows))
    print("Accepted the inner box touching the top and right edges")
    for side, box in [
        ("left", (3.359, 100, 3.46, 100.1)),
        ("bottom", (100, 3.779, 100.1, 3.88)),
        ("right", (419.9, 100, 420.001, 100.1)),
        ("top", (100, 340.14, 100.1, 340.241)),
        ("outside", (421, 100, 421.1, 100.1)),
    ]:
        reject(design, maps, report(box), "outside every macro", side)
    for layer in ("Metal4", "M4"):
        reject(design, maps, report(inside, layer + " spacing"), "rule of the stripe layer", layer)
    reject(design, maps, report(inside, total=2), "2 errors and 1 boxes", "incomplete count")
    reject(design, maps, "", "nothing of errors", "empty report")


def reject(design, maps, text, expected, label):
    failures, _ = magic_drc(design, maps, text)
    if len(failures) != 1 or expected not in failures[0]:
        raise ValueError((label, failures))
    print("Rejected", label)


if __name__ == "__main__":
    path = Path(f"verif/layout/{NAME}.supply.json")
    exercise(Path(sys.argv[1]).read_text(), [json.loads(path.read_bytes())])
