# The held-out round, a third time: everything that is left

**In one sentence:** the test of December 10 and 11, in which protocols
nobody here chose are given to a writer that has not built the chip, is
run once more on the chip as it is now, with every protocol the first two
rounds left over, 23 of them, and with a different AI tool as the writer.

This page is the registration. It is written before any task of the round
is started, and nothing above the heading "Results" changes after that.
The first two rounds, their rules and what they found are in
[held-out.md](held-out.md) and [held-out-2.md](held-out-2.md); this page
repeats a rule only where the third round differs.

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
and a question about the memory block's outline file is open with the
shuttle's maintainers and may need a different setting while the round
runs.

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

Not yet run.
