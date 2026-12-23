"""Join by the frozen inventory ID. No selection by observed output."""

from pathlib import Path
from collections import Counter
import csv
import sys
import numpy as np
from compare import BASE, HERE, table, play, FAMILIES

RX = "receiver program"
SETTING = "driver setting"
HARNESS = "our test adapter"
COARSE = "recording too coarse"
REF = "reference decoder"

BLOCKERS = {
    "swd": "Target exposes stores and replies, no passive transaction reader",
    "jtag": "Target and master interfaces lack a passive scan log",
    "ac97": "The receiver depends on a locally generated synchronous clock",
    "lpc": "Host generates clock and initiates the exchange",
    "sda2506": "Controller generates the control word and clock",
    "avr_pdi": "Programmer needs a command and expected reply length",
    "sle44xx": "No adapter for powered card and reader exchange",
    "swim": "No adapter for active controller and speed negotiation",
    "microwire": "No passive byte log from the memory target",
    "gpib": "Serial variant cannot use the parallel adapter",
    "pjdl": "Listener expects mode 4 and a supplied frame length",
    "sdq": "No adapter for the single-drop command exchange",
}


def diagnose(row, result, root):
    """Assign the earliest demonstrated blocker, then a likely cause."""
    k = row["protocol"]
    n = row["id"]
    detail = row["detail"]
    if detail.startswith("untested file"):
        return HARNESS, "observed", "No supported importer with a known time scale"
    if detail.startswith("untested"):
        return (
            HARNESS,
            "observed",
            BLOCKERS.get(k, "No adapter to drive this protocol and collect events"),
        )
    if detail.startswith("supplement"):
        return (
            SETTING,
            "observed",
            "Full-speed setting needs 48 MHz beyond the fixed 40 MHz ceiling",
        )
    if row["expected"] == "-":
        return REF, "observed", detail
    f = root / "work" / (n + ".npz")
    (hz, pins, rate, invert), t, v = play.read(f)
    dt = np.diff(t)
    confidence = "reproduced" if result["change"] == "gain" else "inferred"
    if k == "am230x":
        low = dt[v == 0] * 1e6 / hz
        mark = next((x for x in low if x >= 100), 0)
        if row["expected"] == "0":
            return (
                REF,
                "inferred",
                f"No complete reference frame. First request {mark:.0f} us, decoder range 750 to 25000 us",
            )
        return (
            RX,
            confidence,
            f"Fixed 1025 us start versus observed {mark:.0f} us, reply alignment or timeout",
        )
    if k == "uart":
        if row["outcome"] == "part" and int(row["received"]) + 1 == int(
            row["expected"]
        ):
            return (
                HARNESS,
                confidence,
                f"Host stopped polling at the cut. Final level lasted {dt[-1]*rate/hz:.2f} bit times",
            )
        if v[0] == 0 and dt[0] * rate / hz > 10:
            return (
                RX,
                confidence,
                "Already low at attachment, first framing event has no observed start edge",
            )
        if hz < 3 * rate:
            return COARSE, "inferred", f"Only {hz/rate:.2f} samples per bit"
        return RX, confidence, f"Start or sample phase disagreement at {rate} baud"
    if k in ("spi", "i2c"):
        rising = np.flatnonzero((v & 2 != 0) & (np.roll(v, 1) & 2 == 0))
        if not len(rising):
            return (
                HARNESS,
                "observed",
                "No rising clocks on the selected bus, no testable transaction",
            )
        if k == "i2c":
            if v[0] == 2:
                return (
                    RX,
                    confidence,
                    "Data low with clock high on entry, false initial START",
                )
            coincident = int(np.count_nonzero((v == 2) & (np.roll(v, 1) == 1)))
            return (
                RX,
                confidence,
                f"START or word alignment disagreement. {coincident} simultaneous clock rises and data falls",
            )
        if len(rising) < 2:
            return HARNESS, "observed", "No complete clocked byte"
        period = np.percentile(np.diff(t[rising]), 5)
        ticks = period * int(row["clock"]) / hz
        if period < 3:
            return (
                COARSE,
                "inferred",
                f"Fast clock periods occupy {period:.2f} recorded samples",
            )
        return (
            RX,
            confidence,
            f"{ticks:.2f} chip ticks per fast clock period, transmit work or select timing competes with sampling",
        )
    if k == "can" and hz / rate < 3:
        return (
            COARSE,
            "inferred",
            f"{hz/rate:g} samples per bit, first frame CRC differs on wire and in reference",
        )
    if k == "dmx512":
        return (
            RX,
            confidence,
            "False break on a clipped initial slot before the first start code",
        )
    if k == "usb_power_delivery":
        return (
            RX,
            confidence,
            "Packet acquisition, short preamble or empty timeout marker in the receive path",
        )
    if k == "modbus":
        return SETTING, "inferred", "Even parity on the wire, fixed 8N1 byte timing"
    if k == "rc6":
        return (
            SETTING,
            "inferred",
            "Fixed 16-bit receiver profile versus longer command field",
        )
    if k == "qi":
        return (
            HARNESS,
            "observed",
            "One-shot packet buffer never rearmed for the stream",
        )
    if k == "nec" and row["expected"] == "0":
        return (
            REF,
            "inferred",
            "Pulse pairs present, no complete annotated 32-bit group",
        )
    if (
        k == "em4100"
        and int(row["received"]) > int(row["expected"])
        and "ERR" not in detail
    ):
        return (
            RX,
            "inferred",
            "Additional tag at a capture boundary, complete parity-valid repeat not established",
        )
    if k == "wiegand":
        return SETTING, "inferred", "18-bit grouping leaves a partial group at the cut"
    reasons = {
        "em4100": "Manchester synchronization or parity rejection on a repeated tag",
        "dcf77": "Minute lost or discarded when the count differs from 59 marks",
        "tdm_audio": "Clock loop missed slots. Frame sync gives 1212 on the wire",
        "cec": "Low widths disagree with captured data or end bit",
        "usb": "Setup packet present, no complete decoded setup from the target",
        "nec": "Pulse timing or repeat framing disagreement",
        "rc5": "Manchester alignment or command field mismatch",
        "caliper": "Two falling-edge words expected instead of one rising-edge word",
    }
    return RX, "inferred", reasons[k]


