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

### From a single report to a stream · plan before the next build

* 09:17–09:28 UTC. Opened one draft and built the archived control and
  two-feature replay simulators. Both builds succeeded. An invalid
  multi-file `tail` option made the wrapper exit 1. An early assisted
  transfer needed four SPI reads and 148 writes. A new one-shot program
  used zero SPI transactions after arming. Two independent eight-byte
  reports reached UDP, with 70 clocks of overlapping USB ACK and Ethernet
  drive. Separately, a USB device answered IN and NAK while Ethernet sent
  and received. All 476 USB drive clocks fell within both frame bodies.
  Further damage, phase and pin checks pending.
* **Rank 3 extension, before implementation.** Prefer indefinitely
  repeating fresh reports with a silent host to a larger one-shot
  payload. Read the fixed Ethernet prefix from SRAM, then hand the line
  to a queue-fed transmitter on a precise bit edge. Reassign the other
  machines after USB receive. Budget eight code pages and 192 prefix
  words. Reject a gap, duplicated report or hidden host reload.
* The high-priority transparency test failed against the starting chip at
  sample 2 as intended. A first physical-mask model passed 15 tests.
  The other test sampled EXEC_STALLED before the initial forced JMP
  finished. Corrected only the new test. The pin mapper follows the state
  register in the datasheet, so retain logical data and use the current
  map. An incomplete state conversion caused three failures. After fixing
  both write sites all 16 tests and 38 scanline cases passed. No physical
  result for this design yet.
* Locally preparing the pinned decoders exposed a signature-tool option
  error and unavailable development packages. Corrected the verification
  command, extracted verified development files into scratch, then hit
  missing autoconf platform scripts. The bundled decoder alone lacks
  the required infrared decoder.

### First hardware and a counterexample

* 09:29–09:31. New source `60a1916260bef2d1566e6594d48e457d39dfca66`
  passed chip lint and the replay simulator built. Prepared the 40%
  placement input with the original 20.833333 ns period. A host-only
  revision then followed the SDK by temporarily disabling sticky writes
  around a pin-setting helper. Multicast loading already exists in
  `Host.load_program`. It needs one mask and one transfer per word,
  with no hardware change. A fresh stage reproduced the entire trial
  tree `584fb55745320d8423815641cad414d0c7293809`.
* This version passed 19 directed tests, 19 chips and 65,850 Verilog
  clocks. A separate 44 tests passed with 42 chips and 45,940 clocks.
  These include 38 scanlines, both real program layers and the timing
  machine. The emulator stored the new bits but disagreed on 23 of 41
  isolated cases. It has no working equivalent of all three features.
  A model-based host rehearsal is distinct from a new measurement on a Pico.
* 09:38. The first unrestricted one-edge comparison found a failing
  **invariant**, with the old outputs and state still equal. The store
  repeats a pending sequencer write using the address and data still on
  the host lines. If these change with no new write strobe, a replay can
  look like a write to 0x6a. Ordinary SPI holds the lines. To remove that
  assumption the next design enables these fields on a **direct host
  write** only. The [reverse change](../experiments/design3/pio/failed-retry.patch)
  recreates the failure on the initial version of the new design. No
  route is claimed for the rejected version.
* 09:39. Prepared source `bb532ef0c14df4c74bd9536776b20f5ee37d6a81`
  under the same constraints. The proof compares 5,418 state bits by
  name, width, clock edge and reset, the full old memory interface,
  all pad outputs, read replies and interrupts. The 32 new control bits
  start at zero. Leave 140 new data and claim bits arbitrary. Try every
  host address including 0x6a, excluding only explicit writes enabling
  a new mode. Inject an enabling write from reset as a negative control.
* Separate replay milestones on the original two-feature source.
  The one-shot bridge passed 85 tests on 85 chips and 497,518 clocks.
  Both assemblers agreed on 90 resident instructions and 28 in a
  replacement page. Overlap passed 24 phases × six peer combinations.
  The 27-test sweep used 147 chips and 827,675 clocks. A redesigned
  one-machine sender used 55 words in place of 225 on the 98-byte case.
  It passed nine tests and 179,471 clocks. The repeated relay's first ACK
  lasted one clock too long. Moving the jump inside the final bit fixed
  it. The initial model then carried two unknown reports in succession.

### Reproduction notes

* The missing package providing config.guess and config.sub was
  autotools-dev. A later CLI configure needed libsepol development
  metadata. Built the pinned decoder at `71f4514` and CLI at `f44dd91`
  from source. The infrared probe passed. A first PyPy trial needed the
  library search path of its extracted package. A warm 20,000-clock
  four-machine loop took 0.49 CPU seconds there, 8.83 under the installed
  system Python. This is simulator throughput only.
* Recovered the 40% board submission from run `50691903293`, artifact
  `17411426066`. Each RTL file matched. Its netlist hash equals the
  archived ordinary 40% result, `edc025a03d15d5f30ed0b7efbf98d014a7fca37da48d7d641584524918135d93`.
  The GDS file hash differs. Claim only netlist identity. These gates
  cannot test the new EXECCTRL bits.
* The default container copies a large filesystem on startup. The first
  scratch ACL attempt failed with an invalid argument. Prepared a second
  method using the two exact layers of the preinstalled layout image.
  The default sandbox blocked mapping a test user namespace. A private
  network namespace outside it had TAP and ip but lacked ping. Extracted
  the signed distribution package for the network tests.
* 09:43. Added a branch-specific, read-only job to the existing push
  workflow for the nominated build. Its three requests are 40, 49 and
  50%. The extra 172 flops and pin logic may raise the automatic floor.
  Count only distinct **actual** placements. Confirmed the parsed job
  definitions for all existing checks remained identical. Dry-running
  the new preparation on a fresh checkout reproduced both hashes.
  Diffing the merged settings against the local 40% input showed
  exactly one change, the density. Stopped a redundant archive listing
  after identifying both image layers. The complete extraction continues.
* The SDK runtime scanline variant and exact SPI comparisons expand
  the initial probe run to 49 tests on 46 chips and 47,579 clocks.
  The 42 scanline cases account for 12,555 clocks. Incorrect slots
  fell from nine to zero for the unmodified words and from seven to
  zero for the SDK's programmed delays. These figures supersede the
  smaller run. The rehearsed probe still captures 106 observations.
