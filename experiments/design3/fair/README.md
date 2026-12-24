# Taking turns on page loads

Enable once at setup with `StoreHost.page_fair()` or write 1 to bit 0 of
word address 0x6b. Read the word to check. Reset or a zero write
restores the old policy. If you used the helper, `page_fair(False)` or
`clear()` on that host also does so. The driver cannot detect raw writes
through a different interface. No PIO program changes. This control is
separate from PIO_COMPAT.

| With a quiet host | Clocks to grant | Clocks through release |
| --- | ---: | ---: |
| One request, no contention, store idle | 0 | 99 normally, at most 100 |
| Fresh request from 0, 1 or 2, with any traffic from the others | ≤297 | ≤396 |
| Fresh request from 3, with any traffic from the others | ≤298 | ≤397 |
| Already queued at the last host access, one load per machine | ≤298 | ≤397 |
| Host already queued a second load for the active machine | ≤397 for the second grant | ≤496 for both |

Start at the edge that captures a request, or immediately after the
last host access for a backlog. Count subsequent rising edges through
the one that releases the hold. A machine enabled at divider 1 normally
executes its new first instruction on the following clock. The bounds
do not include execution of the program. They assume the clock continues,
reset stays released, fair mode is set and the host issues no further
reads or writes. The sequencer can still be draining an old write.
Separate host loads for the same pending machine overwrite its requested
page as before. There is one pending slot per machine. For a new
machine request, the capturing edge must itself be quiet to guarantee
its page identity. A simultaneous host PAGE_LOAD can replace that page.
The bound for an existing backlog starts after the last host strobe.

## Watching a load

The same bounds hold when the host watches status as often as every
clock, proved separately with arbitrary reads from four registers.

| Safe read | Word address |
| --- | ---: |
| STORE_PTR | 0x1B |
| PAGE_LOAD, also `StoreHost.page_busy()` | 0x1D |
| STREAM_TX | 0x1E |
| STREAM_RX | 0x1F |

These reads take neither a sequencer slot nor a store memory cycle.
A PAGE_LOAD read gives the pre-edge active-or-pending mask. Thus a
read on the very edge that releases a machine can still show its bit.
A new request can also make the bit high again between samples. The
bound is for service, independent of how often software can observe it.
Do not issue a read to replace a pending host write. The usual host
retry rule applies. STORE_DATA advances the pointer and can request
refill. PAGE_ORDER at 0x6B uses a shared bus slot even on a read.
Reading it on every system clock can block the engine. That negative
control intentionally fails the progress invariant. These are internal
bus cases. Ordinary SPI transactions are many clocks apart.

The [warning example](../alarm) compares four combinations of page
policy and output controls, both with bus silence and with status read
on every clock. It drives the background even while an alarm page loads.

## Why even the last machine finishes

When idle, choose the lowest requester. At completion, choose the lowest
requester **above** the machine finishing its jump. If none is above,
use the lowest requester. Include requests arriving on that edge.
The choice costs no clock. Only one new bit stores the policy. Even with
the switch on, the order cannot change when there is only one contender.
A change of policy takes effect after any decision on the writing edge.

