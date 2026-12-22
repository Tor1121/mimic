# A chip that writes its own PIO program

Teach 15 key and reply pairs on the pins, in any order. Two machines then
serve a new key on **every clock**, including repeated keys, even while
the other two machines keep the store busy. The example at 48 MHz has
three clocks of latency and a digital throughput of 48 million four-bit
answers per second. It requires no per-query SRAM access. The host
uploads the learner once. It can disconnect before the first example
and stay disconnected through a second round of teaching and use.

For a longer reply, [record a bus transaction](waveforms).
Replay one key into another chip. The second chip emits up to
three bytes on one of four serial lines. A single changed sample
can change the response every time that key is used.

The [three short programs](teach.pio) fit in 96 store words, including
padding. The [loader](translator.py) knows no answers. Every response
instruction in the upload is SET PINS, 0. The host leaves the clock
running. In this experiment the SPI chip select remains high.

| Input | During teaching | During use |
| --- | --- | --- |
| GPIO0…3 | Key 1…15. Zero is discarded | GPIO0 low, GPIO1…3 carry the low three key bits |
| GPIO4…7 | Reply, any four bits | GPIO4 is the high key bit, tie 5…7 low |
| GPIO14, GPIO15 | Commit and sample strobes | Both low |
| GPIO8…10 | SPI idle | SPI idle |

| Output | What the observer sees |
| --- | --- |
| GPIO8 and GPIO9 | Ready from SM2 and SM3. Wait for both |
| GPIO10 | One pulse per worker reload after a common launch pulse |
| GPIO12…15 | Four-bit reply, low bit first in pin order |

Inputs and dedicated outputs numbered 8…15 are different pads.
None of the eight bidirectional lines is driven. The SPI reply on output
11 is separate from the experiment. See [the pin map](../../../info.yaml).
The measured throughput is at rising edges in simulation. Allow for
skew, synchronization and board delays before choosing a physical rate.

## Two sessions

1. Start with 70 idle clocks. Set the key and reply. Assert GPIO15
   for 16 clocks with GPIO14 low. Hold the values for eight more
   clocks with GPIO15 low. Repeat for each example. Last write wins.
   Omitted keys retain their earlier reply or their initial zero.
2. Set GPIO0…7 to 2, a benign request for key 1. Raise both control
   lines together for ten clocks. Lower them and leave the same input
   on the pins for 400 more clocks. Check both ready lines. No reply
   should be consumed during the change of program.
3. Apply a key 1…15 per rising edge on GPIO1…4. Keep GPIO0 low.
   Read the reply three rising edges later. At the end of a batch
   the test holds key 1 for six more clocks to drain the pipeline.
4. To teach another batch, send exactly 1 on the low byte for four
   clocks. Both ready outputs drop. Leave the inputs at zero with
   the host deselected for 410 clocks and repeat from step 1.

Commands and data must be stable at the receiver. The schedule assumes
the two commit pins rise together. The raw address selects a program
counter. An odd address other than 1 can put the two workers on the
same phase. A missed strobe can alter the table. There is no integrity
check on the training interface. Reserve GPIO0 high for the return
command during use. Reset and reload if the sender violates the framing.

## How it works

SM0 and SM1 ask for page 1 as soon as they finish their heartbeat.
SM2 observes a training pair. It constructs a 27-bit addressed store
write. The flag is bit 26. The address is twice the key. The data is
0xE000 plus the low four bits of the observed reply, a SET PINS
instruction. No observed reply can select an opcode. Discarding key
zero keeps both control slots out of range. SM3 waits for commit.
The input side of SM2's lookup stream drains these writes in order.

On commit both ask for page 0. In [fair order](../fair) SM2 and SM3
get consecutive services. There are no pending host transactions or
new writes at that point. The two ready indications are 99 clocks
apart, an odd number. The programs now alternate.

| PC | Instruction | Purpose |
| --- | --- | --- |
| 0 | MOV PINS, !NULL | Set the machine's own ready bit. WRAP_TOP 0 goes to WRAP_BOTTOM 3 |
| 1 | MOV PINS, NULL SIDE 2 | Clear ready and reload the teaching program |
| 2, 4, …, 30 | SET PINS, reply | One generated instruction for each nonzero key |
| 3, 5, …, 31 | MOV PC, PINS | Select the very next instruction from the inputs |

