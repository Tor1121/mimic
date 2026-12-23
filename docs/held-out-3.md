# The third held-out round · 23 eligible protocols

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** Examples assume reset settings unless stated otherwise. Earlier build and board results belong to their recorded revisions. [E1 physical record](adopting-e1.md#physical-record).

**Round three tested all 23 eligible protocols with a different AI tool.**
The same AI model that built the chip wrote rounds one and two in fresh
sessions, one per protocol. Each had the frozen checkout (docs, tests
and examples), a brief and one public specification. It could run the
pinned decoder but was told not to read its source. No working history
or sibling sessions were supplied. Round two could read round one's
archived runs. A different tool in round three could read both rounds.
Public draws picked 16. Of the 24 left, MDIO had since been tried here,
leaving 23 eligible.

This corrects the summary in the [original registration](https://github.com/Tor1121/mimic/blob/1178ea673a2eee4aeb5bd96f73d98eeaa5780531/docs/held-out-3.md).
The rules below stand as registered. See [round one](held-out.md#results)
and [round two](held-out-2.md#results) for their results. Compare the
[first brief](../verif/heldout/BRIEF.md), [second brief](../verif/heldout/BRIEF2.md)
and [MDIO exclusion](../verif/heldout/touched3.tsv).

## Why a third round, and why all of it

Two rounds of eight make sixteen protocols. That is a small sample, and
both rounds had the same weak point, named on their pages: the writer was
the AI model that built the chip, only without its memory.

Two things have changed since.

- **There is a second writer.** The project's owner now also works with
  Codex, another company's coding agent. It has not built this chip. It
  costs him little to start a task, so the round need not stop at eight.
- **The chip has changed.** Four things went into it on December 12, two
  of them straight from the second round's list of what was missing: a
  program can write the store at an address, and a machine can wait for a
  combination of pads ([held-out-2.md](held-out-2.md), "What the chip
  would have needed").

So this round asks the old question of every protocol that is left, and
of a writer that owes the chip nothing.

## The chip, frozen

The Verilog in `src/` as it is in commit `c68c0fc`, the last commit that
changed it, which is the commit of the complete build `gds` run
49151044998. And the four files that say what a program means: the
reference model, the model of the store, the instruction set and the
assembler. SHA-256 over each group, each file as its name, a zero byte,
its content and a zero byte, in alphabetical order:

```
src/ the Verilog (eleven files: mimic_*.v, mimic_regs.vh, tt_um_tor1121_mimic.v)   800ec7d09d3f0ce80a17606a726ad97eaf6d32c3c373e450609a4b17d8279b0e
sw/mimic/ asm.py, isa.py, model.py, store.py                                     b6d93a5feea3f323f5b9eadd316aa1f92de3f9af587515600a3c5e29b414199d
```

`sw/tests/test_heldout_3.py` computes both on every push while the round
is open. Programs, drivers and tests may be added; these files may not
change for the round.

One difference from the second round: the build's settings (`config.json`,
the memory block's outline file, the supply grid) are not frozen. They do
not change what any program does, the laid-out circuit is proved equal to
the Verilog on every build ([verification.md](verification.md), layer 9),
and the build may need a different setting for the memory block's
outline file while the round runs.

## The pool

The second round's pool was 32 of sigrok's protocol decoders
([held-out-2.md](held-out-2.md), "The pool"). The third round's pool is
those 32, less the eight the second round drew, less one that has been
worked on here since. That leaves 23:

```
ac97 caliper cec cjtag dsi em4305 ir_rc6 ir_sirc lfast microwire miller
morse pjdl qi rc_encode sae_j1850_vpw sdq seven_segment sle44xx
stepper_motor swim tlc5620 usb_power_delivery
```

The one taken out is `mdio`. On December 13 the second AI tool was asked
for eleven more programs of its own choosing, and MDIO was one of them.
Nobody checked the names against this pool. A protocol that has a program
here is not one that nobody has tried, so it is out, and it counts for
nothing in this round either way
(`verif/heldout/touched3.tsv`). The rule is `verif/heldout/round3.py`.

Nothing else is taken out. What the chip has learnt since the second
round is not a reason to drop a protocol.

## No draw

The first two rounds drew eight names each with a public random number
that did not exist when the page was written. The number was there
because somebody had to pick eight without choosing them.

This round picks nothing. Every one of the 23 gets a task, whatever it is
and however unlikely it looks: a sound chip's serial link, a wireless
charger's signalling, a stepper motor's step and direction, Morse code.
So there is no number to wait for. What still has to be fixed in advance
is everything else on this page, and it is.

## Who writes the programs, and with what

One new task of Codex for each protocol. Each task starts on a fresh
machine with the repository as it is on `main`, the brief
`verif/heldout/BRIEF3.md`, which is the same for every protocol, and one
public specification named in `verif/heldout/specs3.tsv`. The project's
owner starts each task by pasting what
`python3 verif/heldout/round3.py task <name>` prints: the protocol's
name, its specification, the command that fetches `main`, and the
instruction to read the brief and do what it says. One task, one pull request: what the task delivers is the
run, and no protocol gets a second task, with the one exception below.
Each run is kept as written in `verif/heldout/runs3/<name>/`.

The organising session is the AI that built the chip (Claude). It wrote
this page and the brief, it names the specifications, and it reads the
results. It writes no program of the round and answers no question about
the chip. Whatever it tells a task goes through the owner and is logged,
word for word, in that run's `ORGANISER.md`.

What differs from the second round, each a limit to read the result by:

- **The writer is another AI tool, and one that knows this repository.**
  Codex has written programs, tests and reviews here since December 12.
  Its tasks do not carry anything from one to the next as far as anyone
  here can tell, but that cannot be checked from this side. What a task
  has is what it is given: the whole repository, with both earlier
  rounds' runs, the logs and every page.
- **There is no clock.** The first two rounds gave a session 90 minutes.
  A task of this tool has no such limit that can be set from here. It
  works until it delivers.
- **The specifications are named by the organising session**, before any
  task starts: for each protocol the first public document of the
  protocol's own makers or standard that opens, or, where that is not
  public, the most complete public description found. The address, what
  it is and its date are in `specs3.tsv`. Seventeen of the 23 are the
  maker's or the standard body's own document (seven of them in
  somebody else's copy). Six are not, because the real one is sold or
  was never published: the calipers, compact JTAG, the two infra-red
  remotes, J1850 and the seven-segment display. One of the seventeen,
  the note on LFAST, leaves some values to manuals it does not contain.
  The organising session opened every address on December 13 and asked
  each what it holds. It did not read them through, and for two the
  answer was that part of the timing is only in a figure, which that
  check cannot read. A writer that finds its document too thin says so,
  and that is then the row's result.

## The judge

sigrok's decoder for the protocol, at the commit the first round pinned
(`verif/heldout/decoders-71f4514.tsv`), unmodified. The writer may run it
and may not read its source.

Two more looks at each run, because the writer runs the judge itself:

- A separate task of the same tool, started after the runs are in, checks
  each run out fresh, runs its test with the decoder, and confirms that
  the program made wrong on purpose is refused. It changes nothing in a
  run.
- The organising session reads every report and every program, reruns
  each test where it has the decoder, and replays the tests with the
  chip's Verilog beside the model, as after the first two rounds.

The verdict on this page is the organising session's, by the definitions
below. Where it is not the verdict the writer claimed, both are shown
with the reason.

## The four verdicts

The definitions of the first round, word for word
([held-out.md](held-out.md), "The four verdicts"): **Speaks it**, **Speaks
part of it**, **Does not fit**, **Not done**. A second role is tried and
reported on the same row and does not change the verdict.

## What will be reported

For each of the 23, what the earlier rounds reported: the verdict; the
program's size and the machines it takes; the fastest rate shown; what
the decoder printed; every message from the organising session; and, for
whatever does not fit, what the chip would need. In addition:

- whether the task used the store, looking up, writing the store at an
  address, the comparison of several pads, or the four data lines, and
  for what;
- the three rounds side by side, with what makes them hard to compare:
  another writer, no time limit, and a writer that could read two rounds
  of earlier runs;
- every result, also where it is "does not fit" or "not done". A pool
  taken whole has no room for leaving one out.

## When it counts

The registration counts only if this page, the brief and `specs3.tsv`
with its 23 rows are on the `main` branch before the first task's pull
request is created. GitHub's record of the merges and of the pull
requests shows both times.

## Results

[Check the selection, frozen files and run records](../sw/tests/test_heldout_3.py).
The session rules describe the experiment. Replaying a waveform cannot
establish what a writer saw. See [the comparison](#the-three-rounds-side-by-side).

**After the round.** [Two new formats](../sw/examples/readouts.pio)
address the 9 read as q and the incompatible caliper encoding. The
[follow-up tests](../sw/tests/test_board_limits.py) drive all ten digits
at both polarities and send the original six positions as separate
sign-magnitude measurements. The pinned decoders read 9 with the bottom
bar and the distances rounded to 0.0005 inch. The alternate caliper
uses a rising sampling edge. It cannot make the two-word scale format
agree with that decoder. The archived tests and scores below are unchanged.


### How it came out

The round was run on December 14, 2026. The tasks that delivered were
started between about 05:45 and 06:15 UTC, and the last run was committed
at 06:24. **Of the 23, nineteen speak the protocol, three speak part of it
and one was not done. None was shown not to fit.** Every writer claimed
the verdict its row has.

The round is closed.

Three things to know before the table:

- **The one "not done" is the organising session's failure, not the
  chip's and not the writer's.** The document it named for `caliper`
  describes a different format from the one the decoder reads. The
  writer built what the document says, and the decoder could not read
  it. The same kind of thing cost `seven_segment` its 9 and `cjtag` the
  start of its session. All three are set out under "Where the document
  and the decoder disagree".
- **No task took more than a quarter of an hour.** The first two rounds
  allowed 90 minutes and used 18 to 50. Nothing here measures how hard
  the tasks were for the writer.
- **Nineteen of 23 is not a measure to compare with the earlier rounds**
  without reading "How far to trust this" and "The three rounds side by
  side".

The chip is the frozen one. Every task worked on a copy of `main` at
`6051781`, the commit that put the registration there. In it `src/` has
the digest
`800ec7d09d3f0ce80a17606a726ad97eaf6d32c3c373e450609a4b17d8279b0e` and
the model, the store's model, the instruction set and the assembler
`b6d93a5feea3f323f5b9eadd316aa1f92de3f9af587515600a3c5e29b414199d`, the
two named above. No task changed a file that existed: each of the 23 pull
requests adds four files in its own directory and nothing else.

The registration counts by its own rule. GitHub's record has it on `main`
at 05:41:50 UTC (pull request 78) and the first run's pull request at
05:58:09 (pull request 79).

### The false start, and two documents replaced

At about 05:45 the owner started all 23 tasks. 22 of them stopped within
minutes without writing anything. The writer's machine reaches only a
list of sites, and nobody had checked that the specifications' sites were
on it. One task went on: `pjdl`, whose document is a file on GitHub.

The owner added the specifications' sites to the list and started the 22
again, with the same texts, at about 06:05. Twenty delivered.

Two stopped a second time, because the site itself turns automated
readers away: `miller` (a patent office's copy of the patent) and
`ir_rc6` (an article behind a check for robots). This is the case the
registration provides for. The organising session named another public
document for each, wrote both changes down and pushed them (commit
`6b3f21e`, 06:10 UTC) before the third tasks were started:

| Protocol | Registered | Replaced by |
| --- | --- | --- |
| miller | The patent of 1963 in which the code was first described | National Semiconductor's Application Note 808 (Texas Instruments SNLA028), the passage on delay modulation and its figure |
| ir_rc6 | An article written from measurement | The table "RC6 + RC6A" of an article on mikrocontroller.net. The article belongs to a library that decodes the protocol; the task was told that the table is the specification and the library's source is not to be read |

So sixteen of the 23 documents are the maker's or the standard body's
own, not seventeen as registered: the note that replaced the patent is
somebody else's. Each run's `ORGANISER.md` has the text that started
each of its tasks, whole. No other message went to any task.

### The 23

The verdict in each row is the organising session's, by the four
definitions. "Instructions" are counted by the assembler from the run's
file; where a run wrote programs for a second role, the ones behind the
verdict are named here and the others under "The second role". Rates are
for a 40 MHz chip clock unless the row says otherwise. Times are each
task's own account, some with and some without the two or three minutes
its machine took to start; the commits' times agree with them.

| Protocol | Verdict | What was shown | Program behind it | Fastest rate shown | Time |
| --- | --- | --- | --- | --- | --- |
| `ac97` | **Speaks it** | The serial link between a PC's audio controller and its codec, both ends, each on a chip of its own: stereo samples both ways, and the codec's registers written and read back. The decoder reports every slot of every frame in both directions; a program that starts a bit late is refused. One thing to know: the link's bit clock is 12.288 MHz, which a 40 MHz clock cannot make. Both chips ran from the 24.576 MHz clock the specification gives the codec. At 40 MHz the same programs make a 10 MHz bit clock, which is outside the specification | Controller: `frame_sync` 6 and `duplex` 4, two machines. Codec: `bit_clock` 25, `command` 32, `status_reply` 32, `adc` 15, four machines | 12.288 Mbit/s, the link's own rate, at a chip clock of 24.576 MHz; 10 Mbit/s at 40 MHz | 10 min |
| `caliper` | **Not done** | The data output of cheap digital calipers. The program sends what the named document describes, two 24-bit positions, and the test checks the pads against that document clock by clock. The decoder reads another format and prints other distances for all three contents. The document was the organising session's choice. Nothing here shows a limit of the chip | `caliper` 32 of 32, one machine | A 90 kHz clock on the pads, 50 readings a second | 11 min |
| `cec` | **Speaks it** | The control wire of HDMI, both ends on one chip: an initiator that waits for a free wire, sends, and checks every acknowledgement, and a follower that acknowledges what is addressed to it. The decoder reports every byte, every end mark and every acknowledgement; a program with a start pulse too long is refused. Not made: giving out addresses, taking over as follower after losing the wire, and the signal for a bit that is too short | `cec_tx` 32, `cec_start` 31, `cec_rx` 32; three machines | 417 bits a second, the protocol's own rate | 10 min |
| `cjtag` | **Speaks part of it** | Two-wire JTAG, the chip as the debug probe: scans of the instruction and data registers in the three-clock format, against a target played by a second machine. The decoder reports what went in and what came back; a program without the inversion the format asks for is refused. What is missing: the start of the session as the named article gives it. The article selects the two-wire mode with seven changes of the data wire. The decoder accepts exactly six, and after seven it stays in four-wire mode and stops with an error. The scans were therefore judged on a copy of the program that makes six changes; the test shows that copy equal to the real program in every sample after that point. The article's longer connect sequence was not written, because the article does not give its codes | `cjtag` 31, one machine (the target, `cjtag_target` 31, takes one more) | A clock of 4 MHz on the wire, 1.33 million three-clock packets a second | 8 min |
| `dsi` | **Speaks it** | The dimming wire of lamp ballasts, the chip as the controller: one byte of brightness a frame. The decoder reports every byte; a wrong program is refused (nothing is decoded). The decoder labels the start bit "0" where the specification makes it a high level; the test checks the level on the pad | `dsi_tx` 8, one machine | 1,200 cells a second, the protocol's own rate | 8 min |
| `em4305` | **Speaks it** | What a reader sends to an EM4305 radio tag: the switched 125 kHz field on one pad, for all five commands. The three drawn contents are Write Word commands, and the decoder reports the address, all 32 data bits and every parity. Login, Protect and Disable are decoded in further tests, Read Word as bits only. A program with ones and zeros exchanged is refused. The decoder is run with one of its own settings changed (`w_zero_on_min`, 14 where its default is 15): with the default it misses a zero that follows a one on this ideal square field. The writer found that by running the decoder, and the judge task found the same | `em4305_reader` 25, one machine | A 125 kHz field, 3,906 bits a second; also shown at 149 kHz, 4,664 bits a second | 12 min |
| `ir_rc6` | **Speaks it** | Philips's RC6 remote-control code, sending: the envelope and the 36 kHz carrier, for RC6 and two layouts of RC6A. The decoder reports toggle, address and command; a program that takes the payload two bits at a time is refused. One thing to know: given three presses at one sample a chip clock, the decoder prints every bit, but the address and command labels of the last press only. With the model's clock at 576 kHz and the same times on the wire it prints every label. The test has both | `rc6_tx` 25 and `rc6_carrier` 3; two machines | A 36 kHz carrier, 1,125 bits a second, the protocol's own rate | 10 min |
| `ir_sirc` | **Speaks it** | Sony's remote-control code, sending: 12, 15 and 20 bits and a held key, as envelope and as 40 kHz carrier. The decoder reports command, address and the extra byte; a program with a start burst half as long is refused (nothing is decoded) | `ir_sirc_tx` 22, one machine | A 40 kHz carrier, 22 frames a second, the protocol's own rate | 10 min |
| `lfast` | **Speaks part of it** | The link between two NXP microcontrollers, at its low speed: frames that carry one control byte. The decoder reports the frame and the command, for the three drawn bytes and for all five the note lists; two wrong programs are refused. What is missing, in two parts. The note leaves the eight header bits to manuals it does not contain, and the writer chose their value by trying two with the decoder: the header is fitted to the judge, not taken from a document. And the link's high speed, 320 Mbit/s, is too fast for the clock: a pad changes once in 25 ns at the most | `lfast_tx` 6, one machine | 5 Mbit/s, the low speed's own rate | 7 min |
| `microwire` | **Speaks it** | National Semiconductor's three-wire serial link, the chip as the controller: frames of 1 to 64 bits, and the commands of a small memory (read, write, write enable and disable). The decoder reports every bit in both directions; a wrong program on either side is refused | `microwire` 23, one machine | A clock of 5 MHz to a device that only listens; 250 kHz with the memory answering, which is that memory's limit | 11 min |
| `miller` | **Speaks it** | Miller's code (delay modulation), a way of putting bits on a line: bytes out of the store, with the host silent. The decoder reports every bit but the first, which has no edge before it to start from; a program that puts one edge half a bit late is refused | `miller_tx` 16, one machine | 10 Mbit/s | 6 min |
| `morse` | **Speaks it** | International Morse code, keying one pad: the letters, figures and signs of the recommendation, out of the store. The decoder reports every word; two wrong programs are refused (dashes sent as dots; the gap between words as short as the gap between letters) | `morse_tx` 15, one machine | 625,000 dot lengths a second (a dot of 1.6 microseconds) | 7 min |
| `pjdl` | **Speaks it** | The one-wire link of the PJON network, in its fastest mode, both ends: frames of bytes, and the answer the receiver gives in step. The decoder reports every byte and the answer; a program that sends the bytes inverted is refused. The frames judged begin with a preamble of 1 microsecond, which the specification allows. With a longer one the decoder loses the first byte; those frames are checked on the pads and by the chip's own receiver | `pjdl_tx` 32 and `pjdl_rx` 32, one machine an end; with the answer `pjdl_busy` 32 and `pjdl_reply` 18, two an end | 26,756 bits of data a second, the mode's own rate | 11 min |
| `qi` | **Speaks it** | What a phone on a wireless charger sends to the charger: packets as a switched load on one pad, out of the store. The decoder reports every byte with its start, parity and stop bits, and the checksum; a program that sends twelve bits a byte is refused. The three packets judged have an odd number of bytes. With an even number the specification's waveform ends without a last edge, and the decoder then does not print the last byte. That case is checked on the pads and by a second machine that listens | `qi_load` 18, one machine | 2,000 bits a second, the protocol's own rate | 11 min |
| `rc_encode` | **Speaks it** | The code of the PT2262 remote-control encoder: twelve symbols of three kinds and a sync, each word four times. The decoder reports every symbol and every sync; a program that leaves the pad high is refused. The judge task found a program with a sync too short that the decoder accepts; the test's own timing check refuses it | `rc_encode` 14, one machine | 1,562 symbols a second, for an encoder set to 50 kHz | 7 min |
| `sae_j1850_vpw` | **Speaks it** | A single-wire bus of cars (J1850 VPW), sending: frames with one-byte and three-byte headers at the normal speed and at four times that, the check byte made by the chip's CRC unit. The decoder reports every byte and the ends of the frame; a program with one branch reversed is refused. The note does not give the check's starting value and the writer assumed all ones; the decoder prints the check byte and does not verify it. Not made: the answer inside a frame | `vpw_tx` 32 of 32, one machine | 41.6 kbit/s, four times the normal rate | 10 min |
| `sdq` | **Speaks it** | The one-wire link of Texas Instruments' battery memories, both ends: the chip as the host that reads and writes, and as the memory that answers. The decoder reports commands, addresses, data and check bytes of three reads and three writes; a memory that drives the wrong bit is refused. The memory's programming pulse of 12 V is not something a logic pad can make and was not shown | Host: `sdq_host` 23, one machine. Memory: six programs that follow one another in one machine (32, 29, 25, 31, 18 and 21) | 14,286 bits a second | 13 min |
| `seven_segment` | **Speaks part of it** | A seven-segment display driven from a four-bit number: the chip looks the segments up in the store. For the digits 0 to 8, with and without the point and for both kinds of display, the decoder reports each digit; a program that drives six pads of the eight is refused. What is missing: the 9. The named tutorial draws it without its bottom bar, and the decoder calls that shape "q". Nothing of the chip is in the way: a word in the store decides the shape | `seven_segment` 3, one machine | 6.7 million changes a second | 4 min |
| `sle44xx` | **Speaks it** | The memory of older chip cards (SLE 4432 and 4442), the chip as the card reader: reset and its answer, all seven commands, and the clocks a card needs while it writes. The decoder reports every command and every byte; a wrong reader and a wrong card are refused. While the card writes, the decoder counts one clock more than the data sheet's drawings number (256 and 125 for 255 and 124). The test expects the decoder's number and counts the edges itself | `sle_ifd` 32 of 32, one machine | A clock of 50 kHz, the data sheet's limit | 12 min |
| `stepper_motor` | **Speaks it** | Step and direction for a stepper motor driver (DRV8825), with its three mode pads: runs of steps out of the store, each with its direction, step size and speed. The decoder reports speed and position after every step; a program that leaves the direction pad low is refused. The decoder sees neither the mode pads nor the length of a pulse; the test checks both | `stepper_motor` 10, one machine | 250,000 steps a second, the driver's limit | 6 min |
| `swim` | **Speaks it** | The one-wire debug link of STM8 microcontrollers, the chip as the tool: the entry sequence, writing and reading memory at both speeds, and reset. The decoder reports every command, address, count, byte and acknowledgement; a program that sends every bit long is refused. The host loads three programs one after another into one machine (entry, link reset, commands) | `swim_entry` 31, `swim_reset` 8, `swim` 32; one machine | 1 Mbit/s, for a target clocked at 10 MHz | 14 min |
| `tlc5620` | **Speaks it** | A four-channel digital-to-analogue converter on four wires: both lengths of its word and both ways of updating. The decoder reports channel, range and value of every write, and every update; a program that sends no data is refused | `tlc5620` 8, one machine | A clock of 1 MHz, the data sheet's limit | 5 min |
| `usb_power_delivery` | **Speaks it** | The packets with which USB-C devices agree on power, on the CC wire: one port sends its capabilities, a second receives them and answers "GoodCRC" in time. The chip does the coding of four bits as five by looking symbols up in the store and writing them back, and makes the CRC with its CRC unit. The decoder reports the header, every data object and the CRC of both packets; a program that never feeds the CRC is refused. What "it" covers is the packets on the wire (the specification's chapter 5). No power is switched and nothing is negotiated | `pd_encode` 30, `pd_bmc_tx` 32, `pd_bmc_rx` 32; three machines a port | 330 kbit/s (the nominal rate is 300) | 13 min |

Each run's report, programs, driver and test are in
`verif/heldout/runs3/<name>/`, as written, with `ORGANISER.md`.

### Where the document and the decoder disagree

Three rows are less than "speaks it" for the same reason: the document
the organising session named and the decoder do not describe the same
thing. The organising session read the three decoders' source after the
round to find out what happened. The writers did not read it, as the
brief asks.

- **`caliper`.** The named page describes calipers that send two words of
  24 bits, one position counted from a fixed zero and one from the zero
  the user set, 20,480 counts to the inch, read as the clock falls. The
  decoder reads one word: 16 bits of number and 8 flags, of which one is
  the sign and one says inches, read as the clock rises. They are the
  formats of different calipers. The organising session opened the page
  before the round and asked what it holds. It did not compare it with
  what the decoder expects, which it could have done without showing the
  writer anything.
- **`seven_segment`.** A seven-segment 9 is drawn two ways, with a bottom
  bar and without. The named tutorial's table has it without, the
  decoder's table has it with, and it reads the other shape as "q". The
  writer kept to the tutorial, as the brief asks, and reported the
  difference.
- **`cjtag`.** The standard itself is sold, so the named document is a
  debug-probe maker's article. It selects the two-wire mode with seven
  changes of the data wire while the clock is high. The decoder compares
  the count with six (`decoders/cjtag/pd.py`, line 290 at the pinned
  commit) and takes nothing else.

In `lfast` the document is thin where the registration said it was (the
header's bits), and the writer filled the gap with the decoder's help
and said so.

That leaves no row in which a run met a limit of the chip, with one
exception inside `lfast`: its high-speed mode needs a pad that changes
eight times in 25 ns.

### The second role

The table records which other roles were tried. The matching decoder
for `rc_encode` was untried. Some exchanges already include both roles.
These attempts change no verdict.

| Protocol | The other side | How far it got |
| --- | --- | --- |
| ac97 | The codec, beside the controller | Both ends are in the judged exchange, each on its own chip. The codec keeps its registers in the store: it looks them up and writes them at their addresses |
| caliper | Reading a caliper | `caliper_rx`, 27 instructions: recovers every pair of positions from a waveform made by the test, with a glitch on every bit |
| cec | The follower | In the judged exchange |
| cjtag | The target | A second machine plays back answers that the test loads. It keeps to the one clock rate shown; a target for any clock would need its driver switched on an edge |
| dsi | The ballast | Receives every byte, at cells 10% short and 10% long; refuses a short start and a level in the stop cells. The return signal of the lamp's state is made too |
| em4305 | The tag, and the reader hearing it | A tag that answers one Read Word command it was given in advance, and a third machine that brings the answer to the host. Not a tag with a memory |
| ir_rc6 | Receiving | Recovers nine presses from a waveform the test makes from the table's times |
| ir_sirc | Receiving | Works, with the stall watchdog finding the end of a 12-bit or 15-bit frame |
| lfast | Answering a ping | Listens, recognises the ping and answers with no host. What a real device answers the note does not say |
| microwire | The memory | Read, write, write enable and disable, with no host: the command is looked up in the store and a write goes to its address. Erase and the bulk commands are not made |
| miller | Receiving | Works for a sender on the same clock |
| morse | Receiving, and answering a call | A second chip hears a call and its host sends the reply with the call signs exchanged. At a speed known in advance |
| pjdl | The receiver and its answer | In the judged exchange |
| qi | The charger | Hearing the phone's packets works, on a clean signal. The charger's own answers (a shift of its field's frequency) are made and checked against the specification on the pads. The decoder does not read that direction |
| rc_encode | The matching decoder chip | Not tried |
| sae_j1850_vpw | Receiving, and answering in a new frame | Works; the host loads the receiver into the machine in the sender's place |
| sdq | The memory | In the judged exchange: reads from the store by looking up, writes into a buffer in the store, the check bytes from the CRC unit, six programs that follow one another |
| seven_segment | None | A display does not answer |
| sle44xx | The card | A partial SLE 4432 in five programs that follow one another: answers reset, reads from the store, and writes a byte at its address after counting the clocks the data sheet asks for. Not the 4442's code check |
| stepper_motor | None | A motor driver does not answer |
| swim | The target | A second chip on three machines acknowledges, logs writes and answers reads, with its host preparing each reply. No entry sequence and no memory of its own |
| tlc5620 | None | The converter does not answer |
| usb_power_delivery | The receiving port | In the judged exchange: it receives, its host checks the CRC, and it answers in time |

### What was used of what the chip has

- **The store's streams** (a queue fed from the store, or emptied into
  it, with the host silent): ten runs (`ac97`, `cec`, `cjtag`, `lfast`,
  `miller`, `morse`, `qi`, `stepper_motor`, `swim`,
  `usb_power_delivery`).
- **Looking up** (a machine asks for the word at an address): six runs
  (`ac97`, `microwire`, `sdq`, `seven_segment`, `sle44xx`,
  `usb_power_delivery`). In `seven_segment` it is the whole program; in
  `usb_power_delivery` it is a code table; in `microwire` and `sle44xx`
  it serves the second role.
- **Writing the store at an address**, in the chip since December 12 and
  asked for by the second round: five runs (`ac97`, `microwire`, `sdq`,
  `sle44xx`, `usb_power_delivery`). Four of them are the chip playing a
  memory or a register bank that is written, which the second round's
  runs handed to the host.
- **Pages** (a program that goes on in another page out of the store):
  two runs, `sdq` with six pages and `sle44xx` with five. No run of the
  first two rounds used them.
- **The CRC unit:** four runs (`sae_j1850_vpw`, `sdq`, `swim` for a
  parity bit, `usb_power_delivery`).
- **The comparison of several pads** (`PIN_MATCH`), the other thing the
  second round asked for: none.
- **FIFO data on four lines:** none.
- Nine runs used none of the store and missed nothing (`caliper`, `dsi`,
  `em4305`, `ir_rc6`, `ir_sirc`, `pjdl`, `rc_encode`, `sae_j1850_vpw`,
  `tlc5620`).

### What the chip would have needed

Less came out of this round than out of the first two.

- **A clock that fits audio** (`ac97`). At 40 MHz a pad changes on a
  grid of 25 ns, and the link's half period of 40.7 ns is not on it. The
  run used a chip clock of 24.576 MHz, which a board can supply.
- **Nothing a program could use** for `lfast` at 320 Mbit/s. That is
  eight times the clock.
- **A driver that is switched by an edge on a pad**, by the `cjtag`
  writer's account, for a target that follows a clock of any rate. It
  was not tried.
- Several reports name work that would need more program memory than
  one machine has (`cec`, `pjdl`, `sae_j1850_vpw`: each fills 32 of 32
  and leaves parts of its protocol out). `sdq` and `sle44xx` show the way
  round that with pages. None of the three tried it.
- Outside any digital chip: the field coils, the infra-red diode, the
  12 V pulse, the line drivers.

### The judge task, and what the organising session checked itself

**The judge task** (a separate task of the same tool, pull request 105;
see [the log](../verif/heldout/judge3/REPORT.md), [23 rows](../verif/heldout/judge3/results.tsv) and [result checks](../sw/tests/test_heldout_3_results.py)). It checked out each of the 23 runs
afresh and ran its test with the pinned decoders: **184 tests passed, six
failed as their runs say they do** (three of `caliper`, three of `cjtag`:
the cases above), none was skipped. With an empty directory in the
decoders' place, all 23 files failed. Beside each run's own wrong program
it planted one more of its own in every run: all 23 were refused, five by
the decoder's comparison and eighteen by a check of the pads, the timing
or the other end. It found no test or driver that replaces or reaches
into the model, the store's model, the instruction set or the assembler.
Every program fits in 32 words and every chip uses four machines at the
most.

**The organising session** read every report and every program. Of the
23 test files it read three through (`cjtag`, `lfast`, `qi`, the three
whose reports say the judge was met half way) and searched all of them
for tests marked as expected to fail, for anything that patches the model
and for any reading of a decoder's file; for the lines at which each test
hands the pads to the decoder it relies on the judge task's table. It ran
all 23 test files itself with the pinned decoders, changing nothing: 184
passed and the same six failed as expected.

It also read the source of five decoders after the round (`caliper`,
`cjtag`, `seven_segment`, `em4305`, `sae_j1850_vpw`), to say on this page
why a decoder printed what it did.

### The same tests with the Verilog beside the model

Every test of the 23 runs was then run again, unchanged, with a
simulation of the chip's Verilog beside each model
([verif/replay](../verif/replay/README.md)). On every clock the Verilog
is given what the test gives the model, and must drive the same pads to
the same levels and give the host the same answers. It did, in every
test. The judge task had made the same run on its own machine and got
the same three totals. The record, a line a test, is
`verif/replay/heldout3-2026-12-14.tsv`.

| Run | Tests | Chips simulated | Clocks | Tests in which the Verilog differed |
| --- | --- | --- | --- | --- |
| ac97 | 8 | 16 | 106,128 | 0 |
| caliper | 13 | 11 | 2,437,553 | 0 |
| cec | 13 | 13 | 158,972 | 0 |
| cjtag | 9 | 13 | 173,057 | 0 |
| dsi | 5 | 8 | 6,907,657 | 0 |
| em4305 | 10 | 10 | 6,122,310 | 0 |
| ir_rc6 | 12 | 12 | 3,997,020 | 0 |
| ir_sirc | 4 | 5 | 76,992 | 0 |
| lfast | 7 | 7 | 29,204 | 0 |
| microwire | 11 | 11 | 2,720,365 | 0 |
| miller | 6 | 6 | 117,412 | 0 |
| morse | 4 | 9 | 457,613 | 0 |
| pjdl | 6 | 8 | 1,137,408 | 0 |
| qi | 11 | 10 | 14,469,340 | 0 |
| rc_encode | 8 | 4 | 5,041,706 | 0 |
| sae_j1850_vpw | 6 | 9 | 3,208,019 | 0 |
| sdq | 13 | 14 | 4,807,871 | 0 |
| seven_segment | 10 | 16 | 45,045 | 0 |
| sle44xx | 7 | 7 | 1,586,887 | 0 |
| stepper_motor | 8 | 7 | 108,422 | 0 |
| swim | 8 | 10 | 946,317 | 0 |
| tlc5620 | 6 | 6 | 65,159 | 0 |
| usb_power_delivery | 5 | 11 | 900,491 | 0 |
| all 23 | 190 | 223 | 55,620,948 | 0 |

### How far to trust this

- **The writer knows this repository.** Codex has written programs, tests
  and reviews here since December 12, and each task could read the
  sixteen runs of the first two rounds. It did not build the chip, which
  is what the round set out to change. It is not a stranger either.
- **Nobody set a clock, and nothing shows the tasks were hard.** Four to
  fifteen minutes each. The first two rounds' sessions took 18 to 50.
- **The specifications were named by the organising session without
  reading them through**, and it shows: one row lost and two reduced by
  documents that do not match the decoder, two documents that had to be
  replaced, and a first start at which nothing could be read at all.
- **The writer runs its own judge.** That is why there is a judge task
  and a rerun here. Both confirm what the tests do. Neither can confirm
  that a writer did not look at a decoder's source or at somebody else's
  implementation; the reports say they did not.
- **The judge was met half way in five rows, and each says so:** one
  setting of the decoder changed (`em4305`), the shortest preamble chosen
  (`pjdl`), packets of odd length chosen (`qi`), a header found by trying
  (`lfast`), a selection of six changes (`cjtag`). In the first three the
  program still sends what the specification says.
- **The decoders check less than the specifications ask**, as in the
  earlier rounds. In eighteen of the 23 runs the judge task's own planted
  fault was caught by the run's check of the pads and not by the decoder.
  Those checks are the writer's reading of the specification. They are
  useful and not independent.
- **Where the other end is a device, the device is a model or a program
  the same task wrote.**
- **Several "speaks it" are verdicts about less than the name says:** the
  packets of USB Power Delivery and not a negotiation; the reader's side
  of the EM4305 and of the chip card; AC'97 between two chips on one
  clock; one mode of PJDL.
- **Everything is on the reference model.** The replay above puts the
  Verilog beside it. Nothing of this round ran on the FPGA board.

### The three rounds side by side

| | First round | Second round | Third round |
| --- | --- | --- | --- |
| Date | December 10 | December 11 | December 14 |
| Protocols | 8, drawn | 8, drawn | 23 eligible after excluding MDIO |
| Writer | The model that built the chip, fresh session per protocol | Same model, fresh sessions | A different tool with prior work here |
| Could read earlier runs | No | The first round's | Both rounds' |
| Time allowed, and used | 90 min; 18 to 42 | 90 min; 21 to 50 | No limit; 4 to 15 |
| The chip | As of December 10 | With the store as well: streams, looking up, pages | With the four changes of December 12 as well, among them writing the store at an address and the comparison of pads |
| Speaks it | 4 | 7 | 19 |
| Speaks part of it | 3 | 1 | 3 |
| Does not fit | 0 | 0 | 0 |
| Not done | 1 (does not count: the document would not open) | 0 | 1 (the document describes another format) |

What the three have in common is the judge, the definitions, and that
the protocols were not chosen by anybody who knew what the chip is good
at. What differs is the writer, the time, the chip and how much earlier
work the writer could read, all at once. So the table does not say that
the chip got better from round to round, and it does not say which
writer is better. It says that 39 protocols nobody here picked were
given to it, and that 30 came back read by somebody else's decoder and 7
read in part. No row has the verdict "does not fit". Two of the seven
have a part that does not: the Z80's bus has more lines than the chip
has pads, and LFAST's high speed is eight times the clock. The two rows
without a result are both the organising session's: a document that
would not open and a document for another format.

## Second attempts with knowledge of the first results

Every row below is a **non-blind second attempt**, excluded from the
three rounds' totals. The chip stayed frozen. The [reports and replay
record](../verif/heldout/second/README.md) use the original tests and
sigrok `71f4514`. A passing test can confirm a decoder failure. Four
registered links returned HTTP 403. Supplied copies allowed three
more runs. Neither XY2-100 document defines the parity bit the decoder
checks, so that attempt stopped at the documents.

| Round | Protocol | Second attempt | Tests passed | What the decoder read or why the attempt stopped |
| --- | --- | --- | --- | --- |
| 1 | `aud` | Speaks part of it | 16 | The decoder recovers the completed addresses even when a new branch interrupts a trace. RAM monitor mode still has no independent judge. |
| 1 | `ir_irmp` | Speaks part of it | 51 | 30 of 49 codes, including the original 12. This reruns the existing second attempt. |
| 1 | `lpc` | Speaks part of it | 12 | At 5 MHz the decoder recognizes both I/O and memory read cycles. It still labels write data as turnaround. Generating 33 MHz LCLK needs at least a 66 MHz chip clock. |
| 1 | `xy2-100` | Skipped | — | ScannerMAX Mach-DSP User's Manual, pages 12–14, says no parity is used. AN00006 covers conversion to GSBus and gives no parity rule. |
| 2 | `z80` | Speaks part of it | 18 | All five cycle types decode with external waits at 4 MHz. The full bus still needs 29 driven lines and the chip has 16. |
| 3 | `caliper` | Not done | 10 | The decoder reads the converted positions in mm and inches, but still misreads the original scale. |
| 3 | `cjtag` | Speaks part of it | 4 | All three OScan1 exchanges decode after six selection changes. The article requires seven and the decoder still fails there. |
| 3 | `lfast` | Speaks part of it | 15 | At 5 Mbit/s the judge reads three payloads each of 4, 8, 12 and 36 bytes. The headers are inferred and one additional payload loses sync. At 320 Mbit/s the pad would need eight changes per chip clock. |
| 3 | `seven_segment` | Speaks part of it | 9 | All ten digits decode with a closed 9. The tutorial's open 9 still reads as q. |
