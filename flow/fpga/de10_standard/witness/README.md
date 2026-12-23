# Records of runs on the board

> **[E1 rehearsal](../../../../docs/adopting-e1.md) · Do not merge.** These captures predate E1. Use the board checklist for the repeat session.

Printouts of runs on the real board, kept as they were printed, so that
what the other pages say about those runs can be checked against something.

| File | What it is |
| --- | --- |
| `2026-12-08-usb-first-try.txt` | The Pico's printout when a real computer first found the USB device and gave it up, again and again, at the same step |
| `2026-12-08-usb-pico.txt` | The Pico's printout of the run that worked: the computer's requests, then a program on the computer reading the switches and setting the lights |
| `2026-12-08-usb-computer.txt` | What that program printed on the computer in the same run |
| `2026-12-11-spi-link.txt` | The count of wrong reads over SPI with the jumper wires lying together, and again with the clock wire and the chip-select wire moved away from the data wires |
| `2026-12-11-loopback.txt` | The self-test, the chip recording its own pad, and the chip at both ends of three buses. The SPI one of the three is wrong, twice |
| `2026-12-11-pico-peers.txt` | The chip against the Pico's own UART (9,600 and 115,200 baud) and its own I2C controller (100 and 400 kHz) |
| `2026-12-11-store.txt` | The store on the board: its memory, its streams, looking up, pages |
| `2026-12-11-four-lines.txt` | FIFO data on four lines, driven by one of the Pico's PIO machines |
| `2026-12-13-spi-link.txt` | The chip with the four changes of December 12. The count of wrong reads over SPI with the spike filter on and off, on wires lying together and then twisted round each other. One table of five has wrong values (filter off, 4 of 1,800); the other four have none, so the wires were too quiet that day to show what the filter does |
| `2026-12-13-loopback.txt` | The self-test, the chip recording its own pad, and the chip at both ends of three buses, on that chip. The SPI one, wrong twice on December 11, is right twice with the corrected program |
| `2026-12-13-store.txt` | The store again, on that chip |
| `2026-12-13-pico-peers.txt` | The Pico's own UART and I2C again. A first run with two wires on the wrong pins, which the script's lines name, and the run after. The I2C pull-ups were 220 Ω that evening, not 2.2 kΩ |
| `2026-12-13-four-lines.txt` | FIFO data on four lines again. A first run with one wire off, which gives exactly the pattern the board page describes, and the run after |
| `2026-12-13-window.txt` | The four changes of December 12 tried from the Pico (`sw/board/window_demo.py`): host writes while a machine swaps pages, the pin comparator, a program writing the store, and the comparator on the board's switches |
| `2026-12-13-usb-pico.txt` | The USB device against the same Windows laptop, with the proper resistors and a powered hub: one address, no starting over. Before it, a try with the plug out that ran the Pico out of memory |
| `2026-12-13-usb-computer.txt` | What the program on the laptop printed in that run |
| `2026-12-13-ethernet-send.txt` | Ethernet sending on a real cable, seen from the computer: a link at 10 Mbit/s, frames counted with none in error, and the text of five packets |
| `2026-12-13-ethernet-receive.txt` | Ethernet receiving: fifteen frames the chip took in from the computer, each with its length, the CRC unit's verdict and its first fourteen bytes |
| `2026-12-13-ethernet-ping.txt` | The chip sending host-composed `ping` replies via the earlier linked queues. the computer's replies and statistics (69 of 70), the Pico's side, and the statistics of a longer run (299 of 300) |
| `2026-12-21-selftest-fast-clock.txt` | The first run at 48 MHz on hardware: the link count (none of 900 wrong, with one ground wire), the self-test and five internal checks |
| `2026-12-21-usb-keyboard-pico.txt` | The chip as a full-speed USB keyboard on a Windows laptop: the computer's 24 requests, then every switch setting and the report sent for it, up to three keys at once |
| `2026-12-21-usb-keyboard-computer.txt` | The computer's side: the device and the keyboard as Windows lists them, and the letters in the editor as read from two videos |
| `2026-12-21-ethernet-ping-store.txt` | `ping` answered through the store at 40 MHz, on a cable for the first time: 5 of 5, then 299 of 300 |
| `2026-12-21-trial-ethernet-fast-clock.txt` | **Not the chip of `main`.** A trial version that receives Ethernet at 48 MHz, over the same wires: 5 of 5, then 300 of 300 |

