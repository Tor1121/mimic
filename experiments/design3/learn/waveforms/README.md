# Teach a bus transaction with six wires

The first machine to see the data is a recorder. It receives no
instruction stream from the host once teaching starts. It takes
31 samples and makes 31 **SET PINS** instructions. It adds a fixed
exit instruction. A different machine can now play that page, selected
by a four-bit key. Two other machines keep requesting pages.

At 48 MHz, recording takes one sample every three clocks, or
16 million samples per second **within a record**. Each of 15
records has a 112-clock slot. Playback can run at the original
rate or at 48 million samples per second. The clocks spent switching
pages are extra. Nothing here measures board timing.

| Machine | Job | What can reach the pins |
| --- | --- | --- |
| 0, 1 | Fill the service queue with page 16 requests | A one-clock pulse on pin 10 at the beginning of the worker program |
| 2 | Wait in page 0, select pages 1 through 15 and return | Ready on pin 8, five playback lines on pins 0 through 4 |
| 3 | Record from pins 11 through 15 on a pulse at pin 6 | A capture marker on pin 9 |

The [program](sample.pio) uses 17 pages, 544 of 1,024 store words.
Only pages 0 and 16 have their contents uploaded. The RX stream
writes exactly 480 halfwords beginning at address 32. The recorder
itself lives in its machine's local instruction memory. The host
provides the two constants for constructing instructions before
enabling all four machines.

| Mode | Seed | Instruction from each successful IN | Last word |
| --- | ---: | --- | ---: |
| Four data wires and valid | 0xE01 | 0xE010 through 0xE01F | 0xF000 |
| Five independently variable wires | 0x700 | 0xE000 through 0xE01F | 0xF000 |

Each IN shifts left into a freshly prepared ISR and pushes the
word. For a full receive queue, the IN waits and samples when
space returns. Thus a delayed read can change its data. All
possible samples still stay in the allowed set. The last word
clears the outputs and issues a page-zero request by side-set.
With an optional four-bit side-set and a base of 27 on the
player, no ordinary data word triggers a page request.

## Follow a request

Count from the first service clock after setup. The first recording
starts with a strobe at 50. Pins are sampled at 53, 56, through 143.
The FIFO sees those words at 55, 58, through 145.
Drive the key on pins 11 through 14, set pin 15 high and raise pin 7.
The tests keep those inputs stable for 14 clocks. Key 0 is reserved.
Give a new query only after ready has returned.

For key 9 at clock 1,730 and playback divider 3, the pin reader
found the following [events](records.json).

| Page policy | Request | First sample | Exit word | Ready again |
| --- | ---: | ---: | ---: | ---: |
| Priority with two workers | 1,740 | none | none | none |
| Priority without workers | 1,740 | 1,842 | 1,935 | 2,037 |
| Fair with two workers | 1,740 | 1,884 | 1,977 | 2,181 |

The priority experiment ends after 3,830 service clocks. The
[store proof](../../fair) explains why priority can leave the
request unanswered beyond that interval. **Two** loads are
needed for the fair round trip. The longest observed request
to ready interval in 18 trials was 589 clocks with divider 1 and
585 with divider 3. The 397-clock bound applies separately to
each fresh load, through release. It excludes execution.

The six direct runs use 86,092 clocks per circuit (C2, D2 and E1).
The two priority controls also ran for 21,696 clocks on candidate-A.
Each replay checks the actual outputs, enables and memory readback.
The [independent reader](observe.py) reconstructs the samples from
the recorded pins without the assembler or chip model. It predicts
each worker pulse, checks the 480 readbacks and rejects intervening
host activity. The [corruption checks](controls.py) alter the data
and refresh the outer digests.

## Can it keep up while pages load?

Yes, for the stated configuration. The [proof](drain.sv) connects
the actual FIFO, store and write sequencer. At the start of the
receive stream, the ordinary four-word queue is empty with equal
pointers. No transmit stream, neighbour transfer, lookup or
deferred host write is active. Configure the stream for machine
3, lower halfword, addresses 32 through 511. Leave the host
idle. Do not flush the queue or change any options. The other
machines can keep requesting pages. The store may even need
to refresh its host read-ahead after a pointer collision.

| From a successful FIFO push | Earliest | Latest |
| --- | ---: | ---: |
| The store takes the word from the FIFO | 1 clock | 2 clocks |
| The store writes the low 16 bits to the SRAM port | 2 clocks | 4 clocks |

