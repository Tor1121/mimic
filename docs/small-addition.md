# One small addition

Keep main unchanged for January 4. Seven instructions already solve the SPI case, and the only trial that recovered otherwise indistinguishable frames exceeded the area limit.

| Idea | New ability and example | Existing programs at risk if enabled | `make synth` total (µm²) | Change (µm²) | Decision |
| --- | --- | --- | ---: | ---: | --- |
| Main | Four machines, two CRC units, 4 KB store | Control | 3,014,214.98 | 0 | Keep |
| Capture entry into either masked pattern | Remember Z80 port reads and writes with **no machine** watching the strobes. An SPI monitor can also remember a CS pulse while waiting for SCK. | Address decoders, pad analyser, SPI target and users of IRQ 0/1 including USB, CAN and I2C | 2,969,831.62 | −44,383.36 | Small enough. Saves one machine at the price of both comparators and two flags. |
| [Four-input truth table](../flow/reports/small-addition/lut.patch) in place of match B | Recognise either valid single-low Wiegand pulse in one condition, excluding both-low and idle. | Second address decoder and other readers of input 30 | 2,971,597.67 | −42,617.31 | Set aside. Takes over one comparator and still misses pulses between ticks. |
| [Byte strobes](../flow/reports/small-addition/bytes.patch) for addressed writes | Update one byte of a packed I2C EEPROM image in one push without first reading its neighbour. | Store RAM, byte lookups, word streams and page images | 3,041,016.09 | +26,801.11 | Drop at the 10,000 µm² limit. |
| [Vote](../flow/reports/small-addition/vote.patch) on five consecutive half-clock samples | Distinguish noisy 10 Mbit/s FlexRay inputs that are identical at every rising edge. | FlexRay RX, readers of input 12 and masked comparisons. Shares source selection with the line coder and Manchester receiver. | 3,024,926.48 | +10,711.50 | Drop. Recovered 8/8 noisy frames but exceeded the limit by 711.50 µm². |

## Why leave capture out

The local layout flow puts the increase at **125.72 µm²**. Both SPI programs recovered 140 out of 140 frames on the experimental chip. The combined-level program already does that on main, with seven instructions, one machine and no IRQ flag. For Z80 port monitoring, capture can leave every machine free. A six-instruction observer on a spare machine produced the same flags for the tested accesses. I found no current program needing those watchpoints while all four machines are occupied. That is too little benefit to justify changing the layout before January 4.

## What synthesis measures

