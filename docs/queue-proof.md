# Which word comes out?

**Host rule.** Do not read SMn_RXF while machine n+1 has TXLINK on or
STREAM_RX takes from machine n. Both can take the word SPI has sampled
before the host pops it. In [two pin tests](../verif/formal/queue/README.md)
the host returns 1, the other reader takes 1 and word 2 disappears.

**Look before you read.** Do not read an empty SMn_RXF either. SPI copies
the empty queue. If a word arrives before the read is complete, the host gets 0
and the word is removed. The status byte, FLEVEL and FSTAT say whether a word
is there, and the drivers here ask first. A repair of both is being tried on
a branch.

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
  A conflicting access or a flush at either end stops a move.
  SAT witnesses show an unrelated write during a move, a competing
  write, a write during flush and a move blocked by flush. These are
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
lists all 90 FIFO and 36 routing edits and explains six harmless changes.
