# Maple bus (sigrok `maple_bus`): report

Started: Fri Dec 11 22:05:22 UTC 2026 (the first command's `date -u`).
Ended: Fri Dec 11 22:34:59 UTC 2026.

## Verdict: Speaks it

For data packets in both directions and both roles, and for the reset
sequence. One thing the article describes is not done: the light gun's
beam detection sequence (see "What is not done"). If that sequence is
counted as part of the protocol, read this row as "Speaks part of it:
everything but the light gun sequence".

Why "Speaks it":

- sigrok's `maple_bus` decoder (the round's decoders, unmodified, run with
  `sdcka=0:sdckb=1` on one sample a chip clock, 40 MHz) reads the two pads
  from the reference model and reports, field by field, the bytes the test
  sent, with "Start pattern" and "End pattern" around every packet and no
  warning, for three contents drawn from seed 20261211 (three packets
  each, payloads of 0 to 8 words).
- Four programs made wrong on purpose, and the right program told to make
  a wrong start pattern, are not accepted.
- The second role exists and was done: a second modelled chip in a
  peripheral's place hears the first chip's request off the wires and
  answers; sigrok reads request and answer off the one pair of wires.

37 tests, 48 s: `cd sw && python3 -m pytest -q ../verif/heldout/runs2/maple_bus/test_maple_bus.py`.

## The specification, and how much of it I had

https://dreamcast.wiki/Maple_bus, read with the page-fetching tool, three
times. The tool does not hand over the page: it answers questions about
it, from a stored copy it says it retrieved on 2026-12-11 at 15:27 UTC. I
asked for the signal sections sentence by sentence and got them restated,
not quoted. I could not check the date of the article's last edit.

The article's figures (start sequence, end sequence, clocking phases, the
six kinds of transition, light gun, reset) are images, and nothing of
their content reached me. Everything below is from the article's text:

| The article | The program |
| --- | --- |
| Both lines pulled high at rest | Between packets the machine drives neither line (`set pindirs, 0`) |
| Start: A low, B "toggles 4 times", A high | A low; B low and high four times; A high |
| Bit: (1) clock line high, (2) data line to the bit, (3) clock line low, where the bit is read. A is the first clock, then the lines take turns. One line changes in a phase | The same, two ticks a phase |
| End: A high; B high, then low; A toggles twice; B high | The same |
| Edges on different lines at least about 125 ns apart, on one line about 225 ns | One phase between edges on different lines, two between edges on one line |
| Dreamcast about 160 ns a phase, peripherals about 250 ns | The divider: 3 is 150 ns, 3.2 is 160 ns on average (six clocks or seven), 5 is 250 ns |
| Words of 32 bits, least significant byte first, each byte most significant bit first | The driver puts the bytes in wire order; the OSR shifts left |
| Frame word: payload word count, sender, recipient, command, in that order on the wire; 0 to 255 payload words; one byte of checksum, the XOR of all bytes | `driver.packet_bytes` |
| Reset: like a start, with 14 pulses | `MapleTx.reset()`: the same program, told 14 pulses and no bits |

One reading of mine is in that table. "Toggles 4 times" I took as four low
pulses (eight edges), because the article itself says "8 pulses" and "14
pulses" for the two sequences it calls similar. The judge agrees: three
pulses and five are refused, eight it calls "SDCKB occupancy pattern",
fourteen "RESET pattern".

## The programs (`maple_bus.pio`)

| Program | Instructions | Machine | Does |
| --- | --- | --- | --- |
| `maple_tx` | 29 of 32 | 0 | Sends a whole packet: start, bits, end. Lets go of the lines between packets, and does not start while SDCKB is low |
| `maple_rx` | 18 of 32 | 1 | Receives packets, at the chip's clock, following the edges; finds the end pattern; watchdog for a bus gone quiet |

Two machines, 47 instructions. Machines 2 and 3 are free. Both programs
serve both roles: a peripheral is the same pair with a divider of 5.

`maple_tx`: side-set drives both lines, one instruction or two a phase.
Each bit is taken with `out x, 1` and a `jmp !x` chooses between two
short paths (the bit is 1, the bit is 0), once for "A is the clock" and
once for "B is the clock". Y counts pairs of bits. The number of start
pulses comes from the data, so the reset sequence costs one instruction
(`jmp !y`).

