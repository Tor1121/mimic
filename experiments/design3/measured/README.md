# E1, after the Pico W run

The [first file](../pico/measured/2026-12-22/raw.txt) is the complete
`probe.py --interruptions` run from d92ecf66. The [second file](../pico/measured/2026-12-22/pico-2026-12-22-extra.txt)
adds restart, delay, instruction interactions and feedback. The
[third file](../pico/measured/2026-12-22/pico-2026-12-22-d3y.txt)
adds 92 checks of IRQ WAIT, MOV and side-set. All three came
from an RP2040 at 125 MHz, ID 20002927. The files retain their original
line endings. The table below distinguishes the predictions that guided
the circuit from the evidence now available.

Use the [searchable ledger](pico.html) to inspect individual
values and [the results table](../pico/measured) for test coverage,
the earlier observations, the calibrated issue offsets and limits.

| Observation | C2 or D2 prediction | Measured | E1 choice |
| --- | --- | --- | --- |
| SM0_INSTR release relative to IRQ_FORCE | C2 +1 clock, D2 0 | +1 in 16/16 | Keep C2 timing |
| `mov`, `hold-mov`, `live-mov` | C2 2, 2, 0x30002 | 1, 1, 0x30003 | Qualify the post-operation MOV PINS value before rotating it |
| Side-set and direction interactions | C2 predicts independent side-set | 20/20 agree | Keep both planes independent |
| Nonzero low bits of PUSH or PULL | C2 skips, except explicit PEEK | FIFO transfers on all 31 indices tested, `indexed` 0x10, data 0x33 | Accept ordinary transfers unless the per-machine TX_PEEK extension is on |
| Blocked EXEC child | C2 only reports a host force | 12 additional EXEC_STALLED indications in the interaction tests | Record a child stall only after an attempted issue |
| INSTR while an override is pending | C2 reads slot, D2 reads program | Program at PC in all 11 interruption reads | Return the word at PC |
| Paused delay and IRQ WAIT | C2 loses both on a force | Both resume in the tests | Use a shared instruction slot and keep a separate delay and pending IRQ number |
| Forced EXEC while disabled | C2 queues the child | The child wrote 9 before re-enable | Pass the force permission to the child |
| Input feedback | Legacy 1/3 clocks, bit 4 gives 2/4 | 12/72 differ from 1/3, 0/72 from 2/4 | Keep bit 4 |
| SM_RESTART with EN high | No issue lost | Odd parity of lost issues in a two-word loop | Keep as a measured difference until latency is resolved |
| IRQ WAIT sharing a pin with no host activity | Main and C2 repeat side-set, predicting `35000001` for levels and `35000100` for directions | `35000000` in both rows | Apply side-set once on issue, then poll the IRQ |
| Side-set counts 6 and 7 | E1 clips at five. A second prediction shifts left by one or two places | Clip misses 20/92 D3Y readings. Shift misses 0/92 | Preserve E1. The RP2040 does not support these counts |

The [unattended program](../merge/irqwait/shared.pio) is the key
distinction. In the level case SM1 uses side-set to drive high and
waits for IRQ 4 to clear. SM0 waits five clocks, writes low and
clears the flag. Main and C2 write high again during the wait and
outvote SM0. The Pico and E1 in measured mode leave the pin low.
The second case changes direction instead. **Yes**, this can affect a
supported unattended program even when no one reads a status register.

Of 736 individual readings, E1 matches 711. There are 23 unsupported
width differences across both probes, and two restart observations
requiring a host. The three supplied files account for 690 of those
matches in 715 rows. A separate 300 earlier matches follow from a
published aggregate. The [first version](readings.html) keeps the
earlier 944-row comparison available for reproduction.

## Selecting the behaviour

```sh
python3 -B experiments/design3/stage.py --variant e1 /tmp/e1
```

Configure before loading the machines. Use `measured=True` for bit 6,
`v0=True` for bit 7. E1 reads bit 5 as zero. Both new controls start off.

```python
host.pio_compat(outputs=True, mov=True, ignore_delay=True, input_stage=True,
                measured=True, v0=True)
```

