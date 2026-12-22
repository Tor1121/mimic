# Three layers on one byte-wide bus

[Run the four non-driving Pico probes in one command](BOARD.md). The
guide explains the 416 observations and 16 timing rounds.
[The December 22 measurements](measured/README.md) include those probes,
62 interruption readings, 50 interactions, seven timing checks, 72
GPIO2 loopback readings and 92 new D3Y results.
[See every original prediction beside the Pico W result](measured/all.tsv).
The [emulator comparison](measured/README.md#cross-check-with-the-emulator)
distinguishes differences from the earlier predictions and differences
from the actual board.

* [Load a program with the SDK assembler](SDK.md), including the
  generated defaults, placement, float divider and host IRQ limitations.
* [Reproduce the SDK's masked pin sequence](MASKED.md), including
  every intermediate level and direction on an idle target.
* The [FIFO debug probe](#does-a-nonblocking-pull-set-txstall) tests
  the empty nonblocking PULL used by PWM and serial targets.
* [Run both original timing probes](TIMING.md) to check instruction
  issue on a restart edge and the old delay after forcing a NOP.
* Add `--interruptions` for [62 more non-driving observations](#optional-interruption-tests)
  on forced instructions, pending EXEC children and delays.
* An independent [side-set and branch probe](#side-set-and-branch-interactions)
  checks direction writes, transparency and EXEC through a host branch.
* [The D3Y follow-up](measured/FOLLOWUP.md) shows why a lower-priority
  writer can win during IRQ WAIT without any host intervention. It also
  checks MOV after inversion or bit reversal, and oversized side-set.
* The separate [physical feedback check](#optional-physical-feedback-check)
  drives one selected GPIO. Use only a bare board with that pin isolated.
* [Repeat the actual line on a Pico](#repeat-the-actual-line-on-a-pico)
  with the pinned assembler and video inputs.

A changing background appears through **two independent overlays**. A transparent
word exposes a lower-priority writer on that clock. Its previous colour stays
on the pins if nobody writes. Driving an enable low instead would lose the
background. These checks observe both the colour and all eight output enables.

## The experiment

[The loader](scanline.py) checks the SHA-256 of both inputs from the
[pinned download](../../../tools/fetch_third_party.sh#L24). For every
program, the project's assembler and the SDK assembler must agree on the
instructions, labels, origin and wrap addresses. No external code is copied
into this directory.

* SM0 sends 13 uncompressed 16-bit values. SM1 and SM2 send runs of colour.
  The machines use identical instructions at origin 0, right shift, 32-bit
  autopull and joined TX FIFOs. They drive bits 0–7. SM0 holds its last
  output. SM1 and SM2 can also release it, using bit 5 by default. The
  selector requires no extra pad. The chosen bit still appears in the byte
  when its index is below eight.
* SM3 runs the six instructions of the timing program. It clocks pin 14,
  marks three states on 8–10 and executes the supplied IRQ instructions.
  Each plane waits for IRQ 4. One synchronized start releases all four
  machines. Preloading takes 8, 7, 8 and 3 words. No SPI accesses occur
  during the line. Nothing streams from SRAM.
* The two source variants assemble to 16 and 15 words, both with zero
  delay placeholders. We run **those words unchanged**. A run lasting
  `n` slots needs `2*n - 4` as the loop counter at those delays. We also
  run the default variant with the exact image the
  [driver loads at horizontal scale 1](https://github.com/raspberrypi/pico-extras/blob/52fd7a786ce47c989afeaee67e0c6aebee56ed2d/src/rp2_common/pico_scanvideo_dpi/scanvideo.c#L1660-L1681).
  It sets three delay fields to 1. This uses regular `n - 3` counts and
  `raw_2p` for pairs. [The same driver](https://github.com/raspberrypi/pico-extras/blob/52fd7a786ce47c989afeaee67e0c6aebee56ed2d/src/rp2_common/pico_scanvideo_dpi/scanvideo.c#L1721-L1730)
  sets the background and overlay modes. This fixture chooses its own
  eight-pin window, timing intervals and data.
* At a 48 MHz clock the 13 slots take 26 clocks, or 24 million slots per
  second **during the burst**. The test reads settled digital values after
  each edge. Data and the rising marker can change together. An external
  receiver's timing margin and sustained service remain unmeasured. The timing
  FIFO deliberately runs out after the last interval. Only SM3 reports
  TXSTALL, all four PCs return to address 1 and all FIFOs are empty.

For selector 5, each column below spans two clocks. Dots mark transparent
slots. The old-path row uses the unmodified source image.

```text
slot          0  1  2  3  4  5  6  7  8  9 10 11 12
background   01 02 03 04 05 06 07 08 09 0a 0b 0c 0d
SM1 visible  a2 a2 .. .. .. a5 a5 a5 a5 a5 .. .. ..
SM2 visible  .. .. .. 70 70 70 .. .. 71 71 .. .. ..
combined     a2 a2 03 70 70 70 a5 a5 71 71 0b 0c 0d
old path     59 02 8a 70 05 a5 52 08 71 0a 56 0c 0d
```

For example SM1 becomes opaque at slot 5, counting from zero. SM2 still wins.
SM2 turns transparent at slot 6 and SM1 reappears **without a new SM1 write**.
At slot 10 both overlays turn transparent and the background is already 0x0b.

| Mode | Wrong slots in source image | Wrong slots in driver image |
| --- | ---: | ---: |
| Options off, all EXECCTRL bits requested | 9 | 7 |
| Sticky alone | 8 | 8 |
| Inline alone | 6 | 4 |
| Both with selector 5 | 0 | 0 |

[The comparisons](check_scanline.py) check a separate prediction for every
mode, including the incorrect bytes in the three controls. The full
source images also run with every selector 0 through 15. The complete
SPI uploads differ from their controls only by a leading `ea 01 00 00 00`
transaction. The default source image takes 434 bytes in 62 transactions
with that write and 429 bytes in 61 without it. The
[package bench](scan_pins.sv) sends filtered writes at six clocks per bit.
It reads the 15 exposed PIO output bits and eight enables, excluding MISO.
It checks for unknowns, an exact launch edge, idle SPI, 71 waveform clocks,
the final stalled level and normal termination. Gate runs are functional
unless separate timing evidence says otherwise.

## What the RP2040 specifies

I checked the [RP2040 datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf),
build `3184e62-clean` dated 2025-02-20. Printed pages are used below.
The [SDK register definitions](https://github.com/raspberrypi/pico-sdk/blob/079c6f39023649b154152db30f1d781e884879bc/src/rp2040/hardware_regs/include/hardware/regs/pio.h#L795-L824)
and [configuration helper](https://github.com/raspberrypi/pico-sdk/blob/079c6f39023649b154152db30f1d781e884879bc/src/rp2_common/hardware_pio/include/hardware/pio.h#L714-L729)
give the same fields.

| Text | Consequence |
| --- | --- |
| §§3.4.5, 3.4.8, 3.4.10, pp. 325–331 | OUT presents a zero-extended field, MOV to pins uses OUT mapping, SET has its own mapping. |
| §§3.5.1, 3.5.6, pp. 331–332, 341–342 | Side-set operates even on a stall and wins overlaps in its own machine. Highest-numbered writing machine wins per bit, independently for levels and directions. With no writer the latch retains its value. Pin mapping follows the machine's register stage. Unavailable inputs read zero. |
| Tables 368, 382, 386, pp. 372, 376, 378 | SM_RESTART releases the held write. EXECCTRL bit 17 keeps the most recent OUT or SET asserted. Bit 18 gates an OUT on the data bit selected by EXECCTRL[23:19]. A zero releases the previous write. PINCTRL sets the output windows. |
| §3.5.7, pp. 342–344 | “Immediately” describes replacing the fetched instruction and ignoring the divider and the forced word’s delay. The text gives no timing relative to IRQ_FORCE. In [all 16 Pico W rounds](measured/2026-12-22/raw.txt), SM0_INSTR released the counter **one clock later than IRQ_FORCE**. Main, candidate-A, C2 and E1 reproduce that offset. Bit 2 controls the delay exception separately. D2 bit 5 predicted zero offset. |

The register text is brief. [An upstream report](https://github.com/raspberrypi/pico-sdk/issues/988)
describes an injected SET that kept writing through a PINCTRL change.
[The SDK helpers](https://github.com/raspberrypi/pico-sdk/blob/079c6f39023649b154152db30f1d781e884879bc/src/rp2_common/hardware_pio/pio.c#L265-L321)
clear sticky during such writes. That supports retaining logical data and
using the current mapping. The remaining questions follow below.

## What to measure on a Pico

The [captured transcript](measured/2026-12-22/raw.txt) includes all 106
rows. [The board code](on_pico.py) has no
expected answers. [The host checker](check_pico.py) labels the design's
predictions and reports every differing value. A result on a reserved
encoding characterizes that device only.

Use a freshly booted MicroPython RP2040 board with PIO0 entirely unused.
This **overwrites PIO0 instruction slots 0–8 and state**, including FIFO,
IRQ and debug flags. Power cycle before other work. No jumpers or GPIO
configuration changes are needed. Preflight checks the board, block size,
machines, queue levels, IRQ state, pending outputs and GPIO muxes before
the first write. It cannot detect a disabled program stored for later use.
All observed outputs are internal DBG_PADOUT and DBG_PADOE latches.
Substitute the board's serial port below.

```sh
cd experiments/design3/pico
mpremote connect /dev/ttyACM0 run on_pico.py > readings.txt
python3 check_pico.py read readings.txt
```

The checker requires a complete numbered capture in order and returns a
nonzero status on any discrepancy. Keep the raw capture, board revision
and firmware version. No model, assembly tools or JS runtime are required
for this comparison. Samples pack the low output byte in bits 7–0 and
directions in 15–8 except where specified.

<a id="unresolved-questions-and-controls"></a>

### Original predictions and measured controls

These are the original hexadecimal predictions with the December 22
result in the last column. The controls passed. Eight rows differed.
In particular, INLINE_OUT_EN also gates MOV PINS. The running machine
exposed the lower writer's 3. The stopped machine retained the previous 1.

| Probe rows | Question | Predicted observation | Pico W |
| --- | --- | --- | --- |
| `readback`, `plain`, `suppress`, `outside-mask`, `bit31`, `above-shift` | Is the selector inside the zero-extended shifted data, before OUT_COUNT? | `fff000 0609 0609 060a 0609 0609`. Bit 2 can gate two pads. Bit 31 works on a 32-bit shift and is zero for a four-bit shift. | Matched. |
| `left-data`, `left-suppressed` | Does the same rule use the leading nibble on a left shift? | `02 02`, even when bit 3 of the original word disagrees with the shifted field. | Matched. |
| `background`, `sel00`–`sel31` | Does every selector reveal a lower writer upon release? | Background `30`. Each row packs hit above release. Expect `00100030`, `00200030`, then thirty copies of `00000030`. | Matched. |
| `stopped`, `idle-latch`, `release`, `restart-latch`, `restart` | Does the last value persist without a writer after a transparent OUT or restart? | `02 02 01 02 03`. The competing write takes effect only after release. | Matched. |
| `disabled`, `reenabled`, `restart-active` | Does halting preserve a running machine's claim? | `20 20 30`. Only restart releases it. | Matched. |
| `set`, `hold-set`, `mov`, `hold-mov` | Can SET and MOV bypass inline and still hold? | `01 01 02 02`. Bit 2 is clear in both payloads. | `01 01 01 01`. |
| `hold-dirs`, `release-dirs`, `hold-setdirs`, `switch-plane` | Does inline qualify OUT PINDIRS? Is there a single held write across both destinations? | `0201 0301 0201 0103`. A level write replaces the old direction claim. | Matched. |
| `live-set`, `live-mov`, `live-setdirs`, `live-outdirs`, `live-skipdirs`, `live-change` | Do those cases hold up against a live writer, even between ticks at divider 7? | Low halves `0001 0002 0200 0200 0300 0103`. PC 3 occupies bits 20–16. Bit 31 must stay clear over eight software samples. This can detect intermittent assertion but cannot prove every clock. | Low halves `0001 0003 0200 0200 0300 0103`. PC 3 throughout. |
| `replace-mask`, `remap`, `set-remap`, `zero-width` | Does a new claim replace the previous mask and follow PINCTRL, including a write at width zero? | `0b a6 d0 08`. The wider mapping exposes additional stored data bits. | Matched. |
| `toggle`, `enable-after-write`, `reselect` | Can a setting change revive or cancel an old claim? | `03 03 02`. Sticky off clears ownership. Enabling it alone cannot restore it. Selection happens at write time. | Matched. |
| `side-suppressed`, `side-priority`, `stall-side`, `after-side`, `after-side-pc` | Does side-set survive suppression, win overlap and end when a stall clears? | `03 02 03 02 03`. The underlying held write reappears after WAIT. | Matched. |
| `out-stall`, `out-release` | Does an autopull stall preserve the previous claim before the next transparent word? | `10002 10003`, including PC 1 in the upper half. | Matched. |
| `forced00`, `forced31`, `done00`, `done31` | Does the injected IRQ's delay affect the race? | Both leave 1, with PCs `0704`. Preserving the old delay leaves 2 in the second race. The separate timing probe below tests relative launch latency. | Matched. |
| `irq-index`, `irq-race0`, `irq-race1` | Is index bit 3 ignored, and does set win over simultaneous clear in either order? | `09 08 08`. | Matched. |
| `left-*`, `right-*`, `early-*` count, ISR, X and Y | Does shifting beyond 32 pad with zeros, while passing threshold 16 keeps the rest of that word? | `30 9a 123456 7800`, `30 f0 345678 12`, `30 9a 123 45`. | Matched. |
| `op3`, `double-join`, `out33`, `set7`, `side7` | Can we repeat the [earlier MOV measurement](../../../verif/silicon/pio_reserved-2026-12-13.txt)? How do unsupported counts behave? | `57ffffff 01010101 ff e0 e0`. Counts above the valid range clamp here. Both joins disabled by simultaneous selection is a documented control. | `57ffffff 01010101 ff e0 83`. |
| `indexed`, `indexed-data`, `movdirs`, `wait-jmp0`, `wait-jmp1` | How does RP2040 decode later instruction encodings? | `01 00 0300 00 01`. This chip ignores the indexed words, implements MOV PINDIRS and waits on the selected jump pin. GPIO31 has no pad. | `10 33 00 00 00`. |

### Two independent follow-ups on stopped and running machines

Each script below is self-contained. Apply the same idle-board precautions
and start from a fresh boot for each. Both use only PIO0, touching no GPIO
configuration. They can be run without the 106-row script. The host checkers
need only Python and the files in this directory to read captures.

```sh
mpremote connect /dev/ttyACM0 run on_pico_status.py > status.txt
python3 check_status.py status.txt

mpremote connect /dev/ttyACM0 run on_pico_latency.py > latency.txt
python3 check_latency.py latency.txt
```

[Status and FIFO script](on_pico_status.py) · [checker](check_status.py).
This replaces slots 0–4 and SM0's settings and queues. The 21 rows test
three questions. All 21 triples matched. On this device IN 5 shifted STATUS
and counted the bits. Partial and newly full OSRs behaved as predicted.
Both join bits together exposed both empty and full flags on each FIFO.

* **Does reserved IN source 5 read STATUS?** §3.4.4 p. 325 reserves 101.
  The SDK's [C instruction definitions](https://github.com/raspberrypi/pico-sdk/blob/079c6f39023649b154152db30f1d781e884879bc/src/rp2_common/hardware_pio/include/hardware/pio_instructions.h#L78)
  flag STATUS as invalid for IN. Its [assembler grammar](https://github.com/raspberrypi/pico-sdk/blob/079c6f39023649b154152db30f1d781e884879bc/tools/pioasm/parser.yy#L323-L330)
  accepts it. Both assemblers emit `40a8` for `in status, 8` with explicit
  RP2040 or version 0 selection.
  For TX and RX separately compare FIFO levels 0 and 1 with thresholds
  0, 1 and 2. Each row reports `IN` word `40a8` with ISR seeded to 21 and
  shifted left eight bits, a MOV STATUS sampled at the same FIFO level, and
  the corresponding IN NULL. MOV should change from all zeros to all ones
  when level falls below threshold. IN NULL should give `1500`. If IN 5
  tracks MOV it gives `1500` or `15ff`. Constant `1500` indicates a zero
  source. Unchanged `15` indicates no shift. With TX empty and threshold 1
  the count row tests autopush after eight bits, then an unconditional PUSH.
  Expect `15ff 10 20` for STATUS, `1500 10 20` for a counted zero source
  or `15 00 10` for a no-op. The pinned emulator agrees on these nine
  stopped-machine rows. Its agreement cannot define a reserved encoding.
* **When is the OSR full?** §§3.4.7 and 3.5.4.2, pp. 328 and 339, specify
  the autopull barrier for a full OSR. The [earlier board cases](../../../verif/silicon/pio_corner_cases.py#L46-L72)
  support discarding a partial word. Test both shift directions with three
  words preloaded. After OUT X, 8 at threshold 32, ordinary PULL should
  replace the remainder with `55667788`. PULL IFEMPTY and NOP should retain
  `22334400` on a left shift and `00112233` on a right shift. At threshold
  8 the second word is freshly full, so ordinary PULL should retain
  `55667788`. A read of `99aabbcc` indicates an extra pull. OUT ISR, 32 captures the
  result without depending on a MOV from an automatically filled OSR.
  FLEVEL should be `10` after replacement or the full-word barrier and `11`
  for the two retained partials. PC should be 4.
* **Are both FIFOs unavailable when both joins are set?** §3.5.3 p. 335
  specifies this and says changing the join mode discards data.
  With SM0 stopped, read FSTAT masked to
  its four flags, FLEVEL and SHIFTCTRL at each join setting. Normal, TX,
  RX and both should yield `01000100 01000101 01010100 01010101`, zero
  levels and an unchanged control word. No FIFO access occurs while both
  joins are set.

[Latency script](on_pico_latency.py) · [checker](check_latency.py).
Use RP2040 firmware with the Thumb inline assembler. This replaces slots
0 and 1 and both SM0 and SM1 settings. SM1 waits on IRQ 4, then decrements
X every clock. Two short Thumb sequences write the trigger, wait eight or
nine NOPs, then stop the counter. Interrupts are masked around the sequence
and restored immediately. Across 16 rounds the order rotates between five
trials. Zero trigger must give zero. The extra NOP must add exactly one count
for both IRQ_FORCE and a forced IRQ on stopped SM0. All counts must repeat
exactly. The checker rejects unstable or uncalibrated results. Equal counts
mean equal release offsets. A forced count one smaller means one extra
clock. The direct-issue trial gives equal counts with bit 5 set. The original
issue path has one extra clock. This compares two register effects under
equal CPU store timing. The Pico W gave decimal counts **0 10 11 9 10**
in every round, supporting the original one-clock lag. The probe cannot
establish absolute APB or pad latency.

### IRQ ties, count limits and unofficial encodings

[This generator and checker](check_edges.py) produces a separate probe
locally. It shares the main script's preflight and cleanup, uses all
four machines and slots 0–17, and leaves GPIOs disconnected from PIO0.
Create the file with ordinary host Python. Its 289 observations have a
different log tag from the original 106.

```sh
work="$(mktemp -d)"
python3 check_edges.py --emit > "$work/edges.py"
mpremote connect /dev/ttyACM0 run "$work/edges.py" > "$work/edges.txt"
python3 check_edges.py --read "$work/edges.txt"
```

* **Do output masks wrap and clamp?** With OUT_BASE 6, write ones to
  levels via MOV and directions via OUT. Sweep all 64 OUT_COUNT encodings.
  On each low byte bit 6 is first, followed by 7. Counts 27 through 32
  add bits 0 through 5, ending in `ffff`. All 31 unsupported values
  33–63 also gave `ffff` on this Pico W. The count is the configuration
  field. The OUT PINDIRS instruction always shifts 32. Only the two low
  latch bytes are sampled. An all-ones result cannot establish the
  precise implementation of a wide mask.
  Then prefill ones and clear via SET, mandatory side-set
  and enabled optional side-set, each in its own trial. These bytes pack
  into `small-0` through `small-7`. The prediction for widths 5–7 was
  `e0e0f0` throughout. The Pico gave `e0e0f0 e0c1e1 e083c3`.
  Table 386 p. 378 specifies widths 0–32 and 0–5. Out-of-range readings
  only characterize that device. A separate race tests whether any
  delay bits remain at each side-set width. With all five bits high
  and mandatory or optional side-set, widths 0–4 should leave pin 0
  low. Width 5 and both out-of-range widths should leave it high here,
  as the simultaneous SET from SM1 wins. The parked PCs should be 5 and 2.
* **Which IRQ indices alias?** On SM1, the low byte is IRQ SET applied
  to zero flags. The next byte is WAIT 1 IRQ applied to all flags set.
  Each row should hold one bit and its complement. Bit 16 records a
  stalled WAIT. Sweep all five-bit indices. Bit 3 has no effect here.
  Relative accesses rotate within each four-flag group, including the
  `3 → 0` and `7 → 4` boundaries (§§3.4.3 and 3.4.9).
* **What happens at GPIO 30 and 31?** The two-bit IN result should be
  zero. WAIT GPIO should complete at polarity zero and stall at one.
  The input mapping rule is in §3.5.6.2 p. 342. In the model PIO_COMPAT
  bit 3 also suppresses virtual inputs.
* **Does a nonzero PUSH or PULL index do anything?** Test every index
  with one known TX word and a cleared OSR. An ordinary PUSH captures
  the OSR after the indexed PULL. Empty the TX queue, then test the
  indexed PUSH. The packed bytes hold FLEVEL at each PUSH and the
  captured data. The local behaviour gives `110000` for indices 1–31
  and `101031` for the ordinary index 0 control. The Pico gave
  `101031` for **all 32**. In ordinary FIFO mode E1 treats these low
  bits as ignored. With TX_PEEK enabled the extension keeps its own rules.
  These 31 rows and `small-6` and `small-7` were the only disagreements
  with the 289 initial predictions.
* **Does IRQ SET beat IRQ CLEAR? Does it beat a consuming WAIT?** Each of the
  12 ordered pairs of different machines starts on one CTRL write with
  dividers reset and visits flags 0–7 in consecutive ticks. For every
  row the two parked PCs occupy the high bytes `11 08`. Independent
  controls SET, CLEAR and WAIT must finish with `ff 00 00`. Ties
  between SET and CLEAR leave `ff` here for both initial levels. Starting
  high, concurrent SET and WAIT 1 IRQ also leave `ff`. Starting low,
  WAIT stalls once and consumes each previous SET one tick later, leaving
  `00`. The Pico confirmed the 24 SET/CLEAR rows, 12 high and 12 low
  SET/WAIT rows and 36 controls. Each row is one final mask and two
  parked PCs after visiting all eight flags.
* **Can a host write win the same tie?** SM0 sets or clears a selected
  flag every clock. SM1 waits for the opposite level. A single-clock
  change sends SM1 to PC 3 after setting a marker four flags away.
  Each row packs the observer's starting PC, ending PC and all flags.
  The observer must start at PC 1 and stay there without a host write.
  With SM0 off, one host write must leave PC 3 and only the marker.
  With both competing, a write-one-to-clear against SET should leave
  PC 1 and the initial high flag. A host force against CLEAR should
  reach PC 3 and leave only the marker. SM0 acts on every clock to
  remove any dependence on host write timing. The Pico matched all
  16 such races and 32 idle and host-only controls across eight flags.
  See the [full breakdown](measured/README.md#d3e-counts-and-irq-ties).

The pinned emulator differed from the original predictions on 41 of 141
stopped observations. Its
`pinValuesChanged` and `pinDirectionsChanged` explicitly omit wrapping
after 31, affecting counts 27–63. This includes six **valid** counts
required by §3.5.6 p. 341. It also allows SET and side-set widths 6 and 7
and stalls on WAIT 0 GPIO 30 and 31. It agrees with the original predictions on all index rows. On the board
the FIFO index sweep instead gave the ordinary-transfer value throughout.

### Optional physical feedback check

**Only this separate probe drives an actual pin.** Generate it only for a
bare RP2040 board with the selected header GPIO free, electrically
unconnected and unused by firmware or on-board peripherals. The example
uses GPIO 2. Choose one free GPIO from 2 through 7. Software cannot check
for external connections. Skip this experiment if no pin is suitable.

[The generator](check_feedback.py) checks the board type and pin settings,
requires idle PIO0, changes the pin mux, and restores it and the original
synchronizer setting on exit. It overwrites slots 0–9 and SM0 and SM1
state. Use a fresh boot and power cycle before other work.

```sh
work="$(mktemp -d)"
python3 check_feedback.py --emit 2 > "$work/feedback.py"
mpremote connect /dev/ttyACM0 run "$work/feedback.py" > "$work/feedback.txt"
python3 check_feedback.py --read "$work/feedback.txt"
```

What is the shortest delay from a SET to a subsequent IN seeing the new
level? Section 3.5.6.1 p. 342 gives two clocks with synchronizers bypassed
and four with synchronizers active, assuming zero propagation. With the
optional input stage off, zero-delay internal loopback gives **one and
three clocks**. Enabling bit 4 in the input-stage trial gives two and four.
The 72 checks use three repetitions, dividers 1, 2 and 4, both synchronizer
settings, both edges and two steady controls. Each records PC 9 and one RX
word, followed by a baseline bit and six samples after SET. For a rising
edge at divider 1 the six samples should give `1f` and `07` under the
reference delays, or `3f` and `0f` under the design delays. At dividers
2 and 4 both cases agree. The falling edge complements all seven bits.
The reader reports differences from both predictions and returns nonzero
if the board data depart from the reference delays. The physical GPIO2
capture matched two and four clocks on all 72 rows. The one- and
three-clock path differed on 12 rows. Pad loading and
propagation can add delay. Bypassing synchronizers requires controlled
synchronous signals. This experiment uses only the pin's own output.

### Optional interruption tests

The [forced-instruction follow-up](check_force.py) uses an idle PIO0 and
slots 0–5 on a fresh boot. It leaves the GPIOs disconnected. Add
`--interruptions` to the [single-command launch](BOARD.md) to record 62
more observations and compare both predictions. To run only this probe,
use the following commands from this directory.

```sh
work="$(mktemp -d)"
python3 check_force.py --emit > "$work/force.py"
mpremote connect /dev/ttyACM0 run "$work/force.py" > "$work/force.txt"
python3 check_force.py --read "$work/force.txt"
python3 check_force.py --immediate --read "$work/force.txt"
```

The default reader predicts next-clock issue with the forced-delay
exception enabled. The second reader predicts direct issue with bit 5
set. Both readers return 1 for differences. The predictions differ on
21 rows. The [Pico W readings](measured/2026-12-22/raw.txt) differed
from the first prediction on 31 rows and the second on 18. In most
rows bit 31 is EXEC_STALLED.
From high to low the bytes hold PC, IRQ, FIFO levels and output bits.

* Section 3.5.7 pp. 343–344 says a stalled direct word stays pending.
  A NOP or restart cancels it. `nop` and `restart` should both leave
  IRQ 4 high after the host sets it. `finish` should consume it. A
  blocked PULL should consume the arriving `11`. Replacing it with
  SET before data arrives should instead leave one TX word and pin
  value 7.
* Does a stalled forced WAIT retry while disabled, even at divider
  62,500? The host sets flags 4 and 5 together. SM1 consumes 5, then
  tries 4 one tick later. Without a competing WAIT it reaches PC 4
  and writes 3. If SM0 takes flag 4 promptly, SM1 parks at PC 2 and
  leaves zero. The `winner` rows pack EXEC_STALLED, SM1 PC, IRQ and
  output into `00040003` or `00020000`. Repeat slow trials to check
  for coincidences with a divider tick.
* Table 385 p. 378 describes a read of SMx_INSTR as the word addressed
  by PC. For `nop-read`, `restart-read` and `finish-read` that word is
  `e00d`. For `mov*-read` and `out*-read` it is `e009`. The next-clock
  interface exposes the pending WAIT, `20c4`, in both cases. Direct
  issue returns the instruction memory contents.
* After a forced IRQ WAIT 4, a forced IRQ 5 should set the new flag
  and end the stall. Does a successful direct word preserve a **normal**
  IRQ WAIT's phase? Pause the program, optionally inject a NOP or IRQ 5,
  clear 4 and re-enable it. The unchanged control reaches PC 2 and writes
  9. A restarted WAIT reasserts flag 4 and stays at PC 0.
* When ordinary MOV EXEC or OUT EXEC has a stalled WAIT child,
  does a successful direct NOP preserve it? The `0` rows are controls,
  `1` rows inject NOP. A surviving child remains at PC 1, then consumes
  flag 4 before writing 9 at PC 1 and parking at PC 2. A lost child
  reaches PC 2 early and leaves flag 4 high. The separate `stopped`,
  `child` and `enabled` rows try a forced EXEC of SET 9 with the machine
  disabled. Does the child run before enable, on enable, or disappear
  after NOP? The p. 344 caution says a **stalling** direct word overwrites
  a pending child in the shared latch. The probe avoids that combination.
* Does a direct instruction cancel a program's remaining delay? Stop
  SM0 during a 31-tick delay at divider 62,500. Expect PC 1 and pin 1
  in each `ready` row. Resume at divider 1 against SM1's eight-tick
  delay. If SM0 keeps enough delay, it writes 2 last. If it loses the
  delay, SM1 writes 3 last. The final rows pack PCs 5 and 2 above the
  pin value. An unchanged control other than `050202` makes the race
  inconclusive. It detects which side of eight ticks remained.

The Pico reported `e00d` and `e009` at the indicated readbacks.
The normal IRQ WAIT had already advanced to PC 1. After the host
cleared the flag, both injected cases reached PC 2 with data 9.
An EXEC child waiting at PC 1 asserted EXEC_STALLED. The injected NOP
displaced that pending child. A forced EXEC of SET 9 had already written
9 while disabled. All three delay races ended at `050202`, consistent
with the old delay surviving the interruption. A [separate IRQ WAIT
probe](measured/FOLLOWUP.md) shows that another machine can change
the pin while the wait is active. This difference from C2 does not
require a host action.

Against the original predictions, the pinned emulator differs on
**12 of 18** stopped-machine observations
with next-clock issue and **7 of 18** with direct issue. Its SMx_INSTR
readback matches the PC-addressed word. Its forced completions can
advance PC, restart leaves a stall reported and both disabled EXEC
children write immediately. The emulator does not settle these questions.
Compare the two reports with `python3 check_force.py --emulator` and
`python3 check_force.py --emulator --immediate`.

### Side-set and branch interactions

[This separate generator](check_interactions.py) uses an idle PIO0, SM0
and SM1 and slots 0–4. It makes no GPIO mux changes. The script is
generated locally. Use a fresh boot and the same precautions as the
main probe. Its 50 observations have their own tag `D3P`, so earlier
captures are unchanged.

```sh
work="$(mktemp -d)"
python3 check_interactions.py --emit > "$work/interactions.py"
mpremote connect /dev/ttyACM0 run "$work/interactions.py" > "$work/observed.txt"
python3 check_interactions.py --read "$work/observed.txt"
python3 check_interactions.py --immediate --read "$work/observed.txt"
```

**Can side-set still control direction when inline gating suppresses
the data?** Sections 3.5.1 and 3.5.6, pp. 331–332 and 341–342, specify
separate arbitration of direction and level and give side-set priority
on overlap. The [SDK configuration](https://github.com/raspberrypi/pico-sdk/blob/079c6f39023649b154152db30f1d781e884879bc/src/rp2_common/hardware_pio/include/hardware/pio.h#L529-L545)
and Table 382 p. 376 use bits 30 and 29 for optional side-set and
directions. Two side bits plus one optional flag take three instruction
bits. The script compares `dirs-` and `levels-` rows by swapping the
destinations. The low bytes always pack direction above level.

| Rows | Side-set to directions | Side-set to levels | What distinguishes the cases |
| --- | --- | --- | --- |
| `priority` | `0001` | `0100` | Without sticky, side 0 overrides a valid OUT of 2. |
| `split`, `separate` | `0302 0102` | `0203 0201` | Side 3 and OUT 2 update different registers. A lower machine can replace the side value alone. |
| `transparent`, `retained` | `0301 0201` | `0103 0102` | A suppressed OUT still has side effects. A fresh OUT of 2 must hold against the lower writer. |
| `nonpin` | `00010201` | `00010102` | OUT X with enable bit clear should put 1 in X without dropping the previous pin claim. X occupies bits 23–16. |
| `blocked`, `released` | `80000101 0201` | `80000101 0102` | A stalled WAIT asserts side 1 on the held pins. After IRQ 4 clears, the held data should reappear. |
| `suppressed`, `lower` | `0001 0301` | `0100 0103` | With both writers targeting the same register, a transparent OUT allows side 0 and then the lower writer's 3. |

Page 332 specifies immediate side-set on a stall. The Pico matched every
one of these 20 predictions, including a lower writer arriving **later**
during the stalled WAIT. The unmodified emulator differs on 10 of these 20
stopped-machine observations. It allows the lower writer's 3 through
during the stall in both directions, and has no retained pin claim.
Use `python3 check_interactions.py --emulator` to see individual values.

**What happens when a host instruction writes PC during an EXEC
child?** Section 3.5.7 pp. 343–344 gives the normal resumption rule
and warns that a stalling direct command overwrites the child. All
commands here complete immediately. Compare a branch changing PC, a
branch falling through and a MOV that writes the same PC back. The
[SDK restart rule](https://github.com/raspberrypi/pico-sdk/blob/079c6f39023649b154152db30f1d781e884879bc/src/rp2_common/hardware_pio/include/hardware/pio.h#L1150-L1168)
and Table 368 p. 372 clear the pending child while preserving PC.
For both MOV EXEC and OUT EXEC the child waits for IRQ 4 at PC 1.
The prediction for every `before` row was `01000000`. The Pico gave
`81000000` on all ten, with EXEC_STALLED high. The high byte includes PC,
the next byte holds IRQ and the low byte holds the output. A preserved
child leaves `01000000` before IRQ, consumes IRQ 4 and finishes at
`02000001`. If dropped, the program runs early and IRQ 4 stays high.

| Host command | Predicted after resume | Predicted after IRQ 4 | Pico after resume | Pico after IRQ 4 |
| --- | --- | --- | --- | --- |
| None | `01000000` | `02000001` | `81000000` | `02000001` |
| JMP 3 | `04000002` | `04100002` | `04000002` | `04100002` |
| JMP !X, 3 with X = 1, direct issue | `01000000` | `02000001` | `02000001` | `02100001` |
| JMP !X, 3 with X = 1, next-clock issue | `02000001` | `02100001` | `02000001` | `02100001` |
| MOV PC, X with X = 1, or restart | `02000001` | `02100001` | `02000001` | `02100001` |

The two JMP !X rows show two predictions for the **same** observations.
Both EXEC parents gave those values. All four readings that distinguish
the two predictions agreed with C2. Its 12 differences are confined to
EXEC_STALLED, on the ten initial snapshots and both unmodified resumes.

The readers differ on four rows. Each exits 1 if any observed value
differs from its own prediction. Record discrepancies even if both
predictions fail. A 1 in `nonpin` bits 23–16 with a lower writer's
3 in the selected register would indicate that OUT X updated X while
releasing the previous pin write. A value of 31 in X would indicate
that the OUT itself did not reach X.

### Does a nonblocking PULL set TXSTALL?

[The separate generator and reader](check_fifo_flags.py) use an idle
PIO0 on a fresh RP2040, SM0 and SM1 and instruction slots 0–4. No GPIO
is assigned to PIO0. The 26 observations have a separate `D3Q` tag.
Run from this directory.

```sh
work="$(mktemp -d)"
python3 check_fifo_flags.py --emit > "$work/flags.py"
mpremote connect /dev/ttyACM0 run "$work/flags.py" > "$work/flags.txt"
python3 check_fifo_flags.py --read "$work/flags.txt"
```

Section 3.4.7 p. 327 says an empty PULL NOBLOCK copies X to the OSR.
Table 370 p. 373 describes TXSTALL for a blocking PULL or empty autopull
OUT. It explicitly includes a nonblocking full PUSH for RXSTALL. On this
chip an empty nonblocking PULL also sets TXSTALL. The old behaviour is
covered by `sw/tests/test_defined_behaviour.py`. A program polling that
flag might see a normal PWM fallback as a stall.

The [December 22 Pico W measurement](measured/2026-12-22/pio_txstall-2026-12-22.txt)
resolves the basic running case. After a clear, a loop at 2 MHz for
1 ms left the flag clear with no pull and with data ready. An empty
nonblocking pull set it, matching the existing RTL. A blocking empty
pull also set it. This was a separate probe on SM0. The raw capture
does not cover the entire set of 26 observations here, particularly
forced instructions and clear races. Keep the original flag logic.

Bit 31 is EXEC_STALLED, 24 TXSTALL, 16 RXSTALL, bits 15–8 the two FIFO
levels and the low byte the copied value. The reader compares both
predictions and returns 1 if neither matches. All numbers here are hex.

* A blocked PULL gives `81000000`. Clearing TXSTALL during the wait
  should let it reappear. Supplying data gives `01000053` and the next
  clear gives zero. MOV OSR, X is the no-stall control `00000015`.
* `empty`, `ifempty`, `threshold`, `auto` and `live` discriminate. The
  design predicts `01000015`. A nonblocking PULL that leaves TXSTALL
  clear would give `00000015`. Check `live-pc` is 4 and every completed
  operation's clear row is zero. Only `live` runs in instruction memory.
* `full` and `barrier` must preserve Y's `1b`. `available` reads `53`.
  A full-FIFO nonblocking PUSH gives `00014000`. The next PUSH after
  making room should show the ISR was cleared, leaving `00010000` on
  drain and zero after clearing RXSTALL.

With `python3 check_fifo_flags.py --emulator`, the pinned emulator
differs on eight of 23 stopped rows. It reads X on `full` and `barrier`
and keeps TXSTALL asserted on six clears. It agrees on the initial flag
for an empty nonblocking PULL. Those are emulator observations only.

## Repeat on the host

Use the development environment's `PIOASM` and `PIO_THIRD_PARTY` variables.
These refer to the official assembler and the pinned flat input directory.
Run from this checkout. The [staging script](../stage.py) creates a separate
tree for the chip. If it already exists, set `chip` to that directory and skip
the staging step. The JS probe resolves dependencies from this checkout.

```sh
demo="$PWD/experiments/design3/pico"
chip="$(mktemp -d)/chip"
python3 -B "$demo/../stage.py" "$chip"
npm ci --prefix verif/oracle
make -C "$chip/verif/replay"
export PYTHONPATH="$demo:$chip/sw:$chip/verif/replay"
python3 -m pytest -q "$demo/check_bundle.py"
python3 -m pytest -q -s -p recorder "$demo/check_scanline.py" "$demo/check_rehearsal.py"
python3 -m pytest -q -s -p recorder "$demo/check_status.py" "$demo/check_latency.py"
python3 -m pytest -q -s -p recorder "$demo/check_board_scan.py"
python3 -m pytest -q -s -p recorder "$demo/check_edges.py" "$demo/check_feedback.py"
python3 -m pytest -q -s -p recorder "$demo/check_force.py"
python3 -m pytest -q -s -p recorder "$demo/check_interactions.py"
python3 -m pytest -q -s -p recorder "$demo/check_fifo_flags.py"
python3 "$demo/check_status.py" --emulator
python3 "$demo/check_edges.py" --model
python3 "$demo/check_edges.py" --emulator
python3 "$demo/check_feedback.py" --model
python3 "$demo/check_pico.py" model
python3 "$demo/check_pico.py" control
python3 "$demo/check_pico.py" emulator
python3 "$demo/scan_pins.py" "$chip"
```

### Revision with an optional input register

[The extra checks](check_input_stage.py) run only on a revision with
`PIO_COMPAT.INPUT_STAGE` at bit 4. Use that revision for `chip` and build
its replay executable as above.

```sh
python3 -m pytest -q -s -p recorder "$demo/check_input_stage.py"
```

The tests select bit 4 in isolation and repeat the 72 feedback trials
with the bit off and on. With it on, a synchronized pin takes the extra
clock after two synchronizer stages. Bypassing the synchronizer leaves
one register in the input path. The stage continues taking samples while
the option is disabled. A change of mode selects current or previous
samples, which can skip or repeat an edge. Configure it before starting
a program.

One machine each uses WAIT GPIO, WAIT PIN, JMP PIN or MOV on the same
one-clock pulse. A divider restart races the delayed edge in a separate
test. In a third program all four machines copy one input nibble each on
every clock. While they run the host changes the bypass and inversion masks,
the compatibility settings and the IRQ flags. The checker reconstructs
the expected pin levels from the original stimulus and register write
times. It also checks the pair activity bit, both registered comparisons
and the virtual-input mask. These are digital checks. A match on the
feedback interval cannot verify absolute physical input and output timing.

### Revision with direct issue

The Pico disagreed with direct issue in all 16 relative timing rounds.
This section reproduces the earlier digital experiment.
[The direct issue checks](check_immediate.py) need a chip revision with
`PIO_COMPAT.IMMEDIATE` at bit 5. Keep bit 2 clear to check that direct
issue ignores the delay field on its own. Run the timing, interruption
and STATUS trials with bit 5 alone. Also run the documented example
from §3.5.7 pp. 342–344. A forced jump leaves a running hang loop,
`OUT EXEC, 32` executes instructions sent through the TX FIFO and
the interleaved data word 12345678 must arrive as the sole RX word.
Repeat the output, edge, feedback and relocated line probes with bits
0, 1, 3, 4 and 5 together.

```sh
python3 "$demo/check_force.py" --model --immediate
python3 -m pytest -q -s -p recorder "$demo/check_immediate.py"
```

### Package and launcher options

For the standard driver image add `--sdk`. For the old path use
`--mode control`. With `PDK_ROOT` set, `--latch` selects the process latch cells
and 1,024 × 16 SRAM model. `--gates FILE` selects a functional netlist,
optionally gzip compressed, with the same library and memory model.

The [launcher tests](check_bundle.py) use synthetic transcripts and
never open a serial port. They run separately from RTL replay.

[The unpatched emulator](emulator.js) receives the same stopped-machine
writes and reads from the board script. Version 1.4.4 differs from the
original predictions on **23 of 41 observations**. It reads all three fields back and ignores their
output effects. Sixteen differences involve those effects, one is MOV
operation 3 and six are corner rows. Its PIO implementation retains fixed
four-entry FIFOs, has no sticky handling in the pin writer and marks restart
handling of sticky as unfinished. No emulator result here establishes live
timing, arbitration between simultaneous writers or the joined-FIFO video
sequence. [The rehearsal tests](check_rehearsal.py) check each expected
difference, signed 32-bit reads, refusal before writes, cleanup after an
interrupt, damaged log rejection and the old delay behaviour.

## Repeat the actual line on a Pico

[The generator](check_board_scan.py) emits one disposable MicroPython file
**locally** from the pinned assembly inputs and the chip's upload routine.
It embeds instruction words, register settings and queue data. Only the
generator is checked in. The Pico needs no files installed in flash. Use
the same idle-board precautions as above. This run takes **all four PIO0
machines** and slots 0–21, or 0–20 for the shorter variant.

The colour words keep origin zero. The timing program follows them in
shared instruction RAM. Only its jump target, wrap bounds and initial PC
move. The Pico lacks the global option bit, so the control clears the three
EXECCTRL fields directly. No GPIO is muxed to the PIO. During each line
the CPU reads the internal latches without feeding the machines. Each run
exercises all three controls and the combined behaviour. Starting from the
host environment above, use a freshly booted board.

```sh
work="$(mktemp -d)"
python3 "$demo/check_board_scan.py" > "$work/scan.py"
mpremote connect /dev/ttyACM0 run "$work/scan.py" > "$work/scan.txt"
python3 "$demo/check_board_scan.py" "$work/scan.txt"
```

Add `--variant 1` to both Python commands to select the shorter source
variant or `--sdk` to check the default driver image. Generate a fresh file
for each. The checker binds the log to an input digest and rejects missing,
extra or reordered rows, damaged samples and wrong final status. It expects
72 successive changes from the first marker through the high clock on
the final stall, including directions, FIFO and IRQ checks. SM3 should be
at relocated address 17 or 16, the others at 1. The hardware question is
whether one IRQ wakes all three waiting planes and whether the observed
priority and release match **every slot**, including both changes at slot 10.

The board probe deliberately slows the machines to a divider of 62,500
(one tick per 500 µs at 125 MHz) to permit software polling. The replay
uses divider 8 and samples on the host bus. Missed polling instants can
look like missing or changed data. Repeat an incomplete capture before
attributing a mismatch to the PIO. The check compares ordered transitions,
without establishing their exact timing or electrical performance.

## Recorded runs

The [attempt log](attempts.md) separates measurements and corrections.
Both the first experimental source and the direct-write revision passed
the same 49 checks. In each run the recorder compared 46 chip instances
over 47,579 clocks, including 42 scanline cases over 12,555 clocks.
The other three tests check the SPI upload bytes, board preflight
and emulator results without constructing a chip. The 106-row board sequence
takes 11,074 model clocks without the preflight and teardown. Turning all
options off changes 60 answers. Keeping only the original delay rule changes
one. These are model and Verilog results.

The [per-test table](replay.tsv) lists the four original-chip controls,
all 59 checks in the expanded direct-write run and subsequent revision
checks. It gives each source tree and omits local directory prefixes.
A row with no chip is labelled host-only. The expanded run includes the
earlier 49.

| Direct-write checks | Tests | Chips | Replay clocks |
| --- | ---: | ---: | ---: |
| Three-plane image, loader and SPI | 43 | 42 | 12,555 |
| Shared-memory board images | 1 | 3 | 18,105 |
| Main probe, controls and emulator | 6 | 4 | 35,024 |
| Status and FIFO | 4 | 1 | 2,312 |
| Relative instruction latency | 2 | 1 | 9,013 |
| IRQ, alias and count cases | 2 | 1 | 24,584 |
| Input feedback | 1 | 1 | 13,617 |
| **Total** | **59** | **53** | **115,210** |

The input-stage revision alone passed 15 focused checks on 15 chip
instances over 29,366 replay clocks. The revision with optional input
stage and fair page access repeated
all 59 plus 15 input-stage checks. All 74 passed on 68 chip instances
over 144,576 replay clocks. Fair access was left off. Six more checks
covered the 62 interruption observations, the stopped-machine emulator
and the launcher. Those used one chip over 6,181 clocks. In total the
revision passed 80 checks on 69 chips over 150,757 clocks.

The ten direct-issue checks passed with ten chips over 84,578 clocks.
The issued word released the counter at the same offset as IRQ_FORCE.
All 62 **digital** results matched the direct-issue predictions, including
the 21 differences from next-clock issue. The physical Pico W later
disagreed with 18 of those 62 predictions and with equal issue offsets. All three relocated line images
retained the complete expected traces when used with direct issue and
the additional input stage. All 80 prior checks matched the preceding
combined revision in outcome and per-test clock counts with bit 5 clear.
Together these runs passed 90 checks on 79 chip instances over 235,335
clocks. Four more interaction checks compared both assemblers, the
emulator and both issue paths. Each issue path used 4,662 replay clocks.
The direct-issue revision and its revised instruction mux and watchdog
logic each passed **94 checks on 81 chips over 244,659 clocks** including
these follow-ups. Each test matched in chip count, clocks and verdict
between source trees `5bde6ecf` and `3e76f183`. These totals include
host controls and exclude the separate package runs. To repeat the
second revision's two groups with the host environment above, use

```sh
python3 -m pytest -q -s -p recorder "$demo/check_immediate.py" \
  "$demo/check_force.py" "$demo/check_interactions.py"
python3 -m pytest -q -s -p recorder "$demo/check_input_stage.py" \
  "$demo/check_edges.py" "$demo/check_feedback.py" "$demo/check_board_scan.py" \
  "$demo/check_rehearsal.py" "$demo/check_latency.py" "$demo/check_scanline.py" \
  "$demo/check_status.py" "$demo/check_bundle.py"
```

The second revision also passed [six SDK checks](SDK.md) over 325 clocks
and the two FIFO debug checks over 2,078 clocks. Its extended total is
**102 checks, 85 chip instances and 247,062 clocks**. The additional
host-only tests and board predictions are listed in the per-test table.

[Five package records](package-runs.json) include the source tree for each
run, the process model digests, transfers, launch clock, total clocks and
observed bytes. `spi_sha256` hashes the generated `launch.vh` transaction
file. The first two runs predate the additional driver image. A missing
`sdk` field there means the unmodified source image. The two driver-image
tests use the same process latches and macro. Adding the option write
removes all seven colour errors and shifts the launch from clock
21,695 to 21,951. Gates are recorded separately if run.
