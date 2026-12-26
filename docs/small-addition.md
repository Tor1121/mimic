# One small addition

**Keep main unchanged for January 4.** Capture more than doubled local routing overflow. Seven instructions already solve the SPI case, and the five-sample voter exceeded the area limit.

| Idea | New ability and example | Existing programs at risk if enabled | `make synth` total (µm²) | Change (µm²) | Decision |
| --- | --- | --- | ---: | ---: | --- |
| Main | Four machines, two CRC units, 4 KB store | Control | 3,014,214.98 | 0 | Keep |
| Capture entry into either masked pattern | Remember Z80 port reads and writes with **no machine** watching the strobes. An SPI monitor can also remember a CS pulse while waiting for SCK. | Address decoders, pad analyser, SPI target and users of IRQ 0/1 including USB, CAN and I2C | 2,969,831.62 | −44,383.36 | Reject. Saves a machine for two watchpoints but raises overflow from 6,713 to 15,186. |
| [Four-input truth table](../flow/reports/small-addition/lut.patch) in place of match B | Recognise either valid single-low Wiegand pulse in one condition, excluding both-low and idle. | Second address decoder and other readers of input 30 | 2,971,597.67 | −42,617.31 | A program can classify the pulses. This takes over one comparator and still misses pulses between ticks. |
| [Byte strobes](../flow/reports/small-addition/bytes.patch) for addressed writes | Update one byte of a packed I2C EEPROM image in one push without first reading its neighbour. | Store RAM, byte lookups, word streams and page images | 3,041,016.09 | +26,801.11 | Drop at the 10,000 µm² limit. |
| [Vote](../flow/reports/small-addition/vote.patch) on five consecutive half-clock samples | Distinguish noisy 10 Mbit/s FlexRay inputs that are identical at every rising edge. | FlexRay RX, readers of input 12 and masked comparisons. Shares source selection with the line coder and Manchester receiver. | 3,024,926.48 | +10,711.50 | Drop. Recovered 8/8 noisy frames but exceeded the limit by 711.50 µm². |

## Why leave capture out

With the 1,024 × 32 SRAM macro fixed, capture adds **125.72 µm²** of standard cells (0.025%). Its benefit is freeing a machine for two watchpoints. A spare machine already handles the tested Z80 accesses in six instructions. I found no existing program needing both watchpoints with all four machines busy. For SPI, the [seven-instruction program on main](../sw/examples/spi_reframe_level.pio) recovered **140/140** cases with one machine and no IRQ flag. Neither use justifies the routing risk.

## Local layout at 48 MHz

Both local runs finished through `OpenROAD.STAMidPNR-3`. Main (`0b691dd`) and capture (`260c06e`, same RTL as this draft) used byte-identical merged configurations generated with `tt_tool.py --create-user-config --pdk ihp-sg13cmos5l`. Both target 48 MHz (20.833333 ns), with timing and routability enabled and 58% placement density requested. OpenROAD used five threads, Metal1–4, a 30% routing adjustment, up to 50 overflow iterations per pass and congestion allowed.

I ran both designs locally in the same offline container with LibreLane 3.1.0rc1, Yosys 0.71 and the sg13cmos5l process kit at `e73adb4`. The [recorded build](../STATUS.md) used LibreLane 3.1.0 and Yosys 0.72.

| Local measurement | Main | Capture |
| --- | ---: | ---: |
| Standard-cell area before placement (µm²) | 503,296.23 | 503,421.95 |
| Placement half-perimeter wire length (µm) | 2,259,145 | 2,332,004 |
| Final placement congestion score | 1.7540 | 1.7637 |
| Core used after clock-tree repair | 66.681% | 66.651% |
| Setup / hold slack before routing (ns) | +5.297 / +0.561 | +5.052 / +0.569 |
| Global routing demand / resources | 460,123 / 613,902 (74.95%) | 488,264 / 613,824 (79.54%) |
| Overflow, Metal1 / 2 / 3 / 4 | 966 / 235 / 5,394 / 118 | 3,032 / 2,081 / 9,659 / 414 |
| Max H / Max V in the Total row | 14 / 8 | 20 / 11 |
| **Total overflow** | **6,713** | **15,186** |
| Global wire length (µm) | 4,744,735 | 5,045,155 |
| Estimated setup / hold slack after global routing (ns) | +5.440 / +0.418 | +4.792 / +0.420 |

