# Experiment 3 · One chip, two live links at 48 MHz

## Ranked before building · December 22, 2026, 09:16 UTC

The two-feature chip can switch between USB and Ethernet by changing
programs. A judge should be able to change the incoming data and see
the consequences on the wires. The following costs are budgets, pending
measurement. The first two questions set the order of the hardware work.
Program experiments can run beside it.

| Rank | What a judge could see beyond the starting chip | Price and test that would reject it |
| ---: | --- | --- |
| 1 | Load unmodified PIO words for two writers. A high-priority layer persists through waits, then one transparent word reveals the moving layer underneath on that very clock. | Enable the three EXECCTRL fields together. Budget 7 configuration bits and one saved write per machine, a 32-way bit select and the existing priority merge. Probe side-set, restart, stalls and every selector. Reject a lost or late lower write, or changed behaviour with the option off. |
| 2 | A real USB transfer changes a network packet. A second experiment answers a USB request while an Ethernet frame is still arriving, on one continuous 48 MHz clock. | Programs first. Four machines, one shared coder and CRC, 1,024 halfwords. Separate preparation from actual overlap. Check bytes, checksums, enables and every reply edge against single-peer runs. A one-clock slip fails. |
| 3 | An incoming packet determines an outgoing frame while the SPI host stays silent. Vary an input after loading the program and decode the result on the other wire. | Reuse queues, lookup and a bounded template. Count all precomputed bytes, accepted requests and interframe gaps. Reject any live host write, stale answer or valid reply to damaged input. Prefer this to several small driver changes. |
| 4 | Run a program that uses the measured reserved MOV combination and compare it against the existing silicon capture. Load a shared instruction image once for several machines. | Try independent reverse and invert selects behind an opt-in bit, and multicast in the host. Check the source timing path and the legacy reserved encodings. Classify every remaining PIO difference before adding more hardware. |
| 5 | Combine a live pin source with a higher-priority alarm or overlay without a host round trip. | Use the new priority rules in a realistic program. Budget two to four machines and a bounded data rate. Prefer a reliable live bridge if the two cannot coexist. |

No retry of an unsuccessful design without a change in approach.
Use the same source at three distinct placement densities. The submission
floor is +0.500 ns slow setup and +0.150 ns fast hold on **each** at 48 MHz,
preferably +0.300 ns hold, plus all checks. Report smaller positive
results separately. Always distinguish a software result on an existing
layout from a new routed chip. Keep existing tests byte for byte.

## Run log

### Starting point

* 09:15 UTC. The first fetch filled only FETCH_HEAD because the checkout
  tracks one remote branch. Fetching the named experiment into its local
  remote-tracking ref fixed the start. Branch point `f4c5118`. No
  `candidate-A` tag was advertised. No design built yet.
* The branch's checked-out source is the control. I used
  [the staging script](../experiments/design2/candidate_a/stage.py) on
  `e25d5a3`, including its current ISA, tour and program survey. Verified
  the control tree `0cceb65120a87060bc7b3ad78cd0cb2033ee99f0` and candidate
  tree `755596fd9da7623f3a3e5fd3a619686ec52c9dfc`. The candidate source
  tree is `9ee3be291a15e3c1265f8ba729b41dde86263eca`. Keep the original
  build record separate from any new physical evidence.
* An existing test deliberately writes all seven unsupported bits and
  requires zero on readback. Preserve that contract by explicitly enabling
  compatibility before writing the ordinary EXECCTRL word. Programs and
  instruction encodings need no changes. Treat unmeasured silicon corners
  as questions, even if the model and Verilog agree.