The induction cuts the trace just before a possible push.
The queue is empty. The previous word can still occupy the
store's input register, but then no read-ahead is owed. A page
fetch can put its write off one more clock. Pushing an arbitrary
word preserves this condition after three clocks. Skipping a
push preserves it after one clock. The FIFO holds at most one
word. The next destination counts completed writes plus any
buffered word. The proof follows both data and address through
a simultaneous write and pop, including at the final address.
It covers every push through the end of the stream. Further
input after the 480th word needs another stream.

For example, [the reset run](scope.py) pushes 0xE001 at clock
297. The page engine occupies the next bus slot. The store
pops the queue on the jump at 299. At 300 a page fetch uses the
SRAM port while the next sample enters the empty FIFO. At 301
the store writes 0xE001 to address 102. It can accept a steady
stream even though this particular word spent four clocks in
transit. Two synchronizer clocks precede the push. From the
original pad sample the upper bound is six clocks.

The [measured distribution](observed.json) was identical for C2,
D2 and E1. In 1,730 service clocks, 559 page reads shared that port
with 480 recorded halfwords. The latencies from push to write
were two clocks 315 times, three clocks 160 times and four clocks
five times. Address 511 was written before the first query.

| Circuit | Recorder and player | Receive path |
| --- | --- | --- |
| E1 | [47 and 66 witnesses](step-e1.json) | [13 witnesses](drain-e1.json) |
| C2 | [47 and 66 witnesses](step-c2.json) | [13 witnesses](drain-c2.json) |
| D2 | [47 and 66 witnesses](step-d2.json) | [13 witnesses](drain-d2.json) |

The receipts list the source digests. On E1 the elaborated option
input to both machine proofs was four zero bits. The programs use
default settings. Deliberately widening IN, changing the exit
instruction or selecting the other halfword produced a counterexample
on each circuit.

## Wire it to another chip

Use the five-wire mode at divider 3. The sixth line, ready, is the
second chip's active-low select. The other chip's four machines
implement four separate 12 MBaud UART transmitters. The first eight
clock edges name a narrow FIFO in serial mode. Subsequent pairs of
edges convey one byte each, high nibble first. Rising and falling
edges are three clocks apart.

| Recorder | Receiver input | Role |
| --- | --- | --- |
| Output 0 | Input 0 | SPI select |
| Bidirectional 0 | Input 1 | SCK |
| Bidirectional 1 through 4 | Inputs 2 through 5 | DQ0 through DQ3 |

The [two-state harness](chain.cc) and [four-state bench](chain.sv)
instantiate two unmodified packages. Each package starts with its own
SPI upload. After connection the only outside inputs are lessons
and queries, except for the deliberate wire fault. The four-state
bench includes 2.5 ns of cable delay. The [decoder](compare_chain.py)
finds start bits directly in the four receiving outputs. It checks
the framing and bit lengths independently of the SPI decoder.

The first query for key 7 normally selects the third serial line
and sends 0x09. Change one payload bit in the lesson to send 0x19
on every replay of that key. Corrupt that bit on the wire instead
and only one reply should change. Omit the last clock from the
lesson and none of the three attempts should deliver a whole byte.
The other controls change a query or replace the entire input book.

The [six runs on D2](link.json) take 55,580 clocks apiece and
have the same two uploads. The table counts **delivered UART
bytes**, including repeats. Times below refer to the first
start bit of the three responses to key 7, counted from plug-in.

| Change | Line 0 | Line 1 | Line 2 | Line 3 | At 9,660 / 12,432 / 13,224 on line 2 |
| --- | ---: | ---: | ---: | ---: | --- |
| None | 8 | 8 | 11 | 6 | 09 / 09 / 09 |
| Ask for key 3 first instead of key 7 | 8 | 8 | 13 | 6 | 37 28 DB / 09 / 09 |
| Change the lesson | 8 | 8 | 11 | 6 | 19 / 19 / 19 |
| Change the wire | 8 | 8 | 11 | 6 | 19 / 09 / 09 |
| Omit the last clock | 8 | 8 | 8 | 6 | All three absent |
| Replace the book | 8 | 8 | 11 | 6 | A2 / A2 / A2 |

The active-low select stays asserted while the first chip fetches
a page. The bus clock is quiet during that wait. SPI at the receiving
end takes 10, 12 or 14 rising edges for one, two or three bytes. Each
transmitter starts as soon as its FIFO and program permit. The
recorder and player never have to know a UART byte format.

## Repeat the experiments

Use the [staged source](../../README.md), an empty output directory
and a Python interpreter with assertions enabled. `trial` is the
chip root and `parent` is the staged two-feature tree. Build both
replay programs with `make -C PATH/verif/replay`. Use an absolute
`work` path and set `lab` to the absolute path of `experiments/design3`.
Use another fresh directory to repeat with the other variant.