Step 41 counts demand above local track capacity. Both designs finished with congestion. Capture used 6.33% more wire and had **2.26 times** the overflow. Every layer got worse. Metal3 accounted for 4,265 of the 8,473 extra units. One placement per design cannot isolate the effect of placement variation. The increase was large enough to stop without retuning.

The slack figures are the worst at 1.20 V, 25 °C using placement estimates in step 40 and global-route parasitics in step 45. Capture lost 0.647 ns of setup slack. Both worst setup paths end at the existing Manchester falling-edge sampler. Both power grids passed after the flow extended the stripes over the SRAM, resolving the initial warnings.

## What synthesis measures

I selected four general operations from the [hardware limits](program-limits.md#chip-resources-and-the-host) and measured each separately against `0b691ddd0e9c342b35c45b8a3b0cdff6c3ffa22e`. The draft RTL contains only capture, disabled after reset. Apply one linked patch at a time to the control for the other probes. All four passed `make lint`. None adds a machine port or a new signal to all four machines.

Capture feeds the shared IRQ register. The truth table indexes the low 16 bits of `PIN_MATCH_B` with pads 0–3 before its result register. Byte strobes use bit 27 of a store write to choose the lane. The voter reuses input 12.

I used the same directory for all five `make synth` runs, with Yosys 0.65+71 (`e56c6a954`) and the typical 1.20 V, 25 °C sg13cmos5l library. Repeating main and the first three probes gave identical totals. This target maps the simulation memory into gates. **The negative numbers do not mean the chip shrank.** Even an unchanged store can map very differently.

| Compared with main (µm²) | Store in stock synthesis | Change excluding store | Total change with fixed SRAM | Edited modules with fixed SRAM, change |
| --- | ---: | ---: | ---: | ---: |
| Main | 2,521,271.00 | 0 | 0 | 0 |
| Capture | 2,476,546.19 | +341.45 | −1,243.73 | +261.31 |
| Truth table | 2,477,933.72 | +719.98 | −506.33 | −45.78 |
| Byte strobes | 2,547,034.69 | Changes the store itself | −973.39 | +375.09 |
| Voter | 2,531,951.77 | +30.73 | +168.29 | +486.37 |

For the cross-check I added only `-DMIMIC_SRAM_MACRO` to `read_verilog` in a temporary `flow/synth.ys.tpl`. This excludes the fixed SRAM and gives 521,181.83 µm² for main. The edited modules are the core for capture and the table, the store for strobes, and the core and Manchester receiver for the voter. The unchanged store accounts for **10,680.77 µm²** of the voter's stock increase. These differences illustrate the [mapping variation](architecture.md#lesson-3-finding-where-the-area-is-and-taking-some-back). I applied the 10,000 µm² cutoff to the requested stock command in both cases.

## Seven instructions recover SPI framing on main

The [previously corrected SPI target delay](../STATUS.md#known-gaps-and-risks) suggested a separate question about passive monitoring. Can a monitor remember deselection while waiting for SCK? I committed the [test program](../sw/examples/spi_reframe.pio) at `e9859d7` before changing the hardware or model. After three bits (`101`), CS went high and low while the machine waited for SCK. The next bytes were `39 C3` in hex. The [model](../sw/tests/test_match_irq.py) (1, 2, 4 and 8 clocks high) and [pin test](../test/match_pins.py) (2 clocks) returned **`A7`** first on main. That is the stale prefix followed by the first five new bits. The attempted enable write went to an unused address. Both tests received `39 C3` with capture.

The [workaround on main](../sw/examples/spi_reframe_level.pio) combines the two signals. Configure `host.pin_match({1: 0, 2: 0})` for SCK and CS both low, and set JMP pin to 1 (SCK). Waiting for input 26 to go **low** now wakes the machine for either signal. If SCK is still high, sample data. Otherwise discard the partial byte and wait for selection.

| One machine, seven instructions each | Main | With capture hardware |
| --- | ---: | ---: |
| IRQ program, attempted enable | 0/140 | 140/140 |
| Combined level program, IRQ flags free | 140/140 | 140/140 |

The [comparison](../flow/reports/small-addition/compare.py) checked every combination of 1–7 stale bits, 0, 1, 2, 4 or 8 clocks before CS rose, and 1, 2, 4 or 8 clocks high. Both versions assume mode 0, dedicated SCK low between transfers, eight core clocks per half-cycle and sufficient FIFO space. Neither drives MISO or shortens the existing target's release time. A real asynchronous pulse can miss a sampling edge.

## Z80 watchpoints with no machine free

With every machine stopped, I put the low eight address bits on pads 0–7 and active-low I/O request, write and read on 11–13. The host was idle during the strobes. A write to port `42` hex left flag 0, a read left flag 1, and a write/read/write burst left both. Neighbouring ports left neither. On main all four traces left zero. These sticky flags cannot tell the order, count, data or time of the accesses.

With one spare machine, a six-instruction loop on main matched the capture flags on the same traces. It waits for address and I/O request, branches on the write line, sets the corresponding flag and waits for release. This comparison used ordinary reads and writes with four sampled clocks per strobe and no interrupt acknowledge cycle. The model and Verilog agreed for **110,100 clocks per design** across the SPI and port cases.

The [register](registers.md#remembering-a-match-experiment) at `0x6C` resets to zero. Bit 0 arms entry into match A on IRQ 0, bit 1 arms B on IRQ 1. Set wins over a simultaneous clear. A held match does not retrigger. Reserve the flags before use. Changing a mask while armed can itself create an event. Only a direct host write of 1, 2 or 3 to this previously unused address enables capture.

## No spare machine can recover these FlexRay frames

The [published FlexRay receiver trial](../verif/heldout/runs2/flexray/REPORT.md) (lines 213–217) describes a glitch at the strobe spoiling a bit. At 10 Mbit/s the five-sample vote needs observations between machine ticks. All four machines observe ordinary pins on the same edges.

I [moved one inverted half-clock sample](../flow/reports/small-addition/strobe.py) through the 16 payload bits of a valid frame on main, one error per reception. At 40 MHz **32/256** receptions were wrong and at 48 MHz **32/304** were wrong. Exactly one rising-edge position per bit and phase flipped that bit. Both CRC checks caught every error. The model and Verilog agreed over 662,944 clocks. This sweep measures simulated sample positions. It cannot predict a physical bus error rate.

At `baa587e`, before changing any hardware for this idea, I ran [two frames through that unchanged receiver](../flow/reports/small-addition/flexray_vote.py) on main. Their payloads were `A5 00` and `A5 01`, each with its own valid CRC. Both clean frames passed. Where the two lines differed, I alternated the rising samples identically on both and kept the falling samples correct. Within a bit that corrupts at most two of five consecutive half-clock samples. Both sets of rising samples, including the CRC, were now identical. Any program observing only these samples must give the same answer for both inputs, even with all four machines recording them. At 40 and 48 MHz and two phases half a clock apart, main returned the **same** data for the pair with both CRC verdicts bad. All four requested recovery checks failed.

I checked the only existing path that samples the other edge. The model exposed no Manchester frame or decoded bit for either input in any of the three modes or either polarity (24 paired checks). A preliminary pair containing `39 C2` and `39 C3` accidentally triggered the Manchester decoder in two 40 MHz configurations, so I did not use that pair as evidence of indistinguishability. The claim concerns passive observation, fixed receiver settings, no host intervention during a frame and no external circuitry. Replay also covered the failed receptions.

I tested the voter on a separate copy of main. A direct host write of 1 to `0x6D` arms it. When `CODER_CTRL.PAIR_EN` is set, input 12 goes high if at least three of the last five synchronised half-clock samples of the selected pad are high. Five new flip-flops hold three samples, the result and the enable bit, all zero after reset. It adds latency and can suppress real short pulses. The program must allow the history to fill. The result is general enough for ordinary `wait`, `in` and `jmp pin` instructions.

With the filter enabled, the unchanged receiver program recovered **8/8** noisy frames with correct payloads and both chip and host CRCs. The same test went from 4 failures and 24 passes on main to 28 passes. Replay covered 78,374 clocks per design. At 48 MHz the voter takes an average of 9.6 samples per bit and produces one result per clock. This is a synthetic test of the published limitation. It does not establish FlexRay compliance.

The [patch](../flow/reports/small-addition/vote.patch) includes the model, host API and tests. Nine model tests passed, covering all 32 sample windows on four source pads with both input-stage settings, enable, inversion and clear. The targeted pin test and 2,000 random clocks in each of the flip-flop and latch lockstep runs passed. The area result ended this idea before full regression or placement.

## Regression checks

All pin, lockstep, software and local layout runs finished. Every test that passed on main passed on capture except the unchanged build-record comparison described below.

| Check | Main | Capture |
| --- | --- | --- |
| `make lint` | Passed | Passed |
| RTL pin suite, `make chip` | 66/66 original, 67/67 with the workaround | 67/67 plus two more cases in a separate run |
| Whole-chip pin tests on the local synthesis netlist with the SRAM model | 66/66 | 69/69 |
| Flip-flop / latch lockstep | 24/24 in each mode | 25/25 in each mode |
| Software suite before separate decoder and replay checks | 3,288 passed, 32 xfailed, 1 skipped | 3,315 passed, 32 xfailed, 1 skipped, 1 expected failure below |
| Device tests with pinned decoders | 123/123 | 123/123 |
| Verilator replay checks after building the simulator | 6 passed | 6 passed |
| 56 Pico programs replayed against the main model | 56/56 | 56/56 |

I ran `make lockstep SEEDS=20 CYCLES=5000` with `STORAGE=ff` and `STORAGE=latch`. Each of the four runs compared 109,379 clocks in its random-program test before the rest of the suite. All 24 main test names appear in both capture logs. The extra test exercises the enables, entry into a match and IRQ clearing.

The capture RTL suite started before I added the level monitor and the port test. A separate run of all three [new pin checks](../test/match_pins.py) passed, giving 69 distinct passes. The level monitor passed through the pins on main, both RTL and gates. With an extra monitor test inserted, the next 48 MHz receive test took one fewer 20 ns bench clock. The same shift occurred on unchanged main RTL with the level monitor inserted. The payload and CRC checks passed throughout.

The gate runs used `make GATES=yes` in `test` with the whole-chip netlists from step 6 of the same local layout runs. I compared the XML test lists. Capture passed all 66 original pin tests plus both SPI monitors and the port watchpoints. In the host-port noise test, both chips handled every transaction despite 78,840 injected spikes.

I compared pytest results by test name. Capture collected all **3,444** main cases, including the 123 decoder tests. The 32 existing expected failures in the open-drain tests were identical. Both runs skipped one replay test because collection preceded the simulator build. Once built, the entire six-test replay file passed on both. All 28 cases added at collection passed. I also checked both monitor programs separately against the official assembler after adding the level monitor.

Only the [build-record test](../sw/tests/test_build_of_record.py#L31-L35) changed from pass to fail. Its result is **expected: src/ differs from the recorded build**. It ran unchanged. Main’s `HEAD:src` matches the recorded tree `b0841dc`. The capture tree is `a82f8b3`. This comparison played no part in the hardware decision.

While the runs were in progress main advanced to `23bc478`. Only documents, a diagram and a documentation test changed. The source tree and layout inputs stayed identical. In detached copies I ran the updated documentation, front-page and count checks on that revision and with the experiment. Main passed 398/398. Capture passed 403/404, including the new diagram check, with the same build-record difference. The full-suite counts above use the original control.

- [Disabled comparison](../flow/reports/small-addition/disabled.py) against main passed for each trial. Yosys checked equal resets and, given identical old state and inputs, equal outputs, inputs to every unchanged child instance and next state of all 175 shared bits including the Manchester receiver. It also checked how the two or five new bits can leave zero. An injected readback error made each comparison fail. Compatibility assumes no old host explicitly arms either trial by writing to its previously unused address.
- `python3 verif/formal/program/isolate.py --faults` passed seven proofs including IRQ priority and detected all 30 planted faults.
- `python3 check.py pico` passed all 119 cases, including comparisons with the official assembler. The differential runner cycled through 34 official and 22 additional Pico programs, comparing 609,513 and 500,226 instructions respectively in 3,400 and 3,000 cases. There were no mismatches. Some runs ended early at a known emulator difference, starvation or deadlock.
- I also [rotated all 56 programs](../flow/reports/small-addition/pico.py) in groups of four so every program ran on each machine. Both Verilated cores received the same traffic from the main Python model with both matches configured and capture off. Pin levels, enables and host reads agreed over 147,383 clocks on each. The stimuli are synthetic and programs can stall.

## What was not checked

I stopped at the first paired routing comparison. No density sweep, detailed routing, extracted timing, additional post-route corners, sign-off or board measurements. The gate tests use the local synthesis netlists without delay annotation. The truth table and byte strobes were synthesis probes only. I did not test these two functionally. I did not place either of them or the voter. No GitHub build was requested.

## Repeating the comparisons

To repeat the disabled comparison and the SPI and Z80 experiments, run from this branch with a detached main worktree at `$MAIN` on the revision above. Set `PIO_EXAMPLES` and `PIO_THIRD_PARTY` as for the Pico tests. The simulator builds are local.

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

On main, `compare.py` checks for stale bytes with the IRQ program and zero watchpoint flags with all machines stopped. A pass reproduces those limitations.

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
