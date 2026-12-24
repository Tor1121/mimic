# PXX1 receiver log

## 23 December 2026, before the first run

The [03:45 UTC plan](../../../../docs/codex-experiment-3.md)
keeps the published round result intact. This later experiment
uses one extra wire reference for the missing CRC table. It makes
no silicon or timing-closure claim.

At 03:47 UTC, ranked as the second program in that plan, choose a
three-machine receiver on a separate E1 chip. The first machine
checks widths on pad 0. The second verifies flags, removes stuffed
zeros and records 18 bytes. The third computes a check in hardware.
Each accepted bit travels internally via the IRQ bank. The byte
recurrence needs 256 halfwords and one CRC unit, and saves the host
from having to verify a checksum to decide whether the frame passed.

At 03:47:57 UTC, generated the 256 table words from the reflected
polynomial 0x8408. They matched every entry of the `crc16tab_1189`
definition at `794b55ea` in `radio/src/crc.h`, SHA-256
`4c2d71be4cc63a0fd9560270c896afa166eb188289b49dce9dd0cfe62917829a`.
The generated 512 bytes in big-endian word order hash to
`95c0e382fffe9da88d4933b9a087955fc58ec08ce69f193a7ea7166adfdf5ffd`.

## Attempts

* 03:50 UTC. First assembly stopped at line 80. The assembler
  reserves `one`. Renamed that label to `data_one`. Assembly then
  produced 22, 32 and 28 instructions for the three machines and
  six injected instructions to preload the body count without a TX
  FIFO on the middle machine.
* 03:51 UTC. Started an ID 55 digital control with all eight channels
  centred. Use the original replay plugin on the model and Verilog.
* 03:54 UTC. The first run reported 137,560 input clocks, 863 setup
  clocks, IRQ 24, PCs 21/7/27, model ID 55, eight 1024s, CRC 0xBCA9
  and zero residue. No pad was driven. The combined pytest switches
  produced no replay verdict, so this counts as a model run only.
  Started again with a separate `-p recorder` and a required log.
  The second calculation using left shifts, bit reversal and 0x1021
  agreed on all 256 words. ID 62 inserts zeros after the first run
  of ones and after the very last CRC bit.
* 03:56 UTC. Derived a sufficient timing range of 374 to 400 input
  clocks per nominal 8 µs. Chose those endpoints for controls with
  mixed channels, plus corrupted CRCs, malformed flags, stuffing,
  width and idle controls. Use six unedited transmitter records as
  soon as each is available. Keep these checks separate from the
  earlier round.

## 03:58 UTC · Package order before implementation

1. One reset and one SPI setup. Feed 63 consecutive 9 ms intervals
   unchanged to the input of a separate package. Read a frame and
   rearm in the high gap. No transfers during pulses. Each completed
   frame takes 12 register reads and seven writes or 5,796 clocks
   of a 432,000-clock interval. Pilot first with ID 55 and its
   altered counterpart. This tests persistence of the loaded PIO
   and table, a held idle input and a real sequence of SPI answers.
2. If the short rearm fails, initialize the machines during each
   gap. More SPI traffic, same single boot.
3. Fresh reset per frame tests only individual transactions. Keep it
   for diagnosis if needed.

Use the frozen package library as is. Check its recorded source list
except the final row for the old C++ driver. Record the library and
new driver digests on both sides of linking.

## Core checks

* 04:02 UTC. The explicit replay passed for generated ID 55.
  The model and frozen Verilog agreed on 138,435 clocks, including
  12 final read clocks. Started the six transmitter records with
  ID 62 first, then 14 generated controls and two arithmetic checks.
  ID 62 has a second zero immediately after the stuffed zero at the
  end of the CRC. A receiver that starts the closing flag one bit
  early sees 0x3F.
* 04:04 UTC. Rebuilt all 63 requested payloads and the complete line
  for the six individual transmitter recordings and both 3-frame
  package recordings in software. All bytes and clocks matched.
  The altered checks should leave residues 0xE44C, 0x7D9D, 0xE53A
  respectively. ID 63 selects last channel 22 and CRC 0xE79F,
  another check ending with a stuffed zero. These are predictions
  before the corresponding receiver runs.
* 04:11 UTC. The receiver accepted the ID 62 recording with the extra
  zero, reporting 0xBDDF, IRQ 24 and zero residue. ID 55 also passed.
  Each Verilog replay matched for all 224,923 receiver clocks,
  including 224,048 recorded input clocks.
