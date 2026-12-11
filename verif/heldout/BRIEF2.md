# Brief for one held-out protocol (second round)

You are asked to make a chip speak a protocol by writing a program for it.
You have the repository in front of you and one public specification of
the protocol. Nobody will answer questions about the chip: what you need
is in the documents.

## The chip

Mimic is four state machines that run the Raspberry Pi Pico's PIO
instruction set, each with a 32-instruction program memory, plus a few
units for a chip with no processor beside it, and a memory of 1,024 words
(the store) from which the chip can change a machine's program, feed and
empty a machine's queues, and answer a machine that asks for the word at
an address. Read, in this order:

1. `docs/start-here.md`: what the chip is.
2. `docs/tutorial.md`: one protocol built from its timing diagram to a
   tested program.
3. `docs/isa.md` and `docs/registers.md`: the instructions and settings.
   The store is the section "The store" of the second.
4. `sw/examples/*.pio` and `sw/mimic/drivers/`: programs and their host
   drivers, as models of how to write yours.
5. `sw/tests/sigrok.py` and `sw/tests/test_sigrok.py`: how a waveform from
   the model is given to one of sigrok's decoders.

The repository also holds the first round's eight runs
(`verif/heldout/runs/`), each with its report. You may read them as you
may read anything else here.

## The rules

- Do not change anything in `src/`, `sw/mimic/model.py`,
  `sw/mimic/store.py`, `sw/mimic/isa.py` or `sw/mimic/asm.py`. The chip is
  frozen. If the protocol needs something the chip lacks, that is a
  result: say what, and why no program can supply it.
- Write the program from the specification. You may *run* sigrok's
  decoder for the protocol as a judge. Do not read the decoder's source.
- If the address of the specification cannot be read, say so and stop.
  Do not write from what you remember of the protocol.
- You have 90 minutes. Leave time for the report.

## What to deliver

In `verif/heldout/runs2/<name>/`:

- `<name>.pio`: the program or programs.
- `driver.py`: what the host does (loading, settings, data in and out).
- `test_<name>.py`: a test that runs the program on the reference model
  (`mimic.sim.Sim`), gives the pads' waveform to sigrok's decoder, and
  compares what the decoder reports with what was sent, for three
  contents drawn from a seed. It must also show that a program made wrong
  on purpose is not accepted.
- `REPORT.md`: which of the four verdicts of `docs/held-out-2.md` you
  claim and why; instructions used and machines taken; whether the store
  was used and for what; the fastest rate you showed, for a 40 MHz chip
  clock; what the decoder printed; if a second role exists (answering as
  well as asking), whether you tried it; what you could not do, and what
  the chip would have needed for it.

Say what is true. "Does not fit", with the reason shown, is a full
answer. A program that passes by fitting the judge and not the
specification is not.
