# Program number {number}: {name}

You get a chip, a sheet that describes one wire protocol, and one delivery.
Write the program that makes the chip the **device** of that sheet. You are
one of 40 writers. Each has another sheet, and none sees another's work.

## What you have

- `mimic.zip`: the repository of the chip, as it was frozen. Unpack it and work
  there. Do not fetch the repository from GitHub, and do not look at its other
  branches or pull requests: the work of other writers may be there later.
- `{sheet}`: your sheet. It is the only description of the protocol. Nobody can
  answer a question about it. If something seems open, decide, and write down
  what you decided and why.
- `INTERFACE.txt`: how time, wires and the two sides work in the tests.

Start with `docs/start-here.md`, `docs/tutorial.md`, `docs/isa.md` and
`docs/registers.md`, then `verif/invented/`. The model of the chip and `play`
need nothing but Python 3.11 or newer. Only a run with `INVENTED_VERILOG=1`
needs more: Verilator and a C++ compiler, from `apt-get install verilator g++
make` or from `bash tools/setup_env.sh` (3 GB).

Two practice protocols are worked out completely in `verif/invented/`: the
sheets and the hidden tests in `practice/`, the programs in `rehearsal/`.
`lane.py` passes. `lane_alone.py` passes too, without any help from the
processor: it keeps several pages of program in the store and calculates with
tables. `ridge.py` passes only when the messages come slowly: its header says
why. You may copy from all three.

## What you deliver

One zip, `{number}.zip`, with

1. `candidate.py`: `setup(desk)` loads the chip before the wires have power,
   `serve(desk)` runs from power-up and never ends. `verif/invented/chip.py`
   describes `desk`. The file stands alone: it imports only from `mimic` and
   Python's standard library.
2. `test_candidate.py`: your own test. It contains a requester you wrote from
   the sheet, and it uses `play` from `verif/invented/play.py`.
3. `REPORT.md`: what the chip does, what the processor does, what you decided
   where the sheet was open, what you ran with which result, what does not work.

Deliver once, when you are done. There is no time limit and no second attempt.
Deliver also if it does not work or only half: the report then says so.

## The rule for the processor

The chip is a protocol chip and has almost no arithmetic. So a small processor
beside it may calculate. **The chip deals with the wires, the processor with
bytes.**

The chip alone:

- finds the start, the end and the pauses of a message
- turns wires into bits and bits into bytes
- measures every duration and decides whether it is legal
- makes every wire change of the answer at the right time

The processor may:

- receive bytes, and signs the chip has decided on, such as "the message ended
  properly" or "this message was damaged"
- rearrange or invert the bits of a byte in a fixed way
- calculate checksums and the bytes of the answer, and keep the state between
  messages
- tell the chip to answer or to stay silent, and choose from the times that the
  sheet allows

The processor must never receive a wire level, a duration, a count of clocks or
edges, or bits that still have to be decoded with the help of time. It must not
drive or time a wire. It uses the SPI port, the interrupt pin and the output
pads 12 to 15, all through `desk`, and it may not read registers that show pads
or program counters. A program that breaks this rule fails, also if all its
answers are right.

If the processor does nothing after `setup`, write `ALONE = True` in
`candidate.py`. Those programs also count in a second score. It is extra: a
program that is right with the processor's help counts fully in the first.

## How it is judged

The hidden test imports your file unchanged and sends 40 requests in one run:
messages from the shortest to the longest the sheet allows, at every legal
speed, and damaged ones that must get silence, exactly as the sheet says. Then
only the wires are judged: every bit and every time of every answer. A state
that is kept between messages is not reset inside a run.

**Pass** means that every request of five runs is right: three with varying
times, one with all times at their shortest and one at their longest. The seeds
come from a public random number that does not exist yet. The chip's model and
its Verilog have to agree on every clock.

A limit is exact for what you send. When you receive, the tests keep 100 ns of
distance from every limit (INTERFACE.txt), and the chip sees an edge up to 42 ns
late.

## Numbers that help

At 48 MHz a clock is 20.83 ns. Each SPI transaction also costs the processor 24
clocks to think, which is included here:

| The processor | Clocks |
| --- | ---: |
| asks for the status byte (`desk.host.bus.poll()`) | 88 |
| reads one byte of a queue, four lines, 8-bit words | 120 |
| reads one 16-bit word, four lines | 136 |
| reads two of them in one transaction | 168 |
| reads a 32-bit register, four lines | 360 |
| writes one byte to a queue, four lines, 8-bit words | 96 |
| writes seven bytes in one transaction | 168 |

- The answer has a latest start. Read the bytes while the message is still
  coming, and have the first bytes ready before it ends.
- A long message sent fast is the hardest case. The queue holds eight words.
- After a message that breaks off, the next one must still work. Test every
  kind of damage followed by a good message.
- Try the program at several phases (0, 7, 14, 20) and with
  `INVENTED_VERILOG=1` after `make -C verif/replay`.
- One run of 40 requests takes one to three minutes.

## Rules

Do not change a file of the repository. Do not search the web for the protocol:
it was invented for this test. Do not push anything anywhere. Work alone, from
the sheet: start no other agents, and do not look into earlier chats, saved
memory or project files. Name no person in your files.
