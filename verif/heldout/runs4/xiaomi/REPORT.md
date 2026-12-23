# Held-out round 4 · Xiaomi

| Protocol | Transmitter verdict | Receiver (separate) |
|---|---|---|
| Xiaomi | **Not done**. All three complete presses passed pad checks, but the specified strict judge returned no reading for any of them. | SM2 recovered both frames of all three presses and the swapped bytes in all three controls. |

The missing evidence is a positive external decode and its loss under
the PIO change. The diagnostic below shows where strict matching stops.
I found no hardware bound. No follow-up messages or hints were received.

Elapsed time was about 7½ minutes from branch checkout through verification
and report. I ran the three pytest selections in parallel with
`-k "i0 or draw"`, `-k "i1 or draw"` and `-k "i2 or draw"`. Across the
ten distinct tests, seven passed and the three strict comparisons failed.
Each selection took about two minutes.

## Reproduction

Base commit `ae2ad2d47c53db8e519b83241db508e46aecd1e6`, branch
`heldout4/xiaomi`. From the repository root on the branch, with Python
3.12.14, pytest 8.4.2 and Debian OpenJDK 21.0.13, run

```sh
export IRP_JAR="$(mktemp -d)/irp.jar"
curl -fLsS https://repo.maven.apache.org/maven2/org/harctoolbox/IrpTransmogrifier/1.2.14/IrpTransmogrifier-1.2.14-jar-with-dependencies.jar -o "$IRP_JAR"
echo "bd65fa947bf0698fc0c9eed50ad8ed2e300fae8c8bbbf33e71219956fb2b494e  $IRP_JAR" | sha256sum -c -
java -jar "$IRP_JAR" version
java -jar "$IRP_JAR" list --irp --documentation 'Xiaomi'
export PYTHONPATH="$PWD/sw"
run=verif/heldout/runs4/xiaomi
python -m mimic.asm "$run/xiaomi.pio"
python -m pytest -q -s "$run/test_xiaomi.py"
```

The only specification was the Xiaomi entry in IrpTransmogrifier 1.2.14,
`IrpProtocols.xml` dated 2024-12-27. The documentation identifies a Mi Box
streaming device. I did not follow the links. The IRP is

```text
{36k,290,msb}<2,-2|2,-3|2,-4|2,-5>(1000u,-2,D:8,F:8,C:4,2,^30m)* {C=(D:4:4^D:4^F:4:4^F:4)} [D:0..255,F:0..255]
```

For each of D and F the draw is the unsigned big-endian SHA-256 digest
of UTF-8 `round4:Xiaomi:i:parameter` modulo 256, i.e. its last byte.
These are the first three tuples, frozen before decoding. No duplicates
or substitutions. C is the XOR of the four nibbles, computed on the host.

| i | Seeds | D | F | C | SM0 FIFO word | Final space per frame (clocks) |
|---|---|---:|---:|---:|---|---:|
| 0 | `round4:Xiaomi:0:D`, `round4:Xiaomi:0:F` | 235 | 32 | 7 | `0xeb207483` | 464000 |
| 1 | `round4:Xiaomi:1:D`, `round4:Xiaomi:1:F` | 207 | 251 | 7 | `0xcffb739b` | 371200 |
| 2 | `round4:Xiaomi:2:D`, `round4:Xiaomi:2:F` | 236 | 90 | 13 | `0xec5ad449` | 440800 |

## How the press runs

SM0 (27 words) holds the FIFO word in ISR, loads OSR from it twice and
shifts left. A 20-bit threshold without autopull makes `!osre` distinguish
the ten dibits from the final mark. Each digit s takes a mark of two units
and a space of 2+s units, in order from the top of D to the bottom of C.
One unit is 29 ticks of 400 clocks at 40 MHz. After the last mark, the
remaining 12 bits count out the space to the 30 ms boundary. The driver
subtracts the durations already sent and five ticks of loop overhead.
The repeat reload and the last pass's NOP cost one tick each. There is
no separate introduction or ending in this entry. Release ends the second
extent with both outputs quiet.

SM1 (3 words) sees IRQ 0 as level input 16. It waits one tick, drives high
for 11 and low for 20, then checks the gate again. SM0 raises the gate
with the mark and drops it 10 µs before the mark ends, during the last
pulse's low phase. This prevents another pulse at the leader boundary.
The entry gives no duty factor. I used 11/32. Rounding the divider to the
nearest 1/256 gives 34 + 185/256 clocks per tick. The mean programmed
period is 1111.125 clocks against 1111 + 1/9 ideal.

