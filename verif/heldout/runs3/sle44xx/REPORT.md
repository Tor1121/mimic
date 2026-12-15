# SLE44xx at 50 kHz

**Claim — Speaks it** as the interface device (IFD) in the
[07.95 data sheet](https://www.mikrocontroller.net/attachment/316/sle4432_0795.pdf).
The reader sends all seven command formats in tables 1 and 2, receives the
answer to reset and outgoing bytes, and clocks processing until the card
releases I/O. The pinned decoder recovered three seeded exchanges on
Mimic's pads. The same comparison rejected a broken reader and a broken
card. The second role is a partial SLE 4432 implemented on the same chip.
The claim covers the serial protocol of the two parts in the sheet.

## Reproduce

From the repository root with Python 3.9+, pytest, sigrok-cli and an
unmodified checkout of libsigrokdecode at
`71f451443029322d57376214c330b518efd84f88` available, set
`SIGROKDECODE_DIR` to that checkout's `decoders` directory and run

```sh
PYTHONPATH=sw:sw/tests python3 -m pytest -qs verif/heldout/runs3/sle44xx/test_sle44xx.py
```

I used sigrok-cli 0.7.2 with the 0.5.3 runtime and the pinned decoder
directory first on its search path. The test prints every selected
annotation. I also compared the assembled words of all six programs
with the SDK's pioasm. They agree.

## Machines and timing

| Machine | Program | Instructions | Use |
| --- | --- | ---: | --- |
| 0 | sle_ifd | 32 | Reader, independent of the store |
| 1 | sle_card | 32 | Reset and command dispatch, page 24 |
| 1 | sle_read | 25 | ATR and outgoing data, page 25 |
| 1 | sle_update | 21 | Protection check and pending write, page 26 |
| 1 | sle_compare | 25 | Select processing time, page 27 |
| 1 | sle_busy | 7 | Busy signal and commit, page 28 |

Two machines together, 32 words resident per machine at most. The card
swaps its own program via SET on virtual pins 27–31. Neither role uses
PIN_MATCH or the host's four data lines.

The reader drives CLK on pad 1 and RST on 2. For the two-machine bench
the card uses those same inputs. Pad 3 (reader) and pad 0 (card) share
I/O with a pull-up. Both latches are zero. A direction bit of one sinks
the line. The bench resolves the actual enables every 25 ns, feeds the
levels back to Sim and gives sigrok RST, CLK and resolved I/O at 40 MHz.
There is no generated reply in the seeded tests.

* The reader divides 40 MHz by 50. Eight ticks per half cycle give 10 µs
  high and 10 µs low, **50 kHz** or 50 kbit/s during data, the maximum
  in §3.2.4. RST is high for 30 µs around pulse 0. Its falling edge
  launches bit 0, then 32 more pulses sample the four bytes and release
  I/O (figures 2 and 14).
* Start and stop are 5 µs into their high phases. Each of 24 command
  bits goes out LSB first 1.25 µs after CLK falls. The extra pulse
  carries stop and its falling edge starts the response. There are
  8 × (256 − address) + 1 falling edges for a complete main read,
  including that first edge. A shortened main read instead pulses RST
  for 10 µs with CLK low (§2.6).
* During processing the reader tests I/O 5 µs after each falling edge
  and supplies uninterrupted clocks while low, with a timeout for a
  stuck line. The host passes two FIFO words per command and drains
  one word per received byte plus completion. It must keep up with
  one byte per 160 µs during long reads. Direct-bus polling leaves
  idle clocks for the store, since a host access takes priority.

## Answering with the store

SM1 runs at 40 MHz. Its lookups use words 0–255 as one byte each of main
memory, 256–511 to classify the bit transitions in an old/new nibble
pair, 512–767 for control-byte dispatch, 928–943 to combine the two
nibble results into a busy count, and 944–947 for protection data.
Program pages occupy 768–927. The stop-to-falling-edge interval of
200 chip clocks leaves time for a 100-clock page swap. The card
fetches each output byte by address. The tests check transitions
against the 2.5 µs data-valid limit and check which side drives.

For an update, a 0 to 1 transition requires erase, a 1 to 0 requires
write (§2.1). The card counts clocks and commits the new byte with an
addressed store write at completion. The host checks all 256 words
afterward. All 32 protectable bytes are already protected in this
image. An update to one or a repeated protection write releases I/O
on clock 2 and leaves memory alone.

## Decoder evidence

Seed `0x44324442` supplies three images and new bytes. The first four
bytes use figure 13. Each old byte is set to force the indicated case.
Here are the byte annotations grouped in wire order. Each command
has `Start`, three `Command` bytes and `Stop`.

| Case | Read main | Outgoing data before | Update main | Outgoing data on repeating the read |
| --- | --- | --- | --- | --- |
| Both | 30 fa 00 | ee cd 48 27 19 56 | 38 fa 11 | 11 cd 48 27 19 56 |
| Erase only | 30 ff 00 | 00 | 38 ff 86 | 86 |
| Write only | 30 fc 00 | ff 13 61 a9 | 38 fc 0d | 0d 13 61 a9 |

All three began with `Reset`, four `Answer To Reset` bytes
`a2 13 10 91`, and `34 00 00` returning `00 00 00 00`.
The processing annotations were

```
Processing: 5.08 ms, 256 clocks, I/O 1
Processing: 2.46 ms, 125 clocks, I/O 1
Processing: 2.46 ms, 125 clocks, I/O 1
```

**Count discrepancy.** Figures 7 and 8 number pulses 0 through 254
or 0 through 123. The test independently counts 255 or 124 falling
edges on CLK and checks the reader's count. Elapsed time between the
first and last is 254 or 123 periods. Sigrok's displayed time agrees
and its displayed count is one higher in each case. I used the
figures' pulse counts, including for the single pass where the sheet
also gives a nominal 2.5 ms. Protected commands `38 01 00` and
`3c 01 13` both gave `Processing: 0.04 ms, 4 clocks, I/O 1`.

In the negative tests a two-bit OUT in the reader turned `30 fa 00`
into `c4 f0 ff`. Omitting inversion in the card gave ATR
`5d ec ef 6e` and data `11 32 b7 d8 e6 a9`. Both still yielded
decoded bytes and failed the same content comparison.

## Scope

The additional Sim SPI test uses the reader alone with scripted card
inputs. Sigrok reported `31 00 00` with `07 00 00 00`, `39 00 06`,
and `33 01 12`, `33 02 34`, `33 03 56`. This exercises the extra
4442 formats. It does not verify a PSC. A separate pad check in that
test ends a read after two bytes with Break.

The answering program expects well-framed commands and reset at idle.
It lacks asynchronous abort, malformed command recovery, programming
fresh protection bits and 4442 security state. It assigns three pulses
to unchanged data, for which I found no count in §2.3.3. More program
logic and state would be needed for those cases. I found no evidence
of a missing instruction. Persistent storage across power loss would
require nonvolatile backing. This is a digital simulation. A physical
interface would need a pull-up and compatible levels for the 5 V card
(§3.2), and its rise and fall times would need measuring.

I also ran a full read from address 0 on the first seeded image and
checked the 256 returned bytes and sigrok annotations. The seven run
tests and ten round-registration and frozen-chip checks passed.
Elapsed time was about 12 minutes from checkout through verification,
plus about two minutes for the environment to start.
