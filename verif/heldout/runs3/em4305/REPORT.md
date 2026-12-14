# EM4305

**Speaks it** for the reader's forward link. One machine drives the
gated carrier for all five commands. The pinned judge recovered the
three seeded Write Word frames, including the addresses, all 32 data
bits and their parity, and refused the deliberately wrong program.
The second role is narrower. A tag can answer a matching Read Word
request in reader-talk-first mode.

## From the data sheet to the pad

I used the [supplied text](https://dtsheet.com/doc/1423916/em4205-em4305-data-sheet),
EM4205-EM4305 v4.0 (22-Oct-13), pp. 8–11, Tables 11–12 and Figs. 10–12.
Pad 12 drives a square carrier when the field is on and stays low when
it is off. The MOD input in Fig. 10 has the opposite sense and controls
an external carrier generator. Here the program generates the carrier
itself. The field runs for 4 ms before the command (typical power-up
3.3 ms, Table 4).

The first stop omits 55 RF periods. A sync zero follows. A one is 32
periods on, a zero 18 on and 14 off. I used the nominal 32-period bit
throughout. The sheet also suggests longer stops for high-Q coils.
The driver queues the count and bits in one or two FIFO words, then
raises IRQ flag 0. The PIO loop takes two ticks per RF period. Its
conditional pull takes one tick whether it refills or not. The carrier
runs continuously after the frame. The host must leave time for the
tag to finish before issuing another command.

| Program | Instructions | Machine and job |
| --- | ---: | --- |
| `em4305_reader` | 25 | SM0, carrier and commands |
| `em4305_tag` | 29 | SM1, detect a Read Word and drive load control |
| `em4305_receive` | 10 | SM2, return the Manchester answer to the host |

The command test uses SM0 alone. The round trip uses all three. No
store, lookup, addressed store write, `PIN_MATCH` or four-line host
transfer. The host handles packing and parity. Both assemblers
(`mimic.asm` and Pico `pioasm`) gave the same 64 instruction words.

At **40 MHz**, divider 160 gives a 125 kHz field and 3,906.25 bit/s.
The fastest tested write used divider 134, a 149,253.73 Hz field
(40 MHz / 268) and **4,664.18 bit/s** before framing overhead.
Both have integral half cycles. These are model results. A physical
reader still needs a power stage, coil and receive front end.

## What sigrok reported

I ran the unmodified decoder at
`71f451443029322d57376214c330b518efd84f88` on `Sim.wave(12)` at one
sample per chip clock. I used its public options `coilfreq` rounded to
Hz, `em4100_decode=off` for ordinary user words, and
`w_zero_on_min=14`. With the default minimum of 15 the decoder missed
zeros following ones on this square carrier. Changing the option leaves
the transmitted bursts at 18 periods. The test independently compares
every clock of the pad with the specified carrier, stops, and bits.

Seed 4305, Python `random.Random`. Each row printed `First field stop`,
57 bit annotations, `Write mode exit`, `Logic zero`, `Command`,
`Address`, `Data`, `Write word`, six `Row parity OK` annotations,
`Zero bits`, `Column parity OK` and `Stop bit`, with these fields.

| Sent word (hex) | Address annotation | Four Data annotations (hex) |
| --- | --- | --- |
| FE0D80BD | Addr: 11 | BD, 1, B0, 7F |
| 77BA6E83 | Addr: 7 | C1, 76, 5D, EE |
| 4D9FAA98 | Addr: 13 | 19, 55, F9, B2 |

Sigrok displays D0 at the left of the first byte. The test reverses
each displayed byte and assembles the four bytes least significant
first. It also checks the entire chronological bit string against a
separate construction from the tables. The faster run repeated row one.
Replacing `jmp y-- send_one` by `jmp !y send_one` in the assembled
source reversed the symbols. The same judge saw the first stop, bits
starting `11010` instead of `00101`, and the exit, with no Write Word.

The other command checks use a 1 MHz model clock and divider 4,
preserving the 125 kHz RF and all real durations. The judge printed
`Login` (E6 A2 2C 48), `Protect` (0 1A 0 0) and `Disable` (FF FF FF FF).
For Read Word 6 it gave all twelve bits `010010110000` between the stop
and exit, with no field labels. A final one merges into continuous field
and can be absent from its bit annotations, as seen for address 7.
The program sends the full bit in either case.

## Answering and receiving

At 40 MHz the bench wires pad 12 to input 0 and pad 13 to input 1.
The tag's watchdog detects 32 RF periods without carrier, then the tag
synchronizes on its return. It samples at 24.25 periods into each bit
and compares all 12 request bits against a preloaded Read Word. It
stays quiet for address 6 and answers address 7 without host action.
I used Table 4's typical 586 µs processing pause as a nominal target
for this Manchester example (the table specifies RF/32 bi-phase).
The test allows input synchronization and one 2 µs sampling tick.

The test checks pad 13 against `00001010` plus the Table 12 data,
encoded RF/32 Manchester with no delayed ON (Fig. 14). The receive
machine samples the second halves and pushes 32 + 21 bits. The host
checks the preamble, parity and stop and recovers `77BA6E83`.
This reply check is independent of sigrok.

This is a one-shot, preloaded answer under a common clock. It assumes a
quiet return link, clean carrier edges and a successful read. I did
not implement the tag's memory and protection state, default continuous
readout, other reply encodings, error replies or clock recovery. A full
tag would need persistent memory, command handling and an RF interface.
This run found no instruction or resource limit that proves the
remaining digital functions cannot fit.

## Reproduce

From the repository root with pytest and sigrok-cli installed, point
`SIGROKDECODE_DIR` at the pinned libsigrokdecode checkout. The system
package alone may carry a different revision.

```sh
export SIGROKDECODE_DIR=/path/to/libsigrokdecode/decoders
PYTHONPATH=sw:sw/tests python3 -m pytest -q -s verif/heldout/runs3/em4305/test_em4305.py
```

All ten run tests passed, as did the ten checks in
`sw/tests/test_heldout_3.py`. Base commit `6051781`. Elapsed time
about 15 minutes including roughly three minutes of environment startup.
