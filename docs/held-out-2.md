# The held-out round, a second time

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** Examples assume reset settings unless stated otherwise. Earlier build and board results belong to their recorded revisions. [E1 physical record](adopting-e1.md#physical-record).

**In one sentence:** the test of December 10, in which eight protocols
nobody here chose were given to sessions that had never seen the chip, is
run once more on the chip as it is now, with eight new protocols drawn by
a random number that does not exist yet.

This page is the registration. It is written before the draw, and nothing
above the heading "Results" changes after it. The first round, its rules
and what it found are in [held-out.md](held-out.md); this page repeats a
rule only where the second round differs.

## Why a second round

The first round ended with a list of eight things the chip would have
needed. Three of them have been answered since:

| What the first round found missing | What was done |
| --- | --- |
| A faster way in for data | FIFO data on four lines of the host port, and writes at a sixth of the chip's clock (a quarter with the port's spike filter off) |
| No memory a program can look into | Looking up: a program pushes an address and pulls the store's word there |
| The documents: which words the assembler refuses as labels; what `out` does at the end of a word | Both are in [isa.md](isa.md) now, and the assembler refuses its own words with a message that says why |

One more thing is new and was not on that list: the store itself, 1,024
words from which the chip swaps a machine's program and feeds or empties a
queue. It was being built while the first round ran, and the chip of the
first round did not have it.

Each of these was then tried by the people who built it, on the case that
had called for it. That is the kind of evidence the first round was set up
to avoid. A second round asks the question the right way round: given
protocols nobody chose, and writers who know nothing of the history, does
the chip speak more of them, and do the writers use the additions at all?

The other five items of the list are as they were: a machine still cannot
keep a word aside, a pad still takes several clocks to answer, and so on.
The second round can be expected to find them again.

It also repeats the measurement. One round of eight is a small sample.

## The chip, frozen

