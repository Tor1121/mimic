# PowerSmart remote · round 5

## Declarations before running the cases

I am submitting both directions for full independent judging. Neither has an
official verdict here. No subset claim. The send profile is an Up command
(button 2), channel 0, data 0. Only the ID varies. Each line below is the
complete ordered output for one seed. Eight contiguous copies give one
reading. Neither time nor protocol is included.

```json
[{"model":"PowerSmart-Remote","id":55,"channel":0,"data":0,"button":2,"control":"Up","mic":"CHECKSUM"}]
[{"model":"PowerSmart-Remote","id":4,"channel":0,"data":0,"button":2,"control":"Up","mic":"CHECKSUM"}]
[{"model":"PowerSmart-Remote","id":56,"channel":0,"data":0,"button":2,"control":"Up","mic":"CHECKSUM"}]
```

In both directions model names the device, mic the integrity method,
id the unsigned 22-bit concatenation of channel (6), data (8) and Y (8).
Channel and data are the corresponding unsigned fields. For id below 64
both are necessarily zero. Button is the unsigned 2-bit command and control
its spelling in numerical order (Unknown, Down, Up, Stop). All numbers are
unitless integers with no rounding. I use lower-case keys as shown, including
data, and treat Y as the low byte of id. A, B, Y, fixed bytes, inverse copies
and the check are wire components. The brief specifies logical fields
without supplying a literal example JSON object.

## Reproduction and scope

I worked alone and offline inside the supplied Mimic export
`2e17f740fb854a58653172cb1c84a499c2916902`. I read the four required manuals.
The two LF-terminated fenced blocks in BRIEF5.md hashed to the stated
`b3a4386f4f25677eb282947a1dcccfc107cf892f88c5becc122be6146503895e`
and `5b3b6ff9104ee904f3b5f74c8ebb554928a55ad60f02b652cca67ba69d58f80b`.
Only that brief supplied device information. The wire description is
sufficient to construct the messages below. The independent JSON comparison
and hidden recordings remain with the organiser.

Python 3.12.14, supplied mimic.asm and mimic.sim.Sim, direct bus with store.
From the export root the commands are

```sh
export PYTHONPATH="$PWD/sw" PYTHONDONTWRITEBYTECODE=1
cd verif/heldout/runs5/power_smart
python3 -m mimic.asm power_smart.pio
python3 -m pytest -q -p no:cacheprovider test_power_smart.py
python3 -u test_power_smart.py
```

The assembler succeeded. The pytest invocation exited 1 with
`No module named pytest` (also absent with system Python). No download.
The last command runs the same seven plain test functions with assertions
enabled. All seven passed in 31.803 s wall time on the final run, including
the control comparisons. I also compared both mutated assemblies against
the original using mimic.asm.assemble. Only the words identified below changed.

Every test case and control uses a fresh chip, four machines with 32 words
each, 2,048 × 16-bit store. Both directions request and read back STORE_BANK
mask 0x0, all four selectors low. No store words used, no STORE_DATA reads,
no streams, addressed accesses, lookups or page swaps. Both CRC units remain
off. There is no CRC, parity or further byte check specified. Neither
PIN_MATCH, four-line FIFO mode, loopback, pad inversion, edge sync nor
the Ethernet line coder is used. PIO_COMPAT = 0 throughout, including
INPUT_STAGE = MEASURED = 0. All used dividers INT 1 FRAC 0. INPUT_SYNC_BYPASS
remains zero with two input clocks of latency. Each sm_init restarts its
machine and divider. One synchronous enable per direction. Unjoined
four-word FIFOs and 32-bit host words throughout.

## Send verdict pending

All three local traces matched in full, and the same pad comparison
rejected all three faulty traces. SHA-256 of UTF-8 `5:power_smart:i` for
decimal i = 0, 1, 2 as big-endian integers modulo 63 plus 1 yielded 55, 4,
56 without duplicates. The exact bytes below occur eight times per trace,
MSB first, without a separator. Each entry in the control column produced
the empty list `[]` locally. Each normal result is the corresponding complete
list declared above.

