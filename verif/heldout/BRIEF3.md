# Brief for one held-out protocol (third round)

The text that started your task names one protocol by the name of
sigrok's decoder for it, `<name>` below, and gives one address of a public
specification. You are asked to make a chip speak that protocol by
writing a program for it. You have the repository in front of you and
that one specification. Nobody will answer questions about the chip: what
you need is in the documents.

## Setting up

The text that started your task gave this command. If you have not run
it yet:

```
git fetch https://github.com/Tor1121/mimic.git '+refs/heads/main:refs/remotes/origin/main' && git checkout -B heldout3/<name> origin/main && git config user.name Codex && git config user.email 284363894+Tor1121@users.noreply.github.com
```

## The chip

Mimic is four state machines that run the Raspberry Pi Pico's PIO
instruction set, each with a 32-instruction program memory, plus a few
units for a chip with no processor beside it, and a memory of 1,024 words
(the store) from which the chip can change a machine's program, feed and
empty a machine's queues, answer a machine that asks for the word at an
address, and take a word a machine writes to an address. Read, in this
order:

1. `docs/start-here.md`: what the chip is.
2. `docs/tutorial.md`: one protocol built from its timing diagram to a
   tested program.
3. `docs/isa.md` and `docs/registers.md`: the instructions and settings.
4. `sw/examples/*.pio` and `sw/mimic/drivers/`: programs and their host
   drivers, as models of how to write yours.
5. `sw/tests/sigrok.py` and `sw/tests/test_sigrok.py`: how a waveform from
   the model is given to one of sigrok's decoders.

The repository also holds the sixteen runs of the first two rounds
(`verif/heldout/runs/`, `verif/heldout/runs2/`), each with its report. You
may read them as you may read anything else here.

## The rules

- Do not change anything in `src/`, `sw/mimic/model.py`,
  `sw/mimic/store.py`, `sw/mimic/isa.py` or `sw/mimic/asm.py`. The chip is
  frozen. Do not change any existing file at all: everything you write is
  new and goes into your run's directory. If the protocol needs something
  the chip lacks, that is a result: say what, and why no program can
  supply it.
- Write the program from the specification. You may *run* sigrok's
  decoder for the protocol as a judge, at the revision named in
  `verif/heldout/decoders-71f4514.tsv`. Do not read the decoder's source,
  and do not read other people's implementations of the protocol.
- If the address of the specification cannot be read, say so and stop.
  Do not write from what you remember of the protocol.
- This is one task. Deliver once. Do not ask for a second task and do
  not plan one.

## What to deliver

In `verif/heldout/runs3/<name>/`:

- `<name>.pio`: the program or programs.
- `driver.py`: what the host does (loading, settings, data in and out).
- `test_<name>.py`: a test that runs the program on the reference model
  (`mimic.sim.Sim`), gives the pads' waveform to sigrok's decoder, and
  compares what the decoder reports with what was sent, for three
  contents drawn from a seed. It must also show that a program made wrong
  on purpose is not accepted.
- `REPORT.md`: which of the four verdicts of `docs/held-out-3.md` you
  claim and why; instructions used and machines taken; whether you used
  the store, looking up, writing the store at an address, the comparison
  of several pads (`PIN_MATCH`) or the four data lines, and for what; the
  fastest rate you showed, for a 40 MHz chip clock; what the decoder
  printed; if a second role exists (answering as well as asking), whether
  you tried it; what you could not do, and what the chip would have
  needed for it; and how long the task took.

Push once, at the end: one draft pull request against `main`, titled
`Held-out round 3: <name>`. Do not merge. Do not name any person.

Say what is true. "Does not fit", with the reason shown, is a full
answer. A program that passes by fitting the judge and not the
specification is not.