With V0 clear, MOV PINDIRS keeps its original meaning even when a
corresponding MOV PINS would be suppressed. V0 independently inhibits
that later opcode and WAIT JMPPIN. It reproduces the three tested reserved
words. Broader behaviour of reserved encodings is unspecified.

A force replaces a pending EXEC word. An IRQ WAIT in measured mode
advances the ordinary PC on issue and saves its resolved flag number.
Further normal ticks poll it, including one tick to observe its release.
The forced instruction and any child of that force can run while this
poll or a delay is pending. E1 preserves the remaining count. A second
IRQ WAIT can overwrite the saved flag. These are explicit implementation
choices. The captures alone do not determine every internal transition.

Set the controls while the machines are stopped and before entering
a wait. Turning measured mode on during a legacy IRQ WAIT can reuse
an old saved flag number. A forced EXEC child with its own delay
inherits force permission here and preserves the earlier delay.
The supplied forced children did not distinguish that behaviour.

Here the evidence is digital. No board-level electrical timing, arbitrary
nested waits or exact restart count has been verified.

## Why C2 still runs the same programs

The [core proof](equivalent.py) compares the two complete machines
in the flip-flop storage model. Follow [the C2 proof record](c2-off.json).
The 5,608 shared bits have matching reset values. Compare every output,
all 94 memory command bits, all four instruction selections, and every
next shared bit for arbitrary equal states and inputs. The decoder
comparison can use any four instruction words, even words the actual
selectors could never choose together.

Bits 6 and 7 stay zero from reset provided the host never writes a one
to either at 0x6a. Bit 5 is tied low. Every older option can change live,
including page fairness, the sticky controls and input timing. The 16
added bits inside the machines can start the proof step at arbitrary
values. Equality and the option invariant hold after the edge, hence
for any number of clocks. This argument starts at reset. It makes no
claim that enabling an option, changing the state and then clearing
the option undoes those changes.

Repeat with both zero and one as fills for unspecified logic. Each
run also requires a legal input and two witnesses that the new controls
can actually be selected.

The separate [latch and clock-gate proof](../cells) follows
all 2,645 shared flip-flops, 2,963 latches, and the 40 clock gates
that drive 1,280 of the flip-flops. Both fills gave the same result.
Swapping full clock banks failed the connectivity check. Forcing
one wrong data input, latch enable or clock enable each gave a
counterexample. The [E1 receipt](../cells/e1.json) identifies both
circuits and the two writes that can enable the new modes.

```sh
# From experiments/design3 after staging C2 and E1 in separate directories.
python3 -B measured/equivalent.py c2 /tmp/e1-c2 --separate
cmp /tmp/e1-c2/proof.json measured/c2-off.json
make -C /tmp/e1/verif/replay
make -C /tmp/c2/verif/replay
PYTHONPATH=/tmp/e1/sw python3 -B measured/writes.py \
    /tmp/e1/verif/replay/obj_dir/Vreplay_top \
    /tmp/c2/verif/replay/obj_dir/Vreplay_top | cmp - measured/writes.json
```

The [write tests](writes.py) put a lower-priority writer under MOV,
check a side-set overlap on the issue edge and check the claimed pins
again one clock later. Each mode runs 512 cases spanning 32 selectors,
four MOV transforms, two enable values and two side-set values. Each
case checks levels and directions independently. Another 64 cases
cover every low field with and without the PEEK extension. The
[receipts](writes.json) include two negative controls. Clearing only
the mode write and its readback must break both on-mode traces in C2
and E1. Both cores accept both off-mode traces unchanged.

The [separate comparison with candidate-A](a-off.json) keeps all
new modes off. It checks 5,418 common bits, 37 control bits at reset
and 172 unrestricted extra bits, with the same 94 SRAM interface
bits. Both comparisons are before optimization. In particular the
eight-bit PIO_COMPAT register includes bit 5 here. This bit resets
to zero and every write masks it to zero. It adds no programmable
state. For the second proof run the command above with parent `a`
instead of `c2` in a new directory.

