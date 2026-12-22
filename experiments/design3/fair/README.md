# Taking turns on page loads

Enable once at setup with `StoreHost.page_fair()` or write 1 to bit 0 of
word address 0x6b. Read the word to check. Reset, `page_fair(False)` or
`clear()` on the same host restores the old policy. No PIO program
changes. This control is separate from PIO_COMPAT.

| With a quiet host | Clocks to grant | Clocks through release |
| --- | ---: | ---: |
| One request, no contention, store idle | 0 | 99 normally, at most 100 |
| Any fresh machine request, even with three other machines requesting continuously | ≤298 | ≤397 |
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

## Why even the last machine finishes

When idle, choose the lowest requester. At completion, choose the lowest
requester **above** the machine finishing its jump. If none is above,
use the lowest requester. Include requests arriving on that edge.
The choice costs no clock. Only one new bit stores the policy. Even with
the switch on, the order cannot change when there is only one contender.
A change of policy takes effect after any decision on the writing edge.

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
also checks the time until the target starts. The separate store tests
check the program data. The extreme
values are 100 + 2×99 = 298 to start and 100 + 3×99 = 397 to finish.
Host duplicates can add another 99. There is no bound for continuous
host traffic. The host can take every bus slot.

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
python3 -B "$lab/fair/equivalence.py" "$work/parent" "$work/chip" "$work/equal"
python3 -B "$lab/fair/cycle.py" "$work/chip" "$work/traces"
python3 -B "$lab/checks/pins.py" "$work/chip" "$work/pins" order pages
```

The proof runs a reset case and a one-step induction over arbitrary
host history. The second induction leaves memory data, streams, machine
requests and unstrobbed host wires arbitrary and checks a freely selected
machine. Eight deliberate SAT witnesses test the extreme ranks. A final
negative control requires the old policy to **fail** the ranking check.
The [equivalence check](equivalence.py) compares all old flip-flops,
outputs and SRAM commands under both unspecified-bit fills. With fair
mode off it covers arbitrary contention. With either mode it covers
uncontested decisions. The policy word has its specified new readback.

The [repeat check](cycle.sv) reproduces the four-machine example from
[the original proof](https://github.com/Tor1121/mimic/blob/01ea03688d35dbf126e0fecf8c6b68de5ba0c408/docs/proved-for-every-program.md#why-a-page-request-can-wait-forever).
The [limits check](limit.sv) starts at reset and uses only the core's
public bus. Four programs execute PUSH, NOP and SET PINS, 0 together.
An RX stream writes the word the host just selected. Releases land at
100, 199, 298 and 397. A second trial adds consecutive core-bus writes,
faster than package SPI can produce, to reach 496. The package test
uses separate output pads to make each completion visible.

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
python3 -B "$lab/stage.py" "$work/combined" --variant c2
make -C "$work/parent/verif/replay"
make -C "$work/combined/verif/replay"
python3 -B "$lab/fair/programs.py" capture "$work/parent" "$work/inputs"
python3 -B "$lab/fair/programs.py" replay "$work/combined" "$work/inputs"
```

[Result on C2](evidence/c2-programs.json) · 12 tests, 13 chip
instances, 2,294,158 recorded clocks in **each** of the three
settings. This includes page loads from code and from the host, USB,
CAN, unrelated machines continuing through a swap, the waiting host
write and two long store demonstrations. No old pins, enables or reads
differed. The [D2 replay](evidence/d2-programs.json) agrees on the identical
recording in every setting. The [D2 traces](evidence/d2-cycles.txt)
also reach the bounds from reset. The [full-state induction](evidence/store-equivalent.txt)
also covers programs outside that set. The [C2 cycle traces](evidence/c2-cycles.txt)
include the exact maxima and the two repeat periods.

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
