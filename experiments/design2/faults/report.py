"""Publish or reproduce the two fault tables after checking all 233 site identities."""
import argparse
from collections import Counter
import json
from pathlib import Path

import evidence as ev
import inventory as inv
import outputs

DATA = inv.HERE / "evidence.json"
PAGE = inv.HERE / "results.md"


def code(value):
    return "`" + value.replace("|", r"\|") + "`"


def observation(row, ruling):
    if ruling == "invalid":
        return "Does not build", code(row["detail"])
    if ruling == "equivalent":
        return "Equivalent", "Induction on the paired receivers"
    if ruling == "standing":
        return code(row["check"]), code(row["detail"])
    witness = next(value for value in row["bus"].values() if value)
    return ("New pin test" if witness.startswith(("preamble.", "skew_pins.")) else "New bus test"), code(witness)


def summary(record):
    return Counter(ev.verdict(row, record["controls"]) for row in record["edits"])


def by_file(record):
    files = {}
    for row in record["edits"]:
        name = row["edit"].split(":")[0]
        files.setdefault(name, Counter())[ev.verdict(row, record["controls"])] += 1
    return "\n".join(f"| {code(name)} | {sum(c.values())} | {c['invalid']} | {c['standing']} "
                     f"| {c['new']} | {c['equivalent']} | 0 |" for name, c in sorted(files.items()))