[Lockstep](measured_lockstep.py) compares the architectural state,
option registers, wait state and child status against the software
model. Both configuration memory implementations passed the same
10,222 clocks, covering 128 option combinations, 1,707 forces over
an IRQ phase, 1,339 over a delay and eight blocked children.
The [port comparison](../pico/measured/#control-with-both-new-options-off)
also runs C2's original software against E1. The first 623 rows and
the 92 follow-up rows all produced identical outputs over a combined
78,246 clocks with bits 6 and 7 off.

```sh
python3 -B checks/pins.py /tmp/e1 /tmp/e1-ff measured --storage ff
python3 -B checks/pins.py /tmp/e1 /tmp/e1-latch measured --storage latch
```

## What happens on an arbitrary edge?

The [scheduler model](schedule.vh) predicts 57 bits for the next
clock from arbitrary state and inputs. These are PC, remaining delay,
the wait flag and IRQ number, EXEC valid and force bits, the 16-bit
slot, child stall status and the watchdog counter. It uses the
datapath's branch decision, stall signals and result. It derives
which instruction may issue, what remains pending and when a new
host word replaces the slot. A separate [side-set proof](../merge/SIDE.md)
checks the pin write itself.

The [two-frame check](schedule.py) passed for all four machine IDs
in E1 and in the earlier E2 timeout experiment. Each proof has 12
independent witnesses including a pause, a disabled retry, simultaneous
replacement, delay expiry, IRQ polling, restart and force. Each of
13 changes on SM0 per version gave a counterexample. This proves a
single transition from arbitrary state under the model. It cannot
establish undocumented RP2040 semantics. The [receipt](schedule.json)
records both inputs and the exact cases.

```sh
# After staging E1 and E2, from experiments/design3
python3 -B measured/schedule.py /tmp/schedule
cmp /tmp/schedule/proof.json measured/schedule.json
```

[The assertions](observations.vh) leave the machine state, the
next instruction, host traffic, interrupt flags and a five-bit
pin index free. The write test derives the selected MOV bit from
the source, inversion and bit reversal. It checks both planes,
including side-set, and the write retained for the next clock.
The plane comparison excludes a separate Manchester return half.
The queue test derives whether each possible instruction needs a
transfer, blocks or peeks. It checks both the data and its count
before any independent background refill. In measured mode the status
bit distinguishes an ordinary EXEC child that stalled from one still
waiting for its first attempt. A forced word has its own status rule.

The [proof driver](properties.py) checks the consequences of one
arbitrary transition. Its clocked assertions inspect the saved
transition on the second edge. The solver first sees those results
in frame three. All four machine IDs passed with eight activity
witnesses each. Ten single changes to machine zero failed. They
include retaining a suppressed write, suppressing direction or
side-set writes, popping a peek, dropping a delay, and saving
the wrong IRQ number. These symbolic witnesses demonstrate that
the cases can occur given the free inputs. Use the native traces
for examples reached from reset. The [record](properties.json)
identifies the checked source, monitor and altered copies.

```sh
python3 -B measured/properties.py /tmp/e1 /tmp/e1-assertions
cmp /tmp/e1-assertions/proof.json measured/properties.json
python3 -B -m pytest -q measured/test_costs.py
```

## What the changes cost

Map the complete receiver-capable machine at 20.833333 ns with two
clock gates and ideal wiring. [C2 and E1](maps.json) give a baseline.
The hold numbers here describe one isolated machine before placement.
Use [the layout results](../layout) to judge the complete chip.

| Machine | Generic gates | Flip-flops | Mapped cells | Area (µm²) | Worst setup (ns) | Worst hold (ns) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| C2 | 7,767 | 262 | 4,567 | 58,209.1650 | +9.714163 | +0.039985 |
| E1 | 7,988 | 266 | 4,689 | 59,478.0354 | +9.681300 | +0.037636 |
| E2 | 7,998 | 266 | 4,737 | 59,715.9864 | +10.091344 | +0.039932 |

E1 adds four storage bits per machine and two global controls,
**18 programmable or working bits** across the chip. The isolated
area grew by 2.18%. Of the four local bits, three store the resolved
IRQ number and one remembers a child that actually stalled.

For each [individual experiment](prices.json) remove just the named
behaviour from E1 and remap. The table shows E1 minus that result.
For the last two rows add the named change to E1 and subtract E1.
Generic gates count the combinational inputs to the cell mapper.
The last columns measure the change in mapped area and minimum slack
over the same three corners. Positive slack change means more margin.

| Behaviour included | Δ gates | Δ FF | Δ µm² | Δ setup ns | Δ hold ns |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ordinary FIFO transfer with spare bits | +2 | 0 | +260.6688 | −0.372862 | −0.002283 |
| EXEC_STALLED for a waiting child | +8 | +1 | −610.1298 | −0.831303 | −0.002229 |
| Both optional changes together | +10 | +1 | −394.5186 | −0.308570 | −0.002222 |
| MOV PINS gating | +32 | 0 | +444.7548 | −0.558067 | −0.002283 |
| V0 disable of the later opcodes | +5 | 0 | −827.7444 | +0.530326 | −0.002296 |
| INSTR read at the program counter | +16 | 0 | +155.8116 | −0.402805 | −0.002283 |
| Child runs while disabled | +4 | 0 | −641.4660 | −0.074948 | −0.002296 |
| Preserve delay across a force | +10 | 0 | +577.6974 | −0.309759 | −0.002296 |
| Retired IRQ wait with separate flag poll | +139 | +3 | +351.6156 | −1.373415 | −0.002296 |
| Hypothetical single issue suppressed by restart | +3 | 0 | +0.1890 | +0.273501 | +0.002283 |
| E2 clears abandoned delay on watchdog timeout | +10 | 0 | +237.9510 | +0.410044 | +0.002296 |

Small RTL changes remap other logic and can change which path is
slowest. Negative area differences show that effect. These numbers
do not add. Both optional changes together need just ten generic
gates and one flip-flop in this machine. A force already replaces
the EXEC slot in C2. Keeping that rule and the one-clock issue offset
adds nothing. Giving a child force permission and reading the program
instead of the slot are priced separately. The restart row prices
only an issue inhibit. The two-instruction loop cannot identify the
exact penalty. Neither E1 nor E2 uses that hypothesis.

## E2 and the handler after an abandoned wait

The watchdog is a Mimic extension. The [first test](../merge/WATCHDOG.md)
found that E1 could reach its watchdog vector and then count the
old instruction's 31 remaining delay ticks. [E2](../variants/watchdog.patch)
clears the delay on timeout in measured mode only. An ordinary flag
release keeps every remaining delay tick. [The native sweeps](../merge/RECOVERY.md)
cover normal release, exact expiry, late flags, an unrelated high
flag, and a forced wait interrupting a paused delay.

For all four machine configurations and both unspecified fills the
[transition proof](redirect.py) checks every output and every next
state bit for arbitrary equal prior state and identical inputs.
The only allowed difference is that on a measured timeout E2's
five delay bits must clear. The proof checks which IRQ matters,
including release with all seven other flags high, vector priority
and replacement by a simultaneous force. The [record](redirect.json)
requires a timeout during an ordinary poll, a disabled forced
`WAIT 1 IRQ 4` while IRQ6 is high and a successful release at delay
31. These witnesses check the proof conditions. Native tests separately
establish reachability from reset.

## Reproduce the cost checks

Stage C2, E1 and E2 as `$work/c2`, `$work/e1` and `$work/e2` first.
Use the same synthesis tools and PDK as for the [other single-machine
experiments](../immediate). Run from `experiments/design3`.

```sh
python3 -B immediate/map.py "$work/ref" "$work/c2" "$work/e1"
python3 -B measured/prices.py "$work/cost"
for d in "$work/ref"/{c2,e1} "$work/cost"/{without-*,one-restart,e2}; do
  for c in slow typ fast; do
    (cd "$d" && CORNER="$c" sta -no_splash -exit ../timing.tcl >"$c.log" 2>&1)
  done
done
python3 -B immediate/compare.py "$work/ref/c2" "$work/ref/e1" | cmp - measured/maps.json
python3 -B measured/prices.py "$work/cost" --report "$work/ref/c2" "$work/ref/e1" \
    | cmp - measured/prices.json
python3 -B measured/redirect.py "$work/redirect"
cmp "$work/redirect/proof.json" measured/redirect.json
```
