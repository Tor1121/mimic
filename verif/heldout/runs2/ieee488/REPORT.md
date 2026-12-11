# IEEE 488 / GPIB (sigrok decoder `ieee488`): report of the run

Started 2026-12-11 22:05:21 UTC (`date -u` at the first command).
Ended 2026-12-11 22:26:52 UTC (`date -u` after the last run of the tests).

Specification used: Keithley, "Series 500 GPIB IEEE Controller" manual,
501-904-01 Rev. C, chapter 7 "IEEE 488 Primer", read from the address in
`verif/heldout/specs2.tsv` with the web tool (four questions to it; it
answers in summaries with short quotations, not with the page itself).
Nothing else about the protocol was read. The decoder's source was not
read; the decoder was run.

## Verdict: speaks it

For three contents drawn from one seed (86, 96 and 91 bytes: command
groups with ATN, data messages of 1 to 23 random bytes with and without
EOI, parallel polls), the unmodified decoder at the pinned commit reads
the chip's pads from the reference model and reports what was sent:

- every byte, with the mark that it was a command (ATN) or data,
- `EOI` after exactly the bytes sent with it,
- every parallel poll with the line that answered,
- no warning,
- its binary output "Talker bytes" equal to the data sent, byte for byte,
- its names for the commands equal to the list sent.

Three programs made wrong on purpose are not accepted by the decoder, and
a fourth is accepted by the decoder and refused by the bench's device (see
"What the judge does not judge").

