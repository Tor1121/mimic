# How AI was used

The competition asks entrants to say how AI tools were used. This page is
the short answer; [ai-usage-log.md](ai-usage-log.md) is the day-by-day
record. "The owner" is the person who entered the competition and owns this
repository.

## Who did what

**The owner ran the project and made its decisions.** He chose to build on
Raspberry Pi's PIO and settled the architecture in a discussion with the AI
before any code was written. He chose what to build and in what order, set
the rules the work had to keep, decides what goes into the chip, did all the
work on real hardware and brought in outside criticism. Three times he went
on after the AI had advised against it, and all three are in the chip:
receiving Ethernet, 48 MHz, and the version with two CRC units and a larger
memory.

**He directed two AI tools, and they did the writing.** Claude, by Anthropic,
worked as a coding agent. It wrote the Verilog, the software model, the tests
and the documents, worked out the circuits in detail and proposed ways to do
things for him to choose from. Codex, by OpenAI, joined on December 12. It
reviewed that work, wrote proofs, tests and programs, and tried changes to the
design on branches of its own. One of those experiments brought the chip
[from 40 to 48 MHz](codex-experiment.md). The log names each tool wherever it
did the work.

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
| Dec 8 | Demonstrations with pictures of the wires before more features; a check of keyboard support in the original low-speed control device (the later digital keyboard uses full speed); every document read through for mistakes before anything else is added |
| Dec 8 | Of three ways on for the USB device, the one that changes no hardware: a program on a computer reads a board's switches and sets its lights through it. And `info.yaml` to name the 40 MHz the build guarantees |
| Dec 9 | A memory macro for the chip is studied, on branches outside `main`. When one of the flow's checks stopped that build on the macro itself, he was shown what it reported and decided how to go on: past it, with an exact check of our own in its place |
| Dec 9 | The measurement led to a report about the RP2040 emulator. Release 1.4.4 fixed it |
| Dec 10 | Another try at 48 MHz, which the AI had called too large to try then. It made the chip slower |
| Dec 11 | Four data lines for the FIFOs go in, after he asked twice what speaks against them. The memory's look-up is built |
| Dec 12 | A second AI tool, set up by him, to check the first one's work |
| Dec 17 | The second tool's 48 MHz design goes into the chip. Full-speed USB needs that clock |
| Dec 24 | The version with two CRC units and a larger memory is laid out again, when the AI advised waiting. One layout met every target |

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

The checks below provide evidence for particular results. The roles
and approval rules above are the project account. Test results cannot
establish authorship or document each approval.

| Checked by | What |
| --- | --- |
| Raspberry Pi's assembler | [Instruction words and metadata](../sw/tests/test_asm_vs_pioasm.py) for the example sets, with [a separate pass](check-it-yourself.md#pico-programs) for 22 programs |
| An emulator of the RP2040, and a real RP2040 | [Compared steps](../verif/oracle/differential.py) and [hardware corner cases](../verif/silicon/pio_corner_cases.py) |
| sigrok's decoders, the Linux kernel | [24 wire families and 39 device protocols](protocols.md), plus [network exchanges](../verif/linux/tap_ping.py) |
| Formal checks and clock-by-clock comparisons | Proofs cover stated properties. Random runs compare core and model on the tested clocks |
| A tool that plants faults | [Which planted changes were caught](../verif/mutation/unnoticed/results.md) |
| Tiny Tapeout's flow | [Layout, timing, routed tests and precheck](https://github.com/Tor1121/mimic/actions/runs/51821489180) |

## What the AI got wrong, and what caught it

These selected entries from the dated log identify the check that found each problem.

| What was wrong | What caught it | Whose check |
| --- | --- | --- |
| Its rule for an IN that waits on a full FIFO. The emulator it was compared with had the same rule | A measurement on a real Pico (Dec 7). [Issue 165](https://github.com/wokwi/rp2040js/issues/165) was fixed in rp2040js 1.4.4 | The owner's hardware |
| Its USB device answered at its old address for some milliseconds after being given a new one. The tests' driver made the change in no time, so no test showed it | A real laptop, on the first evening (Dec 8): the same four requests again and again | The owner's hardware |
| Its board scripts had only ever been tried on a freshly reset chip. The second hung after the first, then crashed where it should have reported that | The real board | The owner's hardware |
| Its first latch memory had a race when reset is released | The gate-level simulation, on the cells of the process | Simulation of the real cells |
| Its USB driver could lose an answer when it handed the device a packet at the wrong clock | A simulation of the FPGA board, three days after the driver was written (Dec 8) | Simulation of the board |
| Its first USB programs would have failed on a real line | A model of the line made as bad as the USB standard allows | A model from the standard |
| Its first tests for a group of small protocols passed while missing 43 of 111 planted timing faults | The fault-planting script | Planted faults |
| Its first fault-planting tool counted a check that had not run as a catch, so every fault looked caught | Running the unchanged design through the tool, which is now the first step of every run | A control run |
| It called one planted fault harmless after reading the code (Dec 8) | The whole fault-planting run: one catch more than it had predicted | Planted faults |
| On a branch for a memory macro it copied another project's build settings, among them ones that switch layout checks off (Dec 9) | The tool that reviews what the AI does refused the push. The rule since: a check that fails goes to the owner, and is never switched off by the AI | A review outside the AI's control |
| It added a sixth example to the page in the browser and not to the test that lists what each example must print, and offered the change for merging while the full suite was still running (Dec 9). The main branch's software job then failed | The automatic run on the main branch, read some hours later while working on something else. The page's own check had passed; the list in the test had not been looked for | The automatic runs |
| In the first days it took decisions of its own and merged additions without the owner's review (the build's repair margin, the units added for USB) | Ended by the owner's rule of December 6: nothing goes into the chip without his agreement. The log marks each earlier case | The owner |

Three more are from the December 9 memory study. The store was later adopted.
These examples belong here because each was caught by a
different kind of check on the same night:

| What was wrong | What caught it | Whose check |
| --- | --- | --- |
| A machine asked for a new program page a second time, while the first swap was under way, was let run too early. The model and the Verilog had the fault alike | A proof by induction: the first property written down did not hold. Comparing model and Verilog could not have shown it | The prover |
| The new block answered the host's reads only when a read was announced. The SPI port looks one clock earlier | The first whole-chip test of the block through the pins, at its first line | A test at the pins |
| A machine asked for a page in the very clock its last swap ended was not held | Setting the Verilog beside the model, clock by clock | The lockstep comparison |
