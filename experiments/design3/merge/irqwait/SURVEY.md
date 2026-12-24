# Where a repeated side-set could matter

**No application in the surveyed programs was found to put another
PIO writer on a bit actively side-set by IRQ WAIT.** The existing
[Pico probe](../../pico/measured/followup.py) deliberately does that.
It provides the positive example alongside the new
[six-word program](shared.pio). A pin shared electrically on a bus
can still have a single writer to its PIO output latch.

## Candidates

* The official I²C program branches to `irq wait 0 rel` on a
  negative acknowledgement. Address 1 holds `c030`. It declares
  `.side_set 1 opt pindirs`, but bit 12 of this word is zero.
  The clock line can be shared on the bus. This instruction
  makes no side-set write to it. The [local driver](../../../../sw/mimic/drivers/i2c.py)
  retains the same settings and also uses this address for a timeout.
* [The held-out transmitter](../../../../verif/heldout/runs3/sae_j1850_vpw/sae_j1850_vpw.pio)
  contains the only two active instances in the repository .pio
  files. Addresses 29 and 31, `c020` and `c021`, have mandatory
  `side 0`. **Zero is an active write here.** The
  [driver](../../../../verif/heldout/runs3/sae_j1850_vpw/driver.py)
  maps side-set to bit 14, SET to internal bits 24–26 and JMP to
  the sensed bus. Its receiver and transmitter use one role at a
  time. [The tests](../../../../verif/heldout/runs3/sae_j1850_vpw/test_sae_j1850_vpw.py)
  use separate simulations for transmit and receive. The test
  replying to a message instead switches SM0 from receiver to
  transmitter. Even the arbitration stimulus supplies an external
  input, with no second writer to PIO bit 14.
* [Startup](../../boot/startup.pio) has `c026` on the rejection
  page and `c024` in the command table. The latter really is fed to
  OUT EXEC. Both machines have optional side-set and both words
  leave it disabled. Their configured side bits control internal
  functions.
* The [CAN](../../../../sw/examples/can_errors.pio),
  [CEC](../../../../verif/heldout/runs3/cec/cec.pio) and
  [USB](../../overlap/usb48.pio) words that use IRQ WAIT have no
  side-set field in those programs. Neither do the [store](../../../../sw/board/store_demo.py)
  and [window](../../../../sw/board/window_demo.py) board images
  at their IRQ WAIT instructions.

## Coverage

The [instruction census](survey.json) separates three source
trees and two other views of local programs. They overlap, so
adding the rows would count some code twice. “Active” means the
specific IRQ WAIT writes a side field, even when its value is zero.

| Sources | Files | Programs | Words | IRQ WAIT words | Active |
|---|---:|---:|---:|---:|---:|
| Full official example archive | 26 | 36 | 280 | 1 | 0 |
| SDK archive, including tests | 5 | 16 | 62 | 0 | 0 |
| Repository .pio files before this demo | 130 | 354 | 6,625 | 10 | 2 |
| Repository .pio files with the pulse and pacing programs, excluding the demo | 133 | 362 | 6,804 | 12 | 2 |
| Additional fourth-round files on main at `d369219d`, both groups | 7 | 21 | 409 | 0 | 0 |
| Literal board Program images | 5 | 48 | 591 | 3 | 0 |
| Python strings that assemble directly | 56 | 147 | 826 | 3 | 0 |

The [extended census](survey-extended.json) adds two IRQ WAITs.
The [transmitter](../../pulse/tx/send.pio) at PC 14 issues
`c320` in `contribute`. The [receiver](../../pulse/rx/receive.pio)
at PC 24 issues `c025` in `pulse_frame`. Neither program has
side-set bits. Each file also contains a different program with
side-set. A search for both mnemonics in one file would flag
both by mistake. The [pacing program](../../boot/pins/pace.pio)
adds no IRQ WAIT. All 18 stored uploads still agree byte for byte
with the earlier inventory. The seven files from the later
main revision are separate from the 133 local files. Both
assemblers agreed on every word in all three new local files
and all seven additional files.

[The scanner](survey.py) uses the SDK assembler and decodes
`word & 0xe0e0 == 0xc020`. This includes labels, relative flags,
aliases and raw words. It takes the side width and optional flag
from the assembled program. With optional side-set, bit 12 must be
high. It checks the new demo and a control program with side 0,
plain SET aliases, a disabled field, raw `.word`, IRQ CLEAR and
WAIT 1 IRQ. It cross-checks all 26 example files and all 130 local
files with the repository assembler, including six sources requiring
a version 1 default in the SDK tool. Four SDK files also cross-check.
One version 1 syntax fixture uses neighbouring PIO blocks. Its two
marked WAIT GPIO 40 and 47 operands are counted as WAITs.

The example archive includes two files under ADC and DMA beyond the
24 installed under `pio/`. Text review covered code and documentation
in both archives and the repository. It included literal hexadecimal
and binary encodings, selected decimal literals and helper calls.
The SDK defines the IRQ WAIT encoder in its instruction header.
No additional application using the combination surfaced. The
three board-image and three Python-string hits are the same store
and window examples. The one nonliteral board image, a generated
sequence of 20 SETs, is outside the count. The 24 unassembled Python
fragments are also outside it.

