# Use of AI tools: the day-by-day record

The dates behind [ai-usage.md](ai-usage.md): what the owner decided and did,
what the AI tools did, and what went wrong. "The owner" entered the
competition and owns this repository. "Claude" and "Codex" are the two AI
tools he directed. Their commits carry their names. This page was shortened on
December 27. The longer entries are in the git history.

| Day | What happened |
| --- | --- |
| [December 1 to 3](#december-1-to-3-the-first-design) | The first design, and making it route |
| [December 4 to 6](#december-4-to-6-usb-can-and-ethernet) | USB, CAN and Ethernet; the rule for what goes into the chip |
| [December 7](#december-7-a-real-rp2040-corrects-the-design) | A real RP2040 corrects the design |
| [December 8](#december-8-the-fpga-board-and-a-laptop) | The FPGA board and a real laptop |
| [December 9 to 11](#december-9-to-11-the-memory-and-the-first-blind-rounds) | The memory, a faster host link and the first blind rounds |
| [December 12 and 13](#december-12-and-13-a-second-ai-tool-and-ethernet-on-a-cable) | A second AI tool, and Ethernet on a real cable |
| [December 14 to 17](#december-14-to-17-the-third-blind-round-and-48-mhz) | The third blind round and 48 MHz |
| [December 21 to 23](#december-21-to-23-the-usb-keyboard) | The USB keyboard, and recordings from real devices |
| [December 24 to 27](#december-24-to-27-the-chip-with-two-crc-units) | Two CRC units, a larger memory, a Pico's timing and the checks on them |
| [December 28 to 30](#december-28-to-30-the-final-chip-and-the-largest-tests) | The final chip, 31 real devices, 40 invented protocols and every planted fault |
| [January 1](#january-1-the-pages-are-checked) | A fresh AI session checks every claim on the main pages |

## December 1 to 3: the first design

**The owner** wrote the brief, chose to build on Raspberry Pi's PIO, and
settled the architecture in a discussion with Claude before any code was
written.

**Claude** wrote the first assembler, model, Verilog, tests and documents. It
compared the model with an RP2040 emulator and the assembler with Raspberry
Pi's own. The first layout did not route. About thirty trial builds led to a
new way of storing state, with one program memory for each machine.

**What went wrong**
- The first memory cells had a race when reset is released. The gate-level
  simulation showed it.
- Claude lowered a layout margin to save area. The next full build failed on
  it, and the margin went back.
- The first DMX512 program cut a stop bit short. The decoder caught it, and
  [the tutorial](tutorial.md) tells that story.

## December 4 to 6: USB, CAN and Ethernet

**The owner** set the order of work: area first, then features, then speed. He
put USB first, and chose the FIFO links, CRC unit and line coder that it
needs. He started Ethernet in both directions. Claude advised against
receiving. He pointed to another entry that could do it, and went ahead. It is
in the chip. He bought the parts for an FPGA test. On December 6 he set the
rule the project has kept since: every feature on its own branch, merged only
after a complete clean build and his approval. CAN was the first feature
merged that way.

**Claude** designed and built these blocks and their programs, and rewrote the
documents for a first-time reader to the owner's standard.

**What went wrong**
- Before the rule, Claude added parts of the USB hardware and merged them
  without the owner's review. It also chose a layout margin alone.
- It said that Ethernet needs a faster clock. That was wrong for sending.
- It planned CAN without new hardware, and that was wrong too.
- The first USB programs would have failed on a real cable. A model of the
  worst line that the standard allows showed it.

## December 7: a real RP2040 corrects the design

**The owner** measured six open questions on a real RP2040. One answer
differed from the model, and from the emulator the model had been checked
against. A second measurement settled the rule, and the chip was changed to
match. No simulation here could have found it. He merged Ethernet receiving
and the 40 MHz clock, chose to make the logic analyser a program instead of
new hardware, and commissioned outside reviews of the repository.

**Claude** wrote the measurement scripts, the logic analyser, the SPI and I2C
targets and six more protocols. It had sigrok, a decoder by other people, read
the chip's signals, and built a tool that plants faults to test the tests.

**What went wrong**
- That tool first counted a check that had not run as a catch. Running it on
  the unchanged design showed this, and is now its first step.
- The first tests for the new protocols missed 43 of 111 planted faults.

## December 8: the FPGA board and a laptop

**The owner** ran 300 random programs on the Pico, and all matched the model.
He built the FPGA version, wired it and ran it. When the first self-test
failed, his measurements showed the cause: the SPI clock input takes a short
spike for a clock edge. Claude's first advice had pointed elsewhere. That
evening he connected the board to his laptop over USB. The laptop gave up at
the same step each time, and his printout led to a fault in Claude's driver
that every test had passed. With that fixed, the laptop read the board's
switches and set its lights. He also had every document checked line by line.

**Claude** wrote the board scripts, the USB fix, more protocols, the
demonstrations and a test in which Linux pings the simulated chip. It planted
1,343 faults and wrote tests or proofs for those that mattered.

**What went wrong**
- The board scripts had never been run one after another. The second one hung.
- Claude called one planted fault harmless from reading. A proof showed that
  it was not.
- The architecture page still said that Ethernet receiving had not been built.

## December 9 to 11: the memory and the first blind rounds

**The owner** reported the emulator's fault to its authors, who
[fixed it](https://github.com/wokwi/rp2040js/issues/165). He decided that the
chip gets a memory block, kept the machines as they were, and picked Tiny
Tapeout's own method of powering it. He pushed for 48 MHz. The first three
attempts passed their checks but were slower than before. He weighed the cost
of four data lines for the host and approved them, and added look-ups in the
memory. For the blind trials he supplied the public random numbers. He ran a
second board session, with every wire and build his own work.

**Claude** wrote the memory's Verilog, model and proofs, the proof that the
finished layout equals the Verilog, the browser page and
[check-it-yourself.md](check-it-yourself.md). It organised the two blind
rounds. Fresh sessions of the same AI model wrote the programs.

**What went wrong**
- Claude copied build settings from another project, and some of them switch
  layout checks off. The tool that reviews its actions refused the push. Since
  then a failed check goes to the owner.
- It had not read the organisers' answer on memory blocks. The owner found it,
  and the design follows it.
- One blind trial does not count, because Claude had named a specification it
  had not opened.
- A branch's build replaced the project's public page. Only `main` publishes
  now.

## December 12 and 13: a second AI tool, and Ethernet on a cable

**The owner** brought in Codex to check Claude's work, and later to write
programs and try designs of its own. On December 13 he spent an afternoon and
evening at the bench: three FPGA builds, every script, USB again, and Ethernet
on a real cable for the first time. The chip answered 299 of 300 pings. When
the receiver's voltage was wrong, he traced it to a resistor marked 2.2 kΩ
that measured 220 Ω. He also measured three kinds of reserved instruction
on the Pico before anything in the chip was changed for them.

**Codex** reviewed the new hardware, wrote proofs for four blocks, eleven
protocol programs and a board script, and tested the instruction page with 192
planted faults.

**Claude** built the pin comparator, a filter for spikes on the SPI wires and
writing to the memory by address, and corrected what the reviews found.

**What went wrong**
- **A fault in the chip.** A setting written by the host while a machine
  changed its program page could be lost. The model had the same fault, so
  comparing the two could not show it. Codex's test did. The write now waits.
- Claude's model differed from the Verilog for one clock in three places. The
  Verilog was right.
- Two claims about the spike filter were too strong. The page now says what it
  does and what it does not do.
- Claude called the front pages up to date when five lines were not.

## December 14 to 17: the third blind round and 48 MHz

**The owner** widened the third blind round from a draw to every protocol that
was left, with Codex as the writer. He kept 48 MHz alive after Claude had
advised staying at 40, and gave Codex a branch of its own to try. It worked.
He merged the 48 MHz design on December 17. Full-speed USB needs that clock.

**Codex** wrote the programs of the third round, made the
[design changes](codex-experiment.md) that reach 48 MHz and followed
"Check it yourself" on an empty machine.

**Claude** organised the round, repeated its tests on the Verilog and read
`main`'s own build after the merge.

**What went wrong**
- One protocol of the round was lost, because the specification Claude had
  chosen describes a different format.
- A test bench changed its pins in the same instant as the clock. One test
  then failed on some gate netlists. The chip was right.
- The old fault tool counted a time limit as a catch. That hid nine of the ten
  faults that changed documented behaviour. New tests catch all ten.
- "Check it yourself" had eleven places where a new reader would trip.

## December 21 to 23: the USB keyboard

**The owner** built the FPGA images, wired the board and ran every script. The
chip worked as a full-speed USB keyboard on his laptop at 48 MHz. At 40 MHz
the memory path answered 299 of 300 pings. The lost ping was in the middle of
the run, and seeing that ruled out a slow first reply. He then had the front
page rebuilt so that the blind trials come first.

**Codex** played 805 public recordings of real devices into the simulated
chip. The first attempt read [296 of 556 hardware files](real-recordings.md),
the second [372](receiver-fixes.md). Both scores stay published.

**Claude** repeated the first attempt in full and half of the second, kept the
board records and drew the picture of the blind trials.

**What went wrong**
- Claude's first picture added all five blind rounds into one score. Rounds 4
  and 4B were registered as separate, and a test now keeps them apart.

## December 24 to 27: the chip with two CRC units

**The owner** had the version with two CRC units laid out again when Claude
advised waiting. One layout met every target, and that version became the chip
with twice the memory. He then measured on his Pico how it differs from ours
in timing: 14,414 programs and cases, in seven sets. The chip can now keep
a Pico's timing. He
settled with the organisers how the
[memory checks](two-step-check.md) are done with a second tool version. He
noticed that the front page's diagram was behind the chip, and had it redrawn.
He commissioned tests with ordinary parts, a check of the whole entry against
the competition's rules, and [a page](your-turn.md) for people who have never
seen the chip.

**Codex** wrote the additions to the chip, proved or disproved Claude's
verdicts on planted faults, tested features in pairs and
[protocols together](running-together.md), prepared the January session and
fitted the bench tests to the [parts the owner chose](parts-checklist.md).

**Claude** ran the layouts, moved the version onto `main`, and wrote the
[tests for ordinary parts](parts-tests.md), the memory checks and the
challenges for newcomers.

**What went wrong**
- Claude called 13 planted faults harmless. Codex showed that one was not:
  with it, the Ethernet receiver takes noise for the start of a frame. Codex's
  own proofs had used the wrong settings. The verdicts held with the right ones.
- No test noticed a fault in choosing the half of the memory. The chip was
  right, and [a new test](../verif/lockstep/store_banks.py) covers it.
- Two proofs about planted faults were wrong as first written and were redone
  ([one](../verif/mutation/e2double/after_reset.py),
  [the other](../verif/mutation/newlines/README.md)).
- **Two faults in the chip since the first week.** SPI copies a word from a
  queue before it removes one. A word that arrives in an empty queue in
  between is lost, and so is one when a linked machine takes the copied word.
  The proof of the SPI port had assumed that a queue does not change under a
  read. Codex's proof of the queues found both. The drivers ask before they
  read and do not read linked queues. The owner merged the version with Pico
  timing and had both [repaired](queue-proof.md) on a branch. Claude's first
  repair left a word behind in a rare case, and an older test caught it.
- That made us check [what every proof takes for granted](proof-assumptions.md).
  Some older proofs had built the state machine without an option the chip has.
- **Three more faults in the chip,** found by a line-by-line review of the
  Verilog and one new proof. A wait could inherit the watchdog's count from the
  wait before it, two ticks could come too close together after a divider
  change, and a restarted machine could still send half a bit of the program
  before. The model had the same faults, so comparing the two had not shown
  them. All three are repaired.
- Four layouts in a row missed their timing or did not finish, because our own
  repair step had blind spots.
- The challenge page showed an instruction that the assembler refuses.
- These pages gave the AI tools too much of the credit for the design. On
  December 27 the owner's decisions were put first.

## December 28 to 30: the final chip and the largest tests

**The owner** froze the hardware after the last three repairs. He had blind round 5
take all 31 devices that met the rules, not a sample of eight. He asked for more
invented protocols, and for every planted fault to be run again on the final chip. He ran 70 timing
cases on his Pico for [the comparison with DMA](pico-dma.md).

**Codex** wrote the programs of [round 5](held-out-5.md) in separate sessions. Others
[invented 40 protocols](invented.md) and wrote a program for each, and two more reviewed the two rounds.

**Claude** organised the rounds, scored them, made the second tries of round 5, ran the
[2,327 planted faults](../verif/mutation/final/README.md) and settled the ones that no check noticed.

**What went wrong**
- In round 5 our own descriptions of seven signals were wrong or not complete, and our converter
  refused three recordings.
- In blind round 5 the AI counted a device whose reading it had split into two
  fields, which the rules do not allow. The independent review found it, and
  both scores went down by one.
- The test of the [invented protocols](invented.md) did not notice that two
  programs never switch the interrupt pin on. The independent review found it.

## Ideas that came from other entries

The owner had the other public entries read for ideas. No code was copied into
the chip. These ideas are theirs: a table that sets each judging criterion
beside its evidence, sigrok as an outside decoder, blind trials on protocols
drawn at random, a model that runs in the browser, a proof that the layout
equals the Verilog, limits on reply time worked out from the program, bench
records that a test reads, and a trimmed copy of the memory's outline file.

## January 1: the pages are checked

**The owner** asked for a check of the whole submission by a session that had not written it, and that the pages
lead with what works. **Codex** ran the tests again and judged 495 claims ([the review](../verif/review-submission/README.md)).
**Claude** compared its main findings with the files and corrected the pages.

**What went wrong:** several sentences that AI had written said more than the tests show. The model was said to match a Pico "clock
for clock" in every case, but 38 of those cases give two different readings on the Pico itself. Calculated wire
delays were called real ones.
