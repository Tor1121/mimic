# Records of runs on the board

Printouts of runs on the real board, kept as they were printed, so that
what the other pages say about those runs can be checked against something.

| File | What it is |
| --- | --- |
| `2026-12-08-usb-first-try.txt` | The Pico's printout when a real computer first found the USB device and gave it up, again and again, at the same step |
| `2026-12-08-usb-pico.txt` | The Pico's printout of the run that worked: the computer's requests, then a program on the computer reading the switches and setting the lights |
| `2026-12-08-usb-computer.txt` | What that program printed on the computer in the same run |

Lines that begin with `#` were added here and say when, by whom, with
what wiring and with which commit of the code. Everything else is the
printout. These three were copied out of a terminal by the project's
owner; nothing recorded which files were on the Pico, so the commit is
from the session's notes.

Later scripts print that themselves: `sw/board/peer_demo.py` begins with
the SHA-256 of each file on the Pico (`sw/board/witness.py`).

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

## What these records are not

A printout is what a program said, not what was on the wires. Nothing here
was measured with a logic analyser or an oscilloscope, and a record of one
run on one laptop is one case. (The idea of keeping bench records where a
test can read them is taken from another entry to the same competition,
which keeps logic-analyser captures of its runs this way; see
[docs/ai-usage-log.md](../../../../docs/ai-usage-log.md).)
