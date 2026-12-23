"""Join by the frozen inventory ID. No selection by observed output."""

from pathlib import Path
from collections import Counter
import csv
import sys
import numpy as np
from compare import BASE, HERE, table, play
from evidence import sensor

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


def packet_failures(path):
    """Count the original parser's rejection reasons at FIFO boundaries."""
    parser, _ = play.archive("usb_power_delivery")
    bits, failures = [], Counter()
    for line in path.with_suffix(".rtl").read_text().splitlines()[1:]:
        word = int(line.split()[1])
        bits.extend(map(int, bin(word)[3:]))
        if word >= 1 << 31:
            continue
        try:
            parser.packet(bits)
        except ValueError as error:
            label = str(error)
            if not bits:
                label = "empty timeout"
            elif bits[:63] == [1, 0] * 31 + [1]:
                label = "short alternating preamble"
            elif label.startswith("tuple.index"):
                label = "invalid symbol"
            failures[label] += 1
        bits = []
    return ", ".join(f"{count} {reason}" for reason, count in failures.most_common())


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
    if len(v) == 1:
        return (
            HARNESS,
            "observed",
            (
                "Selected probe was constant, folder specifies coil on probe 1"
                if k == "em4100"
                else "Selected bus remained constant, no testable transaction"
            ),
        )
    if k == "dcf77" and t[-1] < 59 * hz:
        return (
            HARNESS,
            "observed",
            "Whole-minute comparison on a capture of only 20 seconds",
        )
    if k == "am230x":
        low = dt[v == 0] * 1e6 / hz
        mark = next((x for x in low if x >= 100), 0)
        if row["expected"] == "0":
            count = sum(good for _, good in sensor(hz, t, v))
            if not count:
                return (
                    HARNESS,
                    "observed",
                    f"Requests around {mark:.0f} us, no complete reply for comparison",
                )
            if v[0] == 0:
                return (
                    HARNESS,
                    "observed",
                    "Request already low at sample zero, missing falling edge",
                )
            return (
                REF,
                "inferred",
                f"{count} checksum-valid pulse groups, no annotated reply. First request {mark:.0f} us, decoder range 750 to 25000 us",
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
        if rate == 106000:
            return (
                SETTING,
                "inferred",
                "106000 baud from label, repeated 78 us runs suggest nine bits at 115200 baud",
            )
        if v[0] == 0:
            return RX, confidence, "Attached inside a low symbol without a start edge"
        if dt[0] * rate / hz < 0.5:
            return (
                RX,
                confidence,
                "Initial sub-bit pulses, reference flags invalid starts while receiver samples through them",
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
            if row["outcome"] == "part" and "expected ['S']" in detail:
                return (
                    HARNESS,
                    "inferred",
                    "Last START near the file cut, host poll ends before listener reports it",
                )
            period = np.percentile(np.diff(t[rising]), 5)
            if period < 3 and confidence != "reproduced":
                return (
                    COARSE,
                    "inferred",
                    f"Only {period:.1f} samples per clock period near the fast end",
                )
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
                f"{detail}. {coincident} simultaneous clock rises and data falls",
            )
        if row["outcome"] == "part" and v[0] == 2 and v[-1] & 2:
            tail = np.diff((t[-2:] * int(row["clock"]) + hz - 1) // hz)[0]
            if tail < 5:
                return (
                    RX,
                    confidence,
                    f"Selected with clock high at entry. Only {tail} chip ticks after final rise to latch and drain last byte",
                )
        if len(rising) < 2:
            return HARNESS, "observed", "No complete clocked byte"
        period = np.percentile(np.diff(t[rising]), 5)
        ticks = period * int(row["clock"]) / hz
        if period < 3 and confidence != "reproduced":
            return (
                COARSE,
                "inferred",
                f"Fast clock periods occupy {period:.2f} recorded samples",
            )
        return (
            RX,
            confidence,
            f"{ticks:.2f} chip ticks per fast period, transmit work or select timing competes with sampling. {detail}",
        )
    if k == "can" and hz / rate < 3:
        return (
            COARSE,
            "inferred",
            f"{hz/rate:g} samples per bit, first frame fails independent CRC while reference skips CRC validation",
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
            "First parser rejections include " + packet_failures(f),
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
            HARNESS,
            "observed",
            "Address warning between bit groups resets the adapter before 32 bits",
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


def main(root, destination):
    first = table(BASE / "results.tsv")
    split = table(HERE / "split.tsv")
    halves = {h: table(HERE / (h + ".tsv")) for h in ("choose", "evaluate")}
    for h, group in halves.items():
        assert set(group) == {n for n, r in split.items() if r["half"] == h}
    candidates = {**halves["choose"], **halves["evaluate"]}
    rejected = {r["protocol"] for r in candidates.values() if r["change"] == "loss"}
    totals = Counter()
    with (destination / "comparison.tsv").open("w") as f:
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
    rows = list(table(destination / "comparison.tsv").values())
    misses = sorted(
        [r for r in rows if r["cause"] != "-"],
        key=lambda r: (r["cause"], r["protocol"], int(r["id"])),
    )
    with (destination / "causes.tsv").open("w") as f:
        fields = "cause protocol id half first second evidence reason".split()
        out = csv.DictWriter(
            f, fields, delimiter="\t", lineterminator="\n", extrasaction="ignore"
        )
        out.writeheader()
        out.writerows(misses)
    with (destination / "totals.tsv").open("w") as f:
        out = csv.writer(f, delimiter="\t", lineterminator="\n")
        out.writerow(
            "origin half protocol files first_full second_full first_part second_part first_wrong second_wrong first_unread second_unread gains losses".split()
        )
        for origin in ("hardware", "unclear", "synthetic", "all"):
            group = [r for r in rows if origin == "all" or r["origin"] == origin]
            for half in ("choose", "evaluate", "both"):
                subset = [r for r in group if half == "both" or r["half"] == half]
                for k in ["all"] + sorted({r["protocol"] for r in subset}):
                    matches = [r for r in subset if k == "all" or r["protocol"] == k]
                    counts = [
                        sum(r[attempt] == grade for r in matches)
                        for grade in ("full", "part", "wrong", "not read")
                        for attempt in ("first", "second")
                    ]
                    gains = sum(
                        r["first"] != "full" and r["second"] == "full" for r in matches
                    )
                    losses = sum(
                        r["first"] == "full" and r["second"] != "full" for r in matches
                    )
                    out.writerow(
                        [origin, half, k, len(matches), *counts, gains, losses]
                    )
                    if k == "all":
                        print(origin, half, *counts, gains, losses)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else HERE)