The host uses the transaction-level SPI model at 5 MHz, loads the programs,
preloads one 32-bit word into the four-word TX FIFO and enables the machines
together. It stays silent for the whole press. SM0 returns to a blocking
pull. Two receive words fit in the ordinary four-word RX FIFO until the
host reads them afterwards. No store streams, lookup, addressed writes,
pages, hardware CRC, PIN_MATCH, FIFO links or four-line FIFO transfers.

## Pad measurements

The fastest and only chip clock tested was 40 MHz. SM0 drove pad 12
(envelope), SM1 pad 13 (modulated output). The test takes all clocks from
the first rising envelope edge up to the rising edge of pad 14 (SM0 done).
It also checks that the outputs stay quiet afterwards. Each press has
2,400,000 samples, 48 alternating runs, two frames of 1,200,000 clocks
each, or 33⅓ frames/s while held. The shortest symbol was 46,400 clocks
(1,160 µs). Frame rate includes the trailer and final space.

The leader has 40,000 clocks on and 23,200 off. All other marks last
23,200 clocks. The symbol spaces measure 23,200, 34,800, 46,400 or
58,000 clocks. The table above includes the last space. Every envelope
run and both frame boundaries have zero clocks of error. The tests read
each dibit back from those spaces in both frames and check the bytes and
the XOR separately.

Each press has 534 pulses, 36 per leader and 21 per shorter mark
(20.88 nominal cycles), all inside the envelope. The high widths of 381
and 382 clocks differ from the ideal 11/32 duty width by −0.944 and
+0.056 clock respectively. The rising-edge periods of 1,111 and 1,112
clocks have errors of −1/9 and +8/9 clock. Frequency is 40,000,000
times the 510 within-burst periods divided by their total clocks,
rounded to nearest Hz, halves up. The first rise lags the envelope
because SM1 tests the flag on its next tick and drives on the following
one. The last low measures from the final falling carrier edge to the
falling envelope edge.

## Receiver

SM2 (20 words) listened on the active-high envelope through SYSCFG
loopback. It looks for a mark still high after 790 µs and follows each
symbol's falling edge. It probes for the next mark 720, 1010, 1300 and
1590 µs later. The probe number supplies the two bits. After the trailer
falls it pushes one 20-bit word. The host checks C. This is a receiver
for an already demodulated input. It does not independently enforce every
duration, detect key release, or filter noise. The pad checks separately
verify the full timing. No optical link, silicon, RTL or independent
remote was tested. An IR LED driver and a demodulating front end would
be needed for a physical link. No additional chip feature was needed
to produce or read the measured waveforms.

## External comparison

For each whole capture the test writes each run as
`(clocks + 20) // 40` microseconds, one space-separated line. Every run
is an exact number of microseconds. The test verifies the jar digest and
Java major version and runs

```sh
java -jar "$IRP_JAR" decode --strict --keep-defaulted --protocol 'Xiaomi' --frequency "$hz" --input "$file"
```

The negative control changes the PIO source before assembly. Six shifts
replace `mov isr, osr`, exchanging D and F while copying the low 16 bits
unchanged. This takes all 32 words of SM0. The host still sends the
identical word. Swapping the bytes preserves both the XOR and the sum of
the space lengths, so the control should be a different valid command.

### Results by press

All times in the first three measurement columns are chip clocks.
The frequency column is the integer passed to the judge. Each RX pair
was received twice. The last columns give the process exit code and raw
streams in Python string notation, where `'\n'` is a single line feed.

| i | PIO | 510 periods | First rise | Last low | Hz | RX (D,F) | Exit | stdout | stderr |
|---|---|---:|---:|---:|---:|---|---:|---|---|
| 0 | good | 566674 | 40–70 | 526–681 | 36000 | (235, 32) | 0 | `'\n'` | `''` |
| 0 | bad | 566673 | 35–67 | 528–686 | 36000 | (32, 235) | 0 | `'\n'` | `''` |
| 1 | good | 566676 | 40–67 | 529–681 | 35999 | (207, 251) | 0 | `'\n'` | `''` |
| 1 | bad | 566675 | 35–62 | 533–686 | 35999 | (251, 207) | 0 | `'\n'` | `''` |
| 2 | good | 566677 | 36–65 | 531–681 | 35999 | (236, 90) | 0 | `'\n'` | `''` |
| 2 | bad | 566674 | 37–69 | 526–686 | 36000 | (90, 236) | 0 | `'\n'` | `''` |

