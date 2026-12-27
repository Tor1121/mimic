# Use of AI tools: the day-by-day record

The full record behind [ai-usage.md](ai-usage.md): for each day, what the
owner decided and did, what the AI did, and what went wrong. "The owner"
is the person who entered the competition and owns this repository. The
AI is Claude (Anthropic), working as a coding agent with a shell; its
commits are authored as "Claude" in the git history.

How to read it. The owner's part of each day comes first. The AI's part is
a list, and it keeps its mistakes in: an entry that says the AI "was
wrong", "found a fault of its own" or did something "without asking" is
there on purpose. Where a later day changed what an entry says, a note in
italics (*Since then:*) says so.

| Day | What it is mostly about |
| --- | --- |
| [December 1](#december-1-the-first-two-sessions) | The first design, model, Verilog and tests |
| [December 2 and 3](#december-2-and-3-making-it-route) | Making it route: thirty builds and a new way of storing state |
| [December 4](#december-4-the-order-of-work-and-the-first-additions) | The owner's order of work; FIFO links, the CRC unit, the first USB study |
| [December 5](#december-5-usb-first-ethernet-sending-documents-a-newcomer-can-read) | USB into the chip; Ethernet sending begun; the documents rewritten |
| [December 6](#december-6-the-rule-for-what-goes-into-the-chip) | The owner's rule for merging; CAN; Ethernet receiving; the FPGA kit |
| [December 7](#december-7-a-real-rp2040-corrects-the-model) | The owner's measurement on a real RP2040; 40 MHz; sigrok; planted faults |
| [December 8](#december-8-the-fpga-board-and-a-real-computer-on-the-usb-pins) | The owner's sessions on the FPGA board and with a real computer |
| [December 9](#december-9-the-emulators-authors-get-a-report-a-memory-macro-is-studied) | The report to the emulator's authors; a memory macro; faults planted in programs |
| [December 10](#december-10-i2c-by-the-letter-of-the-standard) | I2C in standard mode |
| [December 17](#december-17-planted-faults-and-the-48-mhz-build) | What time limits hid and how the chip reached 48 MHz |

## December 1: the first two sessions

**The owner** wrote the brief, decided that the chip should be built on
compatibility with Raspberry Pi's PIO, and settled the architecture with
the AI in the discussion that came before any code. Later in the day he
created the GitHub repository and asked the AI to keep going.

**The AI, first session,** produced from that brief and discussion:

- the architecture decisions recorded in `docs/architecture.md`,
- the assembler, reference model and host library in `sw/`,
- the RTL in `src/`,
- the lockstep, whole-chip and gate-level test infrastructure,
- the documents in `docs/`.

How the work was checked, so that it does not rest on the AI's say-so:

- the assembler is compared against the official `pioasm`, not against itself;
- the RTL is compared against the model every clock on random stimulus, and
  the comparison was shown to catch planted bugs;
- the same tests pass on a gate-level netlist with the foundry's cell models.

**The AI, second session:**

- built the comparison with rp2040js (`verif/oracle/`) and worked through
  every disagreement against the datasheet (`docs/verification.md` lists
  them);
- changed two rules in the model and RTL as a result of that reading (PULL
  under autopull; the delay of a host-written instruction);
- added the pad invert overrides and the narrow FIFO word behaviour after the
  official I2C and SPI drivers turned out to depend on them;
- wrote the tests that run the official pico-examples programs, the I2C slave
  model and decoder, and the Python port of `pio_i2c.c`;
- wrote, but could not run, the MicroPython script for checking the open
  datasheet questions on a real Pico. *Since then:* the owner ran it on
  December 7, and one of its six answers changed the chip (see that day).

## December 2 and 3: making it route

**The owner** approved running a prebuilt OpenROAD in the AI's workspace;
the AI worked unattended.

**The AI:**

- diagnosed why the design did not route (placement density, post-placement
  buffers, one horizontal layer) by running some thirty builds through a
  workflow it wrote for the purpose (`.github/workflows/explore.yaml`) and a
  local OpenROAD script (`flow/local/`);
- redesigned the storage: one program memory per machine, all host-written
  state in the library's latch cell behind a write sequencer, shared rotators
  in the state machine; changed the model, host library, tests and documents
  to match;
- found, through the gate-level simulation, that its first latch version had
  a race at reset release, and replaced inferred latches with the cell;
- cancelled one build that had in fact finished routing, by misreading a
  slow run as a stuck one (recorded here because the log shows it);
- lowered the flow's hold margin to save area and reported "no hold
  violations" from a different build; the first full sign-off run then
  failed on one hold violation, and the margin went back;
- added all 34 official example programs, a third-party corpus, the Debug
  Probe SWD test and the structural latch check, and read the sign-off runs.

The table in `docs/architecture.md`, section 6, is the record of those
builds; its numbers are from the build logs.

While the sign-off builds ran, the AI also:

- moved the write sequencer into its own module and proved its timing
  discipline by induction; added the Pico-PIO-USB packet test;
- wrote the DMX512 program, driver, decoder, tests and `docs/tutorial.md`.
  Its first version of the program cut the stop bits of the last slot short
  when a new frame started; the decoder it had written as the independent
  check caught that on the first run, and the tutorial tells it as it
  happened;
- moved the SPI bus into the library so that the board and the simulations
  share it, wrote the board code in `sw/board/`, and checked it under
  MicroPython against recorded traffic. It could not run the board code on
  hardware. *Since then:* the owner ran it on the FPGA board on December 8;
- traced the flow's slew warnings to weak gates on long routed wires, ran
  fourteen builds with different repair margins and set the margin in
  `src/config.json` from their results (first 70%, then 80% once four
  builds at 80% agreed; section 6 of the architecture notes), without
  asking the owner first; the choice is two lines to undo.
- wrote the formal proof of the SPI block (`verif/formal/spi_props.vh`):
  first as a bounded check, which was too slow to reach a whole word, then
  an attempt at an automatic unbounded proof (PDR), which did not converge
  in fourteen minutes, then by induction with hand-written invariants, which
  takes a second. The planted-fault script exists because a proof that
  passes in a second deserves suspicion.

## December 4: the order of work, and the first additions

**The owner** set the order of work: make the design smaller, then add
features, speed last. He chose the features and their order: FIFO links
first, then the CRC unit and the line coder (he wanted USB), then pin
lookup tables. Shown what could be done differently in the CRC unit and at
what cost, he chose to keep the design as written and change it only if it
did not work. He agreed that the line coder would be settled against a USB
device program in the model before any Verilog was written.

**The AI:**

- measured where the area is (`flow/ablate.py`), found and made the three
  rewrites that keep the behaviour, and reported two that it measured and
  left out;
- proposed the FIFO link (it was not on the earlier list of planned
  extensions), designed it, and wrote the RTL, the model, the tests and the
  two bridge programs;
- designed the CRC unit and laid out for the owner what could be done
  differently and at what cost (width, number of parameter sets, the send
  mode, how the program controls it). He chose to keep the design as
  written and change it only if it did not work. The AI then built it,
  model first, and changed four things the tests or the measurements showed
  (listed under "What changed while building it" in section 7 of the
  architecture notes), without asking first: none removes anything he was
  shown, except that the control pins are now written by `set pins` and
  side-set only, not by every instruction that writes pins, which saved a
  third of the unit's area;
- worked out, in the software model first, what a low-speed USB device
  needs from the chip (the owner had asked for USB compatibility and agreed
  that the coder would be settled against a device program before any RTL).
  The AI proposed and built, without further review: the edge-locked clock
  divider, the per-machine line coder, the counting jump that does not
  count while a stuff bit is due, pin 27, and ownership of the CRC unit; and
  dropped two things from its own earlier proposal (a shared coder with an
  enable pin, a lookup table for branching). The four device programs, the
  driver and the test host are the AI's. The owner was told what was added
  and why in the session's reports; the work stayed on branch `usb` until
  place and route showed that it fits;
- changed the FIFO link from a ring to a chain after six builds showed the
  ring cost at least sixty times the routing overflow (table in section 3 of the
  architecture notes). The owner had been told this would be decided by that
  measurement; the ring's one extra ability (machine 0 fed by machine 3) is
  gone;
- made a mistake in its own tooling and found it a day late: the workflow
  it wrote for experiment builds installed a fixed version of the flow,
  and the sign-off action had moved to a newer one, so for at least two
  days experiment builds and sign-off builds of one commit were different
  layouts. The comparisons made with experiment builds hold (each was
  inside one flow); two things it said on their strength did not: that a
  clean experiment build shows a sign-off build will be clean, and how
  much hold slack a sign-off build would have. It showed when the AI tried
  to repeat a failed sign-off build as an experiment and compared the two
  logs. The workflow now reads the version from the action (section 6 of
  the architecture notes has the table);
- wrote the device's side of endpoint 0 (`usb_device.Control`) and a
  modelled host that enumerates it, and found four faults in its own
  driver that way (section 7 of the architecture notes); one of them, a
  packet that outlives its transfer, it could only narrow in software and
  says so there.

## December 5: USB first, Ethernet sending, documents a newcomer can read

**The owner** asked whether pin lookup tables were still worth building
and put USB first. He found the design explanations hard to read, asked
for concrete examples, defined terms and a reading order, and approved the
style of one page before the rest was rewritten. He gave the instruction
to start on Ethernet sending, with receiving to be tried on its own branch
and on an FPGA board, for which he bought the parts. He passed on an
outside review of the design.

**The AI:**

- on the owner's instruction (Dec 5: "start working on the sending
  ethernet", with receiving to be tried on a separate branch and on his
  FPGA board), worked out how the chip can send 10BASE-T at all (the FIFO
  chain as the frame buffer, the CRC unit for the checksum) and added the
  one thing missing, a Manchester setting of the line coder. It had first
  told him Ethernet needed a faster clock than the chip has; that was
  wrong for sending and it said so. An outside review he passed on
  proposed a FIFO crossbar and an event fabric; the AI advised against
  both, on the ring-against-chain measurements, and for the review's third
  idea, a host-free gateway demonstration;
- rewrote the documents for a first-time reader at the owner's request (Dec
  5: he found the design explanations hard to read and asked for concrete
  examples, defined terms and a reading order; he approved the style of
  `docs/start-here.md` before the rest was rewritten). The facts and tables
  are the same; the wording is the AI's;
- after the owner asked (Dec 5) whether pin lookup tables were still worth
  building and chose to put USB first, looked at whether a lookup table
  would close the hole above: it would not (three more instructions in a
  program that is full). Proposed and built instead a smaller addition,
  `EXTCTRL.STATIRQ` (STATUS held by an IRQ flag), which closes it and
  gives STALL. It explained the addition to him when he asked what it was
  and why it should not simply be pushed; he did not object, and it went to
  `main` on December 6 after three clean experiment builds, at the density
  the AI chose from them (54);
- merged branch `usb` into `main` on December 5, after experiment builds
  with the USB units routed clean at three densities, without waiting for
  the owner's review of what the branch adds. The last commit he can go back
  to without them is b485c77, which is signed off.

## December 6: the rule for what goes into the chip

**The owner** set the rule the project has kept since: every new feature
on a branch, merged only after a complete clean build and his yes. He
asked for Ethernet receiving after the AI had advised against it, and
asked how another entry could receive if this one could not, which was the
right question. Shown CAN's trial builds, he decided it should go in once
its complete build had passed. He asked for another entry's public
repository to be read for what could be learned, and decided to keep this
repository public.

**The AI:**

- brought Ethernet sending to `main` on December 6. Its first place and
  route was bad (two of three builds stopped in the router); the AI's
  explanation, an extra rotator, was wrong, as the rewrite without the
  rotator showed; what found a way through was building at more
  densities. The density (42) is the AI's choice from those builds;
- built CAN: one new coder setting (hardware) and a node on three state
  machines, first on a branch. The AI had planned CAN "on the existing
  coder" and was wrong about that; it said so, laid out two ways on, and
  recommended the setting. Whether it went into the chip was the owner's
  decision: shown the trial builds, he asked what reason there was not to
  merge it if it was clean, and it was merged when the complete build of
  the branch had passed;
- built Ethernet receiving on branch `eth-rx` (December 6 and 7), after
  first advising against it. The owner asked for it, and asked how another
  entry could receive if this one could not; that question was the right
  one. He also set the rule it was built under: features go on, each on a
  branch, each merged only if its builds are clean and he says yes. The
  AI's part: the study of how many samples a bit it takes (its own first
  guess, four, was wrong, and it said so); the block, the program, the
  driver, the tests. Two things it got wrong on the way, both recorded in
  [eth-rx-notes.md](eth-rx-notes.md): an arrangement that used the
  transmitting machine as part of the receive queue, so that no link
  pulses were sent while listening (no test caught it; it was noticed
  while writing the driver for the reply), and a block wired to all four
  machines where one was enough, which the trial builds showed to cost
  more routing than the chip has;
- wrote the FPGA test kit for the owner's DE10-Standard board
  (`flow/fpga/de10_standard/`, `sw/board/pico_fpga.py`,
  `sw/board/usb_demo.py`) on December 6, without Quartus or the board, so
  it was neither compiled nor run when written. The pin numbers are from
  the board's manual. *Since then:* the owner compiled it at the first
  attempt on December 7 and ran it on the board and on a real USB port
  on December 8 (see that day);
- found on December 6, while preparing that test, that the USB programs
  would not have been reliable on a real line, and rewrote three of the
  four. The AI had carried "a hub may shorten the start-of-packet pattern"
  as an open item for two days and had told the owner so. That was wrong for
  low speed: it is a high-speed rule, which the AI saw when it read the
  specification's tables to do the work. What those tables do allow
  (edges 75 ns off, a last bit 300 ns long) the programs failed, in the
  model, once the modelled computer was given such edges; the cause and
  the fix are in `docs/architecture.md`, "How much a real line may
  wobble". Nothing in the chip changed. The diagnosis, the rewrite and the
  choice not to change the chip's divider for it are the AI's. The same
  day it ran the enumeration with a driver as slow as MicroPython over SPI
  will be, which no test had done, and that failed too (a FIFO of four
  words for six; the fourth program rewritten, and the order in which the
  driver changes the address). All of this was simulation. *Since then:*
  the owner's laptop found the device on December 8, after one more
  fault that only the real computer showed (see that day);
- simulated the FPGA wrapper with the scripts written for the Pico, before
  anybody had the board, and so found a second fault in its own USB
  driver the same day: three looks at the pins, which the AI had argued
  only a bus reset could satisfy, fell on three ends of packet. The fix
  asks the chip whether a packet ended in between. The AI's first test for
  it did not reproduce the failure; its own planted-fault script showed
  that, and a test made to order replaced it;
- found, the same day, a fault in the USB sending program that the AI had
  written days before and that its own tests had not shown: a packet whose
  data ends in six ones went out one bit short. It surfaced in a first CAN
  transmitter on an experiment branch. The AI's tests had varied timing
  far more than data; a test over awkward endings is there now;
- added link pulses to the Ethernet transmitter (the stall watchdog as
  their timer: the AI's idea) and a board script that sends UDP packets;
  running that script against the simulated wrapper showed a third fault
  of the AI's own, in the Ethernet program: the unsent part of a frame's
  last word led the next frame;
- wrote the DMX512 receiver and the host-free bridge from a lighting desk
  to an LED strip (December 6). The AI had proposed such a bridge to
  the owner in answer to an outside review that asked for an autonomous
  gateway, and it was on the order of work agreed with him. The design
  (forwarding byte by byte, so that the desk's break becomes the strip's
  latch, and the limit that follows from storing nothing) is the AI's;
- wrote `docs/tour.md`, a short tour for a reader who has to judge the
  project quickly, at its own suggestion (the idea of such a page came
  from looking at another entry, as recorded above);
- at the owner's request (Dec 6) read another entry's public repository to
  see how this one compares and what could be learned. Nothing was copied.
  Two ideas were noted for later, as ideas: sampling an input on both clock
  edges (for an Ethernet receiver) and a walkthrough page for judges. He
  asked whether to make this repository private; the AI pointed out that
  the free builds this project runs on are for public repositories, and he
  chose to stay public.

## December 7: a real RP2040 corrects the model

**The owner** ran the AI's script of six open questions on a real RP2040
(a Raspberry Pi Pico W). Five answers were the model's; the sixth was not,
and the emulator the model had been checked against was wrong in the same
way. He ran a second script that separated the possible rules. This is the
one fault in the chip's behaviour that hardware found, and no simulation
here could have found it.

The same day he decided to merge Ethernet receiving and the 40 MHz clock
once their complete builds had passed; chose, of three ways on for speed,
a try at 48 MHz that keeps the behaviour; said yes to a logic analyser
made as a program; set the plan to finish and test this design on the FPGA
board before any redesign; had other AI assistants review the repository
and compare it with other entries, and passed the reviews on; asked for
the other public entries to be searched; and had his name taken out of the
documents.

**The AI:**

- changed the model and the Verilog after the owner ran the Pico script
  on a real RP2040 (Dec 7) and it showed one of the AI's rules wrong: an
  IN with autopush on a full FIFO. The AI had taken that rule from its
  reading of the datasheet, and the emulator agreed with it; the chip
  does not. The AI wrote the second script that separates the possible
  rules, the owner ran it, and the change follows the measurement;
- tried for 48 MHz with a change that keeps the behaviour (Dec 7, the
  owner's choice among three ways the AI put to him: stay at 40 MHz, this
  try, or a redesign). It reached 45 MHz in trial builds, and the AI
  advised leaving the chip at 40 MHz;
- searched for flow settings that meet 40 MHz (Dec 7): eighteen trial
  builds in four rounds, chosen by the AI. Its first guesses (repair
  margins, a fanout limit) changed nothing; timing-driven placement, tried
  in the third round after the AI read where the slow path's time went,
  met it; its complete build passed and the owner decided to merge it;
- merged Ethernet receiving into `main` (Dec 7) at the owner's decision,
  after its complete build passed; the AI had recommended it, with the
  open points (40 MHz in the worst case, no real cable yet, a lost first
  ping on a slow host) stated;
- wrote a logic analyser as a program (Dec 7). Two other entries have a
  logic analyser in hardware; the owner asked whether this chip would get
  one. The AI proposed doing it with a one-instruction program and the
  FIFO links, with no change to the hardware, and he said yes. He then
  passed on a review of the idea by another AI assistant. Most of what it
  asked for was already there (level and edge triggers kept apart, an end
  that is predictable, the sample rate stated); its suggestion to show an
  I2C transfer was taken up as a test. The limit on wide, fast recordings
  through the relays was not in the AI's plan or in that review: the tests
  found it;
- wrote a board script that shows the logic analyser with no wiring
  beyond the self-test (Dec 7; the owner picked it from five next steps
  the AI listed, and set the plan: finish and test this design this week,
  try the redesign for speed next week on a branch);
- wrote an SPI target and an I2C target as programs (Dec 7), from the list
  of ideas the owner had agreed to, in the order he chose (after the
  Ethernet receiver's trial builds). Both designs are the AI's. Its tests
  found three faults in its own first versions (two races between the
  SPI target's watchdog and the bus, and an address bit taken twice);
- ran sigrok's protocol decoders over the model's waveforms (Dec 7), an
  idea noted from other entries and on the list the owner had agreed to.
  The point is that these decoders are not the AI's: every decoder used
  before was written by the AI from the same reading of the specification
  as the program it checked. All fifteen protocol families tried were read
  correctly. Where a sigrok decoder could not cope (two cases), the
  document says what was done instead;
- wrote six more protocols as programs (Dec 7: MIDI, Modbus, LIN, DALI,
  Wiegand, the keyboard's side of PS/2), an option the owner chose from a
  list the AI put to him. The AI's first tests for them passed while
  missing 43 of 111 planted timing faults; its own fault-planting script
  showed that, and the tests were tightened;
- built a tool that plants faults in the Verilog automatically
  (`verif/mutation`), also from that list. Its first version counted a
  check that had not run as a catch, so every mutant looked caught; the
  AI found this by running the unchanged design through the tool, which
  is now the first step of every run;
- read the code at each of the twenty faults that survived the tool's
  first run and sorted them into holes in the tests and changes that make
  no difference; for the holes it wrote two checks (state compared while
  reset is held; a whole-chip test that holds reset) and made the proofs
  a stage of the tool;
- found why two machines of the fault-planting runs were shut down each
  time (a mutant that makes a loop endless), after first taking it for
  chance; and judged the seventeen surviving mutants by reading the code
  at each. That judgement is the AI's and has not been checked by anyone
  else;
- at the owner's request (Dec 7) searched for other public entries and
  read the front pages of fourteen, as stored copies up to some weeks old;
  none was run and nothing was copied. Ideas noted, as ideas: decoding this chip's waveforms with a
  decoder nobody here wrote (sigrok); a page that lists every protocol
  with its program and how far it was tested; a table in the README that
  sets each judging criterion beside its evidence; protocols drawn at
  random from a list published beforehand and written after the feature
  freeze, as a test of "a new protocol is a new program"; captures from the
  board test kept in the repository and checked by the automatic tests;
  a real operating system's network stack pinging the simulated chip; a
  new protocol written by a fresh AI session that has only the documents.
  The first two were then written (`docs/protocols.md`, the table in the
  README), at the owner's word;
- rewrote the README's framing (Dec 7) after the owner passed on two more
  reviews by other AI assistants, one of this repository and one comparing
  it with other entries. Taken from them: say first what the chip does that
  a PIO cannot do alone, state the cost of 32 instructions per machine, of
  the clock and of the half-empty block up front, and move the record of
  runs out of the document a reader lands on (`verification-log.md`). Not
  taken: their estimate of the entry's chances, which the AI thinks too
  high. "Stop adding hardware", which one review and the AI both
  proposed, is not settled: the owner asked for the speed work to go ahead,
  and trial builds for it were started the same night;
- at the owner's request (Dec 7) took his name out of the documents and
  the notes written to him out of the status file. What this file records
  is unchanged; it now says "the owner".

## December 8: the FPGA board, and a real computer on the USB pins

**The owner** ran 300 random programs on the Pico: 300 as the model says.

He built the FPGA version of the chip, loaded it onto a DE10-Standard
board and drove it from a Pico over jumper wires. The first self-test
failed. His measurements (simple values pass, busy ones fail, at any
speed) showed why, against the AI's first advice: the chip's SPI clock
input takes a one-sample spike for a clock edge. With the wiring changed,
the self-test and both demonstrations passed on the board.

That evening he wired the board's USB pins to a plug, with three resistors
standing in for one, and put it into his laptop. The laptop gave the
device up at the same step every time. His printout of the requests led
to a fault in the AI's driver that every USB test had passed. With
the corrected driver the laptop found the device, and his program read the
board's switches and set its lights through it.

He also set the day's order of work; chose demonstrations with pictures
before more features; asked whether the USB device could be a keyboard
and, told it could not, chose the way on that changes no hardware; asked
whether 48 MHz had come within reach; chose the Linux `ping` test as the
next step; found a paragraph standing twice in the architecture page and
had every document read through, three times, until it was done properly;
and passed on a review that named two stronger entries.

**The AI:**

- wrote a set of 300 random programs for the owner's Pico, with the
  model's prediction for each (Dec 8), after his first measurement had
  shown the emulator wrong. The AI has no Pico: the scripts are checked
  only as far as that allows. The owner ran them the same day: 300
  programs, 300 as the model says;
- was shown by the owner's first session on the real board (Dec 8) three
  things it had not known. Its scripts had never been run one after
  another: the second hung after the first. Its error handling had never
  been run under MicroPython with a real error: it crashed on a missing
  name. And the chip's SPI clock input counts a one-sample spike as a
  clock, which jumper wires showed within the hour; the AI's first
  advice, to slow the SPI clock down, was wrong, and the owner's
  measurements (simple values pass, busy ones fail, at any speed) said
  why. The filter that would cure it is a change to the chip and is the
  owner's to decide;
- was shown by the owner's first try of the USB device on a real computer
  (Dec 8, evening) a fault that all its USB tests had passed. The device
  answered at its old address for some milliseconds after being given a
  new one, because the AI had left that change to the driver on the Pico
  and had tested with a driver whose register accesses took no time. It
  had written down, two days before, that a computer may use the new
  address after 2 ms, and fixed the half of it that its tests could see.
  From the owner's printout (the same four requests, each time with the
  next address) the AI made the modelled driver as slow as a Pico,
  saw the model fail at the same step, and moved the change into the
  chip's program. The owner then ran the new driver: the laptop found
  the device, and his program read the switches and set the lights. The
  wiring, the three resistors that stand in for one, the readings and
  the result are his; the AI has no board;
- built, at the owner's choice of three ways on (Dec 8), the USB device's
  switches and lights: two requests on endpoint 0, the tables that ask
  Windows for its own driver, a program for the computer. The AI had
  recommended this way and warned that it could not confirm Windows'
  side for a low-speed device; it then found in other people's notes
  that Windows asks only devices that claim USB 2.0, which the device did
  not, and changed that. (It met a real computer the same evening: two
  entries down);
- found, through that work, two faults in its own USB driver of December
  5 (Dec 8). Neither had been hit by 156 tests, because the answers of an
  enumeration are short and the modelled computer never asked at the
  wrong clock. The simulation of the FPGA board, asked for a 146-byte
  answer at the pace of a real SPI link, lost two packets in twenty
  minutes; each led to a test that hits the fault at every clock;
- looked into a USB keyboard at the owner's request, to report before
  building anything, and found that it does not fit: a keyboard needs a
  second endpoint, and the machine that answers is full
  ([usb-notes.md](usb-notes.md#december-8-why-a-keyboard-does-not-fit)). The AI did not build the
  version that would work only by a host's tolerance of errors, and put
  the choice to the owner;
- wrote, for the owner's next session on the board, a script in which
  the chip talks to hardware nobody here made: the UART and the I2C
  controller of the Pico's own RP2040 (`sw/board/peer_demo.py`, Dec 8).
  Not yet run on hardware. After the evening's lesson it was
  tried on the model with every register access as slow as a Pico's
  before anything else;
- read another entry to the same competition again, at the owner's
  request (Dec 8), for what could be learned from it. Taken from it, as
  an idea and not as code: bench records kept in the repository where a
  test reads them. That entry keeps logic-analyser captures of its FPGA
  runs and checks them on every push. This one had the owner's printouts
  only as sentences in its documents. The three printouts of the USB
  session are now files (`flow/fpga/de10_standard/witness/`), and a test
  plays the nineteen requests the real computer sent against the model
  again. New board scripts print the SHA-256 of the files on the Pico
  first. What that entry has and this one does not, beyond that: real
  parts at the other end of its wires (a memory chip, a temperature
  sensor), and captures of the wires themselves;
- read two more entries (Dec 8, late; the owner had been sent a review
  that named them) and found both ahead of this one in three things: a
  round of protocols drawn at random and written blind, timing that is
  proved and not only tested, and program memories in SRAM macros. It
  registered a round of the first kind for this chip
  (`docs/held-out.md`): the pool from sigrok's decoder list by a rule,
  the draw by a public random number two days ahead, the Verilog and the
  model named by hash. The method follows one of those entries and the
  page says so. The AI that organises the round built the chip, so it
  writes none of the programs;
- wrote the receiving side of Modbus, LIN and DALI (Dec 8; the owner
  set the order of work and asked the AI to carry on through it by
  itself). The first DALI receiver counted ticks from the start of a
  command and failed with a sender 3% off; it was rewritten to follow
  every bit's own edge. A run of the fault-planting script was worthless
  because a test already failed before any fault was planted; the AI
  noticed from the count and made the script check that first;
- wrote HDLC for a clocked line (Dec 8, from the list of further
  protocols the owner asked for), choosing it because it uses the line
  coder and the CRC unit for something other than USB and CAN. Its first
  rule for telling a frame from the flags between frames would have lost
  a legal frame of nothing but ones; a test the AI wrote for that rule
  showed it, and the rule was changed;
- wrote RC5 infrared sending and receiving (Dec 8), and through it found
  a fault in the DALI receiver it had written two hours earlier: a race
  with the stall watchdog that the DALI tests had missed because none
  of them started a command at the unlucky moment. Both receivers were
  changed and a test now tries every moment;
- made the DALI lamp answer (Dec 8, a gap the status page listed). The
  AI rewrote both DALI programs for it: the sender takes the frame's
  length and the rest before it from the host, and the receiver lets the
  stall watchdog end every frame. Its first plan for the receiver kept
  one register for two jobs and would have left old bits in the next
  frame after one particular kind of rubbish; the AI saw that while
  tracing the plan by hand, before any test, and used a second register.
  The new driver used a Python call that MicroPython does not have; the
  AI found that only because it tried the driver under MicroPython, which
  no test did until then;
- wrote a third board script, in which the chip plays both ends of SPI,
  DMX512 and DALI (Dec 8), so that the newer programs and drivers meet
  the FPGA with nothing more wired. Its first version decided "no lamp
  answered" by counting how often the host had looked, which passed at
  the speed the test used and failed at DALI's real speed on a fast
  host; the AI found that by running the real speed once, and changed
  the driver to take the time from the chip (rounds of the stall
  watchdog);
- wrote a 1-Wire device (Dec 8, from the list): a serial-number chip on
  two machines, read by Raspberry Pi's own 1-Wire master on a third. The
  first version had three faults. It took two bits in one slot (its own
  release of the wire takes two clocks to show at its input), which the
  first run showed. It decided on the command too late for a master that
  reads at once, and it cut its own presence pulse short after a reset
  in the middle of its code (both machines write one pad's direction).
  Those two did not show against Raspberry Pi's master; they were found
  by tests of what the protocol allows instead of what one master does,
  and a master made of a list of lows now pins every timing limit to the
  clock. What the device still cannot do is on the protocols page;
- wrote host drivers for MIDI, Wiegand and PS/2 (Dec 8), which until then
  had programs and tests but nothing a user could call;
- wrote a page of five demonstrations with waveform pictures
  (`docs/demo.md`, Dec 8; the owner picked it first from a list of seven
  things the AI offered). The pictures are drawn from the runs, and a test
  fails if the page or a picture no longer matches one. The AI's first
  version of the Ethernet demonstration hung: its modelled computer sent
  the next ping while the chip was still answering the last. That was a
  fault of the demonstration's computer, not of the chip, and the
  computer now waits for each answer as `ping` does;
- let Linux's own network stack ping the modelled chip (Dec 8; the owner
  chose it as the next step). The AI's first version passed with a slow
  host too, which contradicted the documented limit; the cause was the
  script, which gave the kernel's frames to the line only while the
  chip's host was idle. Served at every clock, the slow host loses the
  first ping, as the documents say;
- ran the fault-planting tool on every fault it can make (Dec 8, 1,343;
  the owner had asked what else could be done) and read all 68 survivors
  in the source. Four were holes in the AI's own tests: the host
  interrupt pin had never once been switched on in a test, and three
  settings at the edge of their range were never met. The AI wrote a test
  for each and planted each fault again to see the test fail. The
  judgement that the other 64 make no difference is the AI's, from
  reading, and has not been checked by anyone else;
- closed the three planted faults that no simulation could reach with
  two proofs (Dec 8; the owner had asked for the open items of the list
  to be worked through): one of the stall watchdog, one of the reset
  synchroniser. Neither needed a change to `src/`. Each of the three
  faults was planted again and its proof fails. The AI also added the
  interrupt-pin switch to the lockstep comparison, the gap it had noted
  the night before. The count of survivors that "make no difference" is
  now 61, still on the AI's reading alone;
- was wrong about one of the 61 planted faults it had read and called
  harmless (Dec 8). The whole run, repeated with the two new proofs,
  caught 1,278 where 1,277 were expected; the extra one is a watchdog
  time-out cut down to the wrong value for a setting out of range, which
  the AI had read as "the same value". A proof caught what its reading
  had passed;
- answered the owner's question whether 48 MHz had come within reach
  (Dec 8), after it had noticed that the same sources built with 2.8 ns
  to spare where they had had 0.36 in the build before: the tools had changed
  under the build. Eight trial builds answered it. None reaches 48 MHz,
  the chip as it is came out slower when asked for 21 ns than when asked
  for 25, and the documents keep calling it a 40 MHz chip while showing
  that the current layout would run at 45;
- went through the documents at the owner's request (Dec 8) after he
  found a paragraph standing twice in the architecture page, left by one
  of the AI's rewrites. Reading alone had missed it, so the AI wrote a
  test that checks the documents against the repository (links, file
  names, program sizes, the number of whole-chip tests). It found three
  more stale figures in pages the AI had called finished. What it cannot
  find is a paragraph that is merely badly written;
- read every document line by line (Dec 8, later the same day; the owner
  asked a second and a third time, and was right to: the first pass had
  checked what a test can check and skimmed the rest). The architecture
  page still said that Ethernet receiving had not been built, two days
  after it went into the chip, and described one rule as it was before
  the owner's Pico measurement changed it. Both were paragraphs the AI
  had written, then changed the chip, and not gone back to. The
  verification log has the list. It also added an index of the documents
  (`docs/README.md`) and three more checks.

## December 9: the emulator's authors get a report; a memory macro is studied

**The owner** filed the report of the fault his Pico measurement had
found in the RP2040 emulator, under his own name (wokwi/rp2040js issue
165). He decided to study a memory macro for the chip, on branches outside
`main`, and when one of the flow's checks stopped that build he was shown
the facts and decided how to go on. He asked where the project stands
among the public entries, asked for more work on the chip as it is, said
yes to a page that runs the model in a browser, and had the pages a
newcomer opens first read as a newcomer would.

**The AI:**

- drafted, at the owner's word, the report of the one place where the
  emulator and the real chip had been found to differ (an IN that waits
  for room in the RX FIFO), with a script of twenty lines that shows it
  on the emulator's newest version. The measurement on the Pico is the
  owner's, of December 7; he filed the report under his own name on
  December 9 (wokwi/rp2040js issue 165);
- began, at the owner's decision of December 9, a study of a memory
  macro beside the machines, on branches that are not in `main`. For the
  trial build it took a power-grid step and settings from another
  entry's public repository, and its first version also copied that
  entry's settings that switch layout checks off. The tool that reviews
  what the AI does refused the push; the trial was redone with every
  check as in `main`. When one check then stopped the build (the flow's
  power-grid analysis, on nine places where a supply stripe crosses a
  gap that the macro's outline calls occupied and its layout shows
  empty), the AI put the facts and the two choices to the owner, and he
  decided;
- was asked by the owner (Dec 9) to try for a memory macro, which the
  entries it had read have and this one does not, and put two ways to
  him: leave the machines as they are and add a macro that holds extra
  program pages and long streams of data, or run the programs from
  macros. He chose the first, and the second only if time is left. The
  plan is `docs/store-study.md`; nothing of it is built. A trial build
  with a macro beside the unchanged chip (branch `exp/sram-spike`, never
  to be merged) takes its power-grid step and settings from another
  entry's public repository, named in that branch's notice file. The AI's
  first version of the trial also copied that entry's settings that
  switch layout checks off. The tool that reviews what the AI does
  refused the push; the trial was redone with every check as in `main`,
  and the rule since is that a check that fails is reported, never
  switched off;
- read the trial build (Dec 9): the chip routes and keeps its timing with
  the macro in it, and the flow stops in its power-grid analysis on nine
  reports of a short where a supply stripe crosses a gap of the macro.
  The AI looked the gap up in the macro's layout file, found no metal of
  that layer in it, and put the question to the owner with what three
  other projects do (switch the check off). He decided to go on past the
  nine reports with an exact check in their place; the two settings that
  takes are on the trial branch only, with the account beside them. The
  same night it wrote the store into the reference model
  (`sw/mimic/store.py`, `sw/tests/test_store.py`) as a wrapper that
  leaves the model's own file untouched, since that file is frozen while
  the held-out round is open;
- wrote the store's Verilog the same night (Dec 9, branch `hw/store-rtl`;
  the owner had said "keep working on the next items") as a line-by-line
  counterpart of the model, and set the two side by side in the lockstep
  test. That found two faults, one in each. It then wrote down what the
  engine must never do and asked the prover; the first property failed,
  on a fault that model and Verilog shared and that no comparison of the
  two could have shown. All of this is the AI's; none of it is in `main`,
  and the owner has not reviewed it;
- replaced the copied power-grid script by a step of the project's own
  (Dec 9; the owner had said "let's write our own"). The trial builds had
  run another entry's script, unchanged and credited. The AI wrote
  `flow/macro_stripes.py` from the idea (a stripe the flow cuts at the
  macro goes onto the macro's nearest supply column) and from the layout
  database's interface, tested its planning part on plain numbers, and
  then ran both on the same database and compared the results shape by
  shape. It also ran the flow's own configuration unchanged, to show that
  it stops. A build with only the twelve moved stripes kept less timing
  margin than the first passing build, which had ten more; the AI told
  the owner and asks for the ten by name. The four flow settings that
  let a build go on past a check, each decided by the owner, are in
  `src/config.json` with what was reported and what is checked instead;
- found a fault of its own in the CAN transmitter and corrected it (Dec
  9; `docs/can-notes.md`). The program, written by the AI on December 6,
  waited for a quiet bus by looking once per bit time, and could step
  over the one dominant bit that stands in the quiet at the end of every
  frame; a waiting frame then started too early and was lost. Its 54
  tests had never combined a slow transceiver with a lost arbitration.
  The fault showed when the AI ran that combination to check the path
  tool's numbers for CAN: 16 of 72 runs failed. Two instructions of the
  program changed, nothing in the chip. Two tests were written and seen
  to fail on the old program first. The same work wrote down a limit the
  node has and a real controller does not: a transceiver may not be
  slower than three eighths of a bit time;
- put the CAN programs' own tests to the test (Dec 9, after the fault
  above): wrote `verif/mutation/programs.py`, which plants one small
  fault at a time in a program and runs the protocol's tests. Of 236
  faults in `can.pio`, the 61 tests noticed 188. The AI read the other
  48: 19 were things the programs promise and no test asked for, and 11
  tests were written for them, each tried on its fault; 29 change nothing
  another node or the host sees, with the reason for each in
  `docs/can-notes.md`. One of the holes corrected a sentence the AI had
  written in that page: the transmitter does not read the ACK slot three
  quarters of the way through on the wire, but a little past its middle
  at 1 Mbit/s. The tests are the AI's and so is the reading of the 29;
  what does not rest on it is that each new test fails on its fault.
  The same day the tool went over DMX512 and Ethernet receiving. The DMX
  receiver, written by the AI on December 8 (its test file had twelve tests
  for sender and receiver together), let 31 of 94 faults pass; two of the nine holes were faults a lamp would show (a
  frame that is not levels taken for levels, slots taken before a
  break). The Ethernet receiver's tests caught all 58; the sender's let
  37 of 121 pass, four of them holes (one pad of the pair left driven
  after a frame or a link pulse, which no test looked at);
- wrote a tool that counts, from a program alone, the ticks between two
  of its instructions over every way through it (`sw/mimic/paths.py`,
  Dec 9), and with it an account of the latest moment a USB answer can
  begin (`docs/usb-notes.md`). A review sent to the owner had asked for
  proved timing, which two other entries have; this is less than that
  and the page says so. The idea of bounding the answer from the program
  is theirs; the tool and the argument are the AI's, and the model was
  held against the tool on random programs before the tool was believed;
- built a page that runs the reference model in a browser (`web/`, Dec 9;
  the owner had said yes to the idea the evening before, after the AI
  had seen such pages in two other entries). The model, the assembler,
  the host library and the five demonstrations are the repository's
  files, unchanged, run by Pyodide; the page adds one Python file and a
  picture of the pins. The AI tried it in a headless browser (every
  example, a phone-sized screen, dark colours, the Stop button) and the
  same Python under Node; `sw/tests/test_web.py` runs it under ordinary
  Python on every push. The idea of such a page is those entries'; no
  code of theirs was read for it;
- wrote `check.py` and [check-it-yourself.md](check-it-yourself.md)
  (Dec 9): one command that runs every check and a page with, for each
  claim, the command and the automatic run. The owner asked where the
  project stands among the public entries; the AI read their front pages
  (nothing of theirs was run or copied) and found that the strongest give
  a judge such a table, which this repository's evidence tables lacked: a
  way to run each claim again. A test written for the page found that
  the lint was in no automatic run, and it was added to one; and the
  script's own first full run found that the document check failed after
  the emulator check had installed its packages, which was corrected;
- wrote "capture and clone" for I2C (Dec 9): a listener, and a stand-in
  that answers in a device's place, as two programs with a driver, a
  demonstration and its picture. The owner asked for more work on the
  chip as it is and the AI chose this from the list of ideas made after
  reading other entries (the idea only; no code of theirs). The design is
  the AI's, and its first one was wrong: it queued the answer before the
  read began, and the AI's own trial at twice the speed got a stale byte.
  The second holds the clock until the host has answered. A test the AI
  wrote for "a slow host is only slow" then failed for writes, and the
  claim was cut down to what is true (reads only), with the limit written
  into the driver and a test of the limit itself;
- read the pages a newcomer opens first (the front page, the tour, the
  status page, the page for beginners) as a reader who has seen none of
  them, at the owner's request (Dec 9). Found and put right: a blank line
  that cut a table of the tour in two, so that its last row showed as
  text full of bars (the documents' test now fails on a table row with
  no heading, and was seen to fail on the old page); "22 more" programs
  by other people where 22 is the whole number; the Manchester receiver
  missing from both lists of what the chip adds to a PIO; and a status
  page that did not say the held-out round is next or that the chip's
  sources are frozen for it. And two things left from the first days,
  when the clock was expected to be 50 MHz: the front page's example, the
  worked example of the register page, the tutorial's demonstration and
  the DMX driver's default all assumed a clock the chip is not built for
  (now 40 MHz, with the same results), and the tutorial said a look at a
  FIFO and a byte over SPI take "about 9 us", which was true of an
  earlier SPI port: they take 672 clocks, 17 us at 40 MHz;
- wrote down a limit the chip inherits from a program it runs unchanged
  (Dec 9): Raspberry Pi's I2C controller holds a START for 10 of the 32
  ticks of a clock period, 3.125 us at 100 kHz where standard-mode I2C
  asks for 4.0. The AI measured it on the model, made the measurement a
  test, and put it in `STATUS.md` with the bus speed below which the
  standard's figure is met. The same day: a test that one machine can be
  given another program while the other three run through the thousands
  of clocks the loading takes, and the status page's sentence on the
  latches in the timing analysis made exact (the slowest path of the
  current build has no latch on it);
- turned the list of its mistakes into a table with what caught each
  (`docs/ai-usage.md`, Dec 9), as a review sent to the owner had asked.
  Three rows are from that study's branch and say so.

## December 10: I2C by the letter of the standard

**The owner** asked whether anything could be done about the I2C timing
limit written down the day before, and kept the AI at work through the
night on the list agreed after the survey of other entries. He asked
three times whether a faster clock was really out of reach; the try he
asked for is below. He supplied the public random number for the held-out
round.
He decided that the memory macro goes into the chip. He had asked what
spoke against it, and was told: about 1 ns of timing margin, one of the
build's checks that stays switched off for the macro, a changed copy of
the foundry's outline file, and a held-out round that is about the chip
before it. And he chose to repeat his board session with a second ground
wire before a filter against spikes on the SPI clock, built on a branch,
is taken into the chip.

**The AI:**

- answered the owner's question (Dec 10) whether anything could be done
  about that I2C limit. It expected to need a program of its own and
  found, reading how START and STOP are made, that the driver alone can
  do it: they are instructions the host hands the unchanged program, and
  sending one twice holds the lines twice as long. Measuring every time
  in the standard's table then showed one more short by 12 ns at exactly
  100 kHz, in the program itself, so the page now says 96.2 kHz and why.
  The driver's option, the measurement and both tests are the AI's;
- proved the routed netlist equal to the Verilog (Dec 10; `verif/equiv`),
  which the strongest other entries have and this one lacked. The method
  (cut both sides at every memory element, compare what is left) is the
  textbook one; the scripts are the AI's and the comparison itself is
  ABC's. Three things went wrong on the way. Its first plan, proving one
  point at a time, stood still at the first hard one after ten minutes,
  and was replaced by ABC's checker, which takes seventeen seconds. Its
  first way of telling which flip-flop is which register, by what each
  depends on, guessed wrong for a register that synthesis had re-encoded
  under its own names; the comparison failed, as it is meant to when a
  match is wrong, and the registers are now found by running both sides.
  And its tool wrote the new pins into the wrong module of the file
  whenever another module followed the design, which the first netlist
  with a memory macro in it showed. What the result
  rests on that is not the AI's: Yosys to read both sides, the process's
  library file for what each cell does, and ABC for the verdict. A
  netlist with one gate changed is run on every build and has to fail;
- wrote a wiring test for the owner's next session with the board
  (Dec 10; `sw/board/wire_test.py`). The owner's plan for that session is
  his own: leave the wires side by side, as they were when they failed,
  and change one thing at a time, starting with a second ground wire. The
  script makes each try a row of numbers. It is tested on the model with
  that session's fault planted, since a test that cannot report wrong
  values is no use on a bench;
- got the netlist proof's job wrong twice before it ran in CI (Dec 10).
  It had written the job without the two lines every other proof job
  here has, a token for the download and the version of the tools, so
  the first run was refused at the download. Run again with the newest
  tools, its own scripts could not read that Yosys's output; they stopped
  with an error and gave no verdict, which is right, but only after 46
  minutes. With the version named the job passes, and the scripts now
  refuse at once. Holding the pull request until the job had run in CI
  is what kept this out of `main`;
- tried for 48 MHz at the owner's insistence, and failed (Dec 10). The AI
  had first said the change (reading each instruction a clock ahead) was
  too large to try now; reading the slowest path showed it was a day's
  work, and it said so. It then built three versions. Each passes the
  comparison with the model, and each is slower than the chip without
  it. Twice the AI named the path that would be the last obstacle, and
  twice the build after it showed another. The plain reading is the one
  the block has given since December 2: it is short of wires, and logic
  added to save time costs more time in wiring than it saves. The
  figures are in the record of runs;
- ran the held-out round as its organiser (Dec 10). The rules were fixed
  on December 8 and the owner decided that the eight blind sessions are
  sessions of the same AI model, each with a copy of the repository, the
  brief and one specification. The owner fetched the public random
  number, since the AI's computer could not reach it. The organising AI
  named the eight specifications, set up the decoders of the registered
  version, started the sessions, ran their tests again afterwards and
  wrote the results; it wrote none of the programs. It got one thing
  wrong: it named a specification for `xy2-100` that it had not opened,
  the session could not open it either, and that row does not count.
  The verdicts are the organiser's and in one case stricter than the
  session's own claim. Every report is in the repository as the session
  wrote it;
- wrote down the two things the round's sessions had to find out for
  themselves (Dec 10; [isa.md](isa.md), "Two things that catch people
  out"): which words the assembler refuses as names, and that an `out`
  never reaches into the next FIFO word. The AI's first draft said the
  words are refused as program names too. The test written beside the
  page showed that `mimic-asm` takes 53 of the 55 there, where the
  official assembler takes none, and the page now says so. The owner had
  asked what else could be done while a build ran; the choice of this
  was the AI's;
- found that the SPI port already takes writes at twice its documented
  speed (Dec 10). Three sessions of the held-out round had run into the
  port's 5 Mbit/s, and the owner chose that as the next work. Before
  designing anything the AI measured the present chip in simulation:
  reading stops working just below a sixth of the chip's clock, writing
  only below a half. The limit in the documents was the limit of reading.
  The AI proposed three ways on, with their risks; the owner chose the
  two it recommended: first to prove, test and document writes at a
  quarter of the clock with no change to the chip (this entry), then
  four data lines on a branch. A port clocked by the host's own clock
  was set aside as too great a risk to the only way into the chip. What
  is claimed is what was checked: a proof for every master that keeps
  the rule, a test through the pins, and the host library's arithmetic.
  Nothing was measured on a board;
- found a way to switch three of the four checks back on that the store's
  build had needed off (Dec 10), and prepared the store for `main` at the
  owner's decision. The idea, a copy of the macro's outline file without
  the bands that the layout does not have, is another entry's; the script
  that makes the copy and refuses if the layout has metal there, and the
  control build that fails without it, are the AI's. The page on the store
  had set a gate on December 9, "every check that `main` has, none
  switched off": that gate is not met in one point, and the page, the
  status and the pull request say so in those words;
- had not read the organisers' FAQ on memory macros before building the
  store's power its own way (Dec 10). Asked by the owner whether it was
  all right to pass over a check, the AI answered that the open point was
  whether Tiny Tapeout accept the memory and advised him to ask them. The
  owner pasted the FAQ's answer and told the AI to read the page again.
  The FAQ allows IHP memory macros that fit and pass precheck. Magic
  errors may be non-fatal if all markers are inside the macro. The FAQ
  names Tiny Tapeout's stripe step. With the owner's agreement, the AI
  tested that step with the original outline, which stopped in the
  voltage-drop report, then with the trimmed outline, which built the
  same chip as the AI's step had. The AI recommended
  their step; the owner asked whether it really thought so, heard what
  would be given up, and decided for it. The branch now uses theirs, and
  the AI's step and its tests are out of the tree;
- brought the assembler into line with the official one on program names
  (Dec 10). The entry above on the instruction-set page had found that
  `mimic-asm` took 53 of its 55 own words as a program's name where
  `pioasm` takes none. The AI made the assembler refuse them, and made
  all three refusals say why: a session of the held-out round had been
  told only "unexpected 'zero'". It also got a fact wrong twice. The
  page said, and the AI's first text of this change repeated, that no
  program in the repository is named with one of the words. Its search
  had looked only at lines that begin with `.program`. One test wrote
  its program in one line of Python and named it `rx`, and the complete
  run of the software tests on GitHub's machines failed on it. The AI
  had run only the tests it thought concerned. The program is renamed,
  the search was done again over every occurrence, and the sentence is
  gone from the page;
- built the four data lines for FIFO data (Dec 10; on a branch, not in
  the chip of `main`). The owner agreed to the pins the host borrows:
  three inputs for writing, three outputs for reading. The AI chose the
  rest: that only FIFO registers use the four lines, so that a host can
  always reach the register that switches the mode; one bit for each
  direction, so that a design which only writes lends no output pins;
  the high half of a byte first. It wrote the Verilog, extended the proof
  before trusting it, and planted ten more faults. Its first statement of
  the theorem was wrong (it demanded read data on the pins during a
  write) and the solver refused it within seconds; the Verilog was right.
  The owner asked twice what the lines are for and what speaks against
  them (few protocols need them; they change the only door into the
  chip; they cost pins; they need a host that can drive them), and
  decided on December 11 that they go in, with a test on hardware to
  follow;
- let a branch's build replace the project's public page (Dec 10). The
  build workflow published the layout viewer, and the page that runs the
  model, from whichever branch was built. The complete build of the
  branch with the four data lines therefore put that branch's layout on
  the page, as the build of another branch had done that morning, each
  time until `main` was next built. The AI noticed it in the list of the
  build's jobs, published `main`'s page again by running those two jobs
  of `main`'s last build once more, and made the workflow publish from
  `main` only;
- dealt with a failed build while the owner was away (Dec 11). The first
  complete build of the store and the four lines together failed hold on
  one path by 1.6 ps. The AI read the path from the timing report (two
  flip-flops of a machine on different branches of the clock tree; no
  part of the store or of the four lines), raised the flow's two hold
  margins, which is the stricter direction, started the build again and
  three variants beside it, wrote the failure at the top of the pull
  request and told the owner what it had done and why. It loosened and
  switched off nothing. The rebuilt chip passes every job; whether it
  goes into `main` is the owner's decision as before;
- wrote the host for the four lines, a PIO program for a Raspberry Pi
  Pico, and got it wrong the first time (Dec 11). The owner had said the
  lines would be tried on hardware within days and asked what else could
  be done meanwhile. The Pico's PIO and this chip speak the same
  instructions, so the AI let the chip's reference model play the Pico
  and wired it, in simulation, to the chip's Verilog. The first program
  put ten bits before the data. Four bits at a time, the sixth piece then
  lay across two of the words the host sends, and a PIO machine does not
  carry one `out` from a word into the next. The AI knew that rule (the
  model has it, from the RP2040's own behaviour) and had not applied it
  to its own program. The test showed words two bits late; the header is
  twelve bits now. Without the test the owner would have met this at the
  bench, with wires as the first suspect. What the simulation cannot
  show is said where the program is described: MicroPython's assembler,
  the wires, the edges;
- studied, on the model only, whether the store can answer the round's
  finding "no memory a program can look into" (Dec 11; branch
  `exp/store-lookup`, nothing in the chip). The owner had asked what
  else could be worked on; the AI chose this and said so before
  starting. The idea is the store's own rule taken one step further:
  the store reads a machine's RX FIFO, as it does for a stream, treats
  the word as an address, and writes what it finds to the machine's TX
  FIFO. The AI wrote the model's part, the tests and the program for
  the round's `mcs48` case, and reported what does not hold as well:
  an 8049 at the manual's hardest limits has no clock to spare, and
  loses some fetches when the host uses the bus meanwhile. Whether it
  is built is the owner's decision;
- wrote the look-up's Verilog after the owner said yes to it (Dec 11;
  branch `hw/store-lookup`). The Verilog follows the model line by
  line, as the rest of the store does; a new lockstep test compares
  the two on every clock, and it was the AI's test that was wrong
  first, not the Verilog: it let an ordinary stream run and then
  asserted that the memory had not changed. Twelve faults planted in
  the new lines are all caught. No layout is built yet: that waits for
  the four data lines to be in `main`, and the result of it (cells,
  timing) decides with the owner whether this goes in. (The layout was
  built the same day, once the four lines were in: every job green);
- registered a second held-out round at the owner's wish (Dec 11: "maybe
  we should do that random protocol test again with the new build").
  The AI wrote the registration, the rule and the brief, and proposed
  running it on the chip with the look-up in it. Preparing it, the AI
  found that the bench every document teaches (`Sim`) was still the chip
  without the store, so that a blind session could hardly have used the
  store at all; it made the bench the whole chip and put a tested
  script for the store into the registers page before the freeze. It
  also corrected its own first draft of the registration, which had
  counted the store among the answers to the first round's findings;
  the store was decided before that round;
- ran the second round the same evening (Dec 11). The owner read the
  random number at its address and passed it on, as in the first round.
  The AI drew the eight, chose one public specification for each and
  dropped three first choices that its tool could not read whole (in
  the first round an unreadable one had cost a row), pushed the list
  before anything started, started eight new sessions and gave each its
  copy, the brief and its one specification. Seven speak the protocol
  and one speaks part of it. The AI's own part went wrong once: the
  process that runs the sessions on its computer restarted in the
  middle, cutting four of them off; each went on from its own record
  after one message about the tools, which is kept with the run. The AI
  then ran every run's tests itself, unchanged, and wrote the results
  page; the verdicts on it are its reading of the four definitions.
  What the page cannot give is a writer who is not this AI model.
- wrote a script that tries the store on the board (Dec 11), when the
  owner said he could do a hardware session and the AI saw that nothing
  on the board page exercised the store, the streams, looking up or
  pages. Its first version read a machine's program memory back while
  the machine was running, which the host library does not allow; the
  test on the model caught it before the owner had the file.
- took the owner through a second session on the board, message by
  message (Dec 11, evening). He did everything at the bench: the wiring,
  the builds, the commands, and he pasted each printout back. The AI
  said what to wire and run next and read the results. It was wrong
  once on the way: when the self-test failed it first suspected the
  store, and withdrew that when his repeated reads showed the memory's
  content right and only the reading unreliable. It asked for the run
  that makes the filter comparison worth something, the chip of `main`
  again on untouched wires after the filter build. When the SPI part of
  one script failed on a link that had just counted no error, it ran the
  script on the model with the host's writes moved a clock at a time and
  found the board's two wrong lines there: a fault in an example program
  the AI had written, which its own test had tried at one timing only.
  The records of the session and the tests that read them are the AI's;
  it copied the printouts from the conversation. It also told the owner,
  wrongly, that UART was the first time the chip had met hardware not
  ours; USB had on December 8, and the page says so.
- corrected the example program the board session had caught (Dec 12).
  The AI measured the old program at every length of pause and found it
  needed a twentieth of the chip's clock where its own comment said a
  twelfth; the comment and the old test were the AI's. It rewrote the
  part that the watchdog enters so that it goes back to its wait in two
  or three instructions, which also made the program shorter, and wrote
  the tests that try every pause, with a stricter model of a controller
  than the one it had used before.
- answered an outside review's fair point, that the held-out results
  rested on the model alone (Dec 12; the owner had asked another AI
  assistant to review the repository and passed its list on). The AI
  first meant to replay recorded runs in the lockstep bench, measured
  that one run was sixteen million clocks and that bench does about 700
  a second, and wrote a compiled simulation with a plugin for pytest
  in its place, which costs nothing beside the model. It ran all 16 runs
  and the whole software suite through it. The suite showed three
  differences; the AI read each before calling them expected (tests
  that break the model on purpose).
- had its front pages read by the second tool as a judge with one hour
  would read them (Dec 12, the owner's task to Codex; pull request 59).
  The tool ran every command of four pages on a fresh machine and
  compared every number with the repository. What it found was the
  AI's: a headline claim about planted faults that had been true four
  days earlier and no longer described the design, timing figures of
  an older build on the first page, two commands that failed after the
  setup script the same page tells the reader to run, a listing called
  complete that did not assemble, and four phrases with "every" in them
  that the checks behind them do not bear out. The AI corrected the
  pages and the script, added one test for a figure it had got wrong,
  and wrote down in the log what of the list it has not done.
- was given proofs for four blocks that had none, by the second tool
  (Dec 12, the owner's task to Codex; pull request 52). The AI had
  written proofs for six blocks and left the CRC unit, the Manchester
  receiver, the configuration latches and the machines to simulation.
  The tool wrote properties for those four from the register and
  instruction-set pages alone, planted three faults in each to see the
  proof fail, and found two sentences of the AI's register page that
  the Verilog does not keep in a corner each. The AI ran all of it
  again on its own machine, put it into the automatic runs as the tool
  wrote it, and corrected the two sentences.
- did not write eleven of the programs (Dec 13). The owner gave Codex,
  the second tool, four tasks one after another: protocols not on the
  list, protocols that sigrok has a decoder for, a full-size Ethernet
  frame received into the store, and the items of the "What is missing"
  list that are programs. Codex chose the protocols, read the
  datasheets and standards, and wrote programs, drivers and tests. The
  owner then had it plant faults in its own programs with the
  project's tool, which showed two of them wrong at one timing each;
  it corrected both. The AI's part was to check: it ran everything on
  its own machine with sigrok, replayed it on the Verilog, repeated one
  of the fault runs, put the two old programs back to see the new
  tests fail, and brought the pages' counts up to date. It changed
  nothing in the programs.
- built the pin comparator (Dec 12). Where the idea came from: three
  sessions of the second held-out round had said a program can wait on
  one pin only, and an outside review the owner passed on proposed a
  masked comparison shown as a virtual pin. The AI chose to put a
  flip-flop after it, tried the layout before writing anything else
  (the owner had asked whether such additions could still fit), and
  only then wrote the model, the tests and the pages. Its first lockstep
  run failed on a fault in the AI's own model, not in the Verilog. Of
  three faults it planted afterwards its tests missed one, and it added
  the test that catches it.
- had the pin comparator reviewed by a second AI tool, at the owner's
  decision (Dec 12; the owner set the tool up and gave it the branch, the
  brief's wording was the AI's). It found no fault in the comparator. Its
  four tests of the comparator, written from the page with a driver of
  its own, pass and are in the repository as it wrote them
  (`verif/lockstep/pin_contract.py`). Its fifth test, the comparator's
  register written while a machine swaps pages, lost half its writes:
  a fault of the AI's in the store, in `main` since the store went in,
  and cured on a branch of its own (`hw/host-write-waits`).
- was shown a fault of its own in the chip by a second AI tool (Dec 12).
  The owner had set up Codex (OpenAI) on the repository to review the
  hardware branches that were waiting for his decision, with a brief to
  find faults and change no Verilog; the brief's wording was the AI's.
  Reviewing the pin comparator, the tool wrote a test in which a machine
  swaps pages while the host writes the comparator's register, and half
  the writes were lost. The fault was not in the comparator. It had been
  in `main` since the store went in on December 9 to 11: a page swap
  uses the same write sequencer as the host's configuration writes, and
  a host write that met a busy sequencer was dropped. The rule "a write
  within two clocks of another is ignored; SPI cannot produce one" was
  the AI's, written in the first week with only the host in mind, and when
  the AI gave the store's engine the same sequencer it did not think of
  that rule again. Its model had the same rule, so the comparison of
  model and Verilog agreed on every clock, and its proofs proved things
  that were true and beside the point.
  The AI reproduced the fault on `main` with a register `main` has (15
  of 30 writes lost through the pins), told the owner, and wrote the
  cure on a branch (`hw/host-write-waits`, a change to `src/`, not in
  `main`): the refused write waits in the store and is made again,
  three flip-flops. Two things went wrong on the way. Its first version
  made every refused write wait, and an old test of its own showed that
  a chip with an idle store was then no longer the chip without one; now
  only a page word makes a write wait. And when it planted eight faults
  in the cure, its first run reported all eight caught, because the
  shortened run failed for a reason of its own; a run on the Verilog
  without a fault showed that, and the second run found seven, the
  eighth changing nothing. The tool's test is in the repository in the
  AI's rewriting, with a register that `main` has.
- turned the host port's spike filter from a trial into a change that
  can be offered for the chip (Dec 12; branch `hw/spi-filter`, a change
  to `src/`, not in `main`, no complete build yet). Where the idea came
  from: the board, on December 8 and again on December 11, when a first
  filter was tried there. The AI wrote the filter for today's port with a
  switch (`SYSCFG.HOSTFILT_OFF`), rewrote the port's proof so that every
  wire may show a wrong level for one sample, added nine planted faults
  (seven in the filter, two in the switch) and a whole-chip test that
  disturbs the wires after every change of level. It chose that the
  filter is on from reset; that choice is the owner's to confirm. Three
  things it had wrong on the way:
  - It first told the owner the filter would slow writes to an eighth of
    the clock. Then its proof with two clocks between changes of SCK
    passed with the filter on, and it noted that a quarter still holds.
    Both were wrong. The proof counts samples, and a real level of two
    clocks is sometimes in one sample: a whole-chip run with an uneven
    SCK at a quarter failed with the filter on. The rule with the filter
    is a sixth, proven with two samples and tested with an uneven clock.
    The same reasoning showed that the port without the filter needs one
    sample only, which the AI then proved, so the old rule of a quarter
    has the clock to spare that the page claimed.
  - The control half of its spike test (the same spikes with the filter
    off must give wrong answers) passed one run in four: with SCK a
    multiple of the chip's clock the spikes fell between the samples
    every time. The control now uses SCK periods that are not.
  - The model of the port let a script write at a quarter of the clock
    whatever the filter's state. It now runs such writes at a sixth
    while the filter is on, and the tests and pages that relied on the
    quarter (two writes inside one word time of xy2-100, for one) say
    that they need the filter off.
- had its spike filter reviewed by a second AI tool, at the owner's
  decision (Dec 12). The owner set up Codex (OpenAI) on the repository
  and gave it the three hardware branches with a brief to find faults
  and to change no Verilog; the brief's wording was the AI's. On the
  filter it wrote two test files and found two things, both real:
  - a pause of 25 ns between two transactions, one sample of chip select
    high, is a spike to the filter, and the two transactions ran into
    one. The page gave no shortest pause.
  - at a sixth of the clock one spike in the middle of a level of SCK
    lost the bit. The AI's page had said that a spike shorter than a
    clock "changes nothing"; its proof had left that case out by a rule
    about where spikes may fall, and its whole-chip test had put its
    spikes only where they do no harm.

  Neither is a fault in the Verilog, which does what was proven. Both
  were wrong claims of the AI's. The AI reproduced both, then told the
  owner that a different filter, the majority of three samples, would
  cure the second, before it had tried it. Tried over every short
  sequence of samples, the majority filter makes clock edges that are
  not there when two bad samples are three apart, which the filter in
  the chip never does. So the filter stays, the page states what it
  promises and what it does not (a pause of three clocks; five clocks
  to a level on wires that put spikes on SCK itself), and the tool's
  tests are in the repository: one file as it wrote it, the other
  rewritten by the AI to hold the chip to the corrected rules.
- made the store writable at an address a program names (Dec 12; branch
  `hw/store-write`, a change to `src/`, not in `main`, no complete build
  yet). Where the idea came from: the second held-out round, whose
  sessions found three times that the chip can be a memory that is read
  but not one that is written. The owner had agreed to trial builds of
  hardware changes on experiment branches; this is the third. The AI
  chose the form (bit 26 of `STREAM_RX` beside the look-up, and bit 26
  of a pushed word to tell a write from a question, so that one machine
  can do both), wrote it in the Verilog and the model, the tests, the
  example memory at the pins and the pages. Two things on the way:
  - Its first tests used a program that pushes whatever is in its TX
    queue. An answer to a question lands in that queue, was pushed on as
    the next word, and after three rounds one such word had bit 26 set
    and wrote the memory. The fault was in the test, and the tests that
    ask a question now use a program that pushes once.
  - It planted seven faults in the model to see whether its tests would
    notice. One went unnoticed: the write taking its data from the top
    half of the word when `HOSTRX_TOP` is set. There was no test of
    that rule; there is one now.
- had the store's writing at an address reviewed by a second AI tool,
  at the owner's decision (Dec 12; the owner set the tool up and gave it
  the branch, the brief's wording was the AI's). The tool wrote three
  test files and reported five things:
  - a fault: the host read a stale word after a machine had written it,
    because the store had read that address ahead for the host before
    the write. The AI had not thought of the word read ahead at all. The
    cure is the AI's (the store reads ahead again when a machine writes
    where the host's pointer is), in the model and the Verilog.
  - three statements of the AI's page that were not exact: the answer to
    a question pushed in the clock after a write takes five clocks, not
    four; a host write of `STORE_DATA` delays a machine's write by two
    clocks, not one; `STREAM_RX` shows the address of a write as soon as
    the store has the word, not once the write is made. The page now
    says what the chip does.
  - that a write of `STREAM_RX` drops a word in transit, also when it
    writes the value already there. The AI kept that behaviour, which
    the streams have had from the start, and wrote it down as a rule.
  - that none of the AI's tests used machine 3: a fault that switched
    writing off for that machine passed them all. The lockstep test now
    takes each machine in turn and the model's test runs on all four.

  The tool's vectors for the store alone are in the repository as it
  wrote them but for three expectations, and its two other files are
  folded into the existing test files with their assertions set to the
  corrected page.
- had its model corrected by the second tool three times in one evening
  (Dec 12). The owner gave Codex three more tasks on `main`: an audit of
  every pair of sources that can write the same thing in one clock, a
  review of the waiting host write, and long runs of the random
  comparison of model and Verilog on seeds nobody had run. Between them
  they found three places where the AI's model differed from the AI's
  Verilog for one clock: twice the model's store used a setting in the
  very clock a write of the host's changed it, where the Verilog still
  has the old one, and once the model kept the second half of a
  Manchester bit due after Manchester had been switched off. The
  Verilog was right each time, so the chip is unchanged; the AI
  corrected the model and kept the tool's reproductions as tests. The
  random comparison had run those paths for weeks without meeting
  them: twenty seeds of five thousand clocks is what the AI had chosen
  to run on every change; the tool ran seventy seeds of twenty thousand,
  and two of the seventy met them. The audit also showed two statements of
  the register page to be wrong or missing, both the AI's. The tool's
  three test files are in the repository as it wrote them, except that
  the tests which showed a difference now demand agreement, the pin
  comparator's register is added to a list, and the test through the
  pins runs at both write speeds.
- had a verdict of its own overturned (Dec 13). When every fault the
  tool can plant was tried on the chip as it is now, 57 went unnoticed.
  The owner gave the first 44 to Codex to judge. It found three that
  change what the chip does, and one of the three was a fault the AI
  had read on December 8 and written down as harmless: the counter of
  equal bits for bit stuffing stopping at 6. The AI's reason then was
  that the count past the stuffing length is never looked at. That is
  true while stuffing stays as it was set, and false when it is
  switched on in the middle of a run of ones. Codex wrote the check
  that catches it, and proofs for the 39 that really change nothing;
  the AI ran both and corrected its old sentence in the verification
  page. *Since then:* the run finished with 59 unnoticed, not 57. Codex
  judged the other 13 of its list: two more holes in the tests, both
  about which pins reach the page pins, and eleven that change nothing.
  The last two had finished after the list was made; the AI read them
  itself, found both harmless, and for one of them added a proof that
  compares the store with the changed store for every input. All 59 are
  read: 52 change nothing, 5 were holes and are closed, 2 need SPI
  signals outside the rules.
- made the model slow and found out from a ping (Dec 13). One of the
  AI's corrections to the model of the day before did a little work on
  every clock that was needed on very few. Nothing the AI ran showed
  it: every test still passed, only later. The one check that runs the
  model against real time, a Linux kernel pinging it once a second,
  began to lose a ping now and then on the build machines. The AI first
  took the failure for the chance it had been before, and ran the job
  again; when it failed a second time it measured the model, found it a
  seventh slower than on `main`, and moved the work to the clocks that
  need it. The ping test was not changed.
- did not write the board script for the four changes of December 12
  (Dec 13). The owner asked Codex, the second tool, for a Pico script
  like the store demo, tests of it and instructions for the board.
  Codex wrote all three. It used the model with the old rule for host writes
  to check that the script reports lost writes. The number lost changed
  with the pause between transfers. For the part that needs a hand on
  the switches, the test changes the model's pad inputs after a set
  number of clocks. Codex also gave MicroPython the replies recorded
  from the model. The script sent the same bytes and printed the same
  lines. It has not run on the board yet. *Since then:* the owner ran it
  on the board the same afternoon, every part correct, the one with the
  switches too.
- sat at the far end of a board session it could not see (Dec 13). The
  owner had every part for the board, Ethernet's among them, and spent
  the afternoon and evening at it: three FPGA builds, every script of
  the board page on the chip with the four changes of December 12, the
  USB device on his laptop again, and then what had never left
  simulation, Ethernet on a real cable, sending and answering `ping`
  (299 of 300). Every measurement of that day is his. The AI said what to
  wire and what to type, read each printout as he pasted it, and kept
  them as records. What it got wrong on the way: its instructions had
  him start the USB script before the plug was in, which ran the Pico
  out of memory, because the AI's driver read on for as long as words
  came (it now stops at sixteen); it told him a supply rail of his
  breadboard was at 3.3 V when he had never wired it; the short script
  it gave him to see what the chip receives called frames too long for
  the queue "DAMAGED", which they were not; and its plan to show the
  spike filter at work came to nothing, because the wires that had
  failed one read in three on December 11 were quiet that day, twisted
  together or not. Where the two disagreed, the meter decided: the
  receive circuit rested at 2.73 V where 1.0 V belongs, the AI said one
  resistor must be ten times off, the owner was sure of both, and with
  everything else unplugged the reading stayed. The resistor marked
  2.2 kΩ measured 220 Ω.
- asked a real RP2040 before changing the chip, and was right to (Dec
  13). Codex's audit of the instruction page had found three reserved
  words that do something where the page promised nothing, and advised
  changing the model and the chip to make them do nothing. The AI
  advised asking the silicon first, wrote the six questions, and the
  owner ran them on his Pico. For two of the three kinds the chip
  already does what an RP2040 does. For the third neither the chip nor
  the audit's advice is the RP2040: a MOV with the reserved operation
  inverts and reverses there. Nobody had predicted that, the AI
  included; its script printed "NEITHER". The page now says what is
  measured, and the chip is as it was.
- had its instruction page audited, and two of its sentences were wrong
  (Dec 13). The owner gave Codex the page and the model and asked which
  tests would notice if the model stopped doing what the page says.
  Codex changed the model in 192 small ways: 161 were caught, and for
  the 31 that no test of the AI's noticed it wrote tests. On the way it
  found that the AI's page called the words of `irq prev` and `irq next`
  no-ops, which they are not, and that reserved words do nothing, which
  is not true of all. The first is corrected as Codex advised. The
  second went to the owner's Pico before anything was changed (the
  entry above this one). Codex's tests set the model's registers by
  hand, and the AI took them over without running the replay on the
  Verilog, which it cannot build on its own machine. The build
  machines ran it and seven of the tests failed there: the Verilog had
  never been given the program. The tests now say of themselves that
  they are set by hand, as one older test does, and the replay leaves
  them out and counts them.
- told the owner the front pages were up to date when they were not (Dec
  13). After the board session the AI changed every page that said
  Ethernet had not met a cable, or so it reported. The owner read the
  README after merging and found a line that still said so. The AI had
  searched for the phrases it expected and not read the pages; a second
  search found that line and four more (the demonstrations page, the
  chip's short description, the architecture page and the protocol
  table). All five are corrected.
- registered a third held-out round, and found its own pool had been
  used (Dec 13). The owner asked why the round should be eight drawn
  protocols when the second tool could be asked for all that were left.
  The AI had proposed a draw out of habit; with a writer that costs
  little there is nothing to pick, so the round is the whole remaining
  pool and has no draw. Writing the rule, the AI found that one of the
  24 names had a program in the repository already: on the same day it
  had handed the second tool a task for eleven protocols of the tool's
  choosing and had not checked the tool's list against the pool. That
  name is out and counts for nothing. The AI then named one public
  specification for each of the 23 by opening each address and asking
  what it holds; it did not read them through. Seven of its first
  choices did not open, or held no description as text, and were
  replaced before the list was written.
- ran the third round and lost a row of it by its own choice of document
  (Dec 14). The owner started the 23 tasks of the second tool; 22 stopped
  at once, because that tool's machine reaches only a list of sites and
  the AI had not asked whether the specifications' sites were on it. The
  owner added them and the tasks ran. Two sites turned the tool away by
  themselves, and the AI named two other documents and wrote that down
  before the new tasks started. The result: nineteen of the 23 speak
  their protocol, three in part, one not done. The one not done,
  calipers, is the AI's: the page it had named describes a different
  format from the one the decoder reads. It had opened the page and
  asked what it holds, and had not compared that with what the judge
  expects. Two of the three "in part" have the same kind of cause. A
  separate task of the second tool reran every test as judge, and the AI
  read every report and program, reran the tests and replayed them on
  the Verilog. Of the 23 test files it read three through and searched
  the rest; the results page says so
  ([held-out-3.md](held-out-3.md), "Results").
- never looked at its own front page as a reader sees it (Dec 14). The
  owner clicked the layout picture on the README and got "Content
  length exceeded". GitHub shows a picture from another site through a
  proxy that refuses more than 5 MB, and the build's picture of this
  chip is several times that; nobody can say from the repository how
  long the picture had been broken. The AI had tested the page's words
  and never opened the page. The build now makes a small copy and the
  README shows that one. The same day the owner asked whether "35
  protocol families" was still true. It was, but only because the AI
  had counted by hand the day before; the number is now counted from
  the protocol page by a test, which fails when a row is added that
  nobody has counted.
- wrote a test bench that raced the clock, and stopped running the check
  that would have shown it (Dec 14). The second AI tool, asked to follow
  the page "Check it yourself" on a fresh machine, found one of the 38
  whole-chip tests failing on the gates that a reader's machine builds.
  The AI reproduced it and found the cause in its own test bench of
  December 1. The SPI host changed its pins in the very instant in which
  the clock rises, where the simulator decides which level the chip
  sees. The Verilog and the routed netlist came out one way and the
  local netlist the other. The CAN test of December 6 needs two nodes to
  start within a few clocks of each other, and one clock of difference
  was enough to fail it. No fault of the chip is involved. The host now
  changes its pins 5 ns before the edge, and the Verilog and the local
  gates give the same bus, clock for clock
  ([the report](../flow/reports/can-node-on-gates-2026-12-14.md)). How
  it went unseen: the last run of the tests on the local gates in the
  record is of December 5, the day before that test was written. From
  then on only the routed netlist's run was looked at, while the page
  went on offering the local check to readers. That run takes hours and
  has not been repeated here with the change: one test was, the one
  that failed.
- wrote instructions it had never followed from nothing (Dec 14). The
  page "Check it yourself" of December 9 was written on a machine that
  already had every tool. The second AI tool followed it on an empty one
  and wrote down eleven places where a reader would trip: the steps
  began after the clone, the disk space named was too little, two
  commands could not be pasted, "an afternoon" was about eleven hours on
  that machine, and a summary of "passed" hid 69 skipped tests
  ([its report](../flow/reports/fresh-machine-2026-12-14.md)). The tool
  then corrected the page, and in doing so removed its opening, the
  three ways in and most of the figures in its table. The AI read the
  change before offering it, put those back and wrote two tests that
  hold them, so that the next correction can add to the page but not
  empty it. The tool also ran the whole check on the gates again with
  the corrected test bench, which the AI had not done: all 38 tests
  pass ([the second report](../flow/reports/gates-after-host-fix-2026-12-14.md)).
  It found one test after which the simulator crashes when that test is
  run alone. The AI repeated that here and did not find the cause; the
  page says so. And the corrected page was wrong again before it was
  offered: two tests merged that afternoon need a program (`tclsh`)
  that the page's list of packages does not bring. The AI's own machine
  lacked it, which is how it was found; the page now names it.

## December 17. Planted faults and the 48 MHz build

**The owner** asked for the fault study to be merged, for the pages to
give the results for this chip and for a test to keep the figures in
step with the evidence. The failed December 10 attempt was to stay in
the record.

**Codex** merged `verify/unnoticed-faults-2`. The review listed the
edits that got through. To count all the edits, Codex matched the
hardware list to the five sets of job logs and counted retries once.
It added the totals to the [report](../verif/mutation/unnoticed/results.md)
and checked the pages against the counts and individual verdicts.

The old tool counted a time limit as a catch. That hid nine of the ten
faults that changed documented behaviour. The other one passed every
old check even though it selected the wrong page. Pin tests now catch
all ten. Codex also separated the 48 MHz build from the older trials
and checked why the Ethernet receiver still needs a 40 MHz clock.

**The owner** merged the 48 MHz design into `main` that evening. **The
AI** read `main`'s own build (`gds` run 50136308829, commit `e8f5b9d`):
every job passed, and the 102 figures its report prints equal those of
the earlier build of the same source. The pages that name the build now
name this one.

## December 21. Full-speed USB and the store path on the board

**The owner** built the images in Quartus, wired the board, ran every
script and filmed the keyboard. He asked why one ping in 300 was lost
and found that it was in the middle of the run. That ruled out a problem
with the first request.

**The AI** gave the steps, read the timing reports, printouts and videos
as they came, and wrote the [records](../flow/fpga/de10_standard/witness/README.md)
and their tests afterwards. It made two mistakes at the bench. It gave
PowerShell commands for a window that was a Command Prompt, and it filled
the Pico's memory by copying drivers the runs did not need. Neither
touched a result.

## December 22. A front page that can be read in one sitting

**The owner** asked what else would improve the entry and agreed to a new
front page.

**Claude** read the page as a judge would. The claim was that the chip
learns protocols, but the first evidence was the timing of one USB
packet. The blind rounds now come first, with every protocol and the
failures in one [picture](img/blind.svg) drawn from the result tables.
Claude's first draft added all five rounds into one score. The
registration of rounds 4 and 4B says that their scores stay separate, so
the draft was wrong, and a [test](../sw/tests/test_blind_picture.py) now
keeps them apart. The long tables moved into sections that open with a
click. No existing test was changed.

## December 23. Recordings from real devices

**The owner** sent the task to Codex and merged the result.

**Codex** played 805 public logic-analyzer recordings into the simulated
chip and compared what it read with other people's decoders. The rules
were committed before the first run. That run read
[296 of 556 hardware files](real-recordings.md) in full. To find the
causes, Codex split the files in two, changed the receivers on one half
and tested them on the other. The second attempt read
[372 of 556](receiver-fixes.md). The first score stays published. The
chip itself did not change.

**Claude** wrote the request for the second attempt, then fetched the
recordings and ran the published scripts again. The first table came out
the same for all 805 files, and the second for all 402 in the half that
was held back. Claude did not repeat the other half of the second attempt.

[The short account](ai-usage.md) of who did what named only the first AI.
This log had recorded the second one, Codex, since December 12. Claude
noticed the gap while drafting the write-up and added it.

## December 24. Board tests for ordinary parts, before any part is there

**The owner** asked for tests with as many ordinary parts as possible, and
agreed that a separate AI session prepares them. Claude proposed the list
of parts and wrote the task, with the rule that every pass is fixed before
the first measurement.

**Claude**, in a scheduled run without the owner, wrote
[the page](parts-tests.md), the scripts, the laptop's programs and models of
the parts, and read the data sheets that the page links to. It wrote both
the scripts and the models, so a data sheet read wrongly would be wrong in
both. Only real parts can show that. The parts' own answers were chosen as
pass rules for this reason.

What Claude got wrong first, the last one found by reading and the others
by the rehearsal:

- The first version answered a DMX512 frame too soon. The Pico needs about
  3 ms to let go of the pair and listen. The laptop's program now waits 10 ms.
- One test went on for eleven seconds after its limit when the chip stopped
  answering, because it took the limit for a silent sensor.
- The film of three parts at once would have sent the LED data only after
  the display had finished. It now counts the frames that overlap.

The reading also changed the parts list: a display without a CS pin would
not work with the program used here. No part was ordered or connected, and
no board ran any of this.

## December 24. The version called E2 gets a layout

**Codex** had written the additions on experiment branches: two CRC units,
a second pin match, Ethernet reception at 48 MHz and Pico timing on request.
Its December 23 layouts did not meet our timing targets.

**The owner** asked for the layouts to be tried again, with other tool
versions and settings, when Claude first advised waiting. He was right to.

**Claude** ran those layouts. One met every target and passed the checks
listed in the pull request. Claude then moved the change onto `main` and
rewrote the pages that describe registers and instructions. A proof script
did not know the second CRC unit and failed. Claude added the unit to its
list of shared parts, and the proof passed.

## December 24. Two more marks on the picture of the blind trials

**The owner** asked for marks on the front page that show which misses were
our own mistake and which worked later. **Claude** took both lists from the
round pages, drew the marks and wrote a test that compares them with those
pages. No verdict and no score changed.

## December 25. The memory checks with a second tool version

The owner asked the organisers whether a layout made with LibreLane 3.1.0
can stay if the memory checks are repeated with 3.1.0.dev4. They agreed,
with conditions. Claude wrote the `dev4` and `pins` jobs, the scripts
behind them and [the page that explains them](two-step-check.md).

What it got wrong: the first version of the pin check misread the list of
supply wires and stopped with an error. Its first run on a real build
showed it. What was run: both jobs on the finished build 51600228384, then
on the build of the chip itself, 51821489180. In between, a trial with the
settings of the wrong memory failed, as it should.

## December 25. The planted faults no check noticed

240 faults were planted in the version with the 4 KB memory, and 13 went
unnoticed. **Claude** read the 13 and called all of them harmless. **Codex**
was asked to prove that or to disprove it, and showed that one was not: with
it, the Ethernet receiver takes noise for the start of a frame. It wrote the
[test that catches it](../verif/mutation/e2double/README.md).

Claude then repeated Codex's six comparisons and found a gap in them. They
used the blocks' default settings, with which even the harmful fault looked
harmless. With the chip's own settings the six verdicts stayed the same. The
**owner** agreed to have the script corrected and the test run on GitHub.

## December 25. A judge's reading and a check before submission

**Codex** read the pages as a judge would, and later checked the entry against
the competition's page. The owner asked for both. **Claude** checked every
finding against the code, corrected the pages, and added the licence notices
that were missing.

What Claude got wrong: it added four tests that break the model on purpose and
did not mark them so. The replay job compares every model with the Verilog,
found them different and failed. What Codex got wrong: it took two paths in a
file of Tiny Tapeout's template for the owner's.

## December 25. Checking the PIO proof with MEASURED set

**Codex** ran the unbounded step comparison on all four machines at zero
and with bit 6 set. Zero passed. With bit 6 set, the written step disagreed
with both the Python model and the Verilog on the first tick of IRQ WAIT
and on indexed FIFO transfers. Codex saved the [shortest traces and
replays](proved-for-every-program.md#what-failed-before-this-proof)
and stopped there as requested. The chip and the written step are unchanged.

## December 25. A second reference for MEASURED

At the owner's request, **Codex** used the recorded Pico W observations
and the RP2040 datasheet to write a second step and committed it before
comparison. It had already read both implementations during the earlier
comparison. The new reference mistakenly changed the delay on an idle
clock. Induction found the mistake. The owner required a separate
reference-only test and a source for any correction. Section 3.5.5 settled
the rule. Codex saved the trace and committed the correction before
repeating the comparison. The [proof and its limits](proved-for-every-program.md#the-measured-comparison-at-0x40)
record which timing choices the observations leave open.

## December 25. A timing question for a real Pico

The proof with MEASURED assumes when a program goes on after `irq wait`.
**Claude** wrote [a script](../verif/silicon/pio_irq_release.py) that measures it
on an RP2040, tick by tick and at full speed, with an ordinary `wait` as the
control. It was rehearsed on the model, and [the model's
answers](../verif/silicon/pio_irq_release_expected.txt) were written down before
the first run on a Pico.

The owner ran it on a Pico W the same evening. 100 of 127 readings were as
predicted. The other 27 showed that the Pico looks at the flag on every clock,
not only on the machine's ticks. **Claude** changed the model and one condition
in `src/mimic_sm.v`, for MEASURED only. The model then gave [all 127
readings](../verif/silicon/pio_irq_release-2026-12-25.txt).
One of the proofs had the old rule in its specification and failed on the
changed chip. **Claude** corrected that line to what the Pico does, for
MEASURED only, and added three planted faults, all found.

## December 25. A fault in choosing the memory half that no test saw

Claude planted faults in the lines that the last hardware merge changed. One sent a
machine's look-ups and writes to the half chosen for the stream out, and no
test noticed. **Claude** wrote a
[lockstep test](../verif/lockstep/store_banks.py) that runs that traffic with
all 16 values of `STORE_BANK` and different words in the two halves. The chip
agrees with the model on every clock. The fault is caught, and so are three
like it. The first version failed on the correct chip: the test bench's model
forgot the second half between two tests.

Two more faults got tests: which level of a coded pair enables an output, and
a checksum unit's result before its first bit. The chip is right in both. Yosys
found no difference for two faults in the Ethernet receiver's time window.

## December 25. The front page was behind the chip

The owner noticed that the front page still told the 40 MHz story of
Ethernet, and that its diagram showed one CRC unit and no memory. The first
AI tool had updated the numbers on that page when the chip changed, but
not the picture, which was from December 8. It searched the pages for
the CRC units, the memory's size, the pin matches and the Ethernet clock,
redrew the picture and corrected nine files. A test now compares the
picture's CRC units and memory size with the Verilog.

## December 26. 2,048 random pairs on a real Pico

The owner ran Codex's random programs on a Pico W. 1,669 of 2,048 differed
from the predictions. **Claude** traced all of them to [two
rules](../verif/silicon/machines.md): a delay on `mov exec`, and where a
fractional divider puts its longer periods. The model had neither then.

## December 26. The second set of random pairs

The owner ran Codex's second set. One of four predictions was right in 1,687
of 2,048 new pairs. **Claude** traced the other 361 to programs that wait for
a pin, and wrote [a short test](../verif/silicon/pio_input_age.py) of when
each instruction sees one.

## December 26. The chip takes the Pico's timing

**Claude** put the measured rules into the Verilog and the model, for
PIO_COMPAT's MEASURED and INPUT_STAGE only: the delay of an EXEC parent, the
late carry of the divider and the later clock of pins found through IN_BASE.
With both settings off, Yosys finds no difference in the state machines from
the chip before. The
script that repairs short paths after routing learned about clock gates. It
had stopped a build.

## December 26. The trial build stopped in our own script

The repair after routing may delay the enable of a clock gate since last
night. It stopped there all the same: the script lends some cells another name
while it works, and **Claude's** check looked for the old one. Its test had
used only the real name. A new test runs the whole step.

## December 25. Proving IRQ WAIT release

**Codex** used the Pico W readings and probe to correct its assumption
that a wait could end only on a machine tick. It committed the reference
before reading the trial changes to the chip and model or comparing with
main. The [shortest traces](proved-for-every-program.md#what-failed-before-this-proof)
show the wait lasting too long between ticks and while stopped. After
merging the trial branch, Codex repeated the proof with the same reference,
added covers and planted three faults in temporary copies. It ran the
probe on both models and used the recorded hardware results. It did not
operate a Pico.

## December 26. Four timing rules in the MEASURED proof

**Codex** read the two sets of Pico W pairs and the pin and IRQ probes.
It committed the extended reference before inspecting the trial state
machine. It proved the [step comparison](proved-for-every-program.md#the-measured-comparison-at-0x40)
at all four positions, saved cover traces, planted faults in temporary
copies and repeated the comparison with each new reference rule removed
separately. The timing of the pad samples comes from the records. The
proof checks their selection at the machine boundary.

## December 26. Two features at once

The owner requested an isolated verification branch, with the design and
reference model left unchanged. Codex wrote ten bus scripts and expectations
from the register and ISA descriptions before opening the implementations.
It added mixed lockstep programs, full store comparisons and an action-pair
table. It ran local simulations against pinned main and a separate IRQ-release
variant, each with its corresponding model.

The first simulator launch mixed incompatible Python and simulator libraries.
The bundled toolchain worked. The first mixed bank choices put both streams
in the same half. Codex corrected the choices. A planted fault that blocked
lookups during page loads survived because the machine doing lookups was
itself being paged. A new case kept the two machines independent and caught
the fault on both variants. The [run notes and limits](../verif/lockstep/feature-pairs.md)
record the checks and the remaining coverage gaps. No hardware was used.

## December 26. Five faults that cannot matter

Five planted faults changed only a reset value, and no check had noticed.
**Claude** had called them harmless from reading. It then wrote
[a proof](../verif/mutation/e2double/after_reset.py) for the whole chip. Its
first version also held the reset's own two flip-flops at zero, which could
have hidden a difference. They are free now.

## December 26. 524 faults on the newest lines

**Codex** listed the edits, but the unchanged chip did not finish in time on
its machine. **Claude** ran them on GitHub and sorted the 21 that no check
noticed ([result](../verif/mutation/newlines/README.md)). It had noted three as
proven equivalent. Written as a script, that proof failed: the registers do
differ after reset, and what holds is that nobody reads them then. The script
now proves that instead.

## December 26. A page for people who have never seen the chip

The owner wanted to ask others to try the chip. **Claude** wrote
[the page](your-turn.md) and three challenges for the browser page, each with
a check that says what is wrong. It solved them itself
([tests](../sw/tests/test_web.py)). Nobody outside the project had tried them
then.

## What does not rest on the AI

The programs under test are Raspberry Pi's own, unmodified. The second
opinion on what an instruction does is an emulator written by other
people, and, since December 7, the owner's real RP2040. The
protocols are read by sigrok's decoders and by the Linux kernel, which
nobody here wrote. [ai-usage.md](ai-usage.md) has the whole table, and the
list of what the AI got wrong with what caught each.

## The owner's part, in one place

- **Direction.** What to build and in what order, from the decision to
  build on PIO compatibility to each feature since (the table of his
  decisions is in [ai-usage.md](ai-usage.md)).
- **The rules.** Nothing into the chip without a complete passing build
  and his yes; features on branches; documents a second-year student can
  read; this record kept true.
- **Hardware.** Every measurement on real hardware in this repository is
  his: the six questions and the 300 random programs on a Raspberry Pi
  Pico, the FPGA build and its sessions on the DE10-Standard, the USB
  device on a real laptop. Two faults in the design and three in the AI's
  scripts and drivers were found only there.
- **Outside criticism.** Reviews of the repository by other AI assistants,
  and comparisons with other entries, which he commissioned and passed on;
  several of the checks that now carry the project came from them.
- **The report upstream.** The fault his measurement found in the RP2040
  emulator. The fault was reported on December 9 and fixed in rp2040js
  1.4.4.

The AI wrote the Verilog, the model, the tests and the documents, and
proposed most of the design. That division is stated on the first page of
[ai-usage.md](ai-usage.md) and is not changed by anything here.

## Two-machine Pico W experiment, before measurement

Codex read the earlier random and IRQ-release experiments, predictions,
recorded readings and model rehearsal. It wrote a paired-program generator,
board runner, host comparison and reduction tool, tests and run notes.
It generated MEASURED model predictions for a control and 2,048 pairs,
rehearsed both trials, compiled the runner with mpy-cross and checked
the generator on desktop MicroPython. It also tried four disposable
model mutations and replayed model output through an offline stand-in
for mpremote. No Pico was used. Board readings and runtime remain open.

## Second paired Pico W experiment, before measurement

Codex read the fitted rules and first experiment notes and checked the
first readings against the original predictions. It wrote new programs,
a windowed sampler, host tools and tests. It generated four predictions
using in-memory model changes, checked the sampled transitions against
the writer outputs, tested rule sensitivity, compiled the assembled script
with mpy-cross and rehearsed the host command with offline replay. It did
not run hardware. The new measurements and board runtime remain open.

## Third bare-board experiment, before measurement

Codex inventoried gaps in the first two paired writer sets and wrote
a third generator, reader integration, regression tests and a Verilator
bridge for the lockstep testbench. It generated a single prediction
from the unchanged model at PIO_COMPAT 0x50 and compared each simulated
clock with the core. It compiled the upload with mpy-cross, audited
the sampler and stalls, replayed the host commands offline and used
in-memory faults as negative controls. No new hardware readings were
taken. Board runtime remains unverified.

The owner then ran it on the Pico W. **Claude** compared the readings with the
prediction: no pair differs. It saved them and added the test that repeats
the comparison.

## Public PIO bare-board experiment, before measurement

Codex reused the public declaration inventory and pinned sources, inspected
initializers, wrote the fetcher, test profiles, reader, comparator and tests,
and generated predictions with the unchanged model at 0x50. It compared
simulated clocks against the Verilated core and ran four in-memory negative
controls. It compiled the reader with mpy-cross and rehearsed capture with
a simulated serial port. No board was connected. Windows and board timing
remain unverified.

**Claude** reviewed it before any reading. It simulated wires that move slowly
on a weak pull and found 12 cases that would have differed for that reason
alone. Their eight programs are now scored with the clock stopped only.

The owner ran it on the Pico W on December 26. **Claude** compared the readings
with the prediction: 269 of 270 cases agree. It traced the one that differs to a
tick lost before the I2C program's first bit, found four rules that would explain
it, and wrote a test that tells them apart. The rule itself is not yet measured.

## Stopped-tick PIO pair experiment

Codex inspected the public discrepancy and refill hypotheses, replayed the
earlier experiments to infer coverage, wrote the directed matrix, host,
reader, tests and documentation, and froze predictions before measurement.
It compared the unchanged model with Verilog, injected isolated delay
faults, compiled the reader and rehearsed the host with simulated readings.
No Pico was connected. Physical timing and Windows USB operation remain open.

The owner ran it, and pio_refill.py, on the Pico W on December 26. **Claude**
repaired the start check, which had stopped the first attempt, and compared the
readings. One of the five rules gives all 4,200 cases. For the 800 of
pio_refill.py it needed one more sentence, about a threshold of 32, which
Claude added after seeing the readings.

**Claude** then put the rule into the model and the Verilog, for MEASURED only,
and ran both in step through every Pico experiment again.

## December 26. Checking the OUT refill rule

Codex wrote the MEASURED reference from the stated rule and Pico W records
and committed it before inspecting the RTL change. It reran the clock
comparison on all four machines in both modes, generated four example
traces, checked two wrong references and planted the generator's 18 edits
to the refill logic in temporary copies. It wrote the proof notes and
rechecked the machine-dependent proofs. It replayed both refill experiments
against the model and Verilated core. The original E1 runner pinned an
older machine file, so Codex first used a temporary copy pinned to the
trial. The trial branch then supplied that same checksum update and
Codex reran the stock runner. No board was connected. The RTL, model,
predictions, readings and existing tests were left as supplied.
