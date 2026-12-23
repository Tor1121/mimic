# Second attempts, not blind

The registered score remains **4 of 8** (1 of 4 in round 4 and 3 of 4 in
round 4B). These attempts used the [review](../draw4/REVIEW.md) and the
four original reports. The [rules](RULES.md) were committed before the
first new decode. All results here are separate from the registration.

## Infrared

Each PIO file and driver is a byte-for-byte copy of its delivery. The
test copies change how the measured press is presented and how the
answer is checked. The chip still sends a full press, including both
iterations. Each test saves the flat envelope from first mark through
the last space before DONE. The tests measure frequency over complete
rise-to-rise periods inside marks and use the original strict command.

The [raw input description](../draw4/checks/decode-help.txt) permits
brackets. The published formulas give the following sequence roles.

| Protocol | Intro | Repeat | Ending | Boundary |
|---|---|---|---|---|
| [Epson](epson/) | `[]` | hold | release | 15 pairs per group |
| [Xiaomi](xiaomi/) | `[]` | frame | absent | 12 pairs per group |
| [Humax 4Phase](humax_4phase/) | T = 0 | T = 1 | absent | 95 ms elapsed |

For Epson and Xiaomi the two repeats must match in chip clocks before
either is submitted. Each gets its own one-line input with an empty
intro. Both Epson inputs include the same measured release. Thus two
strict readings cover a press for these protocols. This differs from
the registered single flat line per press. Humax uses one line containing
both extents. No boundary uses field values or a decoder response.

Each row gives all the external fields in the indicated order, in decimal.
The readings agreed across chip clocks and across repeated submissions.
The host supplied the same data to both programs. No control retained
the original reading.

| Protocol and field order | Seed index | Original | Changed PIO |
|---|---:|---|---|
| Epson D S OBC T1 T2 F1 F2 | 0 | 211 155 7 0 0 3 0 | 89 153 37 2 2 1 2 |
| | 1 | 246 22 21 2 0 1 2 | 86 150 21 2 2 1 2 |
| | 2 | 140 173 37 1 1 0 1 | 166 165 37 1 1 2 1 |
| Xiaomi D F | 0 | 235 32 | 32 235 |
| | 1 | 207 251 | 251 207 |
| | 2 | 236 90 | 90 236 |
| Humax 4Phase D S F | 0 | 20 27 50 | 20 24 50 |
| | 1 | 23 62 70 | 20 2 64 |
| | 2 | 44 30 106 | 32 18 10 |

* Epson shortens two-unit data marks to one. Both 40 and 8 MHz runs
  include the two 75 ms spaces and the 250 ms release space.
* Xiaomi swaps D and F in PIO. The XOR and the 30 ms extents survive.
  Both frames are checked at 40 MHz.
* Humax redirects dibit 11 to 00. The bracketed result has no position
  metadata, so the test checks the two extents on the pads and requires
  one unambiguous D, S, F reading. It reads both receivers before the
  recorder closes their simulations, at 40 and 5.6 MHz.

All three separate loopback checks recovered the original data and
different data on the controls. Epson uses the carrier. Xiaomi and Humax
use the envelope. The original infrared failures were in the input
presentation. No transmitter instruction needed a repair.

## pxx1

The registered reference set lacked the lookup values. The
[additional header and digest](RULES.md) pin the definition at the same
source commit. The [driver](pxx1/driver.py) checks the file digest and
reads the 256 constants as data. It starts at zero, updates once per
protected byte, emits the high CRC byte first and inserts a zero after
each five consecutive ones, including across bytes and through the CRC.
The two 7E delimiters are outside stuffing and CRC coverage.

At 40 MHz, SM0 uses 27 instructions and a 1 µs tick. It generates both
raw flags and times the data on pad 0. The host preloads five words
through single-line 5 MHz SPI into the joined TX FIFO. No mid-frame
service, store access, hardware CRC, pin matching or four-line transfers.
The line is pulled high until output enable. Each capture has 381,472
samples including setup, idle and readback. Low widths are 320 or 640
clocks followed by 320 high clocks, with the last high continuing into
idle. The shortest symbol is 16 µs. The test checks both flags, removes
stuffing, checks the complete body and binds the decoder's ID to its
measured interval immediately after sync.

| Seed index | ID read | ID sample interval | CRC read | Symbols with flags | Changed ID |
|---|---:|---|---|---:|---:|
| 0 | 55 | [27246,33966) | BCA9 | 160 | 0 |
| 1 | 22 | [27246,33326) | 2578 | 160 | 0 |
| 2 | 62 | [27246,34606) | BDDF | 162 | 0 |

All three readings include eight channels of 1024. The changed
[program](pxx1/pxx1.pio) makes `jmp !x high` unconditional. Every body
symbol becomes a zero while the flags and symbol count stay intact.
The same external comparison sees model ID 0 in [27246,32366) every time.
Separately, SM1 uses ten instructions, the joined RX FIFO and a 64 µs
stall timeout. It samples 12 µs after each falling edge. Its recovered
wire bits match the measured symbols on all six transmissions.

