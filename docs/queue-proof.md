# Which word comes out?

**Every word in an RX FIFO goes to exactly one reader.** The readers are the
host, a linked machine (TXLINK) and the store (STREAM_RX). A host that reads an
empty queue gets 0 and removes nothing, also when a word arrives during
the read.

**How the host's read works.** SPI copies a word first and removes it some
clocks later, so that a host may stop early and lose nothing. While it holds
a copy, the link and the stream wait. The chip also remembers whether there
was a word to copy. If there was none, it removes none.

**The wait has an end only if the host ends it.** It lasts until the first
bit after the word, or until chip select rises. A host that stops in the
middle of a read with chip select low holds up the linked machine.

**This was wrong until December 27.** A word that arrived during a read of an
empty queue was lost. So was the next word if a linked reader took
the copied one. No driver here does either. Our proofs missed both because one of them
[assumed](proof-assumptions.md) that a queue does not change under a read.

| Shown by | What it shows |
| --- | --- |
| [`one_taker.py`](../verif/formal/one_taker.py) | The whole core, from any state: each word has one taker. Five wrong versions fail |
| [`host_reads.py`](../test/host_reads.py) | The same through the pins, on the Verilog and on the routed chip. It fails on the chip before the repair |
| [`pin_traffic`](../verif/pin_traffic/README.md) | 115 million clocks of random traffic through the pins. It finds both faults in the older chip |
| [`queue/link.py`](../verif/formal/queue/link.py) | Which reader is served in each case, for any inputs |

**The FIFO block preserves order without a clock limit.** The core checks
below prove individual transfers at their interfaces. A register read
and a complete SPI transaction have different boundaries.

## A list beside the hardware

The [reference](../verif/queue/queue_ref.sv) keeps a list in arrival order.
Each clock it removes the first word on a valid pop and adds an accepted
word at the end. Both decisions use the old level. A full queue rejects
a push even during a pop. An empty queue rejects a pop even during a
push. A reset or flush discards the list, including that clock's arrivals.

Pick any arrival and any 32-bit value. Mark that arrival in the list
if its value matches. Even if every word is identical, only the chosen
arrival gets a mark. Induction checks every marked position against the
hardware's tracked word, checks the head data and compares both levels
and all four flags each clock. With three words ahead, for example,
the fourth successful pop must return this word, unless cleared first.
There is no promise that anyone will ask for four words.

This starts in reset. A join change follows a flush or reset. Checks
cover both four-word queues, either eight-word join and both disabled.
All 13 witnesses ran, including both pointers popping slot seven and
both marked words reaching the front. A separate induction checks
each gated word against its enable every half-cycle, with inputs stable
across the rising edge. That uses the functional IHP gate model.
Physical timing and silicon remain unchecked.

## Following a transfer

* The four-machine routing check compares the bus decode, flush, link
  decision and FIFO ports with the chain rule for arbitrary inputs.
  A conflicting access, a copy the host holds or a flush at either end
  stops a move. SAT witnesses show an unrelated write during a move, a
  competing write, a write during flush, a move blocked by flush, a move
  that waits for the host and a read of nothing that stops nobody. These are
  combinations at the ports. SPI cannot issue arbitrary back-to-back writes.
* Machine checks follow each TX pop into the OSR and each PUSH or
  automatic IN push from the ISR or shifted input. SPI checks compare
  byte and halfword replication and high or low byte selection at the
  shift register. They do not equate a snapshot with a later pop.
* Store checks follow selected RX halves to the memory port, TX reads
  through the waiting register, and word or byte answers to the asking
  machine. Reprogramming a stream cancels pending work. The memory
  boundary is the synchronous RTL port. Service time is unrestricted.

Run `verif/formal/queue/run.sh` from the root with GNU sed, Python,
Yosys, SymbiYosys and Yices. The [fault table](../verif/formal/queue/faults.md)
lists all 90 FIFO and 49 routing edits and explains six harmless changes.
