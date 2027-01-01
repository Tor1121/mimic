# The documents, and which one to open

Every page in this folder, by what you want to know. The project's front
page is [../README.md](../README.md); where the project stands today is in
[../STATUS.md](../STATUS.md), with every figure and gap in [status-in-detail.md](status-in-detail.md).

## Start with one of these

| If you have | Open | What it is |
| --- | --- | --- |
| 5 minutes | [demo.md](demo.md) | Six demonstrations on the model of the chip, each with its output and a picture of the wires |
| A controller and a spare EEPROM | [no-host.md](no-host.md) | Watch Mimic take over I²C, then answer fixed ARP and ping requests with SPI idle |
| 10 minutes and the wish to try | [your-turn.md](your-turn.md) | Three small challenges in the browser, then a protocol of your own |
| 15 minutes | [tour.md](tour.md) | Evidence for the main claims and what remains untested |
| The list of all protocols | [everything.md](everything.md) | 212 protocols and devices, what each is, who checked it and where the proof is |
| An hour, or one question about a claim | [in-depth.md](in-depth.md) | The long version of the front page: every claim with its proof, the build in numbers, who checked what |
| 20 minutes and one digital logic course | [start-here.md](start-here.md) | What the chip is for and how it works, from the beginning |
| A Tiny Tapeout demo board and the chip | [first-day.md](first-day.md) | What to connect, run and measure, starting with the identity register |

## Learn how it works

| Page | What it is |
| --- | --- |
| [tutorial.md](tutorial.md) | One protocol (DMX512, stage lighting) built from its timing diagram to a tested program |
| [architecture.md](architecture.md) | The whole design, and the reason and the cost of each decision. Every section starts with a short summary |
| [what-each-addition-buys.md](what-each-addition-buys.md) | The same jobs with and without each addition, on the model and in Verilog |
| [pico-dma.md](pico-dma.md) | Processor work, SPI traffic and reply deadlines with a Pico W using PIO and DMA |
| [glossary.md](glossary.md) | Common terms used in these pages, in plain language |

## Look something up

