# The held-out round, a second time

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
| A faster way in for data | FIFO data on four lines of the host port, and writes at a quarter of the chip's clock |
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

The sessions have not started. Results follow below this line.