* 04:18 UTC. Six of six unedited transmitter traces passed on the
  independent receiver, 1,349,538 replay clocks. IRQ 24 for the
  three intended bodies, IRQ 28 for the three altered bodies.
  All check bytes and predicted nonzero residues matched. The
  arithmetic tests also passed, covering 256 contributions and
  864 sample-window combinations.
* 04:22 UTC. All eight incomplete controls passed. Omitting the
  mandatory stuffed zero after ID 62's CRC leaves residue zero.
  The framing check still rejected it. The missing-zero case
  matched across 140,267 model and Verilog clocks.
* 04:29 UTC. All 22 tests passed. The Verilog matched for all
  2,628,213 clocks. The two timing extremes delivered the eight
  requested mixed channels. Flipping the highest and lowest bits
  of the CRC left exact residues 0x8000 and 0x0001.

## Package checks

* 04:29 to 04:31 UTC. Linked the new pin driver. All 11 frozen
  source hashes matched before and after the build. The read-only
  copy of the archive matched the original, SHA-256
  `ee6ef9ed526bc6707ea558527f3809365916c05e38dc545c773e0d90d694130e`.
  The linked executable's digest is
  `c8f7d45ae9b54d8c42d6d25f578196877daaf87887c5051b6bd66f54244556b1`.
  Started the two-record pilot.
* 04:32 UTC. The pilot and its independent SPI audit passed. A single
  boot took 97,820 receiver clocks before playback. It accepted ID 55,
  rearmed in the existing high gap, then rejected the changed payload
  at the expected residue 0xE44C. Total 545,916 clocks, including
  448,096 recorded levels. Began the clean three-frame package run.
* 04:38 UTC. The clean package recording and SPI audit passed.
  IDs 55, 22 and 62 all accepted, 1,393,820 clocks from reset
  release, 98,734 clocks minimum margin before SPI. Started the
  three altered frames on a fresh package.
* 04:44 UTC. The changed recording and audit passed, rejecting all
  three payloads. Total 1,393,820 clocks. The shortest idle gap before
  SPI was 78,382 clocks. All 468 MOSI requests, rates and start clocks
  were identical to the clean run. Only IRQ, the CRC register and the
  four body words per frame differed on MISO.
* 04:46 UTC. Before the 63-frame run, predicted 10,165 pulses and
  85 inserted zeros from the requested bodies. Two checks require a
  stuffed zero after the CRC, models 28 (0x269F) and 63 (0xE79F).
  With clock 2,258 as the first low, the last pulse should end no
  later than clock 169,682 and leave at least 70,318 clocks before
  the next SPI operation.
* 04:47 UTC. Repeated the package audits directly from all three
  compressed SPI captures. Every summary matched byte for byte.
* 05:02 UTC. Began continuous playback of all 27,216,000 recorded
  levels for the 63 models at 9 ms intervals. The accompanying
  transmitter metadata matched the predicted pulse count, stuffing,
  two CRC boundary cases and end clock. Await the receiver readback.
* 05:18 UTC. Added a separate channel check that uses only the SPI
  transaction list. It undoes the byte order of FIFO reads, splits
  each shared byte, then compares the eight results directly with
  the requested sequence. The intended payloads predict that swapping
  the two low-byte nibbles on odd-numbered channels would change
  233 values across 63 frames.
* 05:34 UTC. Checked the first 30 receiver readbacks during playback.
  All 240 values matched, including ID 28 with the last stuffed
  zero, check 0x269F and zero residue.
* 05:42 UTC. The execution workspace disconnected mid-run. The
  [interrupted log](evidence/series-partial.log.gz) ends after the
  38th complete receipt at clock 16,325,852. No complete SPI trace
  existed for that run. The process did not survive. The error was

  ```text
  Unified exec process failed: exec-server transport disconnected; failed to resume exec-server session: recovery timed out after 45s
  ```

* 05:46 UTC. After reconnection, preserved the first log, checked
  the executable and source hashes again and restarted in a new
  directory from clock zero. Require the complete 63-frame recording
  in a single run and compare the first 38 readbacks byte for byte
  with the interrupted run.
* 05:48 UTC. All 63 frames and 504 channel values matched in a
  single boot, 27,313,820 clocks including setup. All 38 prior
  receipts matched byte for byte. The independent SPI audit
  confirmed 1,608 transactions and the complete pulse input.
  The predicted counts, CRC boundaries and 70,318-clock minimum
  margin held. The compressed capture gave an identical summary.
  The separate channel check also worked after discarding all
  fields except the SPI transactions.
* 05:48 UTC. Negative control in memory only. Exchanging the nibbles
  of the first channel's low byte changed its decoded value from
  1 to 16. The channel check and package audit each rejected this
  response. The archived recording is unchanged.