`maple_rx`: where A falls the bit is B, read with `jmp pin`; where B
falls the bit is A, the first IN pin. The end pattern is told from a bit
by one thing the article's text gives: after a fall of A, A comes back up
while B is still low. That takes a four-instruction loop that looks at B
(`jmp pin`) and at A (`mov osr, pins`, `out x, 1`, `jmp !x`).

The checksum is made and checked by the host (`driver.packet_bytes`,
`driver.parse`), not by the chip.

## The store: used, for both directions

- **Out.** The driver writes a packet to the store and starts `STREAM_TX`
  to machine 0; the chip then sends it with nobody feeding it. The
  longest packet (255 payload words, 1,025 bytes) is 515 words of the
  store. This is why the program takes 16 bits a FIFO word (autopull at
  16): a store word is 16 bits.
- **In.** `STREAM_RX` empties machine 1's RX FIFO into the store, two
  bytes a word; the host reads packets there when it likes. The longest
  packet is 513 words.
- Not used: pages, looking up, the four data lines.
- Without the store: a packet of at most one payload word fits the TX
  FIFO whole (eight words) and is shown that way; the receiver's FIFO
  path (eight words) is shown for a request with no payload.

A longest packet out and a longest packet in at once do not fit: 515 and
513 words of 1,024.

## The fastest rate shown, for a 40 MHz clock

| Phase | Bit | Raw rate | Divider | What it is |
| --- | --- | --- | --- | --- |
| 250 ns | 750 ns | 1.33 Mbit/s | 5 | A peripheral |
| 160 ns | 480 ns | 2.08 Mbit/s | 3.2 | The Dreamcast (a phase is 150 or 175 ns) |
| 150 ns | 450 ns | 2.22 Mbit/s | 3 | The Dreamcast, whole clocks |
| **125 ns** | **375 ns** | **2.67 Mbit/s** | 2.5 | **The fastest that keeps the article's least times** |
| 50 ns | 150 ns | 6.67 Mbit/s | 1 | sigrok still reads it; the article's least times are broken |

At all of these the chip's own receiver read the packets back. That
proves less than it seems to below 100 ns, because sender and receiver
then share a clock. With the wire resampled so that edges fall anywhere
(`test_receiver_and_a_sender_on_another_clock`), the receiver follows
phases from 196 ns down to 106 ns, not 70 ns; at exactly four clocks a
phase it depends on where the edges fall. Everything the article allows
is 125 ns or more.

## What the decoder printed

Content 0 of the seed, three packets, row "fields" (row "warnings" was
empty; row "bits" was "Start pattern", the bits, "End pattern" for each):

```
Size: 00  SrcAP: 35  DstAP: 4B  Cmd: F7  Cksum: 89
Size: 04  SrcAP: D2  DstAP: CD  Cmd: 95  Data: E2 F9 49 20 03 51 34 D2 A8 A7 7F A4 73 DF 5D 36  Cksum: 5B
Size: 06  SrcAP: 6E  DstAP: F7  Cmd: 69  Data: 49 2D 1A E9 FC 41 90 BC 75 10 EE B6 F7 7D 6C 56 A6 E3 7C BB 1A 92 A3 F0  Cksum: 24
```

(Joined here: sigrok prints one line a field, `Data: E2`, `Data: F9`, ...)
Sent: `00 35 4B F7 89`, `04 D2 CD 95 E2 F9 ... 36 5B`, `06 6E F7 69 49 2D ... F0 24`.

- Reset sequence: `RESET pattern`, no fields, no warnings.
- A packet sent with a wrong checksum: the same fields and `Cksum error`.
- Wrong programs: `Frame error` (sigrok prints it among the fields, not in
  the row of warnings, so the test treats any line that is not a field as
  a refusal), or other bytes than were sent.

## The second role: tried, works

`test_peripheral_hears_and_answers` (three contents): chip 1 sends a
request at 150 ns a phase. Chip 2 receives it with `maple_rx`, its host
gets the bytes sent, and it answers at 250 ns a phase. sigrok reads both
packets off the wires; chip 1 receives the answer. Also shown:

- The receiver waits through a peripheral's pauses (the article: 110 to
  130 us after the frame word and after every four words). A wire
  stretched by 125 us at those places is read by sigrok and by the chip.
  The watchdog is set to 205 us for that reason.