While one machine selects, the other executes the previous selection.
The two synchronized input clocks and the SET edge give three clocks
from input to output. SM2 and SM3 have different OUT windows for ready
and share the same SET window for data. Their X values identify the
roles on return to page 2. This is how a single page can boot both.

## Measurements

| [Recorded circuit](evidence) | Competing workers | First ready pair | Second ready pair | Replies checked | Total clocks |
| --- | ---: | --- | --- | ---: | ---: |
| Fair | 2 | 696, 795 | 2,478, 2,577 | 1,802 | 4,776 |
| Original order | 2 | Neither appeared | — | 0 | 2,708 |
| Original order | 0 | 535, 634 | 2,410, 2,509 | 1,802 | 4,775 |

The first commit is clock 430, the second is 2,305 after a common
service origin at launch. In the first row 3,622 clocks spanning both
sessions have no internal host strobe. In the second row the 15 words
were written correctly but neither responder started during the 1,747
service clocks observed. See the [separate proof](../fair) for the
infinite repeat with fixed priority. The last row distinguishes that
priority problem from a fault in the new program.

The first mapping was 4FB3128DE60A95C in key order. Repeating key C
and presenting key zero twice in the second session gave 4F13108DE60395C.
C2 and D2 matched all three traces, 12,259 clocks per circuit.
The last two matched candidate-A, 7,483 clocks. Every 16-byte replay
record includes the inputs, host operation and expected outputs. The
setup performs writes only. The final reads include all 32 SRAM words
and, when both programs start, both sets of 32 fetched instructions.

## Check a table

Begin with the [staged chips](../README.md). The reader needs only
Python. It checks both clock phases for all 225 ordered pairs per
session. It reconstructs the mapping from the training wires and
reconciles the actual SRAM and instruction readbacks.

```sh
lab="$PWD/experiments/design3"
python3 -B "$lab/learn/read.py"
chip="$work/d2"
make -C "$chip/verif/replay"
sim="$chip/verif/replay/obj_dir/Vreplay_top"
PYTHONPATH="$chip/sw" python3 -B "$lab/learn/run.py" "$work/learn" --all --sim "$sim"
python3 -B "$lab/learn/read.py" "$work/learn"
```

Add another `--sim` for each circuit. Use `--parent` for a
candidate-A executable, which will run only the two controls.
Supply a different 15-digit reply list with `--table 123456789abcdef`.
The destination must be new. The tests use the internal host bus.
The [package experiment](package.py) sends those setup words over SPI.

## What happens at a handoff?

The workers take 198 clocks for a complete round. The external
commit pulse leads both page requests by five clocks in this setup.
When SM1 retires, a pending SM2 gets the next slot. SM3 follows
99 clocks later. The new entry-point instruction to raise ready
takes one more clock after release. Here is the effect of delaying
the same pulse one clock at a critical point.

| Pulse | Requests | SM2 grant | SM2 ready | SM3 release | SM3 ready | Pulse to both |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 591 | 596 | 596 | 696 | 794 | 795 | 204 |
| 592 | 597 | 794 | 894 | 992 | 993 | 401 |

[All 198 phases](evidence/phases.json) matched on C2 and D2.
The [test](phases.py) takes only the blank upload from the earlier
recording, generates new lessons and queries, and calculates every
expected pin value from the handoff times and the training pairs.
Each circuit produced 28,314 replies in 405,801 clocks. Every key
exercised all 16 possible values. The 401 clocks to both ready
signals include five clocks before the requests and one after
the second release. The [general bound](../fair) measures a
different interval, request to release.

```sh
python3 -B "$lab/learn/phases.py" "$sim" --out "$work/phases.json"
cmp "$lab/learn/evidence/phases.json" "$work/phases.json"
python3 -B -m pytest -q "$lab/learn/check_learn.py"
```

The reader checks the output during warm-up, while draining, and
through re-entry. It verifies the pulse slots displaced by each
load, both program counters and all readbacks. The unit checks
deliberately re-hash damaged traces before presenting them to the
reader so a checksum alone cannot satisfy them.

## Rewrite every entry 256 times

[One continuous tape](evidence/retrain.json) starts and ends with a
blank table. In between, each of the 15 entries follows a cycle
through all ordered pairs of four-bit replies. Think of a graph
with 16 vertices and one directed edge for each transition, including
holding a value. Follow each edge once and return to the start.
Permute the symbols differently for each key while fixing zero.