| i | id | Normal copy | Pairs | Last low µs | Faulty copy | Pairs | Last low µs |
|---|---|---|---:|---:|---|---:|---:|
| 0 | 55 | FD 80 00 37 AA 7F FF C7 | 448 | 50225 | FD 80 00 37 AA 7F FF C8 | 441 | 50000 |
| 1 | 4  | FD 80 00 04 AA 7F FF FA | 441 | 50000 | FD 80 00 04 AA 7F FF FB | 448 | 50225 |
| 2 | 56 | FD 80 00 38 AA 7F FF C6 | 441 | 50000 | FD 80 00 38 AA 7F FF C7 | 448 | 50225 |

SM0 compose uses 26 instructions. It takes one logical ID and builds
both words on chip. The high bit of the command goes above channel and
the low bit below data in AB. For the chosen command and channel/data,
AB = 8000 and its 16-bit complement is 7FFF. The last byte is the low
eight bits of ~Y minus one, equal to (254 − Y) mod 256. The loop pushes
16 words through TXLINK to SM1. Blocking while its queues fill is intentional.
The TX mutation replaces compose PC 10 `jmp y-- checked` (008B) with
`nop` (A042), preserving timing and making every check one too large.

SM1 modulate uses 13 instructions, left autopull at 32, OUT and SET on
pad 0 only. Count 511 down through zero. One bit takes 18 clocks at
TX_HZ = 40000. MOV writes the bit for nine clocks then its inverse for
nine including loop overhead. NOP balances the last OUT slot. SET drives
low indefinitely. The host makes 69 writes and one bank read in 177 setup
clocks, including the 39 instruction words, two instruction pointers, 24
initialisation writes, bank, compatibility, one ID and enable. There is
no further service or host-driven edge.

All six Sim traces keep all 11,418 clocks (285.45 ms). Zero-based clock
177 enables the initially low output and 202 begins the first high.
OE stays high from 177 to the end, every external input remains zero and
the released line is low. The eight copies occupy 9,216 clocks or
230,400 µs. The final 2,000 clocks add exactly 50,000 µs low. Nominal and
fastest TX demonstrated is 2,222.22… bit/s, 4,444.44… half-cells/s.
Edges at integer multiples of 25 µs need no rounding. The test compares
every output clock with independently expanded bytes, checks merged runs
(225 or 450 µs before final idle), pad enables, pair counts and bounds,
sync AAA6, both halves, every repeated byte, both complements, the sum
of Y and check modulo 256, and the decoded message.

## Receive verdict pending

All three locally generated eight-copy bursts matched the three declared
lists in order on fresh chips, including a high on the first recording
clock. With the same input and comparisons, the faulty program produced
`[]`, `[]`, `[]`. Each recording contains 44,864 clocks including the 50 ms
tail. Each run totals 45,578 clocks (284.8625 ms). Pad 0 OE and output were
zero throughout setup, recording and drain in all RX tests. The test bench
supplies synthetic signals through the pad callback. The driver touches
only the host API and Sim.run.

| Machine | Words | Processing |
|---|---:|---|
| SM0 windows | 32 | Recover half-cells from edges on pad 0, push sliding histories |
| SM1 manchester | 32 | Search every half in hunt mode for AAA6 and validate pairs |
| SM2 verify | 16 | Verify the entire second word and accept the first valid copy |
| SM3 fields | 26 | Extract and push channel, data, complete ID and button in order |

RX_HZ = 160000, 6.25 µs per clock, 36 clocks per nominal half-cell.
SM0 uses a 40-stall exact watchdog with vector 17 and dispatch via X.
Relative to an observed edge the first WAIT checks clocks 14 through 53.
A run still present at 54 clocks (337.5 µs) gives a second equal half.
The next WAIT begins at 60 on a mark and 61 on a space, ahead of the
nominal double width of 72. A continuing low beyond clock 100 breaks a
partial pair. The final low WAIT covers clocks 120 through 159. At 160
low clocks (1,000 µs) the timeout path clears IRQ4 and breaks pending
pairs in either phase. Normal watchdog firings and empty blocking pulls
are part of reception. These timings re-lock to transitions instead of
accumulating clock error over a copy.