```sh
cd "$lab/learn/waveforms"
export PYTHONPATH="$trial/sw"
python3 -B capture.py "$work/records" --sim "$trial/verif/replay/obj_dir/Vreplay_top" \
    --parent "$parent/verif/replay/obj_dir/Vreplay_top"
python3 -B observe.py "$work/records" | cmp - records.json
python3 -B controls.py "$work/records"
python3 -B prove.py "$trial" "$work/records" "$work/proof"
python3 -B receipt.py "$trial" "$work/records" "$work/proof"
python3 -B drain.py "$trial" "$work/drain"
python3 -B scope.py "$trial" "$work/records" "$work/capture"
python3 -B scope.py "$trial" "$work/records" "$work/capture" --audit | cmp - observed.json
python3 -B -m pytest -q check_decoders.py
bash package.sh "$trial" "$work/pair"
python3 -B chain.py "$work/pair/obj_dir/chain" "$work/chain" --all
python3 -B four.py "$trial" "$work/independent"
python3 -B compare_chain.py "$work/chain" --independent "$work/independent" | cmp - link.json
```

The [transition proof](transition.sv) uses the real machine RTL
and programs read from the setup writes. It covers the recorder and
player in separate local steps, assuming the two constant FIFO
inputs on the recorder and a valid current image on the player.
It checks both divider settings, waits, full and empty queues and
an arbitrary pin word. It has no SRAM model. The direct replay and
the package experiments exercise the complete path with finite
stimuli. [The fairness proof](../../fair) covers arbitration.

## Type a different lesson

In [the offline viewer](../../viewer/mimic.html) choose **Teach
replies** and **Two-chip link**. Enter one to three bytes for key
7 and choose a serial destination. The other 14 patterns stay
fixed. After all 15 lessons, the simulation requests key 7 three
times. Try `41 22 0C`. Changing a recorded bit yields `51 22 0C`
on all three trips. Inverting DQ0 on the cable changes the first
byte on the first trip only. With a one-byte pattern, removing
the last clock leaves the UART idle through all three attempts.

The page uses two [fresh cores](../../live) and the actual SPI
receiver compiled from the staged RTL. Setup is shorter here.
The cores start with 396 and 130 register-bus clocks. The receiving
port uses the programmed eight-bit FIFO widths, the spike filter
and quad-write enable. There are no reads over this cable. The
sender sees no signal from the receiver. The last 14 clocks
before connection are part of each individual replay. Then the
[fixture](bus.js) delivers the six sampled pins on each rising edge,
including selector and clock. The receiving core sees the old
registered bus write on that edge. The [pin reader](browser.py)
checks these exports with a second UART decoder and native Verilog.

The CSV starts at connection. Sender and receiver columns hold a
six-bit number. Bit 0 is active-low select, bit 1 is SCK, bits
2…5 are DQ0…3. The last column is the four-bit serial output.
The two binary downloads include setup. They replay at each
core's individual boundary, which is after SPI decoding in the
receiver. Use the longer package test above for the original
serial uploads and pad timing.

### Check the embedded link

Use the package directory from the preceding instructions, whose
six pairs of hex and trace files are in `$work/chain`. Supply two
staged trees in `$c2` and `$d2`. Run from this directory.

```sh
bash port.sh "$d2" "$work/serial"
cmp setup.json "$work/serial/setup.json"
node check_pair.cjs setup.json "$work/chain" \
    "$d2/verif/replay/obj_dir/Vreplay_top" "$c2/verif/replay/obj_dir/Vreplay_top"
python3 -B browser.py --chromium /usr/bin/chromium \
    --sim "$d2/verif/replay/obj_dir/Vreplay_top" --sim "$c2/verif/replay/obj_dir/Vreplay_top"
```

The first [cross-check](check_pair.cjs) compares all 85,980
service clocks from the six longer package runs, including
both outputs, the cable after connection, and each decoded serial
byte. It then tries 16 fresh cases including all four destinations.
The browser test works with networking disabled and needs
Playwright. It covers a separate selection of four examples.

An independent CXXRTL reference checks 655,360 clocks of raw
receiver inputs. This optional build needs Clang with a WASI
sysroot, C++ headers and the CXXRTL headers from the Yosys
installation. It is not part of the HTML file. The comparison
includes short selects, incomplete commands and single-sample
glitches. Its response digest is also checked by the main test.

```sh
bash reference.sh "$d2" "$work/reference"
node compare_ports.cjs "$work/reference/port.wasm" "$work/serial/port.wasm"
```
