# SPDX-License-Identifier: Apache-2.0
"""Append D3Y to the immutable earlier ledger. No board access or simulation."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path

import evidence as E
import followup as F
import matrix as M

RAW = "pico-2026-12-22-d3y.txt"
DIGEST = "744587189b69f72253e6336298e0fdd6b726bdcdd3a2dc48be3409263ac3a028"
EARLIER = "4004b646df79097210b9aebdd076f09689c820d230eb42810bacb2c687706b37"
GENERATOR = "19257ae00395d7e72aa37287be87e408c842f2493584f184940c769a60e4d361"
EMITTED = "f9ddcd022d7ace89234f92d6d63e6a1ab898b9e088e066c641f3f22c4dea0e67"


def observations():
    """Use pre-existing hypotheses for both columns. Read every actual word separately."""
    E.checked((E.HERE / "followup.py").read_bytes(), GENERATOR)
    if sha256(F.emit().encode()).hexdigest() != EMITTED:
        raise ValueError("D3Y instructions or emitted code changed")
    data = E.checked((E.DEC22 / RAW).read_bytes(), DIGEST)
    before = F.predicted("C2")
    clip, shift = F.predicted(), F.predicted(width="shift")
    # All three chips predict the same clipping rule for the side-N rows.
    prior = {k: clip[k] if k.startswith("side-") else v for k, v in before.items()}
    other = {k: shift[k] if k.startswith("side-") else v for k, v in clip.items()}
    return list(E.scalar(data, 1, RAW, "D3Y", prior, other))


def impact(key):
    if key.startswith(("side-6-", "side-7-")):
        return "W"
    if key.startswith("pindirs-"):
        return "R"
    if key.startswith(("levels-irqwait-", "dirs-irqwait-")):
        # The first sample differs only in PC. Both writers, release
        # and the independent auto program differ on actual pin latches.
        return "H" if key.endswith("-first") else "Y"
    if key.startswith(("plain-", "invert-", "reverse-", "rev31-")):
        return "Y"
    raise ValueError(f"unclassified D3Y difference at {key}")


def history():
    data = E.checked((E.HERE / "rows.tsv").read_bytes(), EARLIER)
    ledger, groups = M.compare(E.archive(), M.rows_from_table(data))
    if ledger != data:
        raise ValueError("earlier rows do not match sources")
    return ledger, groups


def ledger(results):
    table, groups = history()
    rows = observations()
    keys = {(r.group, r.key) for r in rows}
    if len(rows) != 92 or len(keys) != 92 or set(results) != set(M.CHIPS):
        raise ValueError("incomplete D3Y inventory")
    for chip, output in results.items():
        if set(output) != keys or any(type(v) is not int or not 0 <= v < 2**32 for v in output.values()):
            raise ValueError(f"missing, extra or invalid D3Y values for {chip}")
    counts = groups["D3Y"]
    for row in rows:
        values = [results[chip]["D3Y", row.key] for chip in M.CHIPS]
        diff = [c for c, answer in zip(M.CHIPS, values, strict=True) if answer != row.observed]
        code = impact(row.key) if diff else "-"
        counts["rows"] += 1
        counts.update(diff)
        if diff:
            counts[code] += 1
            counts.update((c, code) for c in diff)
        fields = [row.source, row.group, row.key, *(M.encode(row.group, value) for value in
                  (row.prediction, row.alternative, row.observed, *values)),
                  ",".join(diff) or "-", code, M.support(row)]
        table += "\t".join(fields) + "\n"
    return table, groups


def summary(groups):
    earlier = {k: groups[k] for k in M.ORDER}
    lines = M.summary(earlier).splitlines()[:2 + len(earlier)]

    def add(label, counter):
        n = counter["rows"]
        scores = [f"{n - counter[c]} / {counter[c]}" for c in M.CHIPS]
        effects = ", ".join(v for k, v in M.CODES.items() if counter[k]) or "—"
        lines.append("| " + " | ".join([label, str(n), *scores, effects]) + " |")

    add("D3Y · IRQ WAIT, MOV and side-set", groups["D3Y"])
    add("**All observations**", sum(groups.values(), Counter()))
    add("Excluding inferred program rows", sum((v for k, v in groups.items() if k != "random"), Counter()))
    add("Of which the three supplied files", sum((groups[k] for k in M.ORDER[5:] + ["D3Y"]), Counter()))
    add("Of which text printouts", sum((groups[k] for k in M.ORDER[3:] + ["D3Y"]), Counter()))
    return "\n".join(lines)


def receipt(work):
    lines = ["chip\ttest\tinstances\tclocks\tstatus"]
    for chip in M.CHIPS:
        clocks = 6932 if chip in ("main", "candidate-A") else 6934
        actual = (work / (chip + ".tsv")).read_text()
        if actual != f"replay_d3y.py::test_d3y\t1\t{clocks}\tidentical\n":
            raise ValueError(f"failed or incomplete D3Y replay for {chip}")
        lines.append(chip + "\t" + actual.rstrip())
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    args = ArgumentParser(description=__doc__)
    args.add_argument("work", type=Path, help="the five D3Y results from run_d3y.py")
    work = args.parse_args().work
    verified = receipt(work)
    data, totals = ledger({chip: M.load_trace(work / chip, chip) for chip in M.CHIPS})
    for name, text in (("all.tsv", data), ("d3y-native.tsv", verified)):
        (work / name).write_bytes(text.encode())
        if (E.HERE / name).is_file() and (E.HERE / name).read_bytes() != text.encode():
            raise SystemExit(f"changed replay result in {name}")
    print(summary(totals))
    print(M.impacts(totals))
