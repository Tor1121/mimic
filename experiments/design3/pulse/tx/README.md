# Transmit eight channels without host service

An external source presents a fresh 16-byte message on five
pins after the SPI controller leaves. At 48 MHz the [program](send.pio)
builds a PXX1 pulse frame, including its check and inserted zeros.
The sender needs three machines. The fourth stays free. This uses
unmodified E1, with the compatibility and page-order options off.

This is a follow-up after round 4B. The registered outcome remains
**not done**. That round's four reference files did not supply the
check table. This experiment adds `radio/src/crc.h` at the same
revision `794b55ea24bb79e7c624d45c671dc0b588ba0e65`. Its SHA-256 is
`4c2d71be4cc63a0fd9560270c896afa166eb188289b49dce9dd0cfe62917829a`.
All 256 generated terms matched. The table file is a reference
only. The sender generates its own lookup data.

## What went over the wire

Both [original](evidence/clean/receipt.json) and
[altered](evidence/changed/receipt.json) programs ran from package
reset. Each capture covers 1,508,236 clocks after the reset
release, including clearing the store, all 648 SPI transactions,
pad setup and three messages 432,000 clocks apart. SPI finishes at
clock 211,468. The first input slot starts at 212,236. The first
low follows 2,258 clocks later. The **only** change in the second
command stream is instruction `4004` becoming `4044` at clock
192,012. SM1 packs the descending counter in place of the input
while SM0 still computes the correct check from the pins.

| Requested model | External reader | Check bytes | Pulse count | Altered model | Altered check bytes |
| ---: | ---: | --- | ---: | ---: | --- |
| [55](evidence/core/55.txt) | 55 | BC A9 | 160 | [254](evidence/core/55-bad.txt) | BC A9 |
| [22](evidence/core/22.txt) | 22 | 25 78 | 160 | [254](evidence/core/22-bad.txt) | 25 78 |
| [62](evidence/core/62.txt) | 62 | BD DF | 162 | [254](evidence/core/62-bad.txt) | BD DF |

Every channel was 1,024 in all three original readings. The
[external reader](evidence/clean/native.txt) reports check bytes.
The independent [pulse reader](read_wire.py) verifies them and
both flags. The [altered run](evidence/changed/native.txt) gave
three different readings from those requested. All three
payloads became `fedcba9876543210` twice. Their original checks
were still on the pins and all three were invalid for the new
data. The [six core replays](evidence/core/checked.tsv) cover
1,356,852 clocks between the model and RTL. All six package
transmissions match their core traces, from the first falling
edge to the end of the final high, without a resampled clock.

### One boot and all 63 identifiers

In a separate [capture](evidence/series/receipt.json), the sender
received all 63 identifiers in order with changing channel values.
The extra activity after the first 648 SPI transactions came from
the five data and strobe pins. At 48 MHz the package ran 27,428,236
clocks and emitted 10,165 pulses, including 85 inserted zeros.
The latest closing flag ended 169,682 clocks into a 432,000-clock
slot, leaving 70,318 clocks before the receiver's scheduled service
at 240,000. Model 2 took longest. The capture includes 20 messages
with no inserted zero and one with eight.

The [native reader](evidence/series/native.txt) found all 63 opening
flags, model IDs and checks. It agreed on every one of the 1,134
body and check bytes. It reported 61 closing flags and two errors.
The two again line up with checks
ending in five ones, `269F` on model 28 and `E79F` on model 63.
The remaining frames after 28 still decode. The [series check](check_series.py)
reads all five sampled bytes of every clock, including the quiet
intervals and every returned SPI byte.

The channel labels disagree in all 63 messages. On channels 1,
3, 5 and 7 the decoder swaps the low byte's two nibbles. In the
first message, `01 20 00` represents channels 1 and 2 with
values 1 and 2. The native reader prints 16 and 2. The original
all-1024 examples hid the difference because their low bytes
are zero.

The reference in `pulses/pxx1.cpp`, lines 130–134, sends the
low byte of the first channel intact, then four bits from each
channel, then the upper eight bits of the second. The reader in
`pxx1/pd.py`, lines 231–232, reverses the first two groups of
four bits when it prints the first value of each pair. This
predicts all 233 differing labels out of 504 (57, 58, 58 and
60 respectively). Every even channel agrees. The test preserves
each disagreement and compares the raw bytes separately.

### A disagreement at the closing flag

The decoder reports **Header error** after reading the ID 62
message and its altered control. BD DF ends in five ones. The bit
transport in `pulses/pxx1.h`, lines 82–105 and 164–168, inserts
a zero immediately after the fifth one, including at the very end
of the check. The flag is sent separately as a raw byte. The
[actual core wire](evidence/core/62.bin.gz) has two consecutive
short pulses there.

| Core sample interval, end excluded | Meaning |
| --- | --- |
| 130,880–132,032 | Last one of DF |
| 132,032–132,800 | Inserted zero |
| 132,800–133,568 | First zero of 7E |
| 133,568–140,480 | Six ones |
| 140,480–141,248 | Last zero |

The annotation starts at 132,032 and reads 00111111, or 3F.
Reading from 132,800 gives 01111110, or 7E. The pin test also
removes the inserted zero in a private copy and requires rejection.
In the single-frame 55 and 22 records the last pulse has no
following falling edge. The decoder gives no final header
annotation there. It reports both closing flags in the
three-frame recording. Keep these observations separate from
the model ID and channel results.

## Work per machine

