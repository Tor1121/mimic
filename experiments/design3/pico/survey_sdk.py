# SPDX-License-Identifier: Apache-2.0
"""Cross-check SDK imports of two pinned source trees at all possible offsets."""
import json
import os
from pathlib import Path
import subprocess

from mimic.asm import assemble

from sdk_loader import convert


def verify(image, prog, start):
    assert image.offset == start
    # Reconstruct the original operands from the loaded image. Only a
    # JMP can change, and then only its five-bit target can move.
    assert len(image.words) == len(prog.instructions)
    for word, original in zip(image.words, prog.instructions):
        if original >> 13 == 0:
            assert (word & ~31) == (original & ~31)
            assert (word & 31) - start == (original & 31)
        else:
            assert word == original
    cfg = image.config
    assert (cfg.execctrl >> 7) & 31 == prog.wrap_target + start
    assert (cfg.execctrl >> 12) & 31 == prog.wrap + start
    assert (cfg.execctrl >> 29) & 1 == prog.sideset_pindirs
    assert (cfg.execctrl >> 30) & 1 == prog.sideset_opt
    assert cfg.pinctrl >> 29 == prog.sideset_size
    labels = {k: v + start for k, v in prog.public.items() if k in prog.labels}
    assert image.labels == labels
    assert image.constants == {k: v for k, v in prog.public.items() if k not in labels}


def survey(key):
    files = sorted(Path(os.environ[key]).rglob("*.pio"))
    if not files:
        raise RuntimeError(f"no source files under {key}")
    programs = words = moved = cases = constants = labels = 0
    for path in files:
        raw = subprocess.check_output([os.environ["PIOASM"], "-v", "0", "-o", "json", path])
        doc = json.loads(raw)
        local = assemble(path.read_text())
        assert list(local) == [p["name"] for p in doc["programs"]], path
        for name, prog in local.items():
            starts = [prog.origin] if prog.origin >= 0 else range(33 - len(prog.instructions))
            image = convert(doc, name)
            verify(image, prog, starts[-1])
            programs += 1
            words += len(image.words)
            moved += int(image.offset != 0)
            constants += len(image.constants)
            labels += len(image.labels)
            for start in starts:
                verify(convert(doc, name, offset=start), prog, start)
                cases += 1
    print(f"{key}  {len(files)} files, {programs} programs, {words} words, "
          f"{moved} nonzero defaults, {cases} legal placements, "
          f"{constants} public constants and {labels} public labels")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run without -O for assertions")
    for key in ("PIO_EXAMPLES", "PIO_THIRD_PARTY"):
        survey(key)