def render(record):
    counts = summary(record)
    before = counts["standing"]
    added = counts["new"]
    harmless = counts["equivalent"]
    caught = before + added
    rows = record["edits"]
    previous = record["previous"]
    unknown = [row for row in rows if row.get("undecided")]
    deeper = [row for row in rows if "deep" in row]
    witnesses = sum(bool(row["deep"]) for row in deeper)
    receiver = {row["index"] for row in rows if row["edit"].startswith("mimic_mrx.v:")}
    hits = outputs.first_hits(record["outputs"], receiver, set(ev.MITER))
    invalid = counts["invalid"]
    build = "does not build" if invalid == 1 else "do not build"
    also = [str(row["index"]) for row in rows
            if row.get("paired") and row["verdict"] == "caught"]
    lines = [f"""# Planted faults in the two-feature chip

**Of {len(rows)} planted hardware faults, {invalid} {build}, the
checks now catch {caught} and {harmless} cannot change behaviour.**
Standing checks caught {before}. New tests caught {added} more.
Machine-checked proofs support all {harmless} remaining
verdicts. None rest on reading the code. The earlier {len(previous)}
equivalence verdicts all still hold. They form a separate list.

Each edit counts once. A build failure comes first. Next comes a
failed check. Where the checks find nothing, equality has to be
proved. A check of internal state can detect a change that software
cannot see. The receiver output comparison also passed for
row {', '.join(also) or '—'}. We count that row once as detected.

| Scope | Planted | Do not build | Caught before new tests | Additional catches | Equivalent | Unresolved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
{by_file(record)}
| Two-feature diff | {len(rows)} | {counts['invalid']} | {before} | {added} | {harmless} | 0 |

[How to rerun](README.md) · [Recorded checks and changed file hashes](evidence.json)

The base is `{record['base'][:7]}` on main. The candidate source is
`{record['source']}`. Each test passed on a clean copy before we
tried it on an edit. We stopped each series at its first witness.
This gives one way to catch an edit. It does not list every possible
way. The standing checks include the ones shipped with the two changes.

**What the two new catches mean**

* Row 2 makes virtual pin 30 read one at reset with an empty mask.
  The [core read](reset.sv) sees the error. The [release proof](release.py)
  shows that it clears on the next rising edge without changing any
  external output or enable.
* Row 91 lets a damaged preamble start a frame. A [one-instruction
  program](preamble.sv) reports it on output 4 at clock 40. This
  difference reaches a package pin.

A counterexample must start at reset. A failure to complete induction
and a time limit earn no credit. The short induction attempt was
inconclusive on {len(unknown)} edits. The table reports only a definite
witness or a proof.

## Changed lines

Each place gives the file, line and column in the candidate. A test
name ends in the storage type. A property name without a storage
type checks the receiver directly. Both new host tests and the two pin
tests run with both storage types. Cycle counts start at the beginning
of that test. Wave clocks start at zero after SPI setup.

| Row | Place | Single edit | Check or verdict | Witness |
| ---: | --- | --- | --- | --- |"""]
    for row in rows:
        place, edit = row["edit"].split(" ", 1)
        check, detail = observation(row, ev.verdict(row, record["controls"]))
        lines.append(f"| {row['index']} | {place} | {code(edit)} | {check} | {detail} |")
    lines.append(f"""
## What did a longer search find?

We also followed the original receiver assertions for up to
{ev.longer.DEPTH} half steps from reset on the {len(deeper)} edits where the
short receiver proof did not close. This found {witnesses} failures
with traces. This search changes the engine and depth. None of its
results adds a catch to the totals. A blank result would tell us
only that no counterexample appeared within the bound.

| Row | Assertion | Half step |
| ---: | --- | ---: |""")
    for row in deeper:
        hit = row["deep"]
        where, when = (code(hit["detail"]), hit["step"]) if hit else ("—", "—")
        lines.append(f"| {row['index']} | {where} | {when} |")
    lines.append(f"""
## Can the receiver outputs tell us which copy is faulty?

**{len(hits)} of the {len(receiver)} receiver edits changed a frame
flag, a valid flag or a valid bit.** The first {record['outputs'][0]['clocks']:,}
clocks exposed {len(record['outputs'][0]['found'])}. Another
{record['outputs'][1]['clocks']:,} clocks covered the missing boundary
cases. The {len(ev.MITER)} quiet copies passed induction. None of these
extra runs changes the totals at the top.

The [input generator](outputs.py) names each waveform. Phase 1 shifts
it by half a clock. Count from clock 0 of that waveform. The three
bits, left to right, are frame, valid and data. Ignore the last bit
when valid is zero. These signals are at the receiver boundary, inside
the chip. Each row gives the first difference in input order.

<details>
<summary>All {len(hits)} receiver witnesses</summary>

| Row | Mode | Wave | Phase | Clock | Clean | Planted |
| ---: | ---: | --- | ---: | ---: | --- | --- |""")
    for i in sorted(hits):
        _, mode, wave, phase, tick, a, b = hits[i]
        lines.append(f"| {i} | {mode} | {wave} | {phase} | {tick} | `{a:03b}` | `{b:03b}` |")
    lines.append("""
</details>

## Are the earlier proofs still true?

The proof keys are those in the earlier report on main at
`verif/mutation/unnoticed/results.md`. The same four scripts ran
on the candidate source. The logs name 60 sites directly. Common
properties cover 12 more. [The log check](historical.py) matches
each site to its proof and checks the negative controls. **E**
compares every next state and output from a shared state. **W** uses
induction on the held page word. **C** covers the sequencer, loads
and both storage types. **P** checks serial host effects and startup.
**S** checks machine masks and refill. **T** covers the store's
stream, tag and startup rules. **L** compares all store outputs
including memory requests. **B** uses the functional SRAM model
with self-test disabled.

Only the global setup assignment moved. Its full line, edit and
column match. We also [compared all 16 global registers](repeated.py)
and reran the earlier receiver comparison with 48 MHz support enabled.

| Original place | Candidate place | Single edit | Proof | Still holds |
| --- | --- | --- | --- | --- |""")
    for row in previous:
        place, edit = row["edit"].split(" ", 1)
        before = place.replace("mimic_core.v:400:35", "mimic_core.v:401:35")
        lines.append(f"| {before} | {place} | {code(edit)} | {row['proof']} | Yes |")
    lines.append("""
**What I did not check.** These are single edits on the four-machine
chip. I did not rerun the earlier full-chip fault list, combine edits,
model physical defects, check the timing of faulty chips or test silicon.
The register checks include a read at reset release that the slower
external SPI interface cannot make in a single clock.
""")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", type=Path, help="read a directory of completed jobs")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.write and args.collect is None:
        parser.error("--write requires --collect")
    record = ev.collect(args.collect) if args.collect else ev.read(DATA)
    ev.validate(record)
    page = render(record)
    if args.write:
        DATA.write_text(json.dumps(record, indent=2) + "\n")
        PAGE.write_text(page)
    else:
        ev.require(ev.read(DATA) == record, "Recorded evidence differs")
        ev.require(PAGE.read_text() == page, "Reported tables differ")
    print(dict(summary(record)), len(record["previous"]), "earlier verdicts")


if __name__ == "__main__":
    main()