The [upload reader](uploads.py) independently checks [18 archived
traces](uploads.json) from the two-way transfer, startup, learner
and warning demonstrations. It checks their published hashes and
scans bus writes over 5,378,228 records. None of 2,016 IMEM writes
or 340 forced instructions are IRQ WAIT. The only store matches
occur in the three startup host images. Each has one at page 14,
offset 29, and 15 in the low halves of command stream entries.
The reader checks the programmed widths and optional controls
at launch. The bases are 24 and 27. All 48 words have bit 12 clear.
Counts include repeated uploads of the same code.

## Generated verification images

The [archived board batches](../../../../verif/silicon/random)
define 300 one-machine programs with neither IRQ nor side-set.
The default [lockstep test](../../../../verif/lockstep/test_lockstep.py)
also generates 20 four-machine images. The setup for **seed 13**
does contain a shared mapping. SM3 address 3 holds `c035`,
`irq wait 5 rel side 0` on level 15. The other three machines' OUT
ranges include that bit. For example SM1 address 27 is `af11`,
`mov pins, ::x [15]`. This test also generates reserved instructions
and changes the code and controls during execution.

[An external observer](observe.v) uses the original main lockstep
shell in its default flip-flop configuration. [The driver](stress.py)
carries memory over from the preceding wide-transfer test and
twelve random setups and their host traffic in the Python model.
It initializes the RTL store with that 1,024-word image before
reset and drives the original seed 13 sequence. It samples the
chosen word, slot, PC, IRQ phase, flag request, configuration,
side-set and four level writers just before the active edge. It
checks them against the model, together with bus data, interrupt,
resulting latches and pin observations. Only the selected seed
and control run in this separate RTL check.

[The observations](stress.json) include 473 setup clocks and 4,000
cycles of normal seed 13 traffic. SM3 first evaluates the word at
cycle 19 and last at 1,569, numbering the first cycle after setup 0.
There are 78 evaluations, including 10 requests to raise IRQ4.

| What SM3 does on those 78 clocks | Clocks | Other machine writes level 15 on the same edge |
|---|---:|---:|
| Writes level 15 low, including 30 repeats during wait | 35 | 0 |
| Side-set is optional and the instruction leaves it off | 34 | 1 |
| Side-set width is zero | 9 | 0 |

The only peer write is by SM1 at cycle 797. SM3 still evaluates
`c035` with its IRQ phase set. Its PINCTRL is `2432bd1c`. The
one side-set field bit is now the optional enable, and it is
clear in the word. No side data bits remain. The direction
selector is also on. SM1 alone writes level 15 low.
**The shared mapping is real, but no simultaneous write occurs
during the 35 active side-sets.** A separate positive control uses
the same word at the same PC with SM0 requesting high on cycle 5.
The observer sees both requests exactly there. SM3 wins low.
In the receipt, the last two fields of a conflict row are the
machine masks for writers and high requests.

The initial 20 setups have 36 IRQ WAIT bit patterns. Thirteen have
active side fields under the model's clipping rules. Seven of those
use IRQ argument bit 3 or a side width above five. Of the remaining
six, only seed 13 targets a physical level or enable bit. The
other five have internal or absent destinations. This screens
the starting images. The [single-machine instruction comparison](../../../../verif/oracle/differential.py)
likewise generates random instructions but has no second writer.

Level 15 is the internal output latch. On main the pad value is
that bit XOR PAD_OUT_INV[15]. The top module maps it directly to
dedicated output `uo_out[7]`. GPIO15 has a separate input. The eight
bidirectional output enables cannot gate this output. At cycle 797
the level latch is zero, inversion is one and output 7 is high.
The observer checks the core signals and reads the top-level
assignment from source. Electrical timing is outside this check.

## Scope and reproduction

These are static and finite checks. The [generator](../../../../verif/lockstep/stimulus.py)
can also change its code, configuration and forced instructions
on the fly. Arbitrary EXEC data, other seeds, unassembled source
fragments, disassembled binaries, separately fetched submodules
and untracked external fixtures are outside the application
inventory. A future driver could assign two machines to a shared
pin even when the current driver does not.

Use the two complete source tarballs from the official repositories
identified in [the setup script](../../../../tools/setup_env.sh).
The local sparse install alone omits the ADC and DMA sources.
Request each gzip archive by its commit ID. The scanner verifies
both SHA-256 digests before reading files in memory.

| Archive | Commit |
|---|---|
| Examples, sdk-2.3.1 | `0d62f75bafc2c8120d3276c3343d1a9195e909e9` |
| SDK, 2.3.1 | `079c6f39023649b154152db30f1d781e884879bc` |

From this directory with the SDK assembler in `PIOASM`, set
`examples` and `sdk` to those archive paths. Set `PIO_EXAMPLES`
to the installed `pio/` directory to check the local copies too.
The optional text review goes to standard error. Inspect that
file separately, as most matches are comments, diagnostics and
program documentation.

```sh
set -e
python3 -BS survey.py "$examples" "$sdk" --review > /tmp/d3y-survey.json 2> /tmp/d3y-review.txt
cmp /tmp/d3y-survey.json survey-extended.json
# With the additional main revision available in the local Git history
python3 -BS fourth.py
python3 -BS uploads.py > /tmp/d3y-uploads.json
cmp /tmp/d3y-uploads.json uploads.json
# Use Icarus Verilog and the main tree prepared for the six-word demo.
python3 -BS stress.py "$work/main" > /tmp/d3y-stress.json
cmp /tmp/d3y-stress.json stress.json
```
