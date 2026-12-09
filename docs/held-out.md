# A held-out round: protocols nobody here chose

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

*None yet. The draw is on December 10, 2026, at 12:00 UTC.*
