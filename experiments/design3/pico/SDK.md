# Load an RP2040 program assembled by the SDK

[sdk_loader.py](sdk_loader.py) imports the official assembler's JSON
or runs `pioasm -v 0 -o json` on a source file. It needs only Python,
the chip's existing `sw` library and, for source files, the assembler.
Using it is optional. It adds **no chip logic, clock or pad**. Existing
host methods keep their original behaviour.

## Try the unedited square-wave example

From the repository root use the environment from
[tools/setup_env.sh](../../../tools/setup_env.sh). Set `chip` to the staged
chip directory as in [the host checks](README.md#repeat-on-the-host).

```sh
demo="$PWD/experiments/design3/pico"
export PYTHONPATH="$demo:$chip/sw:$chip/verif/replay"
python3 "$demo/sdk_loader.py" "$PIO_EXAMPLES/squarewave/squarewave.pio"
```

This prints the offset, public labels and constants, relocated words and four
configuration registers. Select a particular program with `--program`,
request a location with `--offset`, or reserve slots with a mask such as
`--used 0xff000000`. To keep the assembly step separate, save
`"$PIOASM" -v 0 -o json file.pio` as a `.json` file and use that as input.
Embedded C setup code is never run. The application supplies its actual
pin assignments, shifts, clock, FIFO data, configuration overrides and
start signal.

```python
import os
from pathlib import Path
from mimic.sim import Sim
from sdk_loader import read

image = read(Path(os.environ["PIO_EXAMPLES"]) / "squarewave/squarewave.pio")
image.config.set_set_pins(2, 1)
sim = Sim()
image.install(sim.host, 0)
sim.host.enable_in_sync(1)
sim.run(17)
assert sim.wave(2)[-17:] == [0] + [1, 1, 0, 0] * 4
```

The four words occupy addresses 28–31. JMP goes to 29. The first tick
enables the output and subsequent ticks repeat the two-high, two-low
sequence. The same `install(host, sm)` API accepts an attached host.
Use a stopped, idle target with no pending forced instruction. Pass
`entry="label"` to start at a public label. `install` leaves the machine
stopped. The standard configuration costs **N + 13 register writes** for
N instructions including the pointer and initialization. It reads CTRL,
the page hold state and PC once or twice. Special outputs add a mode
read. Enabling a new global option is a separate write. The counts are
logical register operations, independent of SPI clocking. The four-word
example took 17 writes and four reads on the ordinary model bus. Enabling
direct instruction issue saved one read.

## How placement and defaults work

* Supply occupied instruction addresses in `used`. Add `image.mask` to
  that mask when placing a second program in the same memory. The
  loader has no persistent allocation state. The SDK's
  [placement rule](https://github.com/raspberrypi/pico-sdk/blob/079c6f39023649b154152db30f1d781e884879bc/src/rp2_common/hardware_pio/pio.c#L66-L82)
  searches down from the highest possible start, respecting `.origin`.
* JMP destinations, wrap top, wrap bottom and public labels move by
  the chosen offset. The [SDK adds the offset to JMP words](https://github.com/raspberrypi/pico-sdk/blob/079c6f39023649b154152db30f1d781e884879bc/src/rp2_common/hardware_pio/pio.c#L154-L172).
  This helper rejects a destination that would carry into the condition
  field. Public constants stay at their original values in
  `image.constants`. Supply absolute addresses yourself for runtime writes to PC,
  dynamic instruction streams and data tables.
* A single machine receives the image by default. With `shared=True`
  the loader broadcasts it to all four instruction memories and
  initializes only the selected machine. Stop all four first and
  reserve the chosen slots in every copy. Avoid concurrent host setup
  and page loads. Use one Host object for the enable mask and options.
  A stopped machine may still have a sticky output. Release previous
  claims before reassigning pins.
* The generated defaults include optional direction side-set, IN/OUT
  shift and thresholds, OUT/SET widths, STATUS, FIFO join and CLKDIV.
  The input width is fixed at 32 on RP2040. The helper rejects programs
  declaring a newer PIO version. Raw words are accepted as supplied.
  This cannot validate undocumented instructions, electrical pin choices
  or embedded language-specific configuration.
* To use the output fields, first enable `host.pio_compat(outputs=True)`
  with any other desired global options. Then call, for example,
  `image.config.set_out_special(True, True, 5)` before installation.
  These three values ordinarily come from the program's host setup.

## Divider conversion

Use `image.config.set_clkdiv_int_frac(*sdk_divider(value))` after importing
`sdk_divider` from `sdk_loader`, or supply `--divider` when inspecting an
image. A declared assembler divisor already has integer and fractional
fields and needs no additional rounding. The
[SDK float helper](https://github.com/raspberrypi/pico-sdk/blob/079c6f39023649b154152db30f1d781e884879bc/src/rp2_common/hardware_pio/include/hardware/pio.h#L560-L589)
accepts a binary32 input. By [default on RP2040](https://github.com/raspberrypi/pico-sdk/blob/079c6f39023649b154152db30f1d781e884879bc/src/rp2040/pico_platform/include/pico/platform.h#L70-L72)
it adds 1/512 in binary32 before truncating. Use `nearest=False` for
SDK builds that round down. The valid range is 1 through 65,536. The
upper endpoint is encoded as zero in both fields.

For an input of 1 + 1/512 the original Python helper rounds the tie to
even and writes `00010000`. The SDK and this converter write `00010100`.
Those schedules differ by one system clock every 256 machine ticks.

Keep assembler directives distinct from runtime float arguments.
For `.clock_div 1.999` the pinned assembler emits the fields 1 and
255 in both JSON and the C header. The loader keeps `0001ff00`.
The SDK float helper and `--divider 1.999` give `00020000`.
Both assembler backends reject `.clock_div 65536`. Use the runtime
setting or the pair `(0, 0)` for this valid hardware endpoint.

## Register and setup boundaries

* For compatibility with Table 379 on p. 375, compare
  `host.bus.read(R.DBG_CFGINFO) & 0x003f0f3f` with `0x00200404`
  after importing `from mimic import regs as R`. The three defined
  fields give 32 instruction slots, four machines and FIFO depth four.
  This chip also returns its version in the upper byte. Its complete
  readback is `01200404`.
* The SDK's [masked pin helper](https://github.com/raspberrypi/pico-sdk/blob/079c6f39023649b154152db30f1d781e884879bc/src/rp2_common/hardware_pio/pio.c#L265-L281)
  uses one SET per selected pin. `host.sm_set_pins` groups adjacent
  pins in batches of up to five. With the output option enabled both
  temporarily clear sticky mode. The same final level on idle pins
  can have a different sequence of edges. Use a PIO program for
  timed changes. Writing `ab` under mask `ff` took two SETs here.
  [The optional masked helpers](MASKED.md) reproduce the SDK's
  single-pin SET order and restore both mappings and sticky mode.

## IRQ boundary

All eight internal flags remain available to PIO. The RP2040 has two
processor IRQ outputs with separate enable, force and masked status
registers (datasheet pp. 378–381). This chip has one enabled interrupt
output. INTR bits 11–0 contain flags 3–0 and TX/RX readiness. Bits
15–12 are watchdog events. OR the two 12-bit enables into INTE and
dispatch an INTR snapshot to each handler with its own mask if shared
service is acceptable. Host reads cost bus time. An INTR snapshot does
not preserve events that changed between polls. Keep synthetic host
interrupts in software. IRQ_FORCE sets actual PIO flags and can unblock
a machine. It cannot stand in for the SDK's IRQ0_INTF or IRQ1_INTF.

## Reproduce the checks

Use the pinned SDK object `079c6f39023649b154152db30f1d781e884879bc`
and examples `0d62f75bafc2c8120d3276c3343d1a9195e909e9`. The reference
test infers the SDK checkout from the tools layout or accepts
`PICO_SDK_PATH`. It needs Git, a host C compiler, pytest and a Linux
temporary directory that can load shared objects. For RTL comparison,
build the staged replay executable once.

```sh
make -C "$chip/verif/replay"
python3 -m pytest -q -s -p recorder "$demo/check_sdk_loader.py"
```

[The reference fixture](sdk_reference.py) extracts the pinned SDK helper
bodies, register definitions and placement routines into a temporary
native C harness. It substitutes a 32-word array for instruction memory
and compiles a locally defined two-program fixture emitted by the
official C header backend. This checks conversion and placement. It
does not model a processor bus. [Six tests](check_sdk_loader.py) passed
on the revised direct-issue chip, with three model instances and 325
matching Verilog clocks.

* 15,110 distinct floating-point inputs covered the 256 fractions and
  halfway values at each power of two from 1 to 32,768, adjacent
  binary32 values and the upper endpoint. Both rounding modes matched
  the C helper in all **30,220 comparisons**.
* Two generated configurations each used 66 occupancy masks including
  forced collisions. The four register words and relocated instructions
  matched on successful placements. Unsupported configurations, missing
  programs and overflowing relocations were rejected.
* The official PWM example received one duty word and repeated its
  15-tick cycle three times using the nonblocking fallback. The square
  wave matched all 17 samples. The custom fixture also checked broadcast
  loading, nonzero entry, optional output control and active-target refusal.

## Survey every placement in the pinned sources

Run `python3 "$demo/survey_sdk.py"` with both source directories from
the tools environment. This [host-only check](survey_sdk.py) compares
each SDK image with the chip's own assembler. It verifies the default
location and each explicit start allowed by the source's origin and
length. For each start it reconstructs the original instructions, checks
wrap, side-set and relocated public labels, and verifies that public
constants have not moved.

| Source variable | Files | Programs | Words | Nonzero default starts | Legal placements | Public constants | Public labels |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `PIO_EXAMPLES` | 24 | 34 | 278 | 32 | 836 | 7 | 13 |
| `PIO_THIRD_PARTY` | 11 | 22 | 213 | 19 | 468 | 22 | 57 |

All 1,304 placements agreed. The 491 words and 99 public names count
each program once. This survey checks images only. It does not run the
programs or validate pin choices and protocol timing.