TXLINK feeds each subsequent machine. AAA6 is exactly the eight Manchester
pairs for FD. SM1 dispatches on the low two bits of every second following
history. 01 gives 0, 10 gives 1, 00 and 11 abort. It pushes 24 then 32
bits. IRQ5 tracks a pending second word, so aborting that word sends a
zero partner which cannot match AA. SM2 reconstructs AA, bitwise inverse
AB and (~Y − 1) modulo 256 from the first word. One 32-bit comparison
covers all three requirements. It raises IRQ4 on acceptance and ignores
later copies until reset. The RX mutation changes verify PC 4 from
`set x, 10` (E02A) to `set x, 11` (E02B), requiring BB in place of AA.

SM3 inverts the verified word, yielding 55, A, B and (Y+1) modulo 256.
It decrements and uses the low eight bits to restore Y even when Y = 255.
With AB numbered from LSB 0, channel is bits 14..9, data 8..1 and button
the concatenation of bits 15 and 0. SM3 also joins channel, data and Y
itself. The host names four whole FIFO values, renders the command enum
as text and supplies the fixed model and integrity labels.

Setup costs 458 clocks including 24 settling clocks. There are 162 writes
(106 instruction words, four instruction pointers, 48 initialisation
writes plus one exact watchdog limit, bank, compatibility and enable)
and one bank read. Every 2,048 recording clocks, the final eight clocks
are four slots of rx_empty(3) followed by get(3) or one idle clock.
The remaining input clocks run in full. The fixed 256-clock (1.6 ms)
drain includes one final eight-clock readout. Thus the three normal
cases each use 22 groups, 88 status reads and four FIFO reads, controls
88 status reads and no FIFO reads. No host reads a linked queue.
A nominal copy alone takes 4,608 clocks. Four FIFO slots suffice for one
result between services. The timing contract uses the direct Sim bus.

## Additional RX results and retained failures

* With half widths 200, 212.5, 225, 237.5 and 250 µs, each burst had a
  different second copy. Ordered (id, channel, data, button, control) was
  (2864895,43,182,3,Stop) twice, (63,0,0,0,Unknown), (64,0,0,1,Down),
  (4194302,63,255,2,Up), all PowerSmart-Remote with CHECKSUM. Fastest
  uniform RX demonstrated was 2,500 bit/s. The biased, jittered run test
  with a prefix yielded (108443,1,167,1,Down).
* Flipping one bit of FD, AA, either inverse or check, then corrupting
  pairs to 00 and 11 across seven successive copies yielded `[]`. Adding
  a valid eighth yielded only (88,0,0,1,Down). Separate triple high,
  triple low and interrupted-frame tests each gave `[]`.
* With low gaps of 159, 160, 161 clocks the ID sequences were [40],
  [40,42], [40,42]. ID 40 is Up and 42 is Down, channel and data zero.
* An earlier 80 kHz polling prototype passed the initial six tests in
  17.100 s but split nominally 80-clock gaps late. For both tested phases
  with gaps 77 through 84, returning to ID 40 before each probe, it gave
  [40,40,40,40,40,40,82,40,83,40,84], missing 80 and 81. An intermediate
  80 kHz WAIT version passed the boundary test but failed
  test_fields_and_bursts with AssertionError. It gave IDs
  [2864895,63,64,4194302] instead of [2864895,2864895,63,64,4194302].
  The isolated first burst at 16 clocks per half returned `[]`, while
  widths 17 through 20 returned ID 2864895. Re-entering WAIT after 33
  or 34 clocks was too late for adjacent 32-clock runs. The delivered
  fixed 160 kHz version leaves room for the same operations and passed
  all cases, including these physical widths. No judge feedback used.

## Limits and hardware

No independent judge, real recordings, RF, SPI, RTL, silicon, or 40 MHz
check was run. No hardware-limit claim. The receiver targets the described
one- and two-half runs. It has finite edge resolution, no general noise
filter and one active candidate at a time. It does not backtrack through
a failed candidate for overlapping sync. The stress cases establish only
the tested tolerances. Real operation needs a suitable clock, a pulled-low
logic interface to an OOK modulator or demodulated receiver with compatible
levels and polarity, and verification of edge distortion and oscillator
tolerance. The SPI host would need its own service budget, for example
burst reads after checking available words. Direct register access timing
cannot be assumed over SPI. Recalculate watchdog and delay timing before
changing clocks.