| Machine | Words | Role |
| --- | ---: | --- |
| 0 | 18 | Read every nibble and its position, look up a 16-bit contribution and XOR it into the check. Hand 16 bits to SM1 through the check unit's bit input and IRQ 0. |
| 1 | 23 | Read the same 32 nibbles, pack four data words and the check, then signal SM2. Drive READY on GPIO12. |
| 2 | 22 | Receive one control word, four data words and one check word over the FIFO link. Generate the pulse train on GPIO5. GPIO6 and GPIO7 expose the coder output and provide physical readback. |

The source presents the high nibble first on GPIO3–0. Each slot
holds the nibble for 64 clocks. GPIO4 is low for 8, high for 16
and low for 40. Only the source drives these five inputs. The chip
drives GPIO5–7 with enable mask E0 throughout the live run. A weak
pull-up holds GPIO5 high before the chip takes it. The program
uses 512 of the 1,024 halfwords, one lookup engine, one check
unit and a coder. The line machine runs at 1.5 MHz. A zero stays
low for 384 clocks and a one for 768. Both are followed by 384
high clocks. The closing high merges into the idle level.

### Why a half-store table is sufficient

Write the old check as two bytes H and L. A byte B updates it
to `(L << 8) XOR T(H XOR B)`, where T is the reflected byte
remainder. [The table test](check_table.py) checks T against an
independent byte primitive for all 256 values. It checks
`T(a XOR b) = T(a) XOR T(b)` for all 65,536 pairs. Shifting,
extracting bytes and XOR are linear too. Starting from zero and
applying the update 16 times therefore preserves XOR of messages.

Any 16-byte input is the XOR of its 32 single-nibble messages.
The table holds the check of each possible single-nibble message,
including the zero choices. All 512 entries are also checked from
the serial programming trace. To accumulate a word, SM0 clocks it
through the 16-bit unit with polynomial 1. Each step rotates the
old top bit to the bottom with the input bit XORed into it. In 16
steps each position returns to its starting place with exactly one
bit XORed in. That proves the arithmetic for every 128-bit input.
The timing and instruction checks cover the recorded inputs only.

## Reproduce

Use Python 3.11 or later, pytest, Verilator and a C++17 compiler.
Start here in a checkout with the complete history. The archive
reader alone needs just Python and pytest.

```sh
python3 -B -m pytest -q check_records.py
work=$(mktemp -d)
lab=$(realpath ../..)
python3 -B "$lab/stage.py" --variant e1 "$work/e1"
make -C "$work/e1/verif/replay"
export REPLAY_SIM="$work/e1/verif/replay/obj_dir/Vreplay_top"
export PYTHONPATH="$work/e1/sw:$work/e1/verif/replay:$PWD"
export REPLAY_LOG="$work/replay.tsv" PULSE_TRIAL="$work/core"
mkdir "$PULSE_TRIAL"
python3 -B -m pytest -q check_table.py
python3 -B -m pytest -q -p recorder check_send.py
cmp "$REPLAY_LOG" evidence/core/checked.tsv
bash "$lab/boot/pins/build.sh" "$work/e1" "$work/pair"
bash build.sh "$work/pair" "$work/tx"
python3 -B run_pins.py "$work/tx/Vpackage" "$work/clean"
python3 -B run_pins.py "$work/tx/Vpackage" "$work/changed" --change
for name in clean changed
do
    python3 -BS read_pins.py "$work/$name" --core "$PULSE_TRIAL" \
        --save "$work/$name-checked" --wire "$work/$name-wire"
    cmp "$work/$name-checked/receipt.json" "evidence/$name/receipt.json"
done
python3 -BS run_pins.py "$work/tx/Vpackage" "$work/series" --sweep
python3 -BS read_pins.py "$work/series" --save "$work/series-checked" --wire "$work/series-wire"
cmp "$work/series-checked/receipt.json" evidence/series/receipt.json
python3 -B -m pytest -q check_series.py
```

Each `pins.gz` expands to five bytes per clock, sampled immediately
before the rising edge. The order is UI, UO, resolved bidirectional
bus, chip output and output enables. The command and input log is
in `plan.json.gz`. The [reader](read_pins.py) reconstructs both SPI
directions, verifies each strobe and checks pad feedback before
decoding the pulses. The exported pulse stream begins with the
first input slot. Its bytes are 0 or 1, one per system clock.

To repeat the native comparison, use the adapter from the same
repository and the pinned build recipe. Use a matching Python
runtime and development headers. The compiler and decoder build
need the dependencies described in that recipe. The [test](fresh.py)
starts a separate process for every capture. A missing decoder,
missing reading or nonzero exit cannot count as a rejection.

```sh
ref=d369219d12dfeaa5d33544c8aad8f9f680310ed1
git cat-file -e "$ref" || git fetch --no-tags --no-write-fetch-head --refmap= origin "$ref"
mkdir "$work/judge"
for name in capture4.c build4b.sh
do
    git show "$ref:verif/heldout/$name" >"$work/judge/$name"
done
(cd "$work/judge" && sh build4b.sh)
PULSE_CAPTURE="$work/judge/capture4" python3 -B -m pytest -q fresh.py
"$work/judge/capture4" "$work/judge/dsview/libsigrokdecode4DSL/decoders" pxx1 pxx1 48000000 \
    <"$work/series-wire.bin" >"$work/series-native.txt"
cmp "$work/series-native.txt" evidence/series/native.txt
```

This covers ordinary lower-bank pulse messages on digital package
models with ideal clocks and pad readback. It leaves electrical
levels, a real radio link, binding, failsafe, other banks, serial
transport and tolerance to an untimed data source unchecked.