**Decoder limit at the closing flag.** All three IDs, channel groups
and CRC values are correct. The decoder does not annotate a complete
closing flag for a single isolated frame. For ID 62 it also reports
`Header error` at [128366,135406), after the correct CRC annotation.
BDDF ends in five ones. The required stuffed zero occupies
[128366,129006). The decoder labels the eight symbols starting there
as 3F. The actual flag starts at 129006 and is 01111110, including
the last low starting at 135406. The test checks both the warning and
the complete physical flag. This is a decoder boundary issue. Removing
the stuffed zero would violate the sender formula. The changed program
for 62 also gets a header error because its two former stuffing slots
are now ordinary zeros. No clean external end-of-frame claim is made.

During development the first wire captures used TX alone and yielded
the same IDs. A local edge-count assertion initially counted the end
of idle as a falling edge. Excluding that non-edge from the list of
transitions fixed the test. No samples were removed from the decoder input.

## Replay and reproduction

The [per-test replay log](replay.tsv) records the model count, clock count
and outcome. Shared captures account for the zero-clock assertion rows.
The [evidence archive](evidence.zip) contains the full flat and bracketed
inputs, the replay run logs with readings, and the six wire captures with
both decoder streams. Every flat capture matched the corresponding
[original digest](../draw4/checks/). No simulation was excluded.

The infrared replays ran in separate processes. The copied tests now
import their local drivers relatively so they also collect together.
A combined model run after that import change passed 32 tests covering
8 MHz Epson, 5.6 MHz Humax and both remaining suites in full.

| Attempt | Tests passed | Chips | Clocks compared | Differences |
|---|---:|---:|---:|---:|
| Epson | 19 | 12 | 137,249,348 | 0 |
| Xiaomi | 10 | 6 | 14,798,256 | 0 |
| Humax 4Phase | 18 | 12 | 55,806,720 | 0 |
| pxx1 | 3 | 6 | 2,288,832 | 0 |
| Total | 50 | 36 | 210,143,156 | 0 |

Run from the repository root. Use Java 21 and the registered native
build environment from the [wire brief](../BRIEF4b.md). The test runs
used Python 3.11.11 with a JIT, pytest 8.4.2 and the existing replay
target. The native adapter used Python 3.12. Set `PY` to the test
interpreter if it differs from `python3`.

```sh
set -eu
PY=${PY:-python3}
s=verif/heldout/second4
export CAPTURE_DIR="$(mktemp -d)"
export IRP_JAR="$CAPTURE_DIR/irp.jar"
export PXX1_CRC_HEADER="$CAPTURE_DIR/crc.h"
export DECODERS="$CAPTURE_DIR/dsview/libsigrokdecode4DSL/decoders"
curl -fsSL "$(awk '/^curl / {print $3; exit}' verif/heldout/runs4/epson/ORGANISER.md)" -o "$IRP_JAR"
curl -fsSL "$(awk '/https:.*crc.h$/ {print $1}' "$s/RULES.md")" -o "$PXX1_CRC_HEADER"
python3 verif/heldout/round4.py verify "$IRP_JAR"
cp verif/heldout/build4b.sh verif/heldout/capture4.c "$CAPTURE_DIR"
(cd "$CAPTURE_DIR" && sh build4b.sh)
"$CAPTURE_DIR/capture4" "$DECODERS" pxx1 pxx1
make -C verif/replay
export PYTHONPATH=sw:verif/replay
for d in epson xiaomi humax_4phase pxx1; do
    REPLAY_LOG="$CAPTURE_DIR/$d.tsv" "$PY" -m pytest -q -s -p recorder \
        --basetemp="$CAPTURE_DIR/$d" "$s/$d"
    if test "$d" != pxx1; then
        manifest="$PWD/verif/heldout/draw4/checks/$d/captures.sha256"
        (cd "$CAPTURE_DIR/$d" && sha256sum -c "$manifest")
    fi
done
```

The infrared invocation for each bracketed file is unchanged.

```sh
java -jar "$IRP_JAR" decode --strict --keep-defaulted --protocol "$name" --frequency "$hz" --input "$file"
```

These five probes each exited 1. The missing file produced a file error
for all four suites. The empty directory caused the adapter to exit 1.
No such error counts as a rejected control.

```sh
expect_failure() {
    status=0
    "$PY" -m pytest -q -x "$@" || status=$?
    test "$status" = 1
}
mkdir "$CAPTURE_DIR/empty"
for d in epson xiaomi humax_4phase; do
    IRP_JAR="$CAPTURE_DIR/absent.jar" expect_failure "$s/$d" -k 'comparison or judge'
done
CAPTURE_DIR="$CAPTURE_DIR/empty" expect_failure "$s/pxx1"
DECODERS="$CAPTURE_DIR/empty" expect_failure "$s/pxx1"
```

## What was not checked

No physical chip, optical link, radio module or independent receiver was
tested. The wire run covers one normal pulse frame per reset. It does
not establish continuous operation, non-centred channels, binding,
failsafe, serial modes or external validation of the CRC arithmetic.
Replay checks observable outputs, enables and host reads, without
comparing internal register state.