For 318,504 consecutive clocks there is no bus access. Both workers
keep requesting pages. A total of 3,840 individual changes, 256
discarded lessons for key zero, 255 rearm commands and 8,064 replies
give the checker a chance to catch stale state. Of the rearm commands
128 start on one parity and 127 on the other. C2 and D2 matched
all 319,466 clocks including upload and final readout.

```sh
python3 -B "$lab/learn/retrain.py" "$sim" --out "$work/retrain.json"
cmp "$lab/learn/evidence/retrain.json" "$work/retrain.json"
```

## Why wait for both responders?

The [boundary replay](boundary.py) changes a single key during
warm-up and tries two predictions on the same circuit. At 696, a
one-clock query for key 2 is lost. At 697 it produces F at 700
**and 701**. SM2 is working alone, sampling an address on every
other clock. Once both machines are running, a key at 843 would
produce an answer at 846. A zero there instead leaves the previous
4 on the pins. A zero input goes to the ready instruction at PC 0,
which does not update the answer pins. Do not count that as a reply.

The [fourth check](evidence/boundary.json) keeps the whole input
stream but changes a single bit of the uploaded return instruction.
This selects page 0 instead of page 2. All 901 answers in the first
session still match. The first difference is a spurious ready pulse
at 1,884. The second teaching session will not work.

```sh
python3 -B "$lab/learn/boundary.py" "$sim" >"$work/boundary.json"
cmp "$lab/learn/evidence/boundary.json" "$work/boundary.json"
```

## What is true for any table?

Two local one-step arguments complement the full-chip traces.

* [Teaching](author.sv) starts with SM2 at any legal position
  of its program. The input pins and the FIFO full indication are
  arbitrary. At PC 9 the machine takes a snapshot. At each later
  position the proof checks the part of the store command already
  assembled in ISR, the shift count, the remaining operand, and
  the branch destination. A pushed command is exactly bit 26, an
  address equal to twice a nonzero key, and SET PINS with the
  four-bit reply. No lesson can replace an odd word or word zero.
  Waiting for space preserves the command. This is a safety claim.
  A permanently full FIFO can still stall the writer.
* [Lookup](steady.sv) instantiates SM2 and SM3 with a common arbitrary
  60-bit table. Once aligned, one machine dispatches to twice its
  current key. The other sets exactly the four answer bits for its
  previous key and advances to the following odd instruction. These
  roles swap on the next clock, so this holds for any length of
  input. The one-clock argument begins after synchronization. It
  allows arbitrary upper 27 bits. It also checks warm-up, a zero
  key, and the consecutive requests for page 2 when returning to
  teaching. The machines preserve their X registers, ISR values
  and input shift counts. Two return sequences cover either starting
  parity.

These arguments use the actual machine RTL with the documented
program, clock divider and control words. They assume a clean entry
state, correct instruction fetches, accepted enables and no forced
instructions or restarts. The proofs of command formation and
lookup do not prove all intervening memory, board or timing
behaviour. The [page proof](../fair) covers the transfers. The
replays check the launch, synchronizer, storage and handoff together.

Run with Yosys and Python on a clean staged tree. Use new directories.

```sh
python3 -B "$lab/learn/commands.py" "$chip" "$work/writer"
python3 -B "$lab/learn/prove.py" "$chip" "$work/reader"
python3 -B "$lab/learn/audit.py" "$chip" "$work/writer" "$work/reader"
python3 -B -m pytest -q "$lab"/learn/check_*.py
```

The reader checks 20 writer positions and 15 service cases. The
negative controls shorten a shift, permute the address wires,
flip one data bit or return to the wrong page. The last control
selects page 3 in the proof. The full-chip replay instead selects
page 0, whose contents are known.

## Start with the package

The [C2 two-state runs](evidence/c2-package.jsonl) send every
setup operation through SPI. The experiment with fair service
uses 214 writes over 50,928 setup clocks. The first heartbeat
defines service clock zero, 14 clocks before the upload script
stops driving the host interface. The two teaching sessions
begin with a quiet interval. The three trials respectively
measure 3,622 correct service clocks, 1,747 clocks of the
fixed-priority control and 3,622 clocks with a changed dispatch
instruction. The last trial has 2,924 differences starting at
clock 698. The [four-state bench](package.sv) also rejects unknown
pin values and any drive on the learning inputs.

```sh
python3 -B "$lab/learn/package.py" "$work/c2" --fast --all
python3 -B "$lab/learn/package.py" "$chip" --all
```
