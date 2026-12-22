# The first receive sample

**Drive pad 0 before the first clock, even when Ethernet uses pad 6.**
Until software selects a pair, pad 0 is the receiver input. In a
four-state simulation an open pin reads as Z. A gate that tries to
use it as a logic level can then produce X, an unknown bit.

Use the [checked candidate](../README.md#read-just-the-combined-change)
in `../review-chip`. Set `PDK_ROOT` as for layout and set `netlist` to
the final routed Verilog file. Run from the experiment checkout with
the software dependencies, Icarus Verilog and the formal tools installed.

```sh
here="$PWD/experiments/design2/startup"
candidate="$PWD/../review-chip"
python3 -B "$here/check.py" "$candidate" "$netlist"
work=$(mktemp -d)
cp "$candidate/src/mimic_mrx.v" "$here/handoff.v" "$here/handoff.sby" "$work/"
(cd "$work" && sby -f -j 2 handoff.sby)
```

The first command runs four independent simulations of the same gate
image with the real cell and SRAM models. It prints the netlist hash.
The first run deliberately floats only pad 0 and checks **when** the
first bad sample reaches each stage. The second forces X into one
receiver register on rising edge 150. The checker must fail there.
The reported fatal error in this control is expected.

The next two runs drive every chip input before the first clock. Pad 0
is held low, then high in the other run. The driver sends the SPI
setup for the shipped receive program, including `MRX_CLOCK = 2`.
The test checks the register and active stream, sends an independent
64-byte frame on pad 6 at +100 ppm with 5 ns of jitter, then reads
the entire frame including its FCS back over SPI. A second check at
the SRAM pins requires consecutive writes to words 0 through 33 and
a good CRC flag at bit 14 of the last write. Reading the 32 frame
words causes read-ahead into the already written tail. A read before
a write fails the test. The test never fills the memory model by hand.

The monitor finds every library Q output in the netlist. It checks
the stored bits, inputs and all three output buses one picosecond
after each rising and falling edge, including reset. An X or Z at a
disabled output also fails. This is a settled-value check on a digital
netlist with no delay annotation.

The proof checks what happens when the old pad had a real binary
level which could change at any sample. It compares two receivers.
One starts with arbitrary state and gets two rising edges while off.
The other starts in reset on an idle line. They switch on at step 3.
Both sample inputs of the first can vary independently through step 5.
Steps 6 through 31 give both receivers the same low line. From step 32
on, the two streams and the take signal can change freely, with the
same inputs to both copies. The clock alternates every formal step.

The proof compares frame, valid and each valid bit from step 4 on. It
checks there is no frame or valid bit during the initial quiet period.
It covers different internal states at step 8 and a valid one bit in a
frame in each of the three modes. A binary proof cannot model a floating
pin. The separate gate simulations show the effect of that input.

**What I did not check.** The 13 quiet clocks are a sufficient interval
for this proof. I did not find the shortest interval, simulate analog
pin behaviour or check a physical link.

## Compare different routes

Save the output of the four runs. Check it against the routed
layout record for exactly that netlist. For example, for the
initial 47% layout use the following commands.

```sh
python3 -B "$here/check.py" "$candidate" "$netlist" > receive.log
python3 -B "$here/observe.py" "$here/../results/routed-47.json" receive.log
```

[The transcript check](observe.py) looks for the netlist hash, both
controls and the two runs with opposite input levels. For each run it
checks 18 observations around reset. It computes the expected levels
from the pad value, clock edge and reset length. This is a check on
the reported events. The simulator checks every edge while it runs.

The [saved runs](receipts.json) share one [transcript](startup.txt).
The first line of each run is `Netlist ` followed by that run's full
netlist hash. Every remaining line matched byte for byte after taking
out the local directory before `receive.sv` and dropping the final
blank line. [The test](../test_startup.py) rebuilds each transcript,
checks its full hash, repeats the edge checks and tries six deliberate
errors, including the wrong netlist and a bad reset edge.

```sh
python3 experiments/design2/test_startup.py
```

## Repeat the start of the board script

[Replay](board_prefix.py) the first 349 requests on a candidate
netlist with the SRAM and functional cell models. This needs no
board or host interpreter. Use the same tool environment and
`netlist` as above.

```sh
python3 -B "$here/board_prefix.py" "$netlist" >header.log
python3 -B "$here/board_prefix.py" "$netlist" --audit header.log
python3 -B experiments/design2/test_board_prefix.py
```

The [table](board-prefix.tsv) contains the request number, end time
in ps rounded to whole ns, bytes sent and bytes received. It comes
from the run with weak lows. The first three columns were identical
in all three board runs. A request is either 24 or 40 bits. The
runner derives its exact end time from the bit count, 1 MHz SPI
clock and gaps. The simulator writes that time at chip-select
release. Both the rounded and the exact time must match.

The four modes use the following inputs.

* `open` leaves the unused header positions floating.
* `low` gives the spare inputs weak lows.
* `high` gives only pad 0 a weak high.
* `driven` gives pad 0 a high, gives the other unused inputs lows
  and drives pad 6 from time zero. It watches all pins and stored
  bits from one ps before the first clock.

In the first three cases the peer starts driving pad 6 on rising
edge 107. The [test](../test_board_prefix.py) checks the hashes of
all original reply bits in those cases. The board log prints 40 bits,
padding short transfers on the left with zeros. The replay compares
only the bits actually sent. It requires the time and order of the
first unknown at the driver and at the sample. To run one case,
add `--mode open` or another mode. The audit needs all four.
The [saved checksums](board-runs.tsv) cover the netlist identity,
each mode, every SPI request, time and reply, the unknowns and the
finish counts. Compiler messages and local file names are excluded.

## Read the CRC flag as well

**Write a zero after the flag.** The host can leave chip select low
and clock another word out. The SPI port prepares for that possibility
while it is sending the current word. After the last word this can
fetch a location the receiver never wrote. The SRAM has no reset.
A simulation of a read from a fresh location can return X even when
the first bit the host samples and the last one are both correct.

[GuardedEthernet](guarded.py) takes the same arguments as the store
receiver. Use it in place of `StoreEthernet` when allocating **words
0 through 761** to reception. Use the shipped receive program as
input. The driver builds a separate copy with one extra instruction
at the end, leaving all labels in place. A successful push clears the
input shift register. The machine pushes the CRC flag, releases the
CRC unit and pushes that zero. The host checks the stream position
once more before it lets the usual reader stop the stream.

For a 65-byte frame, words 0 through 31 carry pairs of bytes. Word
32 holds the final byte in its high half. Word 33 carries the verdict.
Word 34 is the zero. Software reads up to and including 33. The store
fetches 34 on its own. It also refreshes its cached copy of word 0
when the stream first writes it, and again when the host sets the
pointer to zero. Those two reads of zero matter when counting accesses.

From the experiment branch, use the same `candidate`, `netlist` and
`PDK_ROOT` as above. Set `REPLAY_SIM` to the absolute path of the
replay binary built from that candidate.

```sh
here="$PWD/experiments/design2/startup"
PYTHONPATH="$candidate/sw:$candidate/sw/tests:$candidate/verif/replay" \
  python3 -B -m pytest -q -p recorder "$here/check_prefetch.py" "$here/check_bound.py"
python3 -B "$here/readback.py" "$candidate"
python3 -B "$here/readback.py" "$candidate" "$netlist"
work=$(mktemp -d)
(cd "$work" && bash "$here/path.sh" "$candidate")
```

* [The model test](check_prefetch.py) follows every store address.
  The standard replay deliberately leaves out models with a replacement
  memory. It runs the same five cases again with ordinary memory to
  check every clock against Verilog. Look for five replayed chips.
  [The count test](check_bound.py) stops the stream one word early,
  then lets the last word through at every possible length. It tests
  the host and does not run a chip.
* [The pin test](readback.py) drives the SPI commands of the real
  `poll_raw()`. Its [monitor](readback.sv) requires an unwritten read,
  unknown stored state and unknown MISO between samples in the old
  program. In the guarded run any such event fails. Every sampled SPI
  bit must be known even in the control. Both runs check the bytes and
  the CRC verdict, allowing either PC in the two-instruction idle loop.
  RTL follows the 60 bits of the read-ahead register and the SPI data
  path. The routed test observes every flip-flop and latch. Both use
  the memory macro model. To check the earlier chip run the same
  command with its source tree, no netlist and `--clock 40`.
* [The passive probe](path.sv) runs alongside the original
  `timed_pins.change_bus` test. It records the precise transition from
  word 34 to MISO. The [decoder](decode.py) also works on `ports.log`
  or `ports.log.gz` from the original delayed tests. It checks every
  rising SPI clock, decodes the transfer and times the unknown interval.

**What I did not check.** The guard covers the receiver's read-ahead.
It leaves the rest of SRAM untouched. Other programs must still write
the locations they use, including a word they may fetch ahead.

## Cold start with an empty store

**Use this only when all 1,024 words may be erased.** A reset leaves
the memory contents alone. [This optional call](clear.py) overwrites
them all. It lets the original program and driver read frames unchanged.
After power-on, before loading any programs or setting any registers,
pass the new `StoreHost` to `clear_at_power_on(host)` once.

Setting the store pointer would fetch the word we were about to write.
Instead, machine 0 pushes zero in a loop. The two receive streams
write words 0–511 and 512–1023. A single stream with equal start and
end addresses would do nothing. The call checks where each stream
stopped and disables the machine, clears its queue and restores its
settings. The second stream wraps to zero. If either check fails, the
call raises an error. Treat the contents as invalid in that case.

With the same paths as in the previous check, run the following.

```sh
PYTHONPATH="$candidate/sw:$candidate/sw/tests:$candidate/verif/replay" \
  python3 -B -m pytest -q -p recorder "$here/check_clear.py"
python3 -B "$here/clear_pins.py" "$candidate"
python3 -B "$here/clear_pins.py" "$candidate" "$netlist"
```

[The model test](check_clear.py) starts with all bits high in its
observed memory. It checks every write, the wrap from 1023 to zero
and the first frame. It repeats the same calls on standard memory
for replay. Two more tests make the status read as zero or permanently
busy. [The pin test](clear_pins.py) generates the startup traffic
from the same function. The memory begins uninitialized. The test
checks all writes at the SRAM port, including the single read of
word 0 after its first write. It then runs the original 65-byte
frame and poll on the same chip without resetting it.

**What I did not check.** This measures the startup commands in a
digital simulation. It does not measure the time a board takes to
prepare them. The host must choose whether to preserve memory.

## Compare the complete readouts

[The saved output](readback.txt) includes both tests on each finished
layout. Each block starts with the path of the routing record. The
two commands use the netlist named there. Only the local path before
`readback.sv` has been removed from the output. To repeat the check
on another machine, redirect the output of `readback.py` and then
`clear_pins.py` into the same file in that order.

```sh
python3 -B experiments/design2/test_store_receipts.py
```

The check requires the netlist hash twice, the five unknown clocks
in the control and the counts on each recorded gate row in the
notebook. It checks both costs from the simulation end times, using 24 bits per instruction
write and 40 per ordinary transfer. It also tries six deliberate
errors per route, including a missing write and a wrong end time.

## Can a pause spoil the cold start?

Run the [proofs](check_cold.py) against the same source tree you gave
the pin test. The command requires the formal tools and both solvers
used by the repository. Supply `--keep` and a new directory to inspect
the witnesses. Use the same command on the frozen chip.

```sh
python3 -B experiments/design2/startup/check_cold.py "$candidate"
```

The script records the instruction and register values sent by
`clear_at_power_on`. A mock status port reports busy once in each
half, then reports the stop position. The script refuses any other
store traffic. It checks two parts of the circuit separately.

* [Machine and FIFO](zeros.v). From reset, take the driver's one
  instruction and wrap setting. Allow any machine enable, FIFO pop,
  pin levels, interrupts and other program words. At PC 0 every
  accepted push is zero. So is every available queue word. A cover
  fills the queue, stalls the machine and then pushes and pops on
  the same edge. A control corrupts the low bit between them.
* [Store](cold.v). Any number of clocks can separate commands or
  status polls. A clock may be spent using the core bus instead.
  The queue may run empty at any time. Its words are zero by the
  first proof. At the memory port the proof counts actual writes,
  checks their addresses and data and permits just one refresh read.
  It cuts the output of the RTL memory array to avoid assuming its
  initial zeros. Only the response to a read supplies zero. All other
  cycles may supply any value. The controls write the pointer first
  or let the memory return a wrong value on a valid read.

The run should show two proofs, two reachable examples and three
expected failures. The script checks which assertion fails and at
what step. An unrelated error or an incomplete induction fails the
run. Read the bounds as steps in these small circuits. The pin test
measures the full startup time.

**What I did not check.** The proofs start with a correctly loaded
machine and valid host commands. They do not model serial framing,
delivery of those writes, SRAM failure or a second memory user. If
the host or machine stops forever, completion is not guaranteed.

## Keep the verdict without another instruction

**Use [SavedEthernet](last_read.py) for a new reader.** It leaves room
for read-ahead without clearing the store at startup. A program and
its driver have to agree on where the verdict lives. Keep the usual
driver with the usual program if another reader needs the flag in
memory.

The input shift register holds the last bits of a frame. The push
at instruction 17 writes them and clears that register. The previous
instruction 18 read two pins into it. That put the verdict in bit 14
of the next stored half-word. Instead, instruction 18 now copies the
pins into the **output** shift register. The input base is pin 24,
so the low bit of the copy is `CRC_OK`. The next push writes zero.
The program then releases the CRC unit and waits for a new request.

The host waits for both pushes and reads the verdict once from
`SM_DBG_OSR` on machine 0. Do this before rearming or writing the
output shift register. Next, stop the stream and read only complete
bytes from the store. For an odd number of bytes the last byte comes
from the high part of the partial word. No new register is needed.

For `n` bits, write `n = 16q + r` with `0 <= r < 16`. The machine
writes `q + 2` words. The host asks for `q` if `r < 8`, otherwise
`q + 1`. Even the next word fetched is therefore in the written
part of this frame. A partial byte still makes the result invalid.

The shorter [residue reader](last_read.py) is a control. The expected
CRC value after a correct frame is `0xc704dd7b`. Start another CRC
before polling and that value becomes `0xffffffff`. The frame is
still good. Only the reader that relied on the live CRC gets it wrong.

Run from the experiment branch with the candidate tree, routed
netlist, memory models and replay binary as above.

```sh
here="$PWD/experiments/design2/startup"
PYTHONPATH="$candidate/sw:$candidate/sw/tests:$candidate/verif/replay" \
  python3 -B -m pytest -q -p recorder "$here/check_last_read.py"
python3 -B "$here/prove_saved.py" "$candidate"
python3 -B "$here/last_pins.py" "$candidate"
python3 -B "$here/last_pins.py" "$candidate" "$netlist"
```

For the earlier chip use its source and replay binary with
`-k '40 or replacement or every_tail'` on the first command and
`--clock 40` on the third. The proof also accepts the earlier chip.
The receive program is the same at both rates.

* [Host tests](check_last_read.py) check every bit count from zero
  through overflow, both verdicts and the case where one push is
  still due. Separate runs observe the model's memory addresses and
  replay the unmodified model against Verilog.
* [The proof](saved.v) uses the two images and settings actually
  loaded by the drivers. It gives the two machines identical but free
  pins, flags, incoming bits, valid signals and queue backpressure.
  The packet pushes and CRC steps must stay on the same clocks.
  The last push must carry the old verdict or the new zero, respectively.
  The new register must hold the same verdict until the next arm.
* [The pin test](last_pins.py) sends three frames. It starts another
  CRC after the first and last. A [monitor](last_pins.sv) checks the
  SPI bits and the memory accesses. From 1 ns after reset assertion,
  before the first clock, any unknown on a pin or in monitored state
  fails the run. The first two runs must fail on purpose. One forces
  a pin unknown, the other a copy of a state bit. Each pulse starts
  100 ps after edge 150 and lasts at most 100 ps.

**What I did not check.** The proof models a configured, enabled
receiver with no forced instruction or restart. The SPI test covers
a specific forced use of the CRC pins between frames. A forced write
to the output shift register would destroy the saved bit. The memory
outside the received frame still has no initial value.

## Does read-ahead stay inside every frame?

**Both readers leave a written word for read-ahead.** To check the
actual [store controller](../../../src/mimic_store.v), run

```sh
python3 -B experiments/design2/startup/prove_addresses.py "$candidate"
```

Add `--keep` followed by a new directory to keep solver logs and
traces. The driver check records both stream commands and compares
the length formula with polls around zero, 64 bytes and the maximum.
It checks one poll before the last write and one after it. It also
counts transfers for the shipped reader.

The [proof](addresses.v) starts the controller at reset. It accepts
any length from 0 to 12,145 bits, including an overflow, at each new
arm. Either reader may follow the other. The host may read other
core registers and the queue may run dry for any number of clocks.
Writes must go to consecutive addresses starting at zero. Even when
the pointer left by the previous frame causes an automatic refresh,
every read address must be below the number of words written for
this frame.

Pick an arbitrary word. Record its value at the head of the queue,
check the value at the write port, then model a synchronous memory
for just that address. All other memory output is free. If the host
reads that word it must see the original value. The choice of address
is unrestricted, so this check covers every requested word. A cover
requires two different values at the same address under different
readers.

Two controls must fail from reset. The first reads through the last
written word, as the shipped reader does, so the next fetch runs past
the end. The second removes the idle clock after pointer and data
accesses. It can read stale data. The software bus supplies this gap.
SPI takes longer than one clock between accesses.

**What I did not check.** The proof starts at the RX queue. It
assumes the specified number of words and a correctly reported packet
length. It allows permanent pauses and proves safety, with no bound
on completion time. It excludes page transfers and other store users.

## How long does it take to assert reset?

[Follow reset](reset_paths.py) from the top-level pin to each of
5,534 storage cells. Give the script the extracted netlist and its
matching SDF. Either can also be gzip compressed.

```sh
python3 experiments/design2/startup/reset_paths.py "$netlist" "$slow_sdf" slow
python3 experiments/design2/startup/reset_paths.py "$netlist" "$fast_sdf" fast
```

At each sink, trace the wire to its driver. Check that both ends
connect to the same net in the Verilog. Continue through the falling
paths of non-inverting buffers, delay cells and the synchronizer's
asynchronous clear. Stop only at the reset pin. The measurement ends
at each cell's reset input. The SDF gives zero delay for the falling
clear-to-Q path used inside this tree.

The [measurements](reset-arrivals.json) give two sums in picoseconds.
One uses the extracted delays directly. The other rounds each cell
delay to the nearest 10 ps, leaving wires alone. The second estimates
what the cell models see. The index of each late bit follows the
storage-cell order of [the gate monitor](check.py). The receiver column
uses Q nets retaining the receiver instance name. The full list
includes all storage bits regardless of name.

This is a propagation calculation for a chip held in reset with the
clock low. It gives no minimum reset pulse width for a board and no
bound on the time needed to release reset safely.

## Read three frames with extracted delays

Use the same [candidate checkout](../README.md#read-just-the-combined-change)
as for the other gate tests. The files `netlist`, `slow_sdf` and
`fast_sdf` must come from one completed layout. Either plain or
gzip files work. The [runner](timed_saved.py) uses the repository
environment, including `PDK_ROOT`. Each command needs a temporary
folder large enough for the uncompressed timing file and simulator.
To keep it, add `--keep` followed by a new directory name.

```sh
startup=experiments/design2/startup
python3 -B "$startup/timed_saved.py" "$candidate" "$netlist" "$slow_sdf" slow >slow.log
python3 -B "$startup/timed_saved.py" "$candidate" "$netlist" "$fast_sdf" fast >fast.log
tail -1 slow.log
tail -1 fast.log
```

A zero exit status requires the three correct byte streams and CRC
verdicts. The final line gives the timing audit and the checksums of
the netlist, SDF and input commands. The [bench](timed_saved.sv)
drives every input from time zero. It asserts reset with the clock
low, looks at every reset pin and Q after 10,416 ps, then looks
again 100 ns later. The first clock edge follows one picosecond
after this second observation. From the second observation through
the last reply, any unknown on a pin or a stored bit fails the run.

The memory model has no reset. A read is allowed only at an address
already written. The monitor checks the address and active write data
at the clock pin of the memory. After a read, all 16 bits must be
known by the next rising edge there. The check follows the address
sequence through the extra word fetched after the last SPI read.

`COMPLETE` ends ordinary traffic. On the next clock, a 100 ps
unknown on the output and another in the copy of stored state
must cause exactly two detections, at the specified times, then
`RECOVERED`. Only then can the [delay audit](../delays/README.md#what-the-simulator-can-check)
accept the run. Keep the simulator's output streams separate until
it exits. Interleaved lines can make a diagnostic unreadable.

**What I did not check.** A half-period is 10,417 ps in this test.
The resulting period is 20,834 ps. The 100 ns reset lead gives the
models time to settle. It is not a measured minimum. The simulator
ignores conditional timing paths and timing-check blocks. The static
timing reports remain necessary. No pad or board timing is included.

## Compare two reset assertions

On the ordinary 47% layout, use the same candidate and the two
timing files as above. Choose a new output directory. Each
[simulation](two_resets.py) writes one trace. The two assertions
in each trace have a clocked release between them.

```sh
startup=experiments/design2/startup
traces=$(mktemp -d)
python3 -B "$startup/two_resets.py" "$candidate" "$netlist" "$slow_sdf" slow \
  --trace "$traces/slow" > "$traces/slow.log"
python3 -B "$startup/two_resets.py" "$candidate" "$netlist" "$fast_sdf" fast \
  --trace "$traces/fast" > "$traces/fast.log"
python3 -B "$startup/predict_reset.py" "$netlist" "$slow_sdf" slow
python3 -B "$startup/predict_reset.py" "$netlist" "$fast_sdf" fast
python3 -B experiments/design2/test_two_resets.py
```

[The bench](two_resets.sv) watches the first buffer and all
5,534 reset inputs. The [saved times](reset-taps.tsv) are in ps
from the first assertion. For the second assertion add 4 ps
at the slow corner and 2 ps at the fast corner. The test
rebuilds all four transcripts that way and compares them
with the [measured hashes](two-resets.json). A difference of
1 ps at any one reset pin changes the hash.

[The calculation](predict_reset.py) also accepts any of the
other five recorded layouts. It uses the cell model's conversion
to 10 ps ticks, leaves the wire delays in ps and checks the
first assertion against the observations in the three-frame test.
It checks both complete traces only for the ordinary 47% layout.
The files must match the recorded hashes. Use [reset_paths.py](reset_paths.py)
to inspect an unfamiliar layout first.

**What I did not check.** These are times at reset inputs.
They cannot establish safe reset release or minimum pulse width.
The timing model omits conditional delays and timing checks.
