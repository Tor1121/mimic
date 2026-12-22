# Two connected packages

## 22 December, 14:55 UTC. Ranked before implementation

1. Load the original three programs into two packages through two
   mode-0 SPI ports in parallel. Use just the register interface and
   six physical wires. Check each source, each destination and both
   RX words. Compare two cold starts differing by one SPI data bit.
   The default test should need two short runs on a single compiled
   image. Budget a few thousand package clocks each.
2. Probe causality in extra RTL runs. Disable SM1 and look for the
   missing marker. Then keep sticky mode active and shorten only
   the first pulse at the listener. Finally disturb just one sample
   of returning data. Check that a wrong SPI result is detectable
   even when every transmitted level was right.
3. Try the same two ordinary cold starts on the original C2 40%
   netlist with four-state cells. Check for unknowns and record
   all source and stimulus digests. No new physical build.

The direct reference runs show the first high at relative edge 3,
the SM1 marker on edges 5 through 11, and reply clock edges 122,
128, …, 164. With the compatibility option off, SM1 still runs.
The separate `off` example disables it. The package test must keep
those two cases distinct.

## 14:58–15:03 UTC. Implementation

* Built a dedicated four-state bench and an SPI loader that writes
  only the 16 and 5 occupied words on the left, 14 and 5 on the
  right. A separate assembly pass with pioasm agreed on all 35
  distinct program positions. One cold-start waveform takes 4,790
  clocks per package. The two run in parallel in the simulation.
  There are 3,526 clocks before the exchange and 1,008 afterward.
* Started C2 at low priority on one core. Compilation produced an
  8.3 MiB Icarus image. Added a separate reader deriving the actual
  transactions from CS and SCK edges in the saved samples.
* The shared runner has other physical checks in progress. Prioritize
  the two ordinary RTL cases in both builds and the disturbed-wire
  controls. Leave gate execution to the final netlist checks. The
  driver accepts either kind of circuit.

## 15:14–15:28 UTC. C2 at the package

Both ordinary cold starts passed the six transmitted bits and the
six received bits at every sample. The FLEVEL checks found exactly
one queued result per side. Status read F1, F1 and F0 on each bus.
The sender's SM1 TX word was consumed. The listener's stopped SM1
still had its word.

| Case | Listener RXF | Sender RXF | Clocks | SHA-256 of the full trace |
| --- | --- | --- | ---: | --- |
| legacy | A6000000 | 59000000 | 4,790 | `9a2f9b4a2218f325a1c3c43e7367623a5c9d68a770e24e1f69776e94c684229a` |
| sticky | A7000000 | 58000000 | 4,790 | `92ed0cbfbf382cb608e35a1e225f6fc0f147033299c48d2a2936db163ef273a3` |

An independent row comparison of `legacy-stim.hex` and
`sticky-stim.hex` found exactly four changed rows, 444 through 447.
Only MOSI on the left changed. Looking at just the 256 exchange rows
of the corresponding output files found 12 changed rows. Relative to
3,526 these were 6 through 11 and 120 through 125. The reply clock and
SM1 marker did not move.

## 15:48 UTC. Disabled SM1

The C2 `off` case passed. It delivered A6000000 and 59000000 in the
same 4,790 clocks. Compared with `legacy`, only the SM1 enable bit and
its divider restart changed on SPI (clocks 3,420–3,423 and 3,452–3,455).
GPIO10 stayed low through edges 5–11. That accounted for every change
on the six wires. This time the left FLEVEL was 0x110 before the read
and 0x100 afterward, confirming the second TX word remained queued.
Trace SHA-256
`c4cfb35badf73e869fdfcda39c5b1a6423f4b7275a535237f85d86bfcc24098d`.

## 16:08–16:24 UTC. Faults in either direction

Both C2 controls passed. `short` inverted only the forward wire at
edges 6 through 11. The sender still drove nine high clocks. The
listener saw three, reported A6 and transmitted 59. The receiving
wire bundle exactly matched the `legacy` bundle. `return` inverted
only edge 123 at the sender's input. All six transmitted signals
retained the exact `sticky` trace. The listener reported A7 and
sent 58, yet the sender reported 59. A comparison restricted to
transmitted pins would miss this error.

| Case | Listener RXF | Sender RXF | Clocks | SHA-256 of the full trace |
| --- | --- | --- | ---: | --- |
| short | A6000000 | 59000000 | 4,790 | `82af8de64621d4c87a2a45bf51384cb0a685718901c5ae689ec908db18119e0e` |
| return | A7000000 | 59000000 | 4,790 | `95547d7fdd450c4d064996d913f0243cfbcabfd1adcf959b6c0ee449d0bec9ab` |

The CPU ran one simulation at a time at nice level 9. Compiling
and running all five C2 cases took 720.852 user and 22.082 system
seconds, 84 min 55.811 s elapsed on a shared worker. The independent
reader recovered every word, found the single changed MOSI bit and
validated every wire sample in 6.488 s elapsed, 0.743 CPU seconds.
The [original receipt](c2.json) is 6,003 bytes and has SHA-256
`e5bcf9d252f8fe5dc317fbac5a6424d5685a0a64f2801b160fb6d7d1b276a815`.
Started D2 only after both C2 processes ended.

## 16:49 and 17:10 UTC. D2 ordinary transfers

The D2 `legacy` and `sticky` runs passed. Compared the two stimulus
files and the two complete pin captures against C2 directly. All four
pairs were byte-identical, including both SPI readbacks over the full
9,580 shared clocks.

## 17:29–18:12 UTC. D2 controls and capture checks

The D2 `off`, `short` and `return` cases passed. All ten files
(five inputs and five traces) were byte-identical across C2 and D2.
The independent reader matched all five rows, including the exact
fault edge and both queue words on the damaged return. The two
software source hashes differ as expected. The C2 receipt records
the common samples and program bytes.

| D2 artifact | SHA-256 |
| --- | --- |
| RTL bundle | `fed87413841ad1676e8483b13276ff6e340a067bbd02a36b65924195319ee7b1` |
| Model bundle | `ff8caa675cfd5c62073c300fb973037efd7d89ad5d9d334a2cdd4c87076fd3ed` |
| Receipt | `293ec19eede1059f73531519480d43fd7de90edfa8675450246a5ed53c7fc9f1` |

D2 took 696.711 user and 20.163 system seconds, 106 min 26.613 s
elapsed. The separate reader took 1.369 CPU seconds, 13.448 s
elapsed. Selecting just the two ordinary rows from D2 and comparing
with the full C2 receipt also succeeded. Then five temporary copies
of the captures were changed, each time updating the corresponding
file hash. The reader rejected all five. The edits flipped one MISO
data bit, flipped both ends of one quiet wire, changed only a receiver
sample, substituted X in one pin row and changed the output-control
bit of the upload. No extra circuit simulation was needed for these
reader controls.