There was no named reading, hence no ambiguity among readings. The blank
control output cannot demonstrate loss of a reading when the original
produced none either. All three strict comparisons fail
because the original produced no named decode. No check is skipped or
marked as an expected failure. Earlier measurements of good 0, 1 and 2
and bad 0 also gave exactly the blank outputs recorded here, before the
strict assertions were added.

### Where the comparison stops

For diagnosis only, I repeated the good i=1 invocation on the same file
with the tool's `--loglevel FINE` before `decode`. The log below shows the
48 durations in the introduction and empty repeat and ending sections.
The Xiaomi IRP puts the entire body in the repeating section. The tool's
`decode --help` describes strict mode as requiring the introduction and
repeat to match exactly. It reports a failure at the introduction,
before a D or F comparison. I kept the specified single line, strict mode
and full press for scoring. I did not insert section markers, discard a
frame, use repeat finding or change the tolerance.

Diagnostic stderr verbatim, with stdout again a single newline

```text
[org.harctoolbox.irp.NamedProtocol recognize] FINE: Protocol: Xiaomi: "{36k,290,msb}<2,-2|2,-3|2,-4|2,-5>(1000u,-2,D:8,F:8,C:4,2,^30m)* {C=(D:4:4^D:4^F:4:4^F:4)} [D:0..255,F:0..255]", actual data: Freq=35999Hz[+1000,-580,+580,-1450,+580,-580,+580,-1450,+580,-1450,+580,-1450,+580,-1450,+580,-1160,+580,-1450,+580,-870,+580,-1450,+580,-9280,+1000,-580,+580,-1450,+580,-580,+580,-1450,+580,-1450,+580,-1450,+580,-1450,+580,-1160,+580,-1450,+580,-870,+580,-1450,+580,-9280][][]
[org.harctoolbox.irp.BitspecIrstream decode] FINE: intro >Level 0: "<2,-2|2,-3|2,-4|2,-5>()+", IrSequence: [1000,580,580,1450,580,580,580,1450,580,1450,580,1450,580,1450,580,1160,580,1450,580,870,580,1450,580,9280,1000,580,580,1450,580,580,580,1450,580,1450,580,1450,580,1450,580,1160,580,1450,580,870,580,1450,580,9280]
[org.harctoolbox.irp.BareIrStream decode] FINE: >Level 1: ""
[org.harctoolbox.irp.BareIrStream decode] FINE: <Level 1: ""
[org.harctoolbox.irp.BitspecIrstream decode] FINE: <Level 0: "<2,-2|2,-3|2,-4|2,-5>()+"
[org.harctoolbox.irp.Decoder lambda$decodeIrSignal$2] FINE: Protocol Xiaomi did not decode: Intro sequence was not matched
[java.lang.Shutdown logRuntimeExit] FINE: Runtime.exit() called with status: 0
```

### Complete measured inputs

Each filename labels the following line. Only the numbers went into its
file. Units are microseconds.

```text
0-good.txt
1000 580 580 1450 580 1160 580 1160 580 1450 580 580 580 1160 580 580 580 580 580 870 580 1450 580 11600 1000 580 580 1450 580 1160 580 1160 580 1450 580 580 580 1160 580 580 580 580 580 870 580 1450 580 11600
0-bad.txt
1000 580 580 580 580 1160 580 580 580 580 580 1450 580 1160 580 1160 580 1450 580 870 580 1450 580 11600 1000 580 580 580 580 1160 580 580 580 580 580 1450 580 1160 580 1160 580 1450 580 870 580 1450 580 11600
1-good.txt
1000 580 580 1450 580 580 580 1450 580 1450 580 1450 580 1450 580 1160 580 1450 580 870 580 1450 580 9280 1000 580 580 1450 580 580 580 1450 580 1450 580 1450 580 1450 580 1160 580 1450 580 870 580 1450 580 9280
1-bad.txt
1000 580 580 1450 580 1450 580 1160 580 1450 580 1450 580 580 580 1450 580 1450 580 870 580 1450 580 9280 1000 580 580 1450 580 1450 580 1160 580 1450 580 1450 580 580 580 1450 580 1450 580 870 580 1450 580 9280
2-good.txt
1000 580 580 1450 580 1160 580 1450 580 580 580 870 580 870 580 1160 580 1160 580 1450 580 870 580 11020 1000 580 580 1450 580 1160 580 1450 580 580 580 870 580 870 580 1160 580 1160 580 1450 580 870 580 11020
2-bad.txt
1000 580 580 870 580 870 580 1160 580 1160 580 1450 580 1160 580 1450 580 580 580 1450 580 870 580 11020 1000 580 580 870 580 870 580 1160 580 1160 580 1450 580 1160 580 1450 580 580 580 1450 580 870 580 11020
```
