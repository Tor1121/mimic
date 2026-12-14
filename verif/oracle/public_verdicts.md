# First differences in the public PIO corpus

**22 programs (60 cases) expose rp2040js differences. One program (12 cases)
uses a newer WAIT encoding.** No first difference establishes a Mimic bug
or a runner setup error. There is consequently no failing model regression
to add. These judgments cover the first discrepancy in each run only.

The judge is [RP2040 Datasheet, chapter 3](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf#page=310)
(build 2024-05-02, 576cee3-clean). The order reflects impact on execution,
from permanent stalls and wrong control flow through lost data and pin
errors to an encoding outside RP2040. It does not estimate application risk.

Each link identifies a declaration in the [pinned results](public_corpus.csv).
PC is the zero-based instruction address before execution. The instruction
column describes the decoded operation. In the timing column, **seeds → first
model clock** counts from the first enabled cycle, including stalls and delays.
For a terminal wait this marks the unmatched completion or start of the
permanent stall. The reference only supplies instruction boundaries.

| Program and declaration line | First differing instruction | Seeds → clock | Verdict and reason |
|---|---|---|---|
| [pico-sdk · amethyst L64](public_corpus.csv#L67) | PC 1 · WAIT low on absolute GPIO 31 | 0,1,2,4,5,8,10,12,15 → 2 · 3,6,7,9,11,13,14 → 3 | **Reference** hangs. The unimplemented input reads zero, satisfying the wait (§§3.4.3, 3.5.6.2). |
| [pico-examples · clocked_input L8](public_corpus.csv#L7) | PC 0 · WAIT low on relative pin 1 | 2 → 1 | **Reference** hangs. IN base 29 plus 1 selects input 30, also padded low (§§3.4.3, 3.5.6.2). |
| [pico-examples · i2c L8](public_corpus.csv#L13) | PC 16 · 16-bit OUT to EXEC, then injected jump to 0 | 4 → 300 · 7 → 313 · 15 → 584 | **Reference** resumes the stalled OUT but leaves EXEC pending at PC 17. The injected jump must execute next, yielding PC 0 (§§3.4.5, 3.5.7). |
| [pico-extras · scanvideo L8](public_corpus.csv#L41) | PC 2 · 16-bit OUT to PC | 4 → 9 · 7 → 11 · 15 → 15 | **Reference** increments after a stalled jump. Targets 0, 31, 0 become 1, 0, 1 respectively. OUT to PC is unconditional (§3.4.5). |
| [pico-extras · scanvideo L66](public_corpus.csv#L42) | PC 2 · 16-bit OUT to PC | 4 → 9 · 7 → 11 · 15 → 15 | **Reference** advances past each loaded target on TX refill, including 31 wrapping to 0 (§3.4.5). |
| [pico-examples · NEC carrier control L8](public_corpus.csv#L17) | PC 10 · JMP on nonempty OSR to 6 | 15 → 216 | **Reference** wraps to 0. The OUT at clock 209 refills the OSR, so the branch must take target 6 (§§3.4.2, 3.5.4.2). |
| [pico-examples · SPI L100](public_corpus.csv#L27) | PC 6 · JMP on nonempty OSR to 0, side 1 | 15 → 129 | **Reference** falls through to 7. Refill at clock 126 resets the count to 0, below 32 (§§3.4.2, 3.5.4.2). |
| [pico-examples · SPI L122](public_corpus.csv#L28) | PC 6 · JMP on nonempty OSR to 0, side 0 | 15 → 129 | **Reference** uses count 32 after the refill was due at 126. PC must become 0 (§§3.4.2, 3.5.4.2). |
| [pimoroni-pico · SD SPI L100](public_corpus.csv#L82) | PC 6 · JMP on nonempty OSR to 0, side 1 | 15 → 129 | **Reference** takes PC 7 despite the queued word at clock 126. The refilled OSR requires the jump (§§3.4.2, 3.5.4.2). |
| [pimoroni-pico · SD SPI L122](public_corpus.csv#L83) | PC 6 · JMP on nonempty OSR to 0, side 0 | 15 → 129 | **Reference** takes PC 7. The last OUT at 126 resets the count by refilling, so PC must be 0 (§§3.4.2, 3.5.4.2). |
| [pico-examples · addition L7](public_corpus.csv#L4) | PC 2 · blocking PULL | 4,15 → 3 · 7 → 5 | **Reference** consumes a second word. With autopull on and zero bits shifted, the full OSR makes PULL a no-op (§3.4.7). |
| [debugprobe · probe_oen L13](public_corpus.csv#L40) | PC 7 · blocking PULL, side 1 | 4,15 → 7 · 7 → 9 | **Reference** replaces an unshifted word. The full-OSR barrier applies even to a blocking pull (§3.4.7). |
| [pico-examples · PWM L10](public_corpus.csv#L22) | PC 0 · nonblocking PULL, side 0 | 15 → 7 | **Reference** takes the next queued word. The barrier applies to nonblocking pulls too (§§3.4.7, 3.5.4.2). |
| [pico-examples · APA102 L44](public_corpus.csv#L6) | PC 0 · blocking PULL if empty | 9 → 563 · 1,3,5,10 → 565 | **Reference** pulls after 16 bits. All thresholds are higher (20, 24 or 31). IfEmpty applies even with autopull off (§3.4.7.2). |
| [pimoroni-pico · pico_unicorn L1](public_corpus.csv#L90) | PC 1 · blocking PULL if empty | 0,9 → 17 · 14 → 18 · 11,12 → 19 · 1 → 20 · 3,5 → 21 · 10 → 22 | **Reference** pulls at count 4, below every failing threshold (8–31). Disabling autopull leaves IfEmpty active (§3.4.7.2). |
| [pimoroni-pico · encoder L39](public_corpus.csv#L69) | PC 2 · MOV from Y to OSR | 4,15 → 3 | **Reference** reports zero TX words consumed. A queued word has already been pulled before MOV overwrites it. See the control below (§3.5.4.2). |
| [pimoroni-pico · ST7789 parallel L1](public_corpus.csv#L84) | PC 0 · 8-bit OUT to pins, side 0 | 4 → 35 | **Reference** lets resumed OUT raise bit 8. Side-set must keep it low (§§3.2.4, 3.5.6). |
| [pico-extras · audio_i2s L28](public_corpus.csv#L43) | PC 0 · 1-bit OUT to pins, side 2 | 4 → 69 | **Reference** clears bit 9 on resume. Side-set wins the overlap and drives it high (§3.5.6). |
| [pico-extras · audio_i2s L46](public_corpus.csv#L44) | PC 0 · 1-bit OUT to pins, side 1 | 4 → 69 | **Reference** clears bit 8 on resume. Side-set drives it high (§3.5.6). |
| [pimoroni-pico · cosmic_unicorn audio L27](public_corpus.csv#L86) | PC 0 · 1-bit OUT to pins, side 2 | 4 → 69 | **Reference** overwrites side-set bit 9 with zero when TX arrives (§3.5.6). |
| [pimoroni-pico · galactic_unicorn audio L27](public_corpus.csv#L88) | PC 0 · 1-bit OUT to pins, side 2 | 4 → 69 | **Reference** overwrites side-set bit 9 with zero when TX arrives (§3.5.6). |
| [pimoroni-pico · stellar_unicorn audio L27](public_corpus.csv#L91) | PC 0 · 1-bit OUT to pins, side 2 | 4 → 69 | **Reference** overwrites side-set bit 9 with zero when TX arrives (§3.5.6). |
| [pico-sdk · amethyst L48](public_corpus.csv#L65) | PC 0 · WAIT low on JMP pin, or PC 1 · WAIT low on JMP pin + 3 | PC 0 at 1,3,10,11,13 → 1 · PC 1 at 2,5,7,9,12,14 → 2 and 4 → 58 | **Newer PIO**. Source 11 (binary) is reserved in §3.4.3. Mimic implements the RP2350 extension and stalls on high input. The RP2040 emulator skips it. |

## How the verdicts were checked

All 72 cases reproduced both in their original batches and with a fresh
reference process per case. Earlier normalized snapshots agreed. The
[runner](public_corpus.py) uses the [oracle](differential.py) normalization
and [wrapper](run_pio.js) corrections. The following details distinguish
input choices from implementation errors in rp2040js 1.4.3.

- **Waits.** RP2040 exposes 30 GPIOs (§3.1). Section 3.5.6.2 pads the input
  bus to 32 bits with zeroes. Absolute selection skips rotation only.
  The reference's `checkWait` requires an existing GPIO object even for a
  low wait. Moving the relative base to 0 or substituting absolute input 29
  in memory made all 17 cases agree for 200 instructions. This refines the
  pin 30–31 discussion in [the verification guide](../../docs/verification.md).
- **Stalled OUT.** The reference's `checkWait` runs `outInstruction` and
  advances PC on resumption. That bypasses normal PC suppression, EXEC
  dispatch and side-set handling. For I²C, the model completed OUT one clock
  before each listed clock. The runner groups OUT and its injected instruction
  in one snapshot. For the pin cases, seed 4 maps 16 OUT bits starting at 7
  and side-set starting at 8. OUT zero-extends to the mapped width (§3.4.5).
  Overlap is legal. The stalled instruction continues (§3.2.4) and side-set
  has priority (§§3.5.1, 3.5.6). Moving side-set to base 0 made all six
  comparisons agree through 200 instructions.
- **Refill timing.** A pending refill is normalized as equivalent to a
  completed one until an instruction exposes the difference. For the five
  branches, the last OUT reached 32 with one TX word waiting. Mimic refilled
  immediately. The emulator deferred the pull to another OUT and tested the
  stale count. For the encoder, raw FIFO levels already diverged at clock 1.
  Reading the OSR with autopull enabled has undefined data (§3.5.4.2).
  Replacing that initial read with a no-op in memory still produced the same
  TX discrepancy at clock 3 in both seeds. A non-OUT cycle with an empty OSR
  and preloaded TX permits refill before the later write. That write can
  discard the refilled word without returning it to TX.
- **Scope.** The [ISA comparison](../../docs/isa.md) explicitly includes
  JMP-pin WAIT in Mimic. Its exclusion here applies to RP2040. The controls
  changed only temporary cases. The corpus results retain their original
  configurations and checksums.
