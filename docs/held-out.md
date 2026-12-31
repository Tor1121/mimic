# A held-out round: protocols nobody here chose

**Result: 4 of 8 work in full and 3 in part. One does not count, because we had named a
document that could not be opened.** [Details](#results). *This line was added later. What follows is the
registration as it stood before the draw.*

*New here? [start-here.md](start-here.md) explains what a program for this
chip is.*

> **In short.** The claim of this project is that the chip speaks
> protocols it was not built for, by loading a program. Every protocol in
> [protocols.md](protocols.md) was picked by the people who built the
> chip, who knew what would fit. This page fixes, *before the fact*, a
> test where nobody picks: a public random number draws eight protocols
> from a list kept by other people, the chip's Verilog stays as it is, and
> somebody who has never seen the chip's history writes the programs.
> Whatever comes out is reported here, including what does not fit.

**Status: registered, not yet drawn.** The draw is on December 10, 2026,
at 12:00 UTC. Nothing below may change after that moment, and the results
will be added under "Results" without touching what is above them.

(Two other entries to the same competition ran rounds of this kind before
this one, and the method here, a public random beacon drawing from
sigrok's list of decoders, follows one of them. The rule, the pool and the
code are this project's own.)

## Why a test that is fixed in advance

A list of protocols that work proves less than it seems to, because the
list was made by people who could leave out what does not work. There are
three ways such a list can flatter a chip, and each rule below closes one.

| How a list can flatter | The rule that closes it |
| --- | --- |
| The protocols are chosen to suit the chip | They are drawn by a random number that does not exist yet, from a list made by other people for another purpose |
| The chip is changed until they fit | The Verilog is frozen: its files are named below by their SHA-256 |
| The programs are written by somebody who knows every trick of the chip, over as many tries as it takes | Each program is written once, by a new session that gets the documents and the protocol's specification and nothing else, within a time limit |
| Only the successes are shown | Every one of the eight gets a row in the results, with one of four verdicts defined below |

## The chip, frozen

The files in `src/` (the Verilog and the build's settings) as they are in
commit `aad502b`, the last commit that changed them; every build since is
of these files. And the three files that say what a program means: the
reference model, the instruction set and the assembler. SHA-256 over each
group, each file as its name, a zero byte, its content and a zero byte, in
alphabetical order:

```
src/ (eleven files)                    3b17039b79a47c6a28100e8ff25d2eddc3cc8ad8c7238961e42c2c0b87f28977
sw/mimic/ asm.py, isa.py, model.py     cf634bac6b3e68199e86b5afb539a5f260df189365e5865c5005a04cc55920d2
```

`sw/tests/test_heldout.py` computes both on every push while the round is
open. Programs, drivers and tests may be added; these files may not
change for the round.

## The pool

sigrok is a logic-analyser project whose protocol decoders were written by
many people over more than ten years, for captures from real hardware. Its list
is the pool because nobody here made it.

The rule, in `verif/heldout/pool.py`:

1. Every decoder of libsigrokdecode at commit `71f4514` (131; the
   snapshot is `verif/heldout/decoders-71f4514.tsv`).
2. Keep those that read raw logic levels (68). The others read the output
   of another decoder and are not a protocol on wires of their own.
3. Drop the seven measuring tools (tag `Util`: an edge counter, a jitter
   meter and the like).
4. Drop the 21 whose protocol this repository already speaks, each named
   with where in `verif/heldout/touched.tsv`.

That leaves 40:

```
ac97 am230x aud avr_pdi caliper cec cjtag dcf77 dsi em4100 em4305 flexray
ieee488 ir_irmp ir_rc6 ir_sirc lfast lpc maple_bus mcs48 mdio microwire
miller morse pjdl qi rc_encode sae_j1850_vpw sda2506 sdq seven_segment
sle44xx stepper_motor swim t55xx tdm_audio tlc5620 usb_power_delivery
xy2-100 z80
```

Some of these will not fit and are in the pool anyway: a Z80 bus has more
wires than the chip has pads, and FlexRay runs at 10 Mbit/s. Leaving them
out would have been choosing.

## The draw

drand is a public service that publishes a random number every three
seconds, signed by a group of independent organisations so that nobody,
they included, can know it early or change it afterwards.

- The number: drand's quicknet chain, round 34,700,212, which is the
  first round at or after **2026-12-10 12:00:00 UTC**.
- The eight: rank the 40 names by the SHA-256 of that round's randomness
  (64 hex characters), a colon and the name; take the first eight.

`python3 verif/heldout/pool.py draw <randomness>` prints them. The
registration counts only if this page is on the `main` branch before that
time, which GitHub's record of the merge shows. If it is not, the round is
void and a new time is named in a new commit.

## Who writes the programs, and with what

One new session of the AI model for each protocol. It gets:

- the repository at the frozen commit, with its documents, its examples
  and its tests;
- the brief in `verif/heldout/BRIEF.md`, the same for every protocol;
- one public specification of the protocol, chosen and named (address and
  date or revision) in `verif/heldout/specs.tsv` after the draw and before
  any session starts.

It does not get this project's working history, the other entries, the
other seven sessions, or help. It may run sigrok's decoder as a judge but
is told not to read the decoder's source. It has 90 minutes. Its final
report is kept as written in `verif/heldout/runs/<name>/`.

The session that organises the round (and wrote this page) knows the chip
well. It may relay a broken tool or a missing file, and each such message
is logged in the run's directory. It may not hint, review or repair.

This is the weak point of the test and should be read as one: the writer
is the same AI model as the one that built the chip, only without its
memory. It is blind to the history, not a different mind.

## The four verdicts

Each protocol gets one, by these definitions and no others.

| Verdict | Means |
| --- | --- |
| **Speaks it** | sigrok's decoder at the pinned commit, unmodified, reads the chip's pads from the reference model and reports the content the test sent, for three contents drawn from a seed; and a program made wrong on purpose is not accepted |
| **Speaks part of it** | The same for a part that the report names (one direction, one frame type, a lower speed), with what is missing |
| **Does not fit** | The session shows why: too many wires, too fast for the clock, too long for the program memories, or a mechanism the chip lacks |
| **Not done** | The time ran out or the result does not pass, with no demonstration that it cannot be done |

Where a protocol has a second role that the chip could play (answering as
well as asking), it is tried and reported on the same row, and does not
change the verdict.

## What will be reported

For each of the eight: the verdict; the program's size in instructions and
the machines it takes; the fastest rate it was shown at; what the decoder
printed; how long the session took; every message from the organising
session; and, for whatever does not fit, what the chip would need. The
last item is the most useful one: it says what to build next.

## Results

[Check the selection, frozen files and run records](../sw/tests/test_heldout.py).
The same AI model that built the chip wrote rounds one and two in fresh
sessions, one per protocol. Each received the frozen checkout (including
docs, examples and tests), [a brief](../verif/heldout/BRIEF.md) and one public specification. It could
run the pinned decoder but was told not to read its source. It received
no prior working history or access to sibling sessions. Round two could
read the first round's archived runs. The session rules describe the experiment. Replaying a waveform cannot
establish what a writer saw. See [the comparison](held-out-3.md#the-three-rounds-side-by-side).

The round was drawn and run on December 10, 2026. **Of the eight, four
speak the protocol, three speak part of it, and one row does not count,
through a failure of the organising session and not of the chip. None was
shown not to fit.** Everything above this heading is as it was registered;
the line that says "not yet drawn" is left standing on purpose.

### The draw

drand quicknet, round 34,700,212, randomness
`944794558f9136d5682b8214f468623f8621fd0f116566e7b96bdf88806290f1`.
`python3 verif/heldout/pool.py draw` with that number prints, in this
order: `ir_irmp aud em4100 am230x mcs48 tdm_audio lpc xy2-100`.

The organising session could not fetch the number itself (the computer it
runs on is not allowed to reach drand). The project's owner opened the
round's address and pasted what it showed, 1 hour 48 minutes after the
round's time. The number of a round cannot change, and anybody can fetch
it and run the line above.

The chip is the frozen one: every session worked on a copy of commit
`099f9cd`, in which `src/` has the digest
`3b17039b79a47c6a28100e8ff25d2eddc3cc8ad8c7238961e42c2c0b87f28977` and the
model, instruction set and assembler
`cf634bac6b3e68199e86b5afb539a5f260df189365e5865c5005a04cc55920d2`, the two
named above. No session changed them.

### The eight

The verdict in each row is the organising session's, by the four
definitions above. Where it is stricter than what the session claimed, the
row says so. "Instructions" are counted by the assembler from the
session's file; where a session wrote more programs than the verdict needs,
the ones behind the verdict are named. Rates are for a 40 MHz chip clock.

| Protocol | Verdict | What was shown | Program behind it | Fastest rate shown | Time |
| --- | --- | --- | --- | --- | --- |
| `am230x` | **Speaks it** | The one-wire bus of a humidity sensor (AM2302, DHT22), both ends: the chip as the sensor and as the microcontroller that asks. The decoder reports every bit, byte and the checksum as sent; six wrong programs are refused (one of them only by comparing the bytes: the decoder alone was satisfied) | `am230x_sensor` 25 instructions, `am230x_host` 16; one machine each | The protocol's own: bits of 77 to 120 microseconds, every level to the microsecond of the data sheet | 27 min |
| `tdm_audio` | **Speaks it** | Multi-channel audio (frame pulse, bit clock, data): the chip makes the clocks and sends 1 to 8 channels of 16 to 32 bits. Also receives, and sends on a stranger's clocks | `tdm_tx` 7 instructions, one machine | Bit clock 20 MHz on the pads; unbroken through the SPI port 4.1 MHz, which is less than the specification's own example (12.3 MHz) | 20 min |
| `mcs48` | **Speaks it** | The program-memory fetch of an Intel 8048: the chip plays the processor (address out, latch pulse, read strobe, byte in) on 14 pads. The decoder reports address and byte of every fetch | `mcs48_cpu` 19 instructions, one machine | 1.4 microseconds a fetch (the fastest part in the manual: 1.36) | 18 min |
| `em4100` | **Speaks it** | A 125 kHz identity card (EM4100) in its Manchester version, the only one the decoder reads: 64 bits with their parities, sent round and round with no host. A reader for such cards was written too | `em4100_tag` 15 instructions, one machine, one pad | The data sheet's fastest (4,688 bit/s); the program itself runs to 2.5 Mbit/s | 41 min |
| `aud` | **Speaks part of it** | Renesas's debug port (AUD), branch trace mode: the chip sends destination addresses shortened as the manual says, comparing each with the one before inside the chip. The other mode of the manual, RAM monitor, was written for both sides and has no judge; the session claimed "speaks it" for the mode the decoder reads and named this stricter word itself | `aud_tx` 22, `aud_cmp` 30, `aud_dup` 7: three machines | Clock 20 MHz; RAM monitor 2.5 MHz, where the manual allows 10 | 31 min |
| `ir_irmp` | **Speaks part of it** | Infrared remote controls: twelve of the about fifty codes this decoder knows (NEC, Sony's, RC5, RC6, Samsung's and others), in five ways of coding a bit. Five more codes were tried and not read; three cannot be written from the specification; the rest were not tried | five programs of 8 to 20 instructions, one machine, loaded as needed | The codes' own times (bursts of 444 microseconds and up) | 42 min |
| `lpc` | **Speaks part of it** | The PC's Low Pin Count bus: the chip as host, read cycles. Writes, wait states and aborts were written and answered by a bench peripheral, but the decoder cannot follow them | `lpc_host` 32 of 32 instructions, one machine | Clock 20 MHz, where the bus runs at 33 MHz: the chip needs two of its clocks for one of the bus | 27 min |
| `xy2-100` | **Not done** | Laser scanner positions. **This row does not count.** The address named as the specification refused the session's reader every time, so the session wrote from what it already knew, and said so at the top of its report. What it wrote passes the decoder (positions on three lines, clock 20 MHz, 8 instructions a line), and is kept; but the test was "from the documents and the specification", and that test was not made. The organising session had opened the other seven specifications before naming them and not this one | (`xy2_100_tx` 8 instructions a line) | | 33 min |

Each session's own report, programs, driver and test are in
`verif/heldout/runs/<name>/`, with `ORGANISER.md`, which holds every word
the organising session gave that run beyond the brief. The organising
session ran each test file itself afterwards, changed nothing, and got:
`am230x` 13 passed, `tdm_audio` 85, `mcs48` 25, `em4100` 19, `aud` 36,
`ir_irmp` 34 passed and 5 skipped (long runs at the real clock, which the
session says it ran), `lpc` 23, `xy2-100` 39.

### What the chip would have needed

This is what the round was for. Every item is a session's finding, in the
order of how often it came up.

| What was missing | Where it showed |
| --- | --- |
| **A faster way in for data.** The SPI port carries 5 Mbit/s at most, less than several of these protocols carry on their wires | `tdm_audio` (a full audio stream cannot be kept fed), `xy2-100` (a new position in every word), `mcs48` (answering as a memory) |
| **A machine cannot keep a word aside.** X, Y and the two shift registers are all there is, and a comparison uses all four | `aud` spent a whole machine on handing another one copies; `em4100` had to read its own pad back |
| **No memory a program can look into.** Asked to be the memory of an 8048, the chip has nothing an address could select | `mcs48`, second role: shown not to fit |
| **Two chip clocks for one clock on the wire.** A bus that runs at 33 MHz would need a 67 MHz chip, or a machine that steps on a pad's edge | `lpc` |
| **Several clocks from a pad to an answer** (two through the input synchroniser, then an instruction). Too many where the other side makes the clock and expects an answer within the same period | `aud` (RAM monitor), `lpc` (as the peripheral), `xy2-100` (status line) |
| **An output pad is low from reset until the host sets it.** A line that rests high is wrong until then | `mcs48` (its read strobe), `ir_irmp` |
| **The watchdog counts in powers of two** | `am230x`: "at least 1 ms" becomes "at least 0.5 ms" |
| **The documents:** which words the assembler refuses as labels; what `out` does when it reaches the end of a word in the queue | `am230x`, `aud`, `ir_irmp` |

Nobody needed a new instruction. Where a session used what the chip adds
to PIO, it was the stall watchdog, the links between queues and the
inverters at the pads.

### How far to trust this

- **The writer is the same AI model that built the chip**, without its
  history. The page said so before the round and it is still the weakest
  point.
- **The specifications were read through a tool that answers questions
  about a page**; it does not show the page. Timing diagrams and figures
  did not come through. Several sessions say where they had to choose (which
  clock edge data changes on, which way round a Manchester 1 is) and that
  the decoder then agreed, or could not tell.
- **The decoders check less than the specifications ask.** Most do not look
  at times at all. The sessions added checks of their own for that, written
  from their own reading: useful, and not independent.
- **One thing was shaped to the judge.** The `lpc` session moved one signal
  by half a bus clock so that the decoder would read the cycle, and argues
  that this is still inside the specification. It says so itself.
- **The organising session chose the eight specifications**, after the
  draw and before any session, and got one wrong (`xy2-100`).
- **The judge had to be put together.** The packaged sigrok lacks ten of
  the forty decoders of the pool, so the sessions ran the decoders of the
  registered commit from a copy of sigrok's source, and for `ir_irmp` a
  library built from that same copy. With these newer decoders two of this
  repository's own older decoder tests fail, because the DMX512 decoder has
  renamed a channel since the packaged version; nothing was changed for
  that during the round.
- **Three sessions could not write their report file** (their tool refused
  it); each handed the report over as its last message and the organising
  session saved it unchanged. One session waited some minutes for a
  permission at its start.
- **Everything ran on the reference model**, as registered: nothing on the
  Verilog, nothing on hardware. (Two days later the tests were run with
  the Verilog beside the model: "Afterwards", below.)
- Sessions took 18 to 42 of their 90 minutes.

The round is closed. The chip may change again after this; these results
are about the chip named above.

### Afterwards: the same tests with the Verilog beside the model

December 12, 2026. This is not part of the round and changes nothing
above.

The round ran on the reference model. The chip is the Verilog. So every
test of the eight runs was run again, unchanged, with a simulation of the
chip's Verilog beside each model ([verif/replay](../verif/replay/README.md)).
On every clock the Verilog is given what the test gives the model: the
levels on the pads and the host's access. It must drive the same pads to
the same levels and give the host the same answers; the first clock on
which it does not fails the test.

| Run | Tests | Chips simulated | Clocks | Tests in which the Verilog differed |
| --- | --- | --- | --- | --- |
| am230x | 13 | 15 | 5,129,652 | 0 |
| aud | 36 | 47 | 183,129 | 0 |
| em4100 | 19 | 43 | 8,069,481 | 0 |
| ir_irmp | 34 | 45 | 3,283,964 | 0 |
| lpc | 23 | 26 | 69,074 | 0 |
| mcs48 | 25 | 25 | 153,962 | 0 |
| tdm_audio | 85 | 90 | 664,140 | 0 |
| xy2-100 | 39 | 51 | 451,752 | 0 |
| all eight | 274 | 342 | 18,005,154 | 0 |

The tests passed as they had in the round (`ir_irmp` again skips its five
long runs). Since the Verilog's pads were the model's on every clock,
what sigrok's decoders and the sessions' own checks read off the model's
pins they would have read off the Verilog's.

Three things this is not:

- **It is today's Verilog and today's model** (`main` at commit `167c1f5`,
  which has the store and the four data lines), not the chip that was
  frozen for the round. The programs, drivers and tests are the round's.
- **It is the Verilog, not the layout.** The layout is tied to the Verilog
  by a proof made for every build ([verification.md](verification.md),
  layer 9), not by these tests.
- **It was run by hand** (`make heldout` in `verif/replay`, about twenty
  minutes for both rounds), not by the automatic runs, which do not have
  the round's decoders.

*Since then:* the chip gained four changes on December 12 (a host write
that waits, the pin comparator, the spike filter, a program writing the
store). On December 13 both rounds were replayed again on that Verilog,
by a second AI tool on its own machine: the table came out the same,
line for line (`verif/replay/heldout-2026-12-13.tsv`).