**What changes for the other machines?** The original idle-host
[analysis](https://github.com/Tor1121/mimic/blob/01ea03688d35dbf126e0fecf8c6b68de5ba0c408/docs/proved-for-every-program.md#why-a-page-request-can-wait-forever)
gave upper budgets of 200 and 300 clocks for 0 and 1 with no
deferred host write or duplicate. Rotation can make each wait
396 clocks from a new request. In the four-way repeat, 0 and 1
each get a turn every 396 clocks instead of every 198. Machines
2 and 3 get the other two turns. A single transfer still has
the same timing. Keep the old policy for a workload that relies on
the earlier preference.

**What counts as one at a time?** At each decision there must be
at most one distinct machine to choose, including requests arriving
on that clock. Individual request pulses on different clocks can
still create a tie. Suppose 1 is loading. Machine 2 asks, then 0 asks
on a later clock before 1 finishes. On retirement the old order
picks 0 and the new order picks 2. Neither selection depends on which
request arrived first.

A request holds the machine, so the machine cannot enter the queue twice.
While a machine waits, the owner can only move towards it in cyclic order.
After a grant, at most three other services can be ahead of a fresh
request. A host that requested the active machine again can leave a
fourth step round the ring. New arrivals cannot overtake a target that
the arbiter would have had to pass to reach them.

Each service writes 32 words three clocks apart, then issues and executes
a jump. The next memory fetch overlaps any busy sequencer clocks. At the
start, allow one clock for the fetch and one possible read-ahead at the
host pointer. A deferred host retry is possible only after at least one
word, when three clocks are already saved. This gives at most 100 clocks
remaining for the current service.

The extra read cannot recur at every handoff. To hit the pointer at the
jump, an RX word needs to be buffered through the preceding issue of the
jump. That issue has no free bus for a new RX word, and any eligible word
would already have been written unless a read-ahead blocked it. When an
RX write itself causes such a read-ahead, the stream either advances the
address or consumes its sole queued write. It cannot leave another write
at that pointer behind the read-ahead. An earlier host access could still
have arranged this condition immediately before quiescence. Reserve one
extra clock at those last two phases, where at most two service clocks
are left anyway.

The [induction](progress.sv) therefore budgets the current remainder,
the possible handoff credit, and 99 per step to the target. It proves
strict decrease on each held clock, correct page retention and no early
release. A pending duplicate must remain pending until the first
service ends, even if the two page numbers are equal. The induction
also checks the time until the target starts. The largest values are
100 + 2×99 = 298 to start and 100 + 3×99 = 397 to finish. A duplicate
can add another 99. An unrestricted testbench can take every
internal bus slot. The [package SPI bound](traffic) is stronger.
Even with continuous host activity, a fresh request finishes within
530 clocks if the host leaves the request and policy in place.

**Why one clock less for 0, 1 and 2?** A new request needs three
predecessors and all 100 clocks of the first to wait 397. If a service
was in progress and continues across the capture edge, a clock has
already gone by. When idle, the only way to put three machines ahead
of a new request is to start at 0 with 3 last. At a handoff, serving
the three others first would require starting immediately after the
requester in cyclic order. With the requester already eligible this
requires the requester itself to be retiring. A machine is held on its
retirement edge and cannot make a new request there. The last argument
does not apply to requests the host has already placed in the queue.

The [word check](words.svh) covers all host activity, either policy and
arbitrary data returned by the synchronous memory. A load starts at
word 0. Each fetch reads its page and offset. The data stays buffered
until a sequenced write to that offset with just the owner's mask.
The setup and open phases carry the same data, address and mask. The
counter advances only on accepted writes. Only after word 31 can the
engine issue JMP 0 to the owner. This proves what the sequencer receives.
A concurrent SRAM writer can still change a word before it is fetched.

## Reproduce

Run from the repository root with the existing prerequisites, Yosys,
Icarus Verilog and Python. Use a fresh working directory. Staging needs
the base commit and the full checkout. The fair-only and combined
variants have identical store logic.

```sh
lab="$PWD/experiments/design3"
work=$(mktemp -d)
python3 -B experiments/design2/candidate_a/stage.py "$work/parent"
python3 -B "$lab/stage.py" "$work/chip" --variant fair
python3 -B "$lab/fair/progress.py" "$work/chip" "$work/proof"
python3 -B "$lab/fair/words.py" "$work/chip" "$work/words"
python3 -B "$lab/fair/worst.py" "$work/chip" "$work/limits"
python3 -B "$lab/fair/equivalence.py" "$work/parent" "$work/chip" "$work/equal"
python3 -B "$lab/fair/cycle.py" "$work/chip" "$work/traces"
python3 -B "$lab/checks/pins.py" "$work/chip" "$work/pins" order pages
```

The proof runs a reset case and a one-step induction over arbitrary
host history. The second induction leaves memory data, streams, machine
requests and unstrobbed host wires arbitrary and checks a freely selected
machine. There are twelve witnesses for simultaneous requests,
replacement and retirement, then sixteen for the maximum ranks. The separate polling induction
exercises those sixteen again during status reads, plus the other
three safe addresses under load. Four
more exercise particular word transfers. The old priority must
**fail** the ranking check. Changing the page address, corrupting a
host load or skipping an offset must each break the transfer proof.

The [equivalence check](equivalence.py) compares all old flip-flops,
outputs and SRAM commands under both unspecified-bit fills. With fair
mode off it covers arbitrary contention, including the edge enabling the
option. With either mode it covers idle and uncontested decisions. A
separate cyclic selector checks both winners. From equal state, the
only differing decision is a tie at retirement where the two rules pick
different winners. Of the old state, only the 11 bits for owner, page
and pending flags may then differ on that transition. The policy word
has its specified new readback. Once owners diverge, later transfers
can of course differ.

The [data test](payload) exercises four distinct pages and a different
host repeat. It checks all 160 words, the running instruction memories
and which of the five installed programs execute. Try the checked and
intentionally damaged images on both storage implementations.

The [repeat check](cycle.sv) reproduces the four-machine example from
[the original proof](https://github.com/Tor1121/mimic/blob/01ea03688d35dbf126e0fecf8c6b68de5ba0c408/docs/proved-for-every-program.md#why-a-page-request-can-wait-forever).
The [limits check](limit.sv) starts at reset and uses only the core's
public bus. Four programs execute PUSH, NOP and SET PINS, 0 together.
An RX stream writes the word the host just selected. Releases land at
100, 199, 298 and 397. A second trial adds consecutive core-bus writes,
faster than package SPI can produce, to reach 496. The package test
uses separate output pads to make each completion visible.
The [eight reset traces](evidence/d2-maxima.tsv) reach every fresh and
duplicate limit. For a first owner other than 0 the other three machines
execute NOP [1] instead of NOP, so their requests arrive one clock later.
The first job then has only 99 clocks left for a fresh requester.

For a pre-layout cost comparison, set PDK_ROOT as in the physical
build, use the same tool versions for both maps and run the following
in a shell with OpenSTA. The ideal clock, unbuffered SRAM inputs and
missing interconnect make this a diagnostic. Full routes are separate.

```sh
python3 -B "$lab/fair/map.py" "$work/parent" "$work/chip" "$work/area"
for which in parent trial; do
    for c in slow typ fast; do
        (cd "$work/area/$which" && CORNER="$c" sta -no_splash -exit "$lab/fair/timing.tcl" >"$c.log")
    done
done
```

### The original page programs

Use the same parent checkout as above. Build the replay simulation in
both trees. The [twelve original tests](evidence/captures.tsv) are
unchanged. The capture command runs those tests with their usual
recorder, saves its inputs and still requires the parent Verilog to
match on every clock. The second command checks those exact bytes
against the new Verilog in reset mode, after explicitly disabling the
option, and after enabling it. Only the two explicit selections prepend
a write and a checked read. A separate wrong readback must fail at
clock 1. Use both programs from an interpreter with assertions enabled.

```sh
python3 -B "$lab/stage.py" "$work/combined" --variant e1
make -C "$work/parent/verif/replay"
make -C "$work/combined/verif/replay"
python3 -B "$lab/fair/programs.py" capture "$work/parent" "$work/inputs"
python3 -B "$lab/fair/programs.py" replay "$work/combined" "$work/inputs"
```

[E1 replay](evidence/e1-programs.json) · 12 tests, 13 chip
instances, 2,294,158 recorded clocks in **each** of the three
settings. This includes page loads from code and from the host, USB,
CAN, unrelated machines continuing through a swap, the waiting host
write and two long store demonstrations. No old pins, enables or reads
differed. [C2](evidence/c2-programs.json) and [D2](evidence/d2-programs.json)
agree on the same recording in every setting. The [D2 traces](evidence/d2-cycles.txt)
also reach the bounds from reset. The [full-state induction](evidence/store-equivalent.txt)
also covers programs outside that set. The [C2 cycle traces](evidence/c2-cycles.txt)
include the exact maxima and the two repeat periods.

For the lead circuit, substitute `--variant e1` for `--variant fair`
in the proof commands. The [E1 repeat](evidence/e1-cycles.txt)
checks 3,489 registers. With priority, only machines 0 and 1 finish
in each 198-clock period. With rotation, all four finish in order
in each 396-clock period. E1 reproduced all eight rows of the
[worst-case table](evidence/d2-maxima.tsv) exactly. The word check
and all four activity witnesses passed. Corrupting a page number,
corrupting a host load and skipping one offset each produced a
counterexample. Both fills in the store equivalence check matched
the [same result](evidence/store-equivalent.txt).

### What does a lost turn cost a program?

In the [teaching experiment](../learn), a fresh pair of requests
lands on a handoff from machine 1. With a pulse at 591, both replies
are ready at 795. Move the pulse to 592 and both are ready at 993.
The second release took 395 clocks after the request, within the
397-clock bound. Here a load is already in flight and there is
no extra read-ahead. The host need not be present and
the page changes make both ready pins observable.

### Area and timing before layout

The [isolated map](evidence/store.json) has the same SRAM and one
additional flip-flop, which holds the policy. The existing two-bit
owner register supplies the starting point. Standard-cell area excludes
the SRAM. The two independently optimized maps differ in gate sizing
and gate combinations. A smaller gate count can accompany a larger area.

| Isolated store at 48 MHz | Starting chip | Fair option | Change |
| --- | ---: | ---: | ---: |
| Flip-flops | 237 | 238 | +1 |
| Standard cells | 1,565 | 1,521 | −44 |
| Standard-cell area, µm² | 25,610.5962 | 25,746.4494 | +135.8532 (+0.5305%) |
| Slow setup from registers to grant, ns | +17.977688 | +17.251760 | −0.725928 |
| Fast hold from registers to grant, ns | +0.200261 | +0.200445 | +0.000184 |

Both isolated maps have negative hold on unbuffered SRAM paths.
The grant numbers describe paths to the owner and page registers.
They give no whole-chip timing guarantee. Run
`python3 -B "$lab/fair/receipt.py" "$work/area"` to include all paths
and corners in the table's machine-readable record.

### Whole-chip cost before repair on LibreLane 3.1.0rc1

**The fair option added one flip-flop and 298 µm² of standard
cells (+0.0485%) in this pair of preliminary routes.** Each job
requested 40% and started at 46%. The original source tree matches
candidate-A. The other changes only the two files in
[order.patch](order.patch). Both used 48 MHz, the same SRAM and
kit `e73adb40`. All 433 resolved settings agree after replacing
only the two filesystem roots for the checkout and kit.

| Step 47 before repair, rc1 | candidate-A | Fair option | Change |
| --- | ---: | ---: | ---: |
| Standard cells | 42,316 | 42,296 | −20 |
| Sequential cells | 5,534 | 5,535 | +1 |
| Standard-cell area, µm² | 614,501 | 614,799 | +298 |
| SRAM area, µm² | 79,673.7 | 79,673.7 | 0 |
| Routed wire, µm | 3,136,312 | 3,109,337 | −26,975 |
| Slow setup, ns | −0.811378 | −1.831028 | −1.019650 |
| Typical setup, ns | +4.641359 | +4.877483 | +0.236124 |
| Fast setup, ns | +5.333926 | +5.427086 | +0.093161 |
| Slow hold, ns | +0.906267 | +1.090352 | +0.184085 |
| Typical hold, ns | +0.429272 | +0.511630 | +0.082358 |
| Fast hold, ns | +0.129900 | +0.177702 | +0.047802 |
| Setup violations | 2 | 33 | +31 |
| Hold violations | 0 | 0 | 0 |
| Detailed routing errors | 0 | 0 | 0 |

The slow-corner result matters. A typical-only comparison would
have shown a gain. **Both preliminary routes failed setup.** The
fair trial [stopped during long-net repair](../layout/evidence/fair-40.json).
The full-chip figures include changes in placement and wiring.
They cannot isolate the delay of a grant gate or establish a
final timing penalty. Neither route counts toward dev4 qualification.

Run these in `experiments/design3/fair` to recompute all 24
[measurements](evidence/rc1-46.json) and differences from the
[original step reports](evidence/rc1-46.json.gz).

```sh
python3 -BS pair.py
python3 -BS check_pair.py
```

The [archive job](https://github.com/Tor1121/mimic/actions/runs/51170874373)
checked the SHA-256 of original artifact 17411790100 before reading
the control. Its smaller copy is artifact 17612996812, SHA-256
`309dd883297844c89665d0423e3449d59f3b6c58d8616a8667be06f6aa4bc204`.
The [original comparison](before_repair.py) reads that directory
and the complete fair reports ZIP 17552544793. It checks the source
files, actual placement, transfer from step 46 to 47, final control
identity and corner minima. The compact replay uses the saved report
hashes. It does not fetch either run.
