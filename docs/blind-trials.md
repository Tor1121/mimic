# The blind trials

**Another AI tool invented 40 new protocols, and all 40 work on this
chip.** Fresh AI sessions wrote the programs without the tests, and a public random number chose
the 8,000 requests. In 11 of them the chip does everything alone, checksum included. In the others a small
processor calculates. We had set a strict rule for what it may do, and an independent
review found that 26 of the 40 programs keep it, 10 do not and 4 can be read either way.
[All 40 and the rules](invented.md).

**In round 5 the chip handles all 31 devices, and the hardware never
changed.** They are weather sensors and remote controls, every one on the list
of the public decoder rtl_433 that met our rules, with pulses on one wire. The
decoder reads every signal that the chip sends. The chip reads three real
recordings of each device, 93 in all. This is simulation, without a radio.

| Round 5 | Works now | On the blind try |
| --- | --- | --- |
| Send | 31 of 31 | **26 of 31** |
| Receive real recordings | 31 of 31 | **15 of 31** |

The later tries in round 5 were not blind: we had measured the same recordings to correct
our descriptions. None of the misses came from a limit of the chip. We had
described seven signals wrongly or not completely, six programs gave a reading
in another form than the decoder, and our converter refused three recordings.
A fresh AI session that had not taken part
[repeated the whole round](held-out-5.md#the-independent-review) and got
the same results. [Every miss and its reason](held-out-5.md#results).

**In rounds 4 and 4B, every miss was our mistake, not the chip's.** We
had given the writer or the decoder incomplete instructions. With those
corrected, all of them work on the same chip. The programs of the three
remote controls did not need one instruction changed.

| Round | Works now | On the blind try |
| --- | --- | --- |
| Round 4, infrared remotes only | 4 of 4 | **1 of 4** |
| Round 4B, other wires | 4 of 4 | **3 of 4** |
| First three rounds | 32 of 39 | **30 of 39**, and 7 in part. One was void and one unfinished |

**On December 31 we ran all these programs again on the final chip,** and every protocol that worked in full
still does. [What was run](../verif/heldout/final/README.md).

**Only the blind try counts as a score.** On a later try the writer knew
the first result. The two later successes of the first three rounds ran on
a later version of the chip.

**We did not choose the protocols one by one.** The names are those that
four open-source decoder programs can read: sigrok, DSView,
IrpTransmogrifier and, in round 5, rtl_433. We set rules that dropped what
we had tried before.
Public random numbers drew from the rest, and two rounds took all that were
left. The chip was frozen during each round. A fresh AI session or a second
AI tool wrote each program from the protocol's specification or, in round 5,
from our description of the signal, and one of
those decoders read the pins of the simulated chip.

![The blind trials, round by round, each protocol marked as working in full, working in part or without a result. Two more marks show which misses worked on a later try and which were our own mistake](img/blind.svg)

The two small marks in the picture say more about the misses:

- **Six worked on a later try:** caliper and 7-segment
  ([round 3](held-out-3.md#results)), three infrared remotes
  ([round 4](held-out-4.md#second-attempts-not-blind)) and PXX1
  ([round 4B](held-out-4b.md#second-attempts-not-blind)).
- **Six were our own mistake:** the same three remotes, PXX1, the
  caliper and the laser scanner. The laser scanner had no later
  run, because no document we found defines a bit the decoder checks.

Every attempt is published, failures included:
[round 1](held-out.md), [2](held-out-2.md), [3](held-out-3.md),
[4](held-out-4.md), [4B](held-out-4b.md) and [5](held-out-5.md).
