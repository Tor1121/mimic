# Regency fan · held-out round 5

I submit TX and RX separately for full judging. I make no subset claim or
hardware-limit claim. Both are locally demonstrated in simulation. Independent
acceptance is **pending** in both directions. I have no exact-decoder results
or results from real recordings. I used only the supplied description and
timing table for this device. I found no missing detail needed to construct
a complete send-profile message.

## TX · one speed command

I fixed command 2, speed 5 before testing. There is one message per call,
no separator or repeat. The observation about roughly eleven messages in a
burst describes independent messages. The send profile explicitly asks
for one. The only host data word is the logical channel.

For each i, interpret SHA-256 of the UTF-8 seed as an unsigned big-endian
integer, reduce modulo 15 and add 1. No duplicate was encountered.
Here are the complete expected readings in order, excluding time and protocol.

```text
5:regency_fan:0
[{"model":"Regency-Remote","channel":11,"mic":"CHECKSUM","fan_speed":"speed 5"}]
5:regency_fan:1
[{"model":"Regency-Remote","channel":7,"mic":"CHECKSUM","fan_speed":"speed 5"}]
5:regency_fan:2
[{"model":"Regency-Remote","channel":8,"mic":"CHECKSUM","fan_speed":"speed 5"}]
```

| i | Channel | Wire channel | Sum mod 16 | Chronological bits, grouped by field |
|---|---:|---:|---:|---|
| 0 | 11 | 4 | 11 | `0 0010 0100 10100000 1101` |
| 1 | 7 | 8 | 15 | `0 0001 0100 10100000 1111` |
| 2 | 8 | 7 | 14 | `0 1110 0100 10100000 0111` |

After a single zero, the four-bit complement of channel, four-bit command,
eight-bit value and four-bit checksum each travel LSB first. The checksum
covers the encoded channel, command, low value nibble and high value nibble.
The start bit and checksum itself are excluded. No further parity or CRC.
SM0 subtracts 7 (= 2 + 5 + 0) from the logical channel and complements the
result. Its low four bits equal the nibble sum modulo 16 even on underflow.
SM0 builds the packet last field first by left shifts. SM1 shifts it right.

TX_HZ = 250000. SM1 holds zero high for 145 ticks then low for 244,
and one high for 244 then low for 145. That gives exactly 580/976 and
976/580 µs with no edge rounding error. A cell takes 389 ticks or 1556 µs.
For each seed and control the complete trace has 20754 clocks, indexed
from zero. External inputs and other pad outputs remain zero. OE is zero
for 192 setup clocks and then exactly 1 to the end. The line starts low,
rises at 230, has 21 mark/space pairs and falls for the last time at
8254. The final low occupies exactly 12500 clocks (50000 µs), replacing
the ordinary space. The machine stays driving low. From enable, SM0
pushes on tick 33, the link transfers on 34, SM1 pulls on 35 and raises
the first mark on 39. For other channels with a short final mark SM0
adds 99 idle ticks before sending to keep the same finish time. Only
the three requested channels were judged locally.

**TX control.** SM0 PC 15 changes `set x, 5` (E025) to `set x, 4`
(E024), leaving the computed checksum unchanged. The transmitted value
becomes 4. The three sums should then be 10, 14 and 13, but the transmitted
checks remain 11, 15 and 14. The same local measurement checks OE,
every mark and space, length, start, all fields and integrity. Three
intended matches and three rejected controls. The observed control
messages in seed order were `[]`, `[]`, `[]` under that local comparison.

## RX · independent rows

RX_HZ = 80000. Pad 0 is always input. All output levels and enables
remain zero throughout setup, input and drain in the local tests.
Each valid row produces one dictionary, including repeated equal rows.
The output contract is as follows, with no scaling or rounding.

| Key | Meaning |
|---|---|
| model | `Regency-Remote` |
| channel | Integer obtained by undoing the four-bit complement |
| mic | `CHECKSUM` for a validated nibble sum |
| fan_speed | `stop` for command 1 and C0 hex, or `speed N` for command 2 and integer N from 1 through 7 |
| light_intensity | `N %` for command 4 and integer N from 0 through 99, in percent |
| light_delay | `off` or `on` for command 5 and 0 or 1 respectively |
| fan_direction | `clockwise` or `counter-clockwise` for command 6 and 07 or 83 hex respectively |

Only the applicable payload key is emitted. Command, raw value and check
nibble are wire fields represented by the payload and integrity label.
No timestamp or protocol number.

1. SM0 times high pulses from synchronized rising edges. It probes every
   two clocks up to the decision at clock 62 (775 µs, the nearest tick to
   the 778 µs midpoint). A high still present gives 1. A fall before
   that gives 0. It waits out a long mark and shifts one bit per pulse.
   The falling-edge observation precedes the next WAIT by five clocks
   on either normal path. The exact watchdog fires on stalled tick 636,
   about 640 clocks or 8000 µs after the fall. Short marks can have a
   one-clock polling uncertainty. The 14000 µs reset also leaves the
   machine ready for a new independent row. There is no cross-row state
   needing a second reset. A timeout emits only if the counter reached
   exactly zero after 21 highs. Idle timeouts produce nothing.
2. SM1 drops the 11 vacant bits of the right-shifted word, requires the
   leading zero, and preserves the rest. Starting from all ones it
   decrements once per unit of each of the next four nibbles. At OUT
   count 28 it complements and truncates the accumulator and compares
   it with the final nibble. It also requires C0 for command 1.