`cd sw && python3 -m pytest -q ../verif/heldout/runs2/ieee488/test_ieee488.py`
runs 24 tests, all passing, in about 45 seconds.
`sw/tests/test_heldout_2.py` (the frozen files' hashes) passes; nothing
outside `verif/heldout/runs2/ieee488/` was changed.

## What was built

The bus is sixteen lines, all active low. The chip is one device on it.

| Pads | Lines | How |
| --- | --- | --- |
| 0..7 (bidirectional) | DIO1..DIO8 | The pad latches stay 0 and the program writes the *directions*: a 1 bit pulls its line low, a 0 bit lets it go. That is the bus's own logic, so a byte is written true, and a device that sends 0 or nothing is off the lines |
| 8..11 | EOI, ATN, IFC, REN | `PAD_OUT_INV`: a 1 written is a line asserted; after that one register write every line is let go |
| 12 | DAV | side-set of the source |
| 13, 14 | NRFD, NDAC | side-set of the acceptor |
| 15 | SRQ | the host sets or reads it; no program |

Each line on pads 8..15 is read back on the input pad of the same number.
All sixteen output pads are taken.

Four programs in `ieee488.pio`, 57 instructions together:

| Program | Instructions | Machine | What it is |
| --- | --- | --- | --- |
| `gpib_source` | 9 | 0 | The source handshake: a Talker's data and a Controller's commands. Sets EOI, ATN, IFC, REN, puts the byte on the lines, waits for NDAC asserted and NRFD let go, asserts DAV until NDAC is let go |
| `gpib_acceptor` | 6 | 1 | The acceptor handshake: takes every byte with EOI and ATN into the RX FIFO. NDAC is held until the byte is in the FIFO, so a full FIFO holds the Talker and a slow host loses nothing |
| `gpib_device` | 29 | 1, in place of the acceptor | An instrument with an address: on the bus for every command, and for data only while addressed to listen. It finds its own listen address and Unlisten among the commands by itself |
| `gpib_ppoll` | 13 | 2 | An instrument's answer to a parallel poll: pulls its one data line while EOI and ATN are both asserted |

A Controller takes two machines and 15 instructions; an instrument three
machines and 51. Machine 3 is never used.

`driver.py` is the host: `command`, `send`, `release`, `listen`,
`receive`, `parallel_poll`, `interface_clear`, `remote`, `srq`,
`request_service`, `instrument`, `poll_answer`, and the two store calls
below. Chip settings used beside the ordinary ones: `PAD_OUT_INV`,
`PAD_IN_INV`, `HOSTW` (two bytes per FIFO word), the `PINS` register (the
host reads a poll's answer, ATN and SRQ there). Not used: watchdog, CRC,
coder, FIFO links, pages, looking up, the four data lines of the host
port.

`gpib_peer.py` is the bench's side of the bus: a device that listens or
talks, written from the same primer.

## The store

Used, and not needed to speak the protocol. The handshake has no clock, so
a slow host only makes the bus slow, never wrong. The store is what makes
it fast behind SPI:

- **Sending** (`send_from_store`): a message's FIFO words are written to
  the store and streamed to the source's TX FIFO (`STREAM_TX`). The
  source's word was laid out for this: two words of at most 16 bits per
  byte, because a stream's word is 16 bits given twice. My first layout,
  one word of 21 bits, could not have been streamed.
- **Receiving** (`receive_to_store`): `STREAM_RX` empties the acceptor's
  RX FIFO into the store (byte, EOI, ATN in one word); the host reads the
  message afterwards.

| Over SPI (`Sim(spi=True)`), Listener or Talker answering in one clock | Clocks a byte | Bytes a second at 40 MHz |
| --- | --- | --- |
| Sending, fed by the host | 1,088 | 36,800 |
| Sending, from the store | 14 | 2,860,000 |
| Receiving, taken by the host | 521 | 76,800 |
| Receiving, into the store | 12 | 3,330,000 |

A stream is at most 1,023 words, so a message from the store is at most
511 bytes; a longer one goes in pieces, with a pause between them that
the handshake absorbs.

One thing about the bench, not the chip: on the model's direct bus a host
can ask in every clock, and the store, which yields to the host, then
never gets a word through. A driver loop that polled without a pause
stopped the stream dead. Over SPI this cannot happen; the driver's waits
now leave six clocks between two questions.

## The fastest rate shown

At a 40 MHz chip clock, one tick a clock:

- **2.86 million bytes a second** (a byte every 14 clocks) from the source
  to a Listener that answers each edge in the next clock. This is the
  chip's own share of a handshake that has no clock: every answer of the
  other side comes on top.
- **2.0 million bytes a second** (20 clocks) from the chip's source to the
  chip's own acceptor over the wires.
- The byte is on the lines 4 ticks (100 ns) before DAV, and stays 4 ticks
  after DAV is let go. The primer names no times at all, so these are
  only what the program takes. The bus's own standard has times; they
  were not in what I was given, and the clock divider is where they go:
  with `div=16` the byte is on the lines 1.6 us before DAV and a byte
  takes 160 clocks (250,000 a second). `test_the_times_of_the_source_are_ticks`
  shows both.

## What the decoder printed

A short exchange (IFC, REN, a listen address with a secondary, a message
with EOI, a parallel poll answered on DIO4, three commands), every
annotation class, as printed:

```
ieee488-1: /3f
ieee488-1: Unlisten
ieee488-1: /25
ieee488-1: Listen 5
ieee488-1: /62
ieee488-1: Secondary 2
ieee488-1: 46
ieee488-1: F
ieee488-1: 31
ieee488-1: 1
ieee488-1: 58
ieee488-1: X
ieee488-1: 0d
ieee488-1: [CR]
ieee488-1: 0a
ieee488-1: [LF]
ieee488-1: EOI
ieee488-1: F1X[CR][LF]
ieee488-1: EOI
ieee488-1: PPOLL DIO4
ieee488-1: /5f
ieee488-1: Untalk
ieee488-1: /3f
ieee488-1: Unlisten
ieee488-1: /08
ieee488-1: Global Execute Trigger
```

(It printed nothing for IFC or REN in this exchange; the test looks at
those wires itself. SRQ was tested on the wires and not given to the
decoder.)

The first lines of the three contents (bytes and EOI only), from the test:

```
content 0: /3f /2f /72 /14 6c dc 69 f7 6e /3f /37 /05 26 9b 87 b5
content 1: /3f /21 /01 /5f /57 87 0a 1a 5d 7e f6 ed 7a 7d 05 b4
content 2: /3f /32 /08 83 ec 10 55 0d 21 51 13 b3 ce da 88 ba
```

And for the programs made wrong (content 0; right is the first line above):

```
seven data lines:       /3f /2f /72 /14 6c 5c 69 77 6e /3f /37 /05     (dc -> 5c, f7 -> 77)
no management lines:    3f 2f 72 14 6c dc 69 f7 6e 00 3f 37            (no command is a command)
valid too early:        /3f /2f /72 /14 6c dc 69 f7 6e 00 /3f /37      (a byte that was never sent)
does not wait for NDAC: /3f /2f /72 /14 6c dc 69 f7 6e /3f /37 /05     (accepted: see below)
```

## What the judge does not judge

Found by running it, and it bounds the claim:

1. **It does not look at NRFD and NDAC.** A source that asserts DAV for
   one tick and never waits for the Listener is read by the decoder
   without complaint; an analyser takes the lines at DAV's edge. So the
   verdict's sentence is true of the bytes, ATN, EOI and the polls. That
   the handshake is *kept*, in both directions, is shown only against
   `gpib_peer.py`, a device I wrote from the same primer: it pulls NRFD
   and NDAC with delays of 1 to 12 clocks drawn from a seed, records
   every change of the lines while DAV is asserted and every DAV out of
   turn, and it refuses that program (bytes missing, violations listed).
   This is the weak point of the run: program and peer have one author
   and one reading of the primer.
2. **It reports an EOI and the text of a message only when something
   follows.** With EOI left asserted after the last byte it printed no
   EOI at all. That was my driver's fault, not the judge's: the primer
   says EOI is asserted *during the transfer of the last byte*, and the
   driver now lets it go when that byte is accepted. Each content also
   ends with the Controller's Untalk and Unlisten, after which the decoder
   has printed everything; without a last command, a last message
   *without* EOI stays in the decoder.
3. **A poll's own EOI.** When the last byte before a parallel poll was
   sent with EOI, the decoder prints `EOI` for the poll as well, over the
   same samples as its `PPOLL` line. The test drops an `EOI` that has a
   poll's samples and no other.
4. **Two names.** The decoder says "Global Execute Trigger" and "Local
   Lock Out"; the primer says Group Execute Trigger and Local Lockout.
   The test's table has the decoder's words and says so.

One thing the judge caught: my first parallel poll asserted EOI and ATN
with the last byte still on the data lines, and the decoder printed
`PPOLL DIO2 DIO3 DIO4 DIO5 DIO6 DIO8`. The driver now lets the data lines
go first.

## What the specification left open, and how it was filled

- **The end of the handshake.** The primer says when the Talker asserts
  DAV (NRFD let go *and* NDAC asserted) and that NDAC goes high when the
  slowest Listener has accepted. As far as the tool showed it, it does
  not say when DAV is let go or what a Listener does then. I took the
  only order its two conditions allow: DAV is held until NDAC is let go;
  then DAV is let go; the Listener then asserts NDAC again and after that
  lets NRFD go, so that both conditions hold before the next byte. I
  cannot claim not to know that this is also how the bus is usually
  described; it is derived here from the primer's sentences.
- **UNL and UNT.** In the copy the tool reads, the hex codes of Unlisten
  and Untalk in 7.7 are garbled by the scan ("(S3P)", "65F)"), and the
  address groups are printed as "the 3 most significant bits 011" and
  "101". I took the bit patterns of the same manual's table 6.2.3, which
  is outside chapter 7: UNL x0111111, UNT x1011111. So a listen address
  is 0x20 + address, a talk address 0x40 + address, UNL 0x3F, UNT 0x5F.
  The decoder's names agree for all 31 addresses of both groups.
- **Times.** None in the primer; see "The fastest rate shown".
- **Logic levels.** "Active low" is all the primer says. Whether the
  drivers are open-collector is not in chapter 7; the program pulls low
  or lets go on the data lines, which is right either way.

## The second role

Tried, in three steps, all passing.

1. **The chip listens** (`gpib_acceptor`): a Talker and Controller on the
   bench says three seeded contents (commands and data, EOI); what the
   host reads from the RX FIFO is what was said, and the decoder reports
   the same from the wires. A host that does not read holds the Talker at
   the fifth byte with NDAC asserted, and nothing is lost.
2. **The Controller's own listening**: a serial poll (Unlisten, Serial
   Poll Enable, a talk address; ATN and the data lines let go; one status
   byte heard; Serial Poll Disable, Untalk). Decoder: `/3f /18 /51 45 /19 /5f`.
3. **The chip as an instrument** (`gpib_device`, `gpib_ppoll`): three
   devices on the wires. The Controller sends a message to another
   Listener; the chip takes the commands (it pulls NDAC 3 clocks after
   ATN) and is off the bus for that data: in every clock of that message
   in which ATN had been let go for 12 clocks it pulls neither NRFD nor
   NDAC, although the message ends with bytes equal to Unlisten and to
   its own listen address. Then it is addressed, hears the question, is
   addressed to talk and answers the other Listener. Three seeds, each
   with its own addresses and bytes; the decoder reports the whole
   exchange. It answers a parallel poll on its line 9 clocks after EOI
   and ATN, by itself, and its own talking over the same pads is not
   disturbed. SRQ is shown both ways.

The instrument's programs have no test of their own with a program made
wrong; the four wrong programs are all of the source.

## What I could not do, and what the chip would have needed

Nothing stopped the protocol. These are the limits of what was made:

- **A Talker that the Controller interrupts.** `gpib_source` does not
  watch ATN. If the Controller asserts ATN while the chip is in the
  middle of a message, the host has to stop the source, and it is
  hundreds of clocks away. A machine can test one pin with `jmp pin` and
  wait on one pin; "wait for NDAC *or* ATN" needs a loop that reads all
  the pins and takes them apart (as `gpib_device` does for "DAV or ATN":
  four instructions, and up to six clocks late). A wait on either of two
  pins would have made both programs shorter and the source safe. The
  watchdog is an "or" of that kind, but it has one vector for all the
  waits of a program, and both programs wait in more than one place.
- **IFC as an instrument.** `gpib_device` keeps its "addressed" state in
  where it is in the program. Interface Clear should take it back to
  "not addressed" at once; here the host has to see IFC in `PINS` and
  restart the machine. Same missing piece.
- **Secondary addresses** are passed to the host as commands; the
  instrument's program compares the primary address only. There were
  three instructions to spare in its memory, not enough for it.
- **Take Control (TCT)** is sent and decoded as a command; handing the
  Controller's role over and back was not played.
- **Electrically.** Pads 8..15 are an output pad and a separate input pad
  each, driven both ways, and nothing here says what current a pad
  sinks. A GPIB port needs bus drivers between the chip and the
  connector: for the eight lines on pads 8..15 one that pulls low or
  lets go, with the line fed back to the input pad. In the bench the
  wires are wired-AND of what the chip and the devices drive, which is
  what such drivers make of it. This was not tested beyond the model.
- **All sixteen output pads are in use.** A chip that speaks GPIB speaks
  nothing else at the same time.
- **Not run:** the Verilog. Everything here is the reference model, as
  the brief asks.

## Time

22:05:21 to 22:26:52 UTC by `date -u`, inside the 90 minutes. No message
from the organising session was needed. The file-writing tool refused
`REPORT.md` and it was written with a shell command, as the assignment
allows.
