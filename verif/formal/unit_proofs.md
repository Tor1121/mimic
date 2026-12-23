# Four block proofs

> **[E1 rehearsal](../../docs/adopting-e1.md) · Do not merge.** The receiver also has fixed and tracking modes at 48 MHz. Run `sby -f mrx48.sby` and `sby -f mrx_track.sby` here for their proofs and covers.

Run in this directory with SymbiYosys, Yosys, Yices and ABC. Tested on
`52093d8` with SBY 0.65 and Yosys 0.65+71.

```sh
for unit in cfg crc mrx sm; do
    sby -f "$unit.sby" prove cover || exit 1
done
sby -f mrx.sby boundary
sby -f sm.sby boundary
python3 mutate_units.py
```

All four safety suites passed k-induction and all 12 covers were reached.
The two separate `boundary` tasks preserve failing interpretations of the
documentation with `expect fail`. Each prints FAIL and exits successfully
when it finds a counterexample. Check the assertion location too. The
solver writes waveforms to `<unit>_boundary/engine_0/trace.vcd`.

## What the proofs say

The checkers start in reset and then release it once. They use the block
ports and signals made visible by Yosys `expose`. Inputs may change every
cycle, including settings and instructions. The contracts come from
[the register guide](../../docs/registers.md) and [the ISA](../../docs/isa.md).

- **cfg** models the three clocks of a host write. The checker supplies
  setup, go and stable data, ignoring busy writes. Both storage choices
  must return the masked word two clocks after acceptance and hold it.
  A repeated four-bit pattern exercises every mask/reset combination.
  Covers include an overlapping request and retention after go.
- **crc** uses four machines and the flop configuration path. It checks
  the five register addresses, selection of polynomial, seed, residue and
  inversion, pin readback, lowest-index acquisition, owner writes while
  enabled, release without a new claimant, serial feedback, zero-fill
  SEND and the stored result after disable. The seed uses the negative
  of the lowest polynomial term. Covers include simultaneous claims,
  sending from B and retaining a nonzero result.
- **mrx** advances half a clock at a time with independent pad and
  synchronised inputs. It checks the falling-edge capture, transfer and
  both sample transitions, phase correction, alternating preamble count,
  delimiter, missing edge, frame flag and latest-bit delivery. The phase
  window uses the implementation's eighth-bit coordinates. Covers reach
  both a take in a frame and unread data after its end.
- **sm** checks machine 0 with MRX enabled. It checks PC hold and wrap,
  ordinary JMP conditions and decrements, delay splitting and countdown,
  injected instructions, IRQ waits, waiting for MRX, blocked autopush,
  nonblocking FIFO corners, ordinary OUT data and refill, and CRC SEND.
  Ordinary shifts and jumps here have coding disabled. Covers exercise
  decrement at zero, a blocked IN, crossing an OSR word with refill,
  delay and SEND refills, and a stalled forced instruction while disabled.

## Two shortest counterexamples on unchanged RTL

[Input traces](unit_traces.txt) include every input for both failures and
all mutations. Length means the first failing solver step from reset,
starting at zero. SMTBMC checks increasing depths. ABC bmc3 checks
successive half-clock frames for the longer receiver traces. A single
clock assertion can report one step after the mismatch is sampled.

**mrx, step 121.** The register guide says the latest bit stays until
taken. The stronger check keeps that obligation across a frame boundary.
The first delimiter is sampled at step 52, a zero arrives at 60 and
`valid` rises at 61. The frame ends at 71. No rising edge consumes the
zero. At step 120 the next delimiter is present with `valid=1`, `on=1`
and `take=0`. At 121 the frame starts and `valid=0` before new payload
arrives. The passing contract allows a new delimiter to discard stale data.

**sm, step 3.** The CRC control table says SEND leaves the OSR and
count alone. The ISA also specifies background autopull on every tick.
At step 1 the count is 32, instruction `0x72e1` is a one-bit OUT EXEC,
CRC is attached and sending, autopull is enabled and TX holds zero.
The OUT completes and `tx_pop=1`. At step 2 the count is zero instead
of 32. The hold assertion reports at step 3. The passing check permits
the independent refill. These are block-level conflicts between readings
of the contracts. Whole-chip reachability remains open.

## Fault injection

Each row changes one fresh temporary copy. The script prints the root
containing the logs and VCDs. Eight base cases failed directly. For the
four marked BMC the short proof was inconclusive, so the script checked
the same assertions from reset to depth 100. Only a reachable failure
counts as caught.

| Block | Fault | Caught | First step | Observed effect |
| --- | --- | --- | ---: | --- |
| cfg | mask reversed | yes | 4 | Writing zero reads 88888888 instead of 22222222 in both paths |
| cfg | writable flops reset low | yes | 2 | Reset reads 22222222 instead of aaaaaaaa |
| cfg | latch output inversion removed | yes | 2 | Same reset mismatch on the latch |
| crc | reverse arbitration | yes | 3 | Machine 1 beats 0 |
| crc | feedback from bit 30 | yes, BMC | 5 | B polynomial b10aaed8 is XORed a second time instead of just shifting |
| crc | any listener can step | yes | 4 | Machine 1 changes machine 3's result to 80000001 |
| mrx | five alternations suffice | yes, BMC | 49 | Early delimiter in the first sample |
| mrx | discard pending bit | yes, BMC | 63 | Valid falls without a take |
| mrx | ignore missing edge | yes, BMC | 13 | Second sample fails to return to idle |
| sm | wrap to zero | yes | 3 | PC misses bottom 16 |
| sm | subtract two delay ticks | yes | 4 | Delay 1 becomes 31 |
| sm | skip decrement at zero | yes | 3 | X stays zero on an untaken JMP X-- |

## Unchecked

- Bus sequencing in the core, gate timing, the library latch and reset during traffic.
- Every configuration parameterisation, CRC handoff detail and SM-to-CRC wiring.
- Clock synchroniser correlation, analogue drift limits and real line waveforms.
- Full ISA equivalence, other SM instances, divider accuracy, side-set output values and integrated FIFO behaviour.
- Whole-chip reproduction of either boundary trace and the existing regression suites.