| Page | What it is |
| --- | --- |
| [memory-waiver.md](memory-waiver.md) | Which memory errors can pass and what checks the rest of the chip |
| [two-step-check.md](two-step-check.md) | Why the memory's power is checked with two tool versions, and what the check-only outline changes |
| [timing-margins.md](timing-margins.md) | Setup and hold at all three corners of the frozen layout |
| [running-together.md](running-together.md) | Which transfers overlap on four machines, how to assign the CRC units and store halves, and which pairs clash |
| [protocols.md](protocols.md) | Every protocol, the program that speaks it, and how far each was tested |
| [pico-programs.md](pico-programs.md) | All 56 Pico programs with both timing settings, including the extra I²C clock |
| [program-limits.md](program-limits.md) | 25 program and driver changes, timing measurements, the [latest ten](program-limits.md#third-batch-in-priority-order) and the remaining limits |
| [external-parts.md](external-parts.md) | What to wire between the demo board and each bus |
| [bench-48mhz.md](bench-48mhz.md) | The three board tests that come first in January: 300 pings, the USB keyboard, and both at once |
| [parts-evening.md](parts-evening.md) | The second evening in January: a sensor, a display, a remote, CAN and RS-485, with recordings that sigrok judges |
| [january-evening.md](january-evening.md) | Twelve saved logic captures and an optional network keyboard |
| [parts-tests.md](parts-tests.md) | Wire an ordinary sensor, display or bus, run one command, read PASS or FAIL. Simulated so far |
| [parts-checklist.md](parts-checklist.md) | Afternoon wiring order, commands and photographs |
| [isa.md](isa.md) | The instruction set, precisely, and where it differs from the Pico's |
| [registers.md](registers.md) | Every setting of the chip, with a worked example |
| [debugger.md](debugger.md) | Stop one machine, inspect its registers and queues, step or run to an address |
| [logic-analyser.md](logic-analyser.md) | How the chip records its own pins with a one-instruction program |
| [info.md](info.md) | The chip's short datasheet and a loopback test |

## Check the evidence

| Page | What it is |
| --- | --- |
| [final-chip.md](final-chip.md) | How the evidence for a build is gathered, and how these pages are moved to a new build |
| [check-it-yourself.md](check-it-yourself.md) | Local checks, separate commands for decoder, routed and web tests, and the automatic jobs |
| [verification.md](verification.md) | Each layer of checking, what it shows and what it does not |
| [real-recordings.md](real-recordings.md) | First replay, measured pulse widths and failures |
| [receiver-fixes.md](receiver-fixes.md) | Causes, receiver changes and results on the other half of the files |
| [proof-assumptions.md](proof-assumptions.md) | What each proof takes for granted, and who guarantees it |
| [proved-for-every-program.md](proved-for-every-program.md) | Instruction and isolation proofs, scope, silicon questions and replay steps |
| [off-is-main.md](off-is-main.md) | Four-machine equivalence with bits 4 and 6 clear, pad timing and fault checks |
| [queue-proof.md](queue-proof.md) | FIFO order, link arbitration and two SPI read races |
| Program deadlines | [I²C and 1-Wire](../flow/reports/program-deadlines-2026-12-17.md), [digital full-speed USB](../flow/reports/usb-reply-deadline.md) and [SPI target](../flow/reports/spi-target-deadline.md) timing proofs and counterexamples |
| [program-faults.md](program-faults.md) | Faults planted in eleven protocol programs, the tests that caught them and the timing fixes |
| [held-out.md](held-out.md) | A test fixed in advance: eight protocols drawn by a public random number, the chip frozen, the programs written blind. Run on December 10: four speak it, three in part, one row void |
| [held-out-2.md](held-out-2.md) | The same test a second time, on the chip with its memory, with eight other protocols. Run on December 11: seven speak it, one in part; and what the chip would have needed this time |
| [held-out-3.md](held-out-3.md) | Of 24 left, MDIO had already been tried. A different AI tool took the 23 eligible protocols with access to both earlier rounds. Run on December 14: nineteen speak it, three in part, one not done |
| [held-out-4.md](held-out-4.md) | Four infrared codes. All four work now. On the blind try one did, because we had handed the recordings over in the wrong form |
| [held-out-4b.md](held-out-4b.md) | Four other wire protocols. All four work now. On the blind try three did, and for the fourth we had left out a table |
| [held-out-5.md](held-out-5.md) | Round five. All 31 qualifying devices with pulses on one wire. All 31 work now. Blind: send 26 of 31, receive 15 of 31, with every miss |
| [blind-trials.md](blind-trials.md) | All blind trials on one page: what worked on the blind try, what works now, and why the others missed |
| [invented.md](invented.md) | Forty protocols that were invented for the test. All 40 work, on a chip that was final before the first program was written. By a strict rule about the processor beside it 26 count, and in 11 the chip did everything alone |
| [verification-log.md](verification-log.md) | Selected dated runs and their results |
| [ai-usage.md](ai-usage.md) | What the owner decided, what the AI tools did, and why the result does not rest on the AI's word |
| [ai-usage-log.md](ai-usage-log.md) | The same, day by day, with what went wrong |

## Lab notebooks

Notes kept while a feature was being worked out, with the versions that
failed left in. They say what was true on the day they were written; the
pages above say what is true now.

| Page | What it is |
| --- | --- |
| [usb-notes.md](usb-notes.md) | Historical notes on the low-speed control device and its first evening with a real computer |
| [can-notes.md](can-notes.md) | The CAN node on three machines, and the trial builds for its one hardware setting |
| [store-study.md](store-study.md) | The shared memory in the chip, from the first proposal to the build and its checks |
| [eth-rx-notes.md](eth-rx-notes.md) | Receiving 10 Mbit Ethernet, the trial builds, how the early build reached 40 MHz and why reception uses that clock |
| [bench-session.md](bench-session.md) | The plan for the board session of December 21, as it was before that evening |
| [codex-experiment.md](codex-experiment.md) | Design trials on the window branch, with timing, area, wire length and checks for each change |

The FPGA version of the chip and the steps for its board are in
[../flow/fpga/de10_standard/README.md](../flow/fpga/de10_standard/README.md).
For a fixed-wiring Pico and FPGA comparison, see the
[side-by-side bench guide](../verif/side_by_side/README.md).