3. SM2 rejects unknown commands and checks the ranges for 2, 4 and 5.
   For intensity, shifting right twice and testing against 24 includes
   99 and excludes 100.
4. SM3 checks both allowed direction codes. Only after all checks does it
   push three separate integers, value, command and logical channel.
   The host translates these into the requested names, units and text.
   The host sees no durations, bits, packed frames or checksum data.

**RX control.** SM3 PC 23 changes `mov osr, !x` (A0E9) to
`mov osr, x` (A0E1). Every four-bit channel then remains inverted, so
even repeats differ. On the three independently constructed local speed
messages the normal readings exactly matched the three TX expectations.
The same comparison rejected each mutated list. Actual control output in order:

```text
[{"model":"Regency-Remote","channel":4,"mic":"CHECKSUM","fan_speed":"speed 5"}]
[{"model":"Regency-Remote","channel":8,"mic":"CHECKSUM","fan_speed":"speed 5"}]
[{"model":"Regency-Remote","channel":7,"mic":"CHECKSUM","fan_speed":"speed 5"}]
```

The additional synthetic checks recovered eleven consecutive speed-7
messages with ±105 µs mark variations, both direction and delay values,
stop, speed 1, and intensities 0 and 99 with 9000 µs inter-row gaps.
Two intensity-57 readings survived around sixteen rejected rows covering
length, leader, checksum and command/value errors. The stimulus rounds
cumulative edge times to the nearest clock, half up. The receiver relies
on distinguishable high widths and low gaps. It does not attempt analog
noise filtering, enforce an unspecified absolute pulse tolerance or
recover an embedded frame inside a longer row.

## Resources, host traffic and timing

| Direction | SM0 | SM1 | SM2 | SM3 | Total words |
|---|---|---|---|---|---:|
| TX | packet 24 | pulses 20 | off | off | 44 |
| RX | capture 20 | check_sum 28 | ranges 29 | fields 26 | 103 |

Each program fits its own 32 words. Both use fresh four-machine Sim with
the full 2048 × 16 store. The accepted STORE_BANK mask is 0x0 in both
directions, verified by store_banks(). Zero store data words used, no
STORE_PTR or STORE_DATA accesses, addressed writes, lookups, streams or
page swaps. No CRC units, line coder, PIN_MATCH, loopback, FIFO joins,
four-line FIFO transfers, automatic pull or push. PIO_COMPAT = 0,
INPUT_SYNC_BYPASS = 0 (two-stage synchronizer), INPUT_STAGE = 0,
MEASURED = 0. All enabled dividers INT 1, FRAC 0. Ordinary four-word
FIFOs, 32-bit host width. TXLINK feeds each enabled machine after SM0
from its predecessor. Direct register bus, no SPI timing simulation.

* TX setup takes 74 register writes and one read including one channel
  put and synchronous enable. No service during transmission or final idle.
* RX setup takes 159 writes and one read including the watchdog limit.
  Four extra clocks enter WAIT, giving 429 clocks before the recording.
  Each full 512-clock block ends with a seven-clock service window. One
  FLEVEL read is followed by six idle clocks or three rx_empty/get pairs
  for one complete output. No other consumer competes for SM3. A partial
  final block runs silently. Fixed drain is four further blocks including
  readout, 2048 clocks (25.6 ms). Thus after arm the total is exactly
  cycles + 2048. For N readings the host reads floor(cycles/512) + 4 + 6N
  registers after arm. Each local seed uses 6568 input clocks and 22
  such reads. The gap, processing (under 300 clocks per valid row) and
  next service fit within drain. The host never times or drives RX edges.

The demonstrated nominal rate is 1,000,000/1556 ≈ 642.67 cells/s in both
directions. No overclock trial or 40 MHz check. Physical use needs the
corresponding stable clock, a low pull on released pad 0, level-compatible
OOK modulation or demodulation hardware and a host fast enough to drain
three fields per row. The direct bus service budget would need adapting
for real SPI. No physical, RF, RTL or board verification is claimed.

## Reproduction and retained failures

Frozen export 2e17f740fb854a58653172cb1c84a499c2916902. CPython 3.12.14,
project mimic.asm and mimic.sim from that export. Commands from mimic/:

```sh
cd verif/heldout/runs5/regency_fan
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=../../../../sw
python3 -m mimic.asm regency_fan.pio -f hex
python3 test_regency_fan.py
python3 -m unittest -v test_regency_fan
```

The five pytest-collectable unittest cases passed in both local runs
(22.697 s and 20.398 s). With pytest installed the command is
`python3 -m pytest -q -p no:cacheprovider test_regency_fan.py`.
Both local version probes failed with `No module named pytest`. I did
not install packages or run pytest itself.

One early smoke test replayed the 250 kHz TX sample array one sample
per 80 kHz RX clock, also feeding the array during setup. It returned
`[]` for channel 11. This stretched even short marks beyond the long-bit
decision. Replaying after idle setup with 6641 samples at the RX rate
from the same 20754 TX clocks returned
`[{"model":"Regency-Remote","channel":11,"mic":"CHECKSUM","fan_speed":"speed 5"}]`.
The submitted RX tests use separately constructed inputs. Neither
mutation relies on an exception, skipped test or missing judge.

Elapsed work from unpacking to packaging was about seven minutes
(02:42:59 to approximately 02:50 UTC on the simulation host).
