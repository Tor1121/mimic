# One small addition

Leave capture out of the January 4 chip because main already handles the SPI case in seven instructions and can watch the port with one spare machine.

| Idea | New ability and example | Existing programs at risk if enabled | `make synth` total (µm²) | Change (µm²) | Decision |
| --- | --- | --- | ---: | ---: | --- |
| Main | Four machines, two CRC units, 4 KB store | Control | 3,014,214.98 | 0 | Keep |
| Capture entry into either masked pattern | Remember Z80 port reads and writes with **no machine** watching the strobes. An SPI monitor can also remember a CS pulse while waiting for SCK. | Address decoders, pad analyser, SPI target and users of IRQ 0/1 including USB, CAN and I2C | 2,969,831.62 | −44,383.36 | Small enough. For these watchpoints it saves one machine but uses both comparators and two flags. |
| [Four-input truth table](../flow/reports/small-addition/lut.patch) in place of match B | Recognise either valid single-low Wiegand pulse in one condition, excluding both-low and idle. | Second address decoder and other readers of input 30 | 2,971,597.67 | −42,617.31 | Set aside. Takes over one comparator and still misses pulses between ticks. |
| [Byte strobes](../flow/reports/small-addition/bytes.patch) for addressed writes | Update one byte of a packed I2C EEPROM image in one push without first reading its neighbour. | Store RAM, byte lookups, word streams and page images | 3,041,016.09 | +26,801.11 | Drop at the 10,000 µm² limit. |
| Vote on five consecutive half-clock samples | Distinguish noisy 10 Mbit/s FlexRay inputs that are identical at every rising edge. | FlexRay RX, users of pad 12, the Manchester sampler and line coder | Pending | Pending | Test on main first. |

## What the extra hardware buys

The local layout flow puts the increase at **125.72 µm²**. Both SPI programs recovered 140 out of 140 frames on the experimental chip. The combined-level program already does that on main, with seven instructions, one machine and no IRQ flag. For Z80 port monitoring, capture can leave every machine free. A six-instruction observer on a spare machine produced the same flags for the tested accesses. I found no current program needing those watchpoints while all four machines are occupied. That is too little benefit to justify changing the layout before January 4.

## What synthesis measures

I took the first three abilities from the [hardware limits](program-limits.md#chip-resources-and-the-host) and measured each separately against `0b691ddd0e9c342b35c45b8a3b0cdff6c3ffa22e`. Apply either linked patch alone to that revision to repeat a rejected probe. The capture RTL and model are in `260c06e`. All three probes passed `make lint`. None adds a machine port or a signal to all four machines. Capture feeds the existing shared IRQ register. The truth table indexes the low 16 bits of `PIN_MATCH_B` with pads 0–3 before its existing result register. The byte probe takes lane bit 27 from a store write.

I repeated `make synth` for all four sources at the same path and got identical totals to the first runs. I used Yosys 0.65+71 (`e56c6a954`) and the typical 1.20 V, 25 °C sg13cmos5l library. **The negative deltas are misleading.** This target maps the simulation array into gates. The unchanged store alone moved from 2,521,271.00 µm² to 2,476,546.19 with capture and 2,477,933.72 with the truth table. Subtracting that module gives **+341.45** and **+719.98** µm² respectively, both within the [architecture study's](architecture.md#lesson-3-finding-where-the-area-is-and-taking-some-back) synthesis noise. The byte probe changes the array itself, so that subtraction would remove the change being measured.

As a cross-check I repeated all four in the same directory with only `-DMIMIC_SRAM_MACRO` added to `read_verilog` in a temporary copy of `flow/synth.ys.tpl`. That leaves the fixed SRAM out of the cell count. From 521,181.83 µm² on main, the total deltas were −1,243.73 for capture, −506.33 for the table and −973.39 for strobes. The respective **edited modules alone** changed by +261.31, −45.78 and +375.09 µm². Remapping elsewhere can dominate the small change. I kept the original `make synth` cutoff for strobes.

The actual local layout flow synthesised the whole chip with the 1,024 × 32 macro. Excluding the same fixed macro, standard-cell area rose from 503,296.23 to 503,421.95 µm², **+125.72 µm²** (0.025%). This is the most relevant size estimate for capture.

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

## A second test that a spare machine cannot solve

The [published FlexRay receiver trial](../verif/heldout/runs2/flexray/REPORT.md#L213-L217) describes a glitch at the strobe spoiling a bit. At 10 Mbit/s the five-sample vote needs observations between machine ticks. All four machines observe ordinary pins on the same edges.

Before changing any hardware for this idea, I ran [two frames through that unchanged receiver](../flow/reports/small-addition/flexray_vote.py) on main. Their payloads were `A5 00` and `A5 01`, each with its own valid CRC. Both clean frames passed. Where the two lines differed, I alternated the rising samples identically on both and kept the falling samples correct. Within a bit that corrupts at most two of five consecutive half-clock samples. Both sets of rising samples, including the CRC, were now identical. At 40 and 48 MHz and two phases, main returned the **same** data for the pair with both CRC verdicts bad. All four requested recovery checks failed.

I checked the only existing path that samples the other edge. The model exposed no Manchester frame or decoded bit for either input in any of the three modes or either polarity (24 paired checks). A preliminary pair containing `39 C2` and `39 C3` accidentally triggered the Manchester decoder in two 40 MHz configurations, so I did not use that pair as evidence of indistinguishability. The claim concerns passive observation, fixed receiver settings, no host intervention during a frame and no external circuitry. Verilog replay matched the model's pads and reads over 78,374 clocks, including the failed receptions.

## Checks so far

The [build-record test](../sw/tests/test_build_of_record.py#L31-L35) passed on main. On this branch its result was **expected: src/ differs from the recorded build**. I ran it unchanged in the suite and separately in both trees. It compares `HEAD:src` to the last complete build. Main's tree is `b0841dcb7fb8258fb819c07806b8d01dd1a71741` and capture's is `a82f8b38131aebb5564e8cc888f6eee36d3d8512`. This check does not enter the hardware decision.

- [Disabled comparison](../verif/formal/program/match_off.py) against main passed. Yosys checked equal resets and, given identical old state and inputs, equal outputs, inputs to every unchanged child instance and next state of all 157 shared core bits. It also checked how the two new bits can leave zero. An injected readback error made this proof fail. Compatibility assumes no old host writes 1–3 to the reserved address.
- `python3 verif/formal/program/isolate.py --faults` passed seven proofs including IRQ priority and detected all 30 planted faults.
- The Pico group and official assembler checks passed. The differential runner cycled through 34 official and 22 additional Pico programs, comparing 609,513 and 500,226 instructions respectively in 3,400 and 3,000 cases. No mismatching case. Some runs ended early at a known emulator difference, starvation or deadlock.
- I also [rotated all 56 programs](../flow/reports/small-addition/pico.py) in groups of four so every program ran on each machine. I gave **both** Verilated cores the same traffic from the **old** Python model, with both matches configured and capture left off. Pin levels, enables and host reads agreed over 147,383 clocks on each. The stimuli are synthetic and programs can stall.
- Full pin, lockstep, software and local physical comparisons are in progress. Detailed routing, sign-off and board testing are outside these results.

To repeat the disabled comparison and the SPI and Z80 experiments, run from this branch with a detached main worktree at `$MAIN` on the revision above. Set `PIO_EXAMPLES` and `PIO_THIRD_PARTY` as for the Pico tests. The two Verilator builds are local.

```sh
python3 verif/formal/program/match_off.py "$MAIN"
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
