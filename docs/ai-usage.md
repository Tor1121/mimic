# How AI was used

The competition asks entrants to say how AI tools were used. This page is
the short answer; [ai-usage-log.md](ai-usage-log.md) is the day-by-day
record. "The owner" is the person who entered the competition and owns this
repository.

## Who did what

An AI (Claude, by Anthropic, working as a coding agent) wrote the Verilog,
the software model, the tests and the documents, and proposed most of the
design.

The owner ran the project. He chose what to build and in what order, set
the rules the work had to keep, decides what goes into the chip, did the
work on real hardware, and brought in outside criticism.

| The owner's rules |
| --- |
| Nothing that changes the chip's hardware goes into `main` without a complete build that passes every job, and his agreement |
| New features are built on branches and tried with trial builds first |
| The documents must be readable by a second-year student |
| This record must stay true: who decided what, and what went wrong |

| When | A decision of the owner's |
| --- | --- |
| Dec 4 | The order of work: make the design smaller, then add features, speed last. The features: FIFO links, then the CRC unit and line coder (so that USB becomes possible) |
| Dec 5 | Ethernet sending at once, receiving later on its own branch; a test on an FPGA board, for which he bought the parts |
| Dec 6 | Each new feature on a branch, merged only after a clean build and his yes. In this way: CAN, Ethernet receiving, the 40 MHz clock |
| Dec 7 | A logic analyser as a program, with no new hardware |
| Dec 7 | The plan for speed: finish and test this design on the FPGA board first, try a redesign afterwards on a branch |
| Dec 7 | The rule his Pico measurement showed to be wrong is changed in the chip, once its build has passed (it passed on December 8) |
| Dec 8 | Demonstrations with pictures of the wires before more features; a check whether the USB device could be a keyboard (it cannot, as programs alone); every document read through for mistakes before anything else is added |
| Dec 8 | Of three ways on for the USB device, the one that changes no hardware: a program on a computer reads a board's switches and sets its lights through it. And `info.yaml` to name the 40 MHz the build guarantees |

**On hardware, the owner** put six questions to a real RP2040 on a
Raspberry Pi Pico. One answer differed from the AI's model and from the
emulator the model had been checked against: the only fault in the design
found by hardware at that point, and one no simulation here could have
found. He then ran 300 random programs on the Pico (all as the model
says), built the FPGA version of the chip, loaded it onto the board and
ran its scripts there. That session found a wiring fault and, behind it,
that the chip's SPI clock input takes a spike for an edge; and it found
that the AI's board scripts failed when run one after another. The same
evening he wired the board's USB pins to a plug and put it into his
laptop: the laptop gave the device up at the same step every time, which
was a fault in the AI's driver that every test had passed. With that
fixed, the laptop found the device and his program read the board's
switches and set its lights through it.

**From outside, the owner** had other AI sessions review the repository
and compare it with other entries. The README's opening, the decoders by
other people, the fault-planting tool and the Linux `ping` test followed
from those reviews.

## Why the result does not rest on the AI's word

Everything the AI wrote is checked by something it did not write.

| Checked by | What |
| --- | --- |
| Raspberry Pi's assembler | every program's encoding |
| An emulator of the RP2040, and a real RP2040 | what each instruction does |
| sigrok's decoders, the Linux kernel | the protocols |
| Proofs, and a comparison on every clock | that the circuit is the model |
| A tool that plants faults | that the tests would notice a wrong chip |
| Tiny Tapeout's flow | that it can be manufactured |

## What the AI got wrong

A selection; the log has all of it.

- Its rule for an IN that waits on a full FIFO was wrong, and so was the
  emulator's. The owner's Pico showed it.
- Its first latch design failed at reset in the gate-level simulation.
- Its first USB programs would have failed on a real line: found when it
  modelled the line as badly as the USB standard allows.
- Its first fault-planting tool counted a check that had not run as a
  catch, so every fault looked caught.
- Its board scripts had only ever been tried on a freshly reset chip. On
  the real board the second one hung after the first, and then crashed
  where it should have reported that, on an error type MicroPython does
  not have.
- Its USB driver could lose an answer when it handed the device a packet
  at the wrong clock: found on December 8, three days after it was
  written, by a simulation of the FPGA board.
- Its USB device answered at its old address for some milliseconds after
  being given a new one, and a real computer does not wait that long. The
  tests' driver did the change in no time, so no test showed it; the
  owner's laptop did, on the first evening.
- In the first days it took decisions of its own and merged some additions
  without the owner's review (the build's repair margin, the units added
  for USB). The log marks each. Since December 6 nothing goes into the
  chip without his agreement.