Lines that begin with `#` were added here and say when, by whom, with
what wiring and with which commit of the code. Everything else is the
printout. These three were copied out of a terminal by the project's
owner; nothing recorded which files were on the Pico, so the commit is
from the session's notes.

Later scripts print that themselves: `sw/board/peer_demo.py` and
`sw/board/store_demo.py` begin with the SHA-256 of each file on the Pico
(`sw/board/witness.py`). The records of December 11 have those lines.
The owner pasted each printout into the conversation with the AI as it
came, and the AI copied it here.

The records of December 21 were made the same way too, and each file
says what was left out. Two lines of one of them are not a printout: the
AI read them from the owner's videos.

The records of December 13 were made the same way. Three things in them
are not as printed, and each file says so where it applies: the folder
in the computer's prompt is left out, rows of the computer's other
network adapters are left out of one table, and the last three bytes of
the network adapter's own address are written `xx`. The computer was set
to Russian; the record of the ping gives its lines in English as well.

## What is checked, on every push

`sw/tests/test_witness.py` reads these files:

- **The computer's requests are played again.** Every request the real
  computer sent in the run that worked is sent to the device on the
  reference model, in the same order, by the test's own USB host, and the
  answer must be what the descriptors say. So what Windows really asks,
  which no document tells in full, has become a test.
- **The two sides of the run must agree.** Every value the computer says
  it set appears on the Pico's side in the same order, and every switch
  reading the computer printed is one the Pico reported.
- **The first try must show the fault it is cited for**: an address, one
  request at it, a bus reset, the next address.
- **The files on the Pico on December 11 were this repository's.** Every
  digest printed that evening is the SHA-256 of that file at the commit
  the record names, with the line endings a Windows checkout gives it
  (the files went to the Pico from a Windows computer). The `software`
  job fetches the full Git history to check both December 11 and
  December 13 against the original commits.
- **The records of December 11 say what the pages say they do**: wrong
  reads at all three speeds before two wires were moved and none after;
  every line of the UART, I2C, store and four-line runs ending as it
  should; the SPI part of `talk_demo` wrong twice.
- **The files on the Pico on December 13 were this repository's**, in
  the same way, for the thirteen files those printouts name.
- **The records of December 13 say what the pages say they do**: which
  runs ended `True`; the two first runs that did not, and that each fails
  only in the half its loose wire belongs to; the one table of the link
  test with wrong values; that the two sides of the USB run agree; that
  the computer counted more frames the second time, with no error; the
  five packets' text; ten good frames of fifteen received, the other
  five each cut off at the queue's length; 69 pings of 70 answered,
  then 299 of 300.
- **The files on the Pico on December 21 were this repository's**, in
  the same way, for the sixteen files the three runs of `main` name.
- **The records of December 21 say what the pages say they do.** The
  computer's 24 requests are sent again, at full speed, to the same
  keyboard driver on the reference model, and each answer is compared
  with the descriptors. Every report on the Pico's side is the one its
  switches call for, and the letters in the editor come in that order.
  The ping counts and times are read from the statistics.
- **The SPI fault of December 11 is reproduced.** The reference model
  gives the two wrong lines of the board, byte for byte, when the host's
  writes fall 6 and 10 clocks later than the ordinary test has them. The
  program at fault has been corrected since; the test keeps the one that
  was on the Pico that evening, and also runs today's at the same
  moments, where it is right.

## What these records are not

A printout is what a program said, not what was on the wires. Nothing here
was measured with a logic analyser or an oscilloscope, and a record of one
run on one laptop is one case. (The idea of keeping bench records where a
test can read them is taken from another entry to the same competition,
which keeps logic-analyser captures of its runs this way; see
[docs/ai-usage-log.md](../../../../docs/ai-usage-log.md).)
