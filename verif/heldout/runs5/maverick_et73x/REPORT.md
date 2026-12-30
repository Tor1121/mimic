# Maverick-ET73x | round 5

## Declarations before testing

Both directions attempt the full profile in BRIEF5.md. The requested
send type is a single independent dual-probe reading without wakes.
ID 0x1234 (4660), state 2 (default), second probe 25 °C. The three
separate sends are expected to produce, in order,

```json
[{"model":"Maverick-ET73x","id":4660,"status":"default","temperature_1_C":18,"temperature_2_C":25}]
[{"model":"Maverick-ET73x","id":4660,"status":"default","temperature_1_C":24,"temperature_2_C":25}]
[{"model":"Maverick-ET73x","id":4660,"status":"default","temperature_1_C":32,"temperature_2_C":25}]
```

Reception uses the same keys. Model identifies the device, id is the
recovered unsigned 16-bit ID, status is default for 2, init for 7 and
unknown otherwise. Each temperature is the corresponding unsigned
10-bit code less 532 in whole °C, without rounding. One dictionary per
accepted row in arrival order, including identical repeats. No integrity
label, checksum, CRC, parity, battery or additional payload field is
specified. The identity word is reversible and carries no redundancy.

## Scope and verdicts

- **Send** — Three complete local matches and three wrong-ID controls
  distinguished by the same pad reader. Full send submitted for judging.
- **Receive** — Three complete local matches on independent synthetic input
  and three wrong-ID controls distinguished by the same field comparison.
  Full receive submitted for judging.
- **Independent verdicts** — Not done here. No claim of an external pass,
  partial subset, or hardware limit. I did not use an outside decoder,
  generator, real captures, other work or a second agent.

Only the exported Mimic at `2e17f740fb854a58653172cb1c84a499c2916902`
and BRIEF5.md were used. The two fenced references, UTF-8 including
the final LF, matched the SHA-256 values in the brief. I read
`docs/start-here.md`, `docs/tutorial.md`, `docs/isa.md` and
`docs/registers.md`. The explicit one-copy send convention controls
over the general four-copy device description. No further device
information was needed to form a message. The reference gives the
field meanings in prose. The JSON spellings above are my declared
mapping. Omit only time and protocol.

## Send evidence

SHA-256 on UTF-8 `5:maverick_et73x:i`, with decimal i substituted,
big-endian integer modulo 31 plus 5. No duplicates occurred.

| i | SHA-256 | °C |
|---|---|---:|
| 0 | b6e8c590cd24ef1dc2763b7c5f61eded2fa5b8a1f2d6d9506240660ca14b6f6b | 18 |
| 1 | 5187478d786214e0937c967905d5fbf1563329598193cb25905f55b1985eb981 | 24 |
| 2 | 9daca1deb704ef70120d255dd9a23143869d9fffda88fa7c55c8ea4602e32aab | 32 |

Exact messages, in hexadecimal, MSB first. Each has 12 constant bits
FA8, 4 state bits, two 10-bit codes and the 16-bit identity word.
Probe codes are 550/556/564 and 557. No separators or repeats inside
the single row. Each pair count includes the final low.

| °C | 52 logical bits | 104 intermediate bits | Mark/space pairs | Final low µs |
|---:|---|---|---:|---:|
|18|FA8289A2D6FFB|55666AA66A6966A65996555565|65|50230|
|24|FA828B22D409C|55666AA66A65A6A6599AAA695A|66|50000|
|32|FA828D22DDBF7|55666AA66A59A6A65959655595|65|50230|

The two substitutions compose to logical 1 → 01 → 0110 and
0 → 10 → 1001, with low=0 and high=1. SM0 consumes four distinct
right-justified FIFO entries (ID, state, first and second codes).
It assembles the 24-bit body and sends that and the calculated word
to SM1. SM1 concatenates 11111, 01010, 00 to make FA8 and packs two
left-aligned groups of 26 bits. SM2 waits through two fixed 1025-tick
blocks, synchronizes with SM1 on IRQ 3 and builds counter 51. Each
branch for a logical bit costs 23 + 23 + 23 + 19 + 1 + 1 + 2 ticks.
The last two ticks fetch and test the next bit or pad the final path.
The second group is ready at the automatic pull. No host service during
transmission. The last SET holds pad 0 low indefinitely.

Every Sim is fresh. TX_HZ = 100000, 10 µs per clock. Recording has
12323 clocks (123.23 ms), including 481 setup clocks. Zero-based,
pad 0 output enable is 0 through clock 476 and 1 from 477 onward.
No other OE bits, inputs or output bits set. Low until the first
rising edge at 2562. The hidden first low half starts at 2539.
The 208 halves occupy 4784 clocks (47.84 ms), then 5000 clocks
of low, added to any last low. Every other mark or space is 230 or
460 µs, including merged runs. Integer edge times require no rounding.
The tests compare all clocks, both Manchester halves, every pair,
prefix 55666A, every field, the identity transform, count and timing.

