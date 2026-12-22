# SPDX-License-Identifier: Apache-2.0
"""Challenge the memory marker checker using a real DEF and synthetic reports."""
import json
from pathlib import Path
import sys

from verif.layout.macro_supply import magic_drc, placed_macros

NAME = "RM_IHPSG13_1P_1024x32_c2_bm_bist"


def report(box, rule="Metal2 spacing", total=1):
    coords = " ".join(f"{v:.3f}um" for v in box)
    return f"{rule}\n--------\n{coords}\n[INFO] COUNT: {total}\n"


def exercise(design, maps):
    macros, unknown = placed_macros(design, maps)
    expected = [("u_core.u_store.u_sram", maps[0], (3.36, 3.78), "FS")]
    if unknown or macros != expected or maps[0]["macro"] != NAME:
        raise ValueError("Expected one fixed wide store at the original placement")
    if maps[0]["size"] != [416.64, 336.46] or maps[0]["layer"] != "Metal4":
        raise ValueError("Wrong wide memory map")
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