def main(root):
    first = table(BASE / "results.tsv")
    split = table(HERE / "split.tsv")
    halves = {h: table(HERE / (h + ".tsv")) for h in ("choose", "evaluate")}
    for h, group in halves.items():
        assert set(group) == {n for n, r in split.items() if r["half"] == h}
    candidates = {**halves["choose"], **halves["evaluate"]}
    rejected = {r["protocol"] for r in candidates.values() if r["change"] == "loss"}
    totals = Counter()
    with (HERE / "comparison.tsv").open("w") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(
            "id half protocol origin first second cause evidence reason".split()
        )
        for n, r in first.items():
            h = split[n]["half"]
            c = candidates[n]
            k = r["protocol"]
            assert (k, r["outcome"], r["origin"]) == (
                c["protocol"],
                c["first"],
                c["origin"],
            )
            final = c["first"] if k in rejected else c["candidate"]
            assert c["first"] != "full" or final == "full"
            assert c["first"] != "part" or final in ("part", "full")
            cause = ("-", "-", "-")
            if r["origin"] == "hardware" and c["first"] != "full":
                cause = diagnose(r, c, root)
                totals[h, cause[0]] += 1
            writer.writerow([n, h, k, r["origin"], c["first"], final, *cause])
    print("Rejected families", sorted(rejected))
    for k in (RX, SETTING, HARNESS, COARSE, REF):
        print(k, totals["choose", k], totals["evaluate", k])
    assert sum(totals.values()) == 260


if __name__ == "__main__":
    main(Path(sys.argv[1]))