## Receive evidence

RX_HZ = 100000. `arm` takes 533 direct-bus clocks on low idle.
SM0 locks onto the first rising midpoint, which supplies a leading
Manchester zero. A central high spanning two halves signifies logical
1 and a central low spanning two halves signifies 0. For either,
a short central run violates the complementary pair requirement.
SM0 tests the level around 1.5 halves (340–350 µs plus first-edge
poll quantization). After the central run the same test distinguishes
a merged boundary from a transition separating two short runs.
The program waits for the next midpoint in the corresponding direction.
It re-synchronizes each bit. An isolated 230 µs wake enters the discard
loop. The watchdog and tail checks detect row idle. The 361-stall
setting accounts for ticks already spent since the edge. The tail
loop tests for further rises and allows 23 additional ticks altogether
for the high quarter of a final zero. On nominal rows with either final
value, a new short pulse after 3990 µs spoiled the row and one after
4010 µs left it intact. This is sampled timing, with a nominal last
high of 230 µs assumed for that compensation.

SM0 uses IRQ 6 for the bit, 5 for its strobe, 4 for an end event
and 7 for a clean end. SM1 checks the first 12 decoded bits against
a retained PULL PEEK constant FA8 (equivalent to the 24-bit pair prefix).
It counts 24 body bits, 16 identity bits and requires a clean end as
the very next event. An extra bit, incomplete row, malformed central
run or wrong constant suppresses delivery. SM1 pushes identity in
the low half of its first word, then the body. SM2 discards the unused
bits, separates 4/10/10 by OUT ISR and emits the three fields plus
the recovered ID as four individual FIFO words. No raw samples, times
or packed fields go to host software.

For an input of N clocks the driver runs exactly N + 4096 clocks
after arming, including all reads. The extra 40.96 ms covers reset,
calculation and draining. There is one two-clock read slot per 512
clocks, then any remaining clocks run silently. A slot reads FSTAT
then either reads SM2 RXF after a nonempty result or idles a clock.
No competing consumer. No branch selects a case by length. Even if
all 24 keys are used, under 2000 clocks suffice for computation
(under 12 per initial ID bit, 55 per body bit including store lookup,
8 per result bit and under 100 for setup and field moves). Allowing
430 clocks to finish a row, the first three fields become available
well before the ID. With four FIFO places and service every 512 clocks
the last read fits within the drain. No physical output or enable bit
was raised in any RX test, including setup and readout.

The three local comparisons use the declared readings above on
test-generated Manchester waveforms beginning at the first rise,
9761 clocks per input, 27 FSTAT reads and four RXF reads per case.
Additional tests pass with four copies of ID 48879, init, −4 and
103 °C, each preceded by eight wakes at 5000 µs intervals. Another
ordered run covers the probe extrema −532 and 491 °C, IDs 0 and
65535, unknown, default and init, 210–250 µs nominal halves and
deterministic run perturbations up to 20 µs. Invalid rows followed
by a changed identity word produce only the new ID, 4661.

## Identity circuit and controls

Both directions use the same SM3. Its input is a 16-bit ID (send)
or the received identity word (receive), followed by the 24 bits in
wire order, state through second probe. IRQ 0 carries one bit at a
time and IRQ 1 is acknowledged after use. CRC unit 0, set A, seed zero,
width 16, polynomial 0x0001 (register 0x00010000) is used as a serial
XOR accumulator. Each step shifts left and inserts old bit 15 XOR
input at bit 0. After 16 steps the result is the original word XOR
the 16 input bits, MSB first. Starting from zero therefore loads the
initial word. Each subsequent data one selects one full 16-bit key to
shift in, while zero leaves the accumulator alone.

For zero-based bit i, address 23−i holds K[i]. These 24 fixed device
constants are independent of all fields. K[0] = DD38 and
K[i+1] = (K[i] >> 1) XOR (8810 if K[i] is odd, otherwise 0), in hex.
Index decrements even for a zero. The test derives all keys from the
recurrence independently. No prefix or identity bits select keys.
CRC_SEND exposes the result on virtual pin 25, one IRQ 2 handshake
per bit. Only SM3 owns the unit. It drops CRC_EN for one clock
between runs. No residue comparison, second CRC unit or line coder.

One PIO instruction differs per control. The data copy used to select
keys is complemented. The actual probes, state, original ID, signals
supplied to the receiver, timing configuration and checks stay fixed.

| Direction | Machine, PC | Normal | Fault |
|---|---|---|---|
| Send | SM0, 16 | `mov osr, isr` | `mov osr, !isr` |
| Receive | SM2, 11 | `mov y, osr` | `mov y, !osr` |

The XOR of all keys is 0x873F, hence each fault changes the ID by
that nonzero mask even on unseen data. Both comparisons still
produce complete well-formed readings. The local wrong TX rows were

| °C | Logical bits | Pairs | Final low µs |
|---:|---|---:|---:|
|18|FA8289A2DE8C4|66|50000|
|24|FA828B22DC7A3|65|50230|
|32|FA828D22D5CC8|67|50000|