I used the [hardware limits](program-limits.md#chip-resources-and-the-host) to look for general operations that cross a fixed resource or sampling limit. I measured each change separately against `0b691ddd0e9c342b35c45b8a3b0cdff6c3ffa22e`. The draft branch contains only the capture hardware. Apply any one linked patch to the control to reproduce the other probes. All four passed `make lint`. None adds a machine port or a signal to all four machines. Capture feeds the shared IRQ register. The table indexes the low 16 bits of `PIN_MATCH_B` with pads 0–3 before its existing result register. The byte probe takes lane bit 27 from a store write. The voter reuses the existing input 12 path.

I used the same directory for all five `make synth` runs, with Yosys 0.65+71 (`e56c6a954`) and the typical 1.20 V, 25 °C sg13cmos5l library. Repeating main and the first three probes gave identical totals. This target maps the simulation memory into gates. **The negative numbers do not mean the chip shrank.** Even an unchanged store can map very differently.

| Compared with main (µm²) | Store in stock synthesis | Change excluding store | Total change with fixed SRAM | Edited modules with fixed SRAM, change |
| --- | ---: | ---: | ---: | ---: |
| Main | 2,521,271.00 | 0 | 0 | 0 |
| Capture | 2,476,546.19 | +341.45 | −1,243.73 | +261.31 |
| Truth table | 2,477,933.72 | +719.98 | −506.33 | −45.78 |
| Byte strobes | 2,547,034.69 | Changes the store itself | −973.39 | +375.09 |
| Voter | 2,531,951.77 | +30.73 | +168.29 | +486.37 |

For the cross-check I added only `-DMIMIC_SRAM_MACRO` to `read_verilog` in a temporary `flow/synth.ys.tpl`. This excludes the fixed SRAM and gives 521,181.83 µm² for main. The edited modules are the core for capture and the table, the store for strobes, and the core and Manchester receiver for the voter. The unchanged store accounts for **10,680.77 µm²** of the voter's stock increase. These differences illustrate the [mapping variation](architecture.md#lesson-3-finding-where-the-area-is-and-taking-some-back). I applied the 10,000 µm² cutoff to the requested stock command in both cases.

The local layout flow synthesised the whole chip with the 1,024 × 32 macro. Excluding the same fixed macro, standard-cell area rose from 503,296.23 to 503,421.95 µm², **+125.72 µm²** (0.025%). This is the most relevant size estimate for capture.

## What failed, and how main recovered

[Status](../STATUS.md#known-gaps-and-risks) records an SPI target polling delay. I wrote a new passive [SPI monitor](../sw/examples/spi_reframe.pio) to expose the problem of missing a deselection. At `e9859d7` the test preceded any hardware or model change. After three bits (`101`), CS went high and low while the machine waited for SCK. The next bytes were `39 C3` in hex. The [model](../sw/tests/test_match_irq.py) (1, 2, 4 and 8 clocks high) and [pin test](../test/match_pins.py) (2 clocks) returned **`A7`** first on main. That is the stale prefix followed by the first five new bits. The attempted enable write went to an unused address. Both tests received `39 C3` with capture.

Then I tried a [different program on main](../sw/examples/spi_reframe_level.pio). Configure `host.pin_match({1: 0, 2: 0})` for SCK and CS both low, and set JMP pin to 1 (SCK). Waiting for input 26 to go **low** now wakes the machine for either signal. If SCK is still high, sample data. Otherwise discard the partial byte and wait for selection.

| One machine, seven instructions each | Main | With capture hardware |
| --- | ---: | ---: |
| IRQ program, attempted enable | 0/140 | 140/140 |
| Combined level program, IRQ flags free | 140/140 | 140/140 |

The [comparison](../flow/reports/small-addition/compare.py) checked every combination of 1–7 stale bits, 0, 1, 2, 4 or 8 clocks before CS rose, and 1, 2, 4 or 8 clocks high. Both versions assume mode 0, dedicated SCK low between transfers, eight core clocks per half-cycle and sufficient FIFO space. Neither drives MISO or shortens the existing target's release time. A real asynchronous pulse can miss a sampling edge.

## What changes when no machine is free

With every machine stopped, I put the low eight address bits on pads 0–7 and active-low I/O request, write and read on 11–13. The host was idle during the strobes. A write to port `42` hex left flag 0, a read left flag 1, and a write/read/write burst left both. Neighbouring ports left neither. On main all four traces left zero. These sticky flags cannot tell the order, count, data or time of the accesses.

With one spare machine, a six-instruction loop on main matched the capture flags on the same traces. It waits for address and I/O request, branches on the write line, sets the corresponding flag and waits for release. This comparison used ordinary reads and writes with four sampled clocks per strobe and no interrupt acknowledge cycle. A program needing all four machines elsewhere could benefit from the hardware. The model and Verilog agreed for **110,100 clocks per design** across the SPI and port cases.

The [register](registers.md#remembering-a-match-experiment) at `0x6C` resets to zero. Bit 0 arms entry into match A on IRQ 0, bit 1 arms B on IRQ 1. Set wins over a simultaneous clear. A held match does not retrigger. Reserve the flags before use. Changing a mask while armed can itself create an event. Only a direct host write of 1, 2 or 3 to this previously unused address enables capture.

## What no spare machine can recover

The [published FlexRay receiver trial](../verif/heldout/runs2/flexray/REPORT.md) (lines 213–217) describes a glitch at the strobe spoiling a bit. At 10 Mbit/s the five-sample vote needs observations between machine ticks. All four machines observe ordinary pins on the same edges.

I [moved one inverted half-clock sample](../flow/reports/small-addition/strobe.py) through the 16 payload bits of a valid frame on main, one error per reception. At 40 MHz **32/256** receptions were wrong and at 48 MHz **32/304** were wrong. Exactly one rising-edge position per bit and phase flipped that bit. Both CRC checks caught every error. The model and Verilog agreed over 662,944 clocks. This sweep measures simulated sample positions. It cannot predict a physical bus error rate.

At `baa587e`, before changing any hardware for this idea, I ran [two frames through that unchanged receiver](../flow/reports/small-addition/flexray_vote.py) on main. Their payloads were `A5 00` and `A5 01`, each with its own valid CRC. Both clean frames passed. Where the two lines differed, I alternated the rising samples identically on both and kept the falling samples correct. Within a bit that corrupts at most two of five consecutive half-clock samples. Both sets of rising samples, including the CRC, were now identical. Any program observing only these samples must give the same answer for both inputs, even with all four machines recording them. At 40 and 48 MHz and two phases, main returned the **same** data for the pair with both CRC verdicts bad. All four requested recovery checks failed.

I checked the only existing path that samples the other edge. The model exposed no Manchester frame or decoded bit for either input in any of the three modes or either polarity (24 paired checks). A preliminary pair containing `39 C2` and `39 C3` accidentally triggered the Manchester decoder in two 40 MHz configurations, so I did not use that pair as evidence of indistinguishability. The claim concerns passive observation, fixed receiver settings, no host intervention during a frame and no external circuitry. Verilog replay matched the model's pads and reads over 78,374 clocks, including the failed receptions.

I tried the voter separately on main. A direct host write of 1 to `0x6D` enables it when `CODER_CTRL.PAIR_EN` selects a pad. Once per clock, three of the last five synchronised half-clock samples decide input 12. Five new flip-flops hold three samples, the result and the enable bit, all zero after reset. It adds latency and can suppress real short pulses. The program must allow the history to fill. The result is general enough for ordinary `wait`, `in` and `jmp pin` instructions.

The unmodified receiver recovered **8/8** noisy frames with correct payloads and both chip and host CRCs. The same test went from 4 failures and 24 passes on main to 28 passes. Replay covered 78,374 clocks per design. At 48 MHz the voter takes an average of 9.6 samples per bit and produces one result per clock. This is a synthetic test of the published limitation. It does not establish FlexRay compliance.

The [patch](../flow/reports/small-addition/vote.patch) includes the model, host API and tests. Nine model tests passed, covering all 32 sample windows on four source pads with both input-stage settings, enable, inversion and clear. The targeted pin test and 2,000 random clocks in each of the flip-flop and latch lockstep runs passed. The area result ended this idea before full regression or placement.

## Checks so far

The [build-record test](../sw/tests/test_build_of_record.py#L31-L35) passed on main. On this branch its result was **expected: src/ differs from the recorded build**. I ran it unchanged in the suite and separately in both trees. It compares `HEAD:src` to the last complete build. Main's tree is `b0841dcb7fb8258fb819c07806b8d01dd1a71741` and capture's is `a82f8b38131aebb5564e8cc888f6eee36d3d8512`. This check does not enter the hardware decision.

- [Disabled comparison](../flow/reports/small-addition/disabled.py) against main passed for each trial. Yosys checked equal resets and, given identical old state and inputs, equal outputs, inputs to every unchanged child instance and next state of all 175 shared bits including the Manchester receiver. It also checked how the two or five new bits can leave zero. An injected readback error made each comparison fail. Compatibility assumes no old host explicitly arms either trial by writing to its previously unused address.
- `python3 verif/formal/program/isolate.py --faults` passed seven proofs including IRQ priority and detected all 30 planted faults.
- The Pico group and official assembler checks passed. The differential runner cycled through 34 official and 22 additional Pico programs, comparing 609,513 and 500,226 instructions respectively in 3,400 and 3,000 cases. No mismatching case. Some runs ended early at a known emulator difference, starvation or deadlock.
- I also [rotated all 56 programs](../flow/reports/small-addition/pico.py) in groups of four so every program ran on each machine. I gave **both** Verilated cores the same traffic from the **old** Python model, with both matches configured and capture left off. Pin levels, enables and host reads agreed over 147,383 clocks on each. The stimuli are synthetic and programs can stall.
- Full pin, lockstep, software and local physical comparisons are in progress. Detailed routing, sign-off and board testing are outside these results.

To repeat the disabled comparison and the SPI and Z80 experiments, run from this branch with a detached main worktree at `$MAIN` on the revision above. Set `PIO_EXAMPLES` and `PIO_THIRD_PARTY` as for the Pico tests. The two Verilator builds are local.

```sh
lab="$PWD/flow/reports/small-addition"
python3 "$lab/disabled.py" capture "$MAIN"
for tree in "$MAIN" "$PWD"; do
    make -C "$tree/verif/replay"
    PYTHONPATH="$tree/sw:$tree/sw/tests:$tree/verif/replay" \
        python3 -m pytest -q -p recorder flow/reports/small-addition/compare.py
    PYTHONPATH="$MAIN/sw:$MAIN/verif/oracle:$MAIN/verif/replay" \
        REPLAY_SIM="$tree/verif/replay/obj_dir/Vreplay_top" \
        python3 -m pytest -q -p recorder flow/reports/small-addition/pico.py
done
```

The test asserts the expected stale bytes and, with all machines stopped, zero watchpoint flags on main. Its passing there means those failures were reproduced.

To repeat the FlexRay comparison, put a second copy of the control at `$VOTE`. Run from the draft branch. The four failures on main reproduce the missing ability.

```sh
lab="$PWD/flow/reports/small-addition"
(cd "$VOTE" && git apply "$lab/vote.patch" && make lint && make synth)
(cd "$VOTE" && python3 "$lab/disabled.py" vote "$MAIN")
make -C "$MAIN/verif/replay"
PYTHONPATH="$MAIN/sw:$MAIN/verif/heldout/runs2/flexray:$MAIN/verif/replay" \
    python3 -m pytest -qs -p recorder "$lab/strobe.py"
for tree in "$MAIN" "$VOTE"; do
    make -C "$tree/verif/replay"
    PYTHONPATH="$tree/sw:$tree/verif/heldout/runs2/flexray:$tree/verif/replay" \
        python3 -m pytest -qs -p recorder "$lab/flexray_vote.py"
done
```