The files in `src/` (the Verilog and the build's settings) as they are in
commit `9bf6fd2`, the last commit that changed them, which is the commit
of the complete build `gds` run 48813873266. And the four files that say
what a program means: the reference model, the model of the store, the
instruction set and the assembler. SHA-256 over each group, each file as
its name, a zero byte, its content and a zero byte, in alphabetical order:

```
src/ (fifteen files)                            eece4ca7b51de3a92adc58e354749a7398cf526d0179ed239f31764cb1e1ca46
sw/mimic/ asm.py, isa.py, model.py, store.py    bd57257d1c9b489562caf41bc690f6ab0a27733b1e198cc963dfa3d514670a68
```

`sw/tests/test_heldout_2.py` computes both on every push while the round
is open. Programs, drivers and tests may be added; these files may not
change for the round.

## The pool

The first round's pool was 40 of sigrok's protocol decoders: all that read
raw logic levels, less the measuring tools, less what this repository
already spoke ([held-out.md](held-out.md), "The pool"). The second
round's pool is those 40 less the eight the first round drew. That leaves
32:

```
ac97 avr_pdi caliper cec cjtag dcf77 dsi em4305 flexray ieee488 ir_rc6
ir_sirc lfast maple_bus mdio microwire miller morse pjdl qi rc_encode
sae_j1850_vpw sda2506 sdq seven_segment sle44xx stepper_motor swim t55xx
tlc5620 usb_power_delivery z80
```

Nothing else is taken out. None of the 32 has been worked on here since
the first round, and what the chip has learnt in between is not a reason
to drop a protocol. The rule is `verif/heldout/round2.py`.

## The draw

- The number: drand's quicknet chain, round 34,741,012, which is the first
  round at or after **2026-12-11 22:00:00 UTC**.
- The eight: rank the 32 names by the SHA-256 of that round's randomness
  (64 hex characters), a colon and the name; take the first eight.

`python3 verif/heldout/round2.py draw <randomness>` prints them. The
registration counts only if this page is on the `main` branch before that
time, which GitHub's record of the merge shows. If it is not, the round is
void and a new time is named in a new commit.

The time was changed once. This page went onto `main` on December 11 at
20:41 UTC naming December 12, 20:00:00 UTC (round 34,767,412). That day
was there only to leave time for the merge, and the merge came within
minutes, so the same evening the time was moved to the one above, in a
commit that has to be on `main` before it as well. Moving the time gives
nobody a choice of protocols: the number of either round did not exist
when the change was made, and nothing else on this page changed with it.

Not yet drawn.

## Who writes the programs, and with what

As in the first round: one new session of the AI model for each protocol,
with the repository at the frozen commit, one brief that is the same for
every protocol (`verif/heldout/BRIEF2.md`), and one public specification
named in `verif/heldout/specs2.tsv` after the draw and before any session
starts. 90 minutes. No history, no other entries, no other sessions, no
help; the organising session may relay a broken tool or a missing file
and logs every word of it. Each run is kept as written in
`verif/heldout/runs2/<name>/`.

Three things differ from the first round, and each is a known limit:

- **The sessions can read the first round's runs.** They are in the
  repository, reports and programs and all. They are about other
  protocols, but they show how a session went about it, and what tripped
  it. A second-round session therefore starts with more than a
  first-round session had.
- **The brief names the store.** It says in one sentence that the store
  exists and where it is described. It does not say when to use it.
- **A session that cannot read its specification stops.** In the first
  round one session's specification could not be fetched, the session
  wrote from memory, and its row did not count. The brief now says: say
  so and stop. The organising session then names another public
  specification of the same protocol, logs that, and a new session
  starts.

The weak point is the one the first round had, and should be read as one:
the writer is the same AI model as the one that built the chip, only
without its memory.

## The four verdicts

The definitions of the first round, word for word
([held-out.md](held-out.md), "The four verdicts"): **Speaks it**, **Speaks
part of it**, **Does not fit**, **Not done**. A second role is tried and
reported on the same row and does not change the verdict.

## What will be reported

For each of the eight, what the first round reported: the verdict; the
program's size and the machines it takes; the fastest rate shown; what
the decoder printed; how long the session took; every message from the
organising session; and, for whatever does not fit, what the chip would
need. In addition:

- whether the session used the store, the four data lines or looking up,
  and for what;
- the two rounds side by side, with the warning that sixteen protocols in
  two draws do not make a trend.

## Results

[Check the selection, frozen files and run records](../sw/tests/test_heldout_2.py).
The same AI model that built the chip wrote rounds one and two in fresh
sessions, one per protocol. Each received the frozen checkout (including
docs, examples and tests), [a brief](../verif/heldout/BRIEF2.md) and one public specification. It could
run the pinned decoder but was told not to read its source. It received
no prior working history or access to sibling sessions. Round two could
read the first round's archived runs. The session rules describe the experiment. Replaying a waveform cannot
establish what a writer saw. See [the comparison](held-out-3.md#the-three-rounds-side-by-side).

**After the round.** The read-only Z80 trial below remains part of the
original result. The [writable RAM](../sw/mimic/drivers/z80_ram.py)
now has an optional `banked=True` mode. It maps 32 bytes at once from
up to 32 banks. With the processor disconnected, `select_bank(n)`
changes the window. On a read it waits until clock ten to enable the
requested data. The original writable profile drives the previous
byte briefly and supplies the new byte at clock nine. The
[bank tests](../sw/tests/test_limit_extensions.py) use 18-clock read
strobes. Neither mode adds address pins or changes the blind score.

### The draw (December 11, 22:00 UTC)

drand's quicknet chain, round 34,741,012, gave this randomness:

```
f93e91430180217877a5f6a95e03839c608c38e39d63483af0030842ca6a48b2
```

Anybody can read it at
`https://api.drand.sh/52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971/public/34741012`
(this project's workspace cannot reach that address; the project's owner
read it there and passed it on). `python3 verif/heldout/round2.py draw`
with it prints the eight, in the order of the rule:

| | Decoder | What it is |
| --- | --- | --- |
| 1 | `sda2506` | A serial memory chip of 1,024 bits made by Siemens, on three wires |
| 2 | `t55xx` | What a reader sends to a T55xx radio tag (the gaps in its field), as a level on one wire |
| 3 | `maple_bus` | The bus between a Sega Dreamcast and its controllers: two wires that take turns as clock and data, 2 Mbit/s |
| 4 | `ieee488` | GPIB, the bus of laboratory instruments: eight data lines and a three-wire handshake |
| 5 | `flexray` | A bus in cars, 10 Mbit/s |
| 6 | `dcf77` | The German time signal: one bit a second, a minute to a frame |
| 7 | `z80` | The bus of the Z80 processor: sixteen address lines, eight data lines and strobes |
| 8 | `avr_pdi` | The two-wire interface through which Atmel's XMEGA microcontrollers are programmed |

One public specification for each is named in
`verif/heldout/specs2.tsv`, in the commit that put this section here and
before any session started. The organising session chose them, as in the
first round, and asked the sessions' own tool of each address whether the
text can be read and whether it covers the wire. Three first choices were
dropped that way and replaced: a copy of the Siemens data sheet that
showed three pages of ten; an application note on the Atmel interface
that names neither the order of the bits nor the idle time; and a web
article on GPIB without the codes of its commands. Three are long
documents of which the tool shows 100,000 characters at a time; the
sessions are told at which character the named chapter begins, and that
is logged with each run.

### How it came out

The round was run on December 11, 2026, between 22:05 and 22:55 UTC. **Of
the eight, seven speak the protocol and one speaks part of it. None was
shown not to fit, and no row is void.** The first round gave four, three
and one void row. Read the section "How far to trust this" before reading
anything into the difference.

The chip is the frozen one: every session worked on a copy of commit
`3a98e1a`, which differs from the registered commit only in this page and
the list of specifications. In it `src/` has the digest
`eece4ca7b51de3a92adc58e354749a7398cf526d0179ed239f31764cb1e1ca46` and
the model, the store's model, the instruction set and the assembler
`bd57257d1c9b489562caf41bc690f6ab0a27733b1e198cc963dfa3d514670a68`, the
two named above. `sw/tests/test_heldout_2.py`, which computes both, was
run in every copy after its session had ended, and passed in all eight.
No session changed a frozen file.

### The eight

The verdict in each row is the organising session's, by the four
definitions. Every session claimed the verdict its row has. "Instructions"
are counted by the assembler from the session's file. Rates are for a
40 MHz chip clock.

| Protocol | Verdict | What was shown | Program behind it | Fastest rate shown | Time |
| --- | --- | --- | --- | --- | --- |
| `sda2506` | **Speaks it** | The chip as the controller of the memory: read, erase, write, and the write that follows an erase. The decoder reports every command as sent; twelve wrong programs are refused, three of them only by the bench's model of the memory. One thing to know: the bytes a read brings back come from the memory, not from the chip, and with one sample a chip clock the decoder prints each of them one bit out of place, because it takes the data line in the very sample in which the clock falls. Recorded as an instrument of 800 kHz would record the same wires, the same decoder prints them right; the test has both | `sda2506`, 22 instructions, one machine | 133,333 bits a second, which is the data sheet's limit and not the chip's | 40 min |
| `t55xx` | **Speaks it** | What a reader sends to the tag: all seven kinds of command of the fixed-length downlink, the gated field on one pad. The decoder reports the bits and their fields; six wrong programs are refused. The decoder is run with its own two options for the gap lengths set to the data sheet's least values; with no options it reads the same program at longer gaps that the data sheet also allows | `t55xx` 16 instructions and `t55xx_carrier` 2; two machines | A 125 kHz field through the SPI port; as fast as the chip goes, a 20 MHz "field" and 300 to 590 kbit/s | 50 min |
| `maple_bus` | **Speaks it** | Packets in both directions and the reset pattern; the longest packet (1,025 bytes) goes out of the store with the host silent. The decoder reports every byte with its start and end pattern; four wrong programs and two wrong start patterns are refused. Not made: the special sequence for a light gun, whose description is in a figure the session could not read | `maple_tx` 29 instructions, `maple_rx` 18; one machine each | 2.67 Mbit/s keeping the article's least times; the console's own rate is 2 Mbit/s | 30 min |
| `ieee488` | **Speaks it** | The chip as controller and talker: commands, data with and without the end mark, parallel polls. The decoder reports every byte, every end mark and every poll; three wrong programs are refused by it and a fourth only by the bench's device. The decoder does not look at the two answering lines of the handshake at all: that the handshake is kept is shown against a device written by the same session | `gpib_source` 9 instructions and `gpib_acceptor` 6; two machines | 2.86 million bytes a second to a listener that answers in one clock | 22 min |
| `flexray` | **Speaks it** | One node sending frames on one channel: static and dynamic frames of 0 to 254 bytes, with the frame CRC made by the chip's CRC unit. The decoder reports every field with both CRCs right; eight wrong programs are refused. What "it" covers here is the coding of frames (the specification's chapters 3 and 4). The schedule of a FlexRay network, in which nodes keep a common clock and send in slots, was not attempted | `flexray_tx`, 31 instructions, one machine | 10 Mbit/s, the protocol's highest | 31 min |
| `dcf77` | **Speaks it** | The time code of a minute as a level on one pad. The decoder reports all 59 marks, every field and the three parities; four wrong transmitters are refused. A minute at 40 MHz is 2,400 million clocks, hours of the model, so the three minutes were run with the model's clock at 1,280 Hz and the divider scaled to match (same program, same tick); at 40 MHz the first mark was run and is exact to the clock | `dcf77`, 6 instructions, one machine | The protocol's own: one bit a second | 42 min |
| `z80` | **Speaks part of it** | The chip as the processor's side of the bus, for five kinds of cycle (fetch, memory read and write, input, output) with the eight data lines, the five strobes and three of the sixteen address lines. The decoder reports each cycle's kind and byte, and reads whole short programs back as their instructions; six wrong programs are refused, a seventh only by the bytes. What is missing: thirteen address lines. A Z80 drives 29 lines and the chip has 16 pads that drive, so the whole bus does not fit, and the row could as well read "does not fit" for it | `z80_cpu` 28 instructions, `z80_sample` 2, `z80_release` 2; three machines | A processor clock of 20 MHz; about 38,000 cycles a second with the host choosing each | 21 min |
| `avr_pdi` | **Speaks it** | The chip as the programmer: all eight instructions of the interface, with answers from a bench model of the microcontroller; the parity bit is made by the chip's CRC unit set to one bit. The decoder reports what was sent and what came back; four wrong programs are refused. The BREAK character is sent but not judged: the decoder stops with an error of its own at any BREAK, also on a waveform drawn by hand | `avr_pdi`, 30 instructions, one machine | A clock of 20 MHz on the wire (1.54 million characters a second) | 39 min |

Four runs were cut off in the middle, 31 minutes in, when the process that
runs the sessions on the organising session's computer stopped and
started again (`sda2506`, `t55xx`, `dcf77`, `avr_pdi`). Each went on from
its own record after one message, the same for all four and about the
tools only; it is in each run's `ORGANISER.md`. No other message went to
any run. The times above include the stop.

Each session's report, programs, driver and test are in
`verif/heldout/runs2/<name>/`, with `ORGANISER.md`. The organising
session ran each test file itself afterwards, in the session's own copy,
changing nothing: `sda2506` 34 passed, `t55xx` 36, `maple_bus` 37,
`ieee488` 24, `flexray` 42, `dcf77` 19, `z80` 35, `avr_pdi` 37.

### The second role

Every session tried the other side of its protocol as well. As registered,
this changes no verdict.

| Protocol | The other side | How far it got |
| --- | --- | --- |
| sda2506 | The chip as the memory | Reads are answered by the chip alone, from the store, by looking up. Erase and write are handed to the host, because a program cannot write the store at an address |
| t55xx | The chip as the tag, hearing commands | Works on the model, two machines. Answering as a tag was not tried |
| maple_bus | The chip as a controller answering the console | Works: a second modelled chip hears the first one's request off the wires and answers |
| ieee488 | The chip as listener, and as an instrument | Works: it takes its own address off the bus, answers a serial and a parallel poll, and raises a service request |
| flexray | Receiving | Works within limits: one sample a bit where the specification asks for a vote of five, and it follows a sender whose bit is 2.5% short to 5.5% long |
| dcf77 | Receiving | Works on the model: finds the missing mark with the watchdog and drops a minute with a lost mark |
| z80 | The chip as a memory on the bus | A read-only memory of 32 bytes from the store, by looking up, for a processor clock of 4 MHz; at 5 MHz the byte comes too late. Not a memory that is written |
| avr_pdi | The chip as the microcontroller's side | One instruction of eight, answered from the store by looking up, up to a 3.33 MHz clock |

### What was used of what is new

- **The store's streams** (a queue fed from, or emptied into, the store
  with the host silent): five sessions (`maple_bus`, `ieee488`, `flexray`,
  `dcf77`, `avr_pdi`). The GPIB session measured the difference: 1,088
  clocks a byte with the host feeding, 14 from the store.
