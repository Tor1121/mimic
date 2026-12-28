# Public PIO on a bare Pico W

**269 of 270 cases gave what was predicted, and one did not.** The programs were
written by other people: 87 of them, in 270 cases, each run twice on December 26.
The [readings](readings-2026-12-26.txt) and the only
[prediction](expected.txt), made before them from the unchanged trial model at
PIO_COMPAT 0x50, are both kept as they were. The case that differs is
[explained below](#the-case-that-differs).

## Run from the checkout root in Windows Command Prompt

Use stock 125 MHz RP2040 MicroPython on a dedicated, idle Pico W. USB only,
nothing on the headers. Close other serial terminals. Leave PIO0 entirely
unused, including disabled programs, DMA and interrupts. The test overwrites
PIO0 memory and state. It uses GPIO0–15 only, saves the mux and pad settings
of each selected pin and restores them in a finally block. It leaves PIO0
disabled. It never configures GPIO23, 24, 25 or 29.

Use Windows Python 3.11 or newer with the standard library. Allow HTTPS
access to raw.githubusercontent.com for the first run. Choose a fresh filename.
The first command saves readings and also compares them. The second works offline.

```cmd
py verif\silicon\public\public_pio.py run COM9 public-readings.txt
py verif\silicon\public\public_pio.py compare public-readings.txt
```

The host verifies SHA-256 even on cache hits under ~/.mimic-pio-sources,
assembles with the repository's Python assembler, checks the profile manifest
and uses the Windows USB serial API and raw REPL. The Pico receives test
inputs only. Progress is per declaration. There are 96 small batches after
upload, targeting under ten minutes. Wall time on a Pico is unmeasured.

## Inputs and exclusions

[sources.csv](sources.csv) preserves the declaration order of #49
(verification/public-pio-corpus at c487d98c1610c67c00be2106e57fd74079505988,
verif/oracle/public_corpus.csv) for IDs 1–92. IDs 93–100 add the USB
declarations from the pins in tools/fetch_third_party.sh. Repeated content
is fetched once. Each declaration retains its file header. The host installs
the assembled instructions unchanged at address zero, then the SM1 helper,
with the SM2 sampler at 31. No upstream source or instruction images are stored.

[settings.csv](settings.csv) lists each base case, its setup reference,
entry, wrap, side-set, directions, FIFO join (T or R), GPIO ownership and
divider in 1/256 units. R/L give right/left shift and the threshold.
Uppercase enables automatic transfers. The test uses settings from the
initializers and examples with fixed choices for caller parameters. The
default divider is one where no specific rate was selected. Helper tables
13 and 49 run separately. Fixture 57 has no driver and uses default shifts.
Short bounded frames and register seeds exercise the PIO code without the
full application startup, external devices or DMA.

Key = 10 × ID + variant. Variant 0 uses the listed divider. Variants 1 and
2 probe 1 + 96/256 and 2 + 255/256 independently of protocol baud. See
[corpus.py](corpus.py) for the exact FIFO frames, legal dispatch targets,
and three fixed pattern/complement/pattern streams. SM1 drives separate
input lanes, supplies IRQ events or idles. Each pad has at most one writer.
Shared-bus SPI uses separate receive lanes. I2C senses its own open-drain
outputs with inverted enables and pull-ups, with no slave acknowledging.
USB receive inputs use inversion. No actual radio, USB data link or
peripheral is exercised.

Variant 3 adds nine delayed refills at stopped tick 10, using variant 1
rates for the separate full-speed capture. IDs 12, 40 and 41 probe EXEC
and PC on resumption. IDs 42, 43, 83, 85, 87 and 90 map a data bit onto
the same machine's side-set lane for the priority test.

| Excluded ID and declaration | Reason |
|---|---|
| 19 onewire | Requires an external pull-up and reads the whole bank |
| 23 quadrature_encoder_substep | All 32 slots occupied, no feeder or sampler space |
| 47 video_dbi_control | Unknown directive at line 12 |
| 58 encodings | PIO v1 MOV PINDIRS |
| 59 bar | Empty |
| 60 foo | Multiple PIO blocks required at line 20 |
| 61 wibble | Absolute WAIT on forbidden GPIO23 |
| 62 wibble2 | Pin out of range at line 41 |
| 63 wibble3 | Empty v1 declaration |
| 64 python | PIO v1 WAIT JMPPIN |
| 65 prev_next | Multiple PIO blocks required at line 58 |
| 66 wee | v1 fixture uses absolute GPIO31 outside the trial pad bank |
| 67 wee2 | Pin out of range at line 72 |

## Observations and limits

Each row starts with key and repeat index. Eight RX words contain the first
128 consecutive two-bit samples (oldest pair in bits 31–30), GP2/3 or
GP0/1 for 16-bit video, with unused lanes masked. SM2 samples the inputs
through the normal pin path. There is no fitted delay. Sampling misses
other lanes, later transitions, analog effects and subclock behavior.

Next comes a separate run with 96 synchronized SM0/1 ticks at divider
65535, restarted and stopped per tick with interrupts masked. This gives a
repeatable snapshot independent of host latency and removes relative rates.
Variant 3 appends PC and masked output before pulses 9–15 inclusive.
After the vertical bar comes the original full-speed state, stopped by the
CPU after a 100 microsecond sleep. Both state blocks contain the following.

- FLEVEL for SM0–2, IRQ flags, owned PADOUT, owned low eight PADOE bits and SM2 PC.
- For SM0 then SM1, PC, RX contents, ISR, X, Y, OSR and TX contents.
  FIFO counts come from FLEVEL. Readback is destructive. Switching joined
  TX back to RX for register access clears TX, so the joined TX contents
  are inferred from measured occupancy and the known suffix. Corruption of
  that suffix cannot be detected. Shift counters and internal stalls are hidden.

The prediction omits the repeat index. Both repeats must match it.
For 194 cases it includes the full-speed state, scored in 174. Eligibility requires both
dividers at most four and unchanged execution state over the last 128 of
768 simulated running clocks. This is a stability heuristic. The other
76 raw end states are retained and repeat variations reported separately,
since the CPU stop phase is uncontrolled. All 270 score the stepped state, and
245 the samples too.

### Wires on a weak pull, decided before any reading

Programs 12, 13, 38, 39 and 52–55 release a wire and leave it to the pad's own
weak resistor. It then takes time to move. The prediction has it move at
once, so their full-speed readings would differ for a reason that is not PIO.
Only their stopped-clock state is scored, where microseconds pass between two
ticks. The other readings are kept and counted on a line of their own. That
concerns 25 cases. The prediction itself is unchanged.

[slow_wires.py](slow_wires.py) looked for every such case: with wires that take
20 to 150 clocks to move, 11 or 12 of the 270 cases change, all in these eight
programs.

## The case that differs

Case 120 is an I2C program. With the clock stopped between ticks the Pico is
behind the model, by one tick or a few. Case 120 alone cannot say how many.

Two more cases of the same program can. In 121 and 122 the wires that the
program itself pulls low move later on the Pico than in the model, by 2 clocks
at 1.375 clocks per tick and by 3 at 2.996. One tick lost before the first bit
gives every one of these edges. No lost tick, or two, does not. A slow wire is not
the reason: no wire has moved yet when the tick is lost.

The program does one thing before its first bit that no other case here does,
nor any pair of the three random sets. One `out` runs past the pull threshold,
and another `out` follows at once. The model had the next word ready in time.
The Pico does not.

**Measured the same evening.** [pio_refill.py](../pio_refill.py) ran 800 small
programs, and its [readings](../pio_refill-2026-12-26.txt) give the rule:

> An `out` that ends exactly on the threshold gets the next word in its own
> tick. One that goes past it gets the word a tick later, and an `out` in that
> next tick has to wait. The count stops at 32, so a threshold of 32 cannot be passed.

Five rules were written down before the run, and none gave all 800. The nearest,
past the threshold, missed 40, which are the ones with a threshold of 32. The
sentence about 32 was added after the readings. The rule as it stands gives all
800, and all [4,200 cases](../pairs/README.md) of a second test made without it.

```cmd
py -m mpremote connect COM9 run verif\silicon\pio_refill.py > refill-readings.txt
py verif\silicon\refill_rules.py compare refill-readings.txt
```

Of the readings that are not scored, 13 of the 25 with a weakly pulled wire
differ at full speed, as [expected](#wires-on-a-weak-pull-decided-before-any-reading).

## Offline evidence

From verif/silicon with Verilator and the repository test environment available:

```sh
sh third-build.sh
cd public
python verify.py /tmp/pubcache --library /tmp/third-core/third.so --raw /tmp/public-new.txt
python public_pio.py compare /tmp/public-new.txt
```

The reader ran against the third experiment's bus bridge with deterministic
pad feedback. The core and model agreed for **1,110,109 simulated clocks**
including setup and readback. Each edge compares bus response, pins, IRQ,
input stage, debug and configuration, all four machines' registers, PC,
shifters, delay, EXEC, stall and divider state, and logical FIFO contents.
The first difference saves public-mismatch.txt locally and stops. Host
instruction timing, pad physics and actual MicroPython execution are outside
this simulation.

In-memory negative controls reuse third_faults.py one change at a time.
Counts use only scored fields, with duplicate declarations counted by ID.

| Fault | Cases | Programs |
|---|---:|---:|
| Old IRQ WAIT release | 5 | 2 (93, 94) |
| Drop parent EXEC delay | 0 | 0 |
| Apply fractional carry early | 127 | 64 |
| Bypass input staging | 9 | 5 (8, 18, 94–96) |

The EXEC sites in 12, 48 and 51 have zero parent delay. This suite
cannot distinguish that rule. The negative controls supply no predictions.

## Earlier emulator discrepancies

These are the first differences recorded in #49's public_verdicts.md,
covering 22 declarations plus one newer encoding. This experiment changes
stimuli and uses application settings. A match cannot resolve a discrepancy
whose original preconditions are absent.

| IDs and programs | Earlier emulator behavior and present scope |
|---|---|
| 6 clocked_input, 66 wee | Hung waiting for padded-low inputs 30/31. Here 6 is remapped and 66 excluded. |
| 12 i2c | Left the injected jump pending on OUT EXEC refill. Variant 3 records resumption. |
| 40 video_24mhz_composable_default, 41 video_24mhz_composable_raw1p_2cycle | Advanced past a resumed OUT PC target. Variant 3 tests bounded targets. |
| 16 nec_carrier_control, 26/81 spi_cpha0_cs, 27/82 spi_cpha1_cs | Deferred autopull left a stale count at JMP !OSRE. SPI uses its native threshold and NEC uses manual pull. |
| 3 addition, 39 probe (probe_oen), 21 pwm | Consumed another word despite the full OSR autopull barrier, even for nonblocking PULL. Native profiles disable autopull. |
| 5 apa102_rgb555, 89 unicorn | Pulled before the IFEMPTY threshold with autopull off. |
| 68 encoder | Missed a background pull before MOV overwrote OSR. Native RX join precludes TX. |
| 83 st7789_parallel, 42/85/87/90 audio_i2s, 43 audio_i2s_swapped | Resumed OUT overrode overlapping side-set. Variant 3 explicitly overlaps lanes within SM0. |
| 64 python | Newer WAIT JMPPIN encoding skipped by the emulator, reserved on RP2040 and excluded. |
