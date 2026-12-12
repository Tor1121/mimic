# Records of runs on the board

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
  (the files went to the Pico from a Windows computer). This one needs
  the repository's history; the automatic runs fetch only the newest
  commit and skip it, so it is run by hand.
- **The records of December 11 say what the pages say they do**: wrong
  reads at all three speeds before two wires were moved and none after;
  every line of the UART, I2C, store and four-line runs ending as it
  should; the SPI part of `talk_demo` wrong twice.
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