- **Looking up:** three sessions, each for the second role, where the chip
  is a memory (`sda2506`, `z80`, `avr_pdi`).
- **Pages** (a program that goes on in another page): none.
- **FIFO data on four lines:** none. The sessions that needed data faster
  than the host port took it from the store.
- `t55xx` used none of them and missed nothing.

### What the chip would have needed

Every item is a session's finding, in the order of how often it came up.

| What was missing | Where it showed |
| --- | --- |
| **A program cannot write the store at an address.** The chip can be a memory that is read, not one that is written | `sda2506` (erase and write go to the host), `z80` (no RAM), `avr_pdi` (the storing instructions) |
| **A machine can wait for, or jump on, one pin only.** Watching two lines at once costs a loop that polls | `ieee488` (a talker interrupted by either of two lines), `sda2506` (clock and chip-enable together: five instructions), `avr_pdi` (no way to check an answer's parity in the program) |
| **Several clocks from a pad to an answer** (also found in the first round) | `z80` as a memory (275 ns after the strobe: 4 MHz, not 5), `avr_pdi` as the device (3.33 MHz, not 4) |
| **The store's words are 16 bits** | `z80` (a cycle is 17 bits, so cycles cannot be streamed), `avr_pdi` (an answer of 15 characters at most to an instruction) |
| **The CRC unit starts from zeros or ones only**, and there is one of it | `flexray` (its start values are neither; the program shifts 24 bits in first, which works. Two channels, or sending while receiving, would need a second unit) |
| **Too few pads that drive** | `z80`: 29 lines against 16 |
| **An output pad is low from reset** (also found in the first round) | `z80`: every strobe is active until the host's first write |
| **Two actions on pins in one tick** | `z80` spent two small machines on it |
| **A machine cannot add** | `dcf77`: the chip cannot keep the time by itself; the host, or 102 minutes laid down in the store, supplies it |
| **A machine that looks up has both its queues taken** | `sda2506`: telling the host anything costs a second machine |
| **The documents:** the stream's "running" bit reads 0 while its last word is still on its way, and a stream started in that moment loses that word; a host that asks in every clock holds up the stream it waits for | `maple_bus` |

Of the first round's list, the faster way in and the memory to look into
did not come up again as missing; the word a machine cannot keep aside
and the watchdog's powers of two did not come up at all in these eight.

### The two rounds side by side

| | First round (December 10) | Second round (December 11) |
| --- | --- | --- |
| Speaks it | 4 | 7 |
| Speaks part of it | 3 | 1 |
| Does not fit | 0 | 0 |
| Not done, or void | 1 (void) | 0 |
| Time a session took | 18 to 42 minutes | 21 to 50 minutes |

Sixteen protocols in two draws do not make a trend. The eight of the
second round are other protocols than the eight of the first, and nothing
here says they were equally hard. What can be said is narrower: the two
things the first round found missing and the chip then got (a way to feed
a machine faster than the host port, and a memory to look into) were
used by seven of the eight sessions, unprompted.

### How far to trust this

- **The writer is the same AI model that built the chip**, without its
  history. This is still the weakest point.
- **These sessions could read the first round's eight runs**, as the
  registration says. They started with more than the first round's
  sessions had: how such a run is laid out, how the decoder is driven, and
  what tripped the earlier sessions.
- **The specifications were read through a tool that answers questions
  about a page** and does not show the page. No drawing came through.
  Every session names what it had to settle without one; the `z80`
  session took several edges of the bus from what it remembered of the
  drawings and lists them, and the `avr_pdi` session says that two
  details of the instruction codes are confirmed by the decoder and not
  by the manual.
- **The decoders check less than the specifications ask.** Every session
  found a wrong program or a wrong waveform that its decoder accepts
  (a FlexRay frame with no low bit in its end sequence; DCF77 marks half
  as long as they should be; a tag's field at half its frequency; a GPIB
  source that does not wait for its answer). Each wrote stricter checks
  of its own from its reading of the specification and kept the case as
  a test. Those checks are useful and not independent.
- **Where the other end is a device, the device is a model the same
  session wrote** (the memory, the microcontroller, the GPIB instrument).
- **`flexray` and `z80` are verdicts about less than the name says**: the
  coding of frames, not a network's schedule; the cycles of a bus with
  three address lines, not the bus.
- **The organising session chose the eight specifications**, after the
  draw and before any session started, and replaced three first choices
  that the tool could not read whole.
- **Nothing ran on the Verilog.** Every result is on the reference model,
  which the Verilog is compared with on every clock elsewhere
  ([verification.md](verification.md)). (The next day the tests were run
  with the Verilog beside the model: "Afterwards", below.)
- **One session's process listing showed the command lines of others'**
  (`sda2506`, `dcf77` say so themselves). Both say they opened nothing.

The round is closed.

### Maple after the round

The [replacement sender](../sw/examples/maple_tx.pio) preloads the
two outputs while waiting for SDCKB. Neither pad changes data and
enable together in the [follow-up](program-limits.md). The sender still
drives highs. The round and its recordings below use the original sender.

### Afterwards: the same tests with the Verilog beside the model

December 12, 2026. This is not part of the round and changes nothing
above.

Every test of the eight runs was run again, unchanged, with a simulation
of the chip's Verilog beside each model
([verif/replay](../verif/replay/README.md)). On every clock the Verilog
is given what the test gives the model, and must drive the same pads to
the same levels and give the host the same answers.

| Run | Tests | Chips simulated | Clocks | Tests in which the Verilog differed |
| --- | --- | --- | --- | --- |
| avr_pdi | 37 | 37 | 535,410 | 0 |
| dcf77 | 19 | 21 | 17,397,198 | 0 |
| flexray | 42 | 66 | 374,207 | 0 |
| ieee488 | 24 | 26 | 351,368 | 0 |
| maple_bus | 37 | 63 | 848,064 | 0 |
| sda2506 | 34 | 46 | 16,321,214 | 0 |
| t55xx | 36 | 44 | 4,032,418 | 0 |
| z80 | 35 | 43 | 144,748 | 0 |
| all eight | 264 | 346 | 40,004,627 | 0 |

The 264 tests passed as in the round. This round's chip had the store,
so the streams and the look-ups of five of these runs went through the
Verilog's store as well.

Here the Verilog and the model are the round's own: `src/` and the model
files of `main` at commit `167c1f5`, where this was run, still have the
two digests registered for the round ("The chip, frozen"). As for the
first round ([held-out.md](held-out.md), "Afterwards"), this is the
Verilog and not the layout, and it was run by hand, not by the automatic
runs.