Verbatim local comparison results for wrong TX, and separately the
same results for wrong RX on *correct* synthetic signals, in order

```json
[{"model":"Maverick-ET73x","id":38155,"status":"default","temperature_1_C":18,"temperature_2_C":25}]
[{"model":"Maverick-ET73x","id":38155,"status":"default","temperature_1_C":24,"temperature_2_C":25}]
[{"model":"Maverick-ET73x","id":38155,"status":"default","temperature_1_C":32,"temperature_2_C":25}]
```

## Resources, rate and hardware

| Direction | SM0 | SM1 | SM2 | SM3 | Total |
|---|---|---|---|---|---:|
| Send | tx_fields 31 | tx_frame 18 | tx_wire 26 | identity 24 | 99/128 |
| Receive | rx_wire 32 | rx_frame 32 | rx_fields 31 | identity 24 | 119/128 |

Four machines in each, each program at address 0. Ordinary
`mimic.sim.Sim` with store and the direct host bus. PIO_COMPAT = 0
including MEASURED and INPUT_STAGE clear. INPUT_SYNC_BYPASS = 0,
normal two-clock pad synchronizer, no inversion, loopback or EDGESYNC.
All dividers INT 1, FRAC 0. All shifts left. No autopush. Only tx_wire
autopulls (26). Standard four-entry 32-bit FIFOs, no join, no four-line
FIFO traffic. TXLINK from 0 to 1 and 1 to 2 on send, 1 to 2 on receive.
RX SM1 has TX_PEEK and status IRQ 7 with threshold zero. No PIN_MATCH
or PIN_MATCH_B. RX SM0 uses WDT_EXACT, 361 ticks, vector 24.

Both directions read back STORE_BANK mask 0x0 (all lower). 24 of
2048 16-bit words used. Host writes STORE_PTR 0 then 24 STORE_DATA
words. No host data reads. STREAM_RX in continuous word lookup mode on
SM3, one addressed read per set body bit. Each request consumes one
reply by blocking PULL, with no host accesses to those FIFOs. No
addressed writes by machines, ordinary RX stream, narrow/wide TX stream,
pages or bank changes. Lookup remains enabled throughout. No stream
completion or pending final TX word is used as a signal.

Direct setup traffic, counting register accesses including program
loads, the four SM initializations and synchronized enable, is 189
writes and 2 reads on send, 204 writes and 1 read on receive. The
send includes four logical FIFO words, receive one prefix constant.
No reads during TX. RX service is limited to field draining as above.

Demonstrated nominal rates in both directions are 1086.96 logical
bits/s and 2173.91 intermediate bits/s within a row. The shortest
nominal half exercised on RX was 210 µs (about 1190.48 logical bits/s
before perturbations). No maximum rate search or 40 MHz check. No
RTL, physical or RF tests. A board needs suitable pin voltage levels,
a low pull when released, an OOK transmitter or demodulated logic
input, a stable clock and a host that can drain the FIFO. The direct
bus uses idealized access times. A real SPI implementation would need
a service schedule accounting for transfer latency and a suitable
system clock and divider, plus checks with actual noise and drift.
No claim about arbitrary glitches, all threshold ties or distorted
Manchester runs outside the tested margins.

## Reproduction and retained failures

From `mimic/`, using Python 3.12.14 and the bundled assembler,
host library and model at the export revision above, with no installs

```sh
cd verif/heldout/runs5/maverick_et73x
export PYTHONPATH=../../../../sw PYTHONDONTWRITEBYTECODE=1
python3 -B -m mimic.asm maverick_et73x.pio
python3 -B -m pytest -q -p no:cacheprovider test_maverick_et73x.py
time python3 -B -u test_maverick_et73x.py
```

The pytest command returned `No module named pytest` in this offline
environment. The same pytest-collectable unittest suite ran directly.
Seven methods passed in 22.994 s (23.192 s real). The additional
invalid-pair sweep below took 74.024 s real and returned `accepted []`
for all 104 fresh chips.

```sh
python3 -u - <<'PY'
from test_maverick_et73x import reference, levels, exercise
msg = reference(24)
accepted = []
for i in range(52):
    for fault in ("00", "11"):
        signal = levels(msg[:2*i] + fault + msg[2*i+2:])
        if exercise(signal):
            accepted.append((i, fault))
print("accepted", accepted)
PY
```

During development the first assembler run reported
`program 'rx_wire' has 33 instructions; the maximum is 32`.
Removing a redundant clear made it fit. The first 18 °C loopback
and the corresponding double-fault debugging loopback both returned
`[]`. The original normal row was FD4289A2D6FFB. The first prefix
builder used 21 for the middle five bits, producing FD4 and causing
the prefix check to reject the row. Changing that constant to 10
produced FA8. Correct-input loopbacks then returned the three declared
readings. These exploratory failures are excluded from the final
comparisons. The external comparisons remain for the organizer.