- Through the SPI port the answer begins 181 us after the request ends
  (the host reads three words from the RX FIFO, writes the answer to the
  store). The article gives no limit, so I cannot say whether that is
  soon enough for a Dreamcast.

The two chips were not run together clock by clock: the second is given
the first one's recorded wire, and then the first is given the second's.
Each pad sees the wire with its own chip's level on it.

## Made wrong on purpose

Not accepted by sigrok, nor by the test's own reader:

| Wrong | sigrok |
| --- | --- |
| End pattern with one pulse on A | the fields, then `Frame error`; no "End pattern" |
| A 0 clocked by A goes out as a 1 | `Size error` for every packet, and other bytes than were sent |
| The lines do not take turns | `Frame error`, `Cksum error`, a "RESET pattern"; one packet, not one that was sent |
| SDCKA and SDCKB exchanged | `Frame error`, no packet |
| Start pattern of three pulses, or five | `Frame error`, no packet |

## What the judge does not see

sigrok reads the bits and counts the pulses. It does not look at the rest
of the end pattern or at any time. Three programs that break the article
pass it (`test_what_the_judge_does_not_see`): the end pattern without B's
pulse; A falling a phase late; B's pulse in the end pattern one phase
long (150 ns between two edges of one line, where the article says about
225 ns at the least).

**The third of these was my first program.** sigrok accepted it at the
first try. It was found by the test's own reader (`own_read`), which I
wrote from the article's text and which checks the shape of start and
end, that one line changes in a phase, and the least times between
edges. Every "good" in the tests means both readers agree.

## What is not done, and what it would have needed

- **The light gun sequence.** The article: a start with eight pulses,
  SDCKA held low for a window of 16.68 or 33.37 ms in which the gun pulls
  SDCKB low when it sees the beam, then SDCKA high, no end pattern. Where
  the window lies is in a figure I could not read. Not attempted. The
  program can make eight pulses and no bits (sigrok then prints "SDCKB
  occupancy pattern"), but that is not the sequence: A must stay low for
  the window, and the moment B falls must be measured. I see nothing the
  chip lacks for it (a counting loop on a third machine), but I have not
  shown it.
- **The checksum on the chip.** XOR of bytes is a CRC with polynomial
  x^8 + 1, which the CRC unit's description covers. Not tried: `maple_tx`
  has three instructions left and the receiver's one JMP pin is taken by
  SDCKB.
- **The receiver does not count start pulses.** A reset or a light gun
  start is taken for a start; no bits follow and the watchdog puts the
  machine back after 205 us (shown for the reset).
- **A damaged length byte.** Each packet ends on a word boundary in the
  RX stream and the host splits them by the length byte. A packet whose
  length byte is damaged misleads the split until the host starts again;
  the chip gives the host no end mark of its own.
- **A full RX FIFO loses data.** Without the store the host must collect
  within eight words.
- **The sender's pauses.** `maple_tx` makes none (the article says
  peripherals "sometimes" do).
- **Collisions.** The sender waits for SDCKB high and nothing else.

## Three things about the chip that cost time

1. **`STREAM_TX`'s "running" bit reads 0 one word early.** It clears when
   the last word has left the memory, before it is written to the TX
   FIFO. With the FIFO full, a new stream started then throws that word
   away: eight packets given one after another came out with a checksum
   missing and the next packet read as a reset. `docs/registers.md` says
   only that the bit "then reads 0". The driver now waits for the bit,
   then for room in the FIFO, then two clocks (`MapleTx._stream_done`).
2. **A host that asks in every clock stops the stream it waits for.** The
   documents say the store waits when the host uses the bus; on the
   model's bus, where an access is one clock, a polling loop never ends.
   SPI cannot do this. The driver idles 16 clocks between looks.
3. **A store word is 16 bits**, so a FIFO word carries two bytes, and the
   receiver had to give one bit a bit (not both lines' levels) for the
   longest packet to fit.

## Files

- `maple_bus.pio`: `maple_tx`, `maple_rx`.
- `driver.py`: `MapleTx`, `MapleRx`, `packet_bytes`, `parse`, `tx_words`, `rx_packets`.
- `test_maple_bus.py`: 37 tests.

Nothing outside this directory was changed; `sw/tests/test_heldout_2.py`
(the frozen files' hashes) passes.
