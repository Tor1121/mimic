# Overlap notebook

The tests and driver belong to [experiment 3](../../../docs/codex-experiment-3.md).
The source for the first trials is the staged candidate, tree
`755596fd9da7623f3a3e5fd3a619686ec52c9dfc`. No new hardware.

## December 22 · plan before the first program run

1. Keep the Ethernet receiver on machine 0 and give it the coder,
   checksum engine and words 0–760. Require an eight-byte digital
   full-speed USB report on a matching IN, followed by NAK. Check both
   lines and enables on every clock. Reject a shifted reply and a
   damaged token. Budget machines 1 and 2 and the two pad comparators.
2. Preload an independent short Ethernet transmission on machine 3.
   Require the USB report and NAK during both network directions.
   Compare with quiet and damaged peers, including a bad FCS. The SPI
   host must be silent for the timed interval. Count memory and phase.
3. If that works, remove the short transmitter's four stored bits per
   data bit. Try a self-clocked sender. Toggle its own IRQ every fifth
   machine tick and inject the middle bit via a computed jump. Reject
   any half-bit off the nearest 48 MHz clock at 10 Mbit/s. Price the
   packing overhead and arbitration with receive. No retry of a failed
   design without changing the method.

The independent USB peer produced 1,858 IN tokens with 32 differential
symbols, 185 with 33, and five with 34 across the 2,048 address and
endpoint pairs. A matching test must cover all three lengths. One pair
at a time is the scope.

### 1 · dedicated digital USB pair

The endpoint occupies 29 and 30 of two separate 32-word instruction
banks. The first scratch simulation of address 44, endpoint 1 returned
`00 00 04 00 00 00 00 00`, captured ACK and NAKed the second poll.
Turnarounds were 5.25 and 5 bit times. The independent assembler accepted
both programs. The pure model and RTL recorder passed 17 tests each,
15 with chip traffic and 109,011 replay clocks in all. These included
324 substitutions of one differential sample pair at a time, all four
states possible including SE0 and SE1, with the right report still
available afterwards. Host-only checks covered 2,048 tokens and 512
repeated-byte reports. An empty poll, including one after a missed ACK,
returns NAK. The host is responsible for requeueing the same DATA PID
and payload until a valid handshake is observed.

### 2 · parallel Ethernet with four stored bits per data bit

The first overlap used the previous short sender with a GPIO launch
in place of its IRQ wait. A 98-byte outgoing body cost 225 words.
On the model and RTL recorder the USB drive windows [553,951) and
[1210,1288) lay in the bodies of both Ethernet directions. TX enabled
at [17,4339). The receiver saved 65 bytes including FCS and a good
verdict. Of 5,385 replay clocks, 4,344 were traffic with no host
access. The chip drove the USB pair on 476 of those clocks.

### 3 · plan for compressed Ethernet

The 31-word self-timed sender and both USB programs matched the external
assembler including labels and wrap. Its five length-dependent code
images round-tripped via disassembly and assembly. Keep the Ethernet
CRC dedicated to RX. Compute TX FCS on the host, store a 16-bit
halfword per two wire bytes, and keep the machine clocked by **its own**
marks on IRQ7. Use the existing independent Ethernet reader to demand
the exact 2,3,2,3,2 cadence on the pads.

### 2 broad sweep and 3 first compact result

The short sender passed 27 model and RTL replay tests with 147 chips
and 827,675 clocks. The 24 groups compared USB only, network only,
both, bad token CRC, bad Ethernet FCS and bad ACK. The other trials
covered the nominal transaction, a 1,518-byte receive with a 117-byte
send, and the host using its SPI model. In this version only the
launch clocks and Ethernet receive phase affected most bit positions.
Add explicit fractional USB input phase and jitter to the next sweep.

The compact sender passed all five endings at 60 through 64 bytes,
plus 513, 514, 1,513 and 1,514. All nine model runs matched Verilog,
179,471 clocks total. Starting at the first preamble bit, every half
bit and the end pulse met its independently rounded 48 MHz boundary.
The pair is enabled and at zero for seven clocks before that bit.
The first compact triple run passed on 5,079 clocks. The 98-byte
reply took **55 words**. TX enabled at [24,4272), both USB enable
windows were unchanged, and RX still had all 65 bytes and a good FCS.

The first RTL chip-pin command combined the virtual environment's
Python library with a simulator using a different libc. It stopped at
startup with a missing GLIBC_2.36 symbol. Switched to the simulator's
own bundled Python and cocotb. No design change.

### 4 · stronger controls before running the large trials

The initial handshake monitor waited for J after sampling both SE0s.
A late return to J might look good. Try a two-bit branch on the pair
at the exact sampling clock. Use WRAP to share an exit on the first
SE0 check. This costs the last two words of the second USB machine.
All three programs matched the external assembler at 29, 32 and 31
words. The direct RTL driver, using independent expected levels and
five clocks per host command, passed its first five addresses and
six lengths at 8,618 and 79,836 clocks. Plan a run across all token
addresses and all legal body lengths. Audit every shared SRAM address
in the model. Intentionally bypass the launch interlock and trigger
TX 24,000 clocks too late to check for real data loss.

### 4 results and 5 · remove the host from the opposite direction

The stricter handshake dispatch passed 57 malformed ACKs and one
correct ACK, a delayed J, one poll between every unpublished write,
and wrong-address controls. Four model and RTL tests, 50,453 clocks.
The first full shared-SRAM trial caught an error in the launch guard
at 60,969 clocks. WAIT itself times out under the RX watchdog. A
515-byte setup-only probe observed unexpected writes to 0 and 1 at
1,056 and 1,058, before the trigger. Use a different entry point at
29 for the timeout. A zero Y goes back to the wait. After arming,
the existing receive program sets Y to all ones and the same timeout
finishes the frame. With that change two 1,514-byte bodies passed.
The tightest of 500 observed reuses was 20,508 clocks at 261. Bypassing
the guard and delaying TX by 24,000 moved the tightest gap to −3,026
at 760 and the frame decoder rejected the send. The normal host SPI
model took 92,835 clocks for the short demonstration. Streaming writes
at one quarter clock, reads and CTRL at one eighth, passed in 51,003.

The next goal was to let a verified frame publish a previously loaded
USB report. Pushing actual incoming data through both FIFO links
turned out to fit. Keep two 32-bit words in SM0, swap pages after
checking length and FCS, reuse the hardware CRC unit with its USB
polynomial and send three raw words to SM1. Use control flow to
represent USB J and K, insert stuffed zeros and supply seven words
to the second queue link. SM2 uses an all-zero pair as the terminator.
SM3 listens for the addressed IN. No report bytes in setup.

The assembler rejected `next` as a reserved label. Renaming it
`ack_sample` fixed assembly. The first model smoke delivered
`000004007fffffc0` exactly. The first full capture passed 6,562 clocks
on the model and Verilog, including 5,900 without host access. NAK
[538,616) during Ethernet, NAK [3213,3291) during conversion,
publication at 3,730, DATA0 [4529,4940), ACK and NAK [5197,5275).
Wrong address and wrong CRC5 each got silence without consuming the
report. Turnarounds 4.5, 4.5, 5 and 4.5 bit times. The suite passed
34 tests, 37 chips, 242,773 clocks. It includes four different live
reports with the same setup hash, 24 receive phases and corruption
controls. A frame one bit short or long was rejected even before
testing byte-count variants.

### 6 · plan before the repeating test

Reuse the four machines and seven code pages. A hardware ACK check
can permit another frame and advance DATA0 to DATA1 or back. An
invalid Ethernet frame should skip without consuming a toggle.
A damaged or missing ACK must halt new reports, preserve the toggle
and still let empty polls return NAK. Admit raw and both fixed-size
UDP layouts. Keep a sticky error bit for each direction. There is
no queue of waiting Ethernet frames.

The new assembler checks passed at 29, 17 and 32 words for the three
additional programs. The first test collection failed because a
renamed Python module still had its old PIO source name. Matched
the filenames before the first simulated packet.

The compact overlap suite finished at 56 tests, 174 chips and
1,175,268 replay clocks. The overlap portion was 30 tests, 150 chips
and 886,696 clocks. The stricter 32-word monitor took 109,101 model
and Verilog clocks in the endpoint suite. Replacing it with the
original 30-word image reproducibly accepted the late J at 991 clocks.
The old Icarus package simulation was stopped during setup at
653,531.33 ns after 399 CPU seconds. No pin verdict from that run.
Use the faster SPI setup and the current image in further pin tests.

### 6 first result and 7 · preserve the report across retries

A first chain of three long UDP frames produced DATA0, DATA1 and
DATA0 and rearmed. It used seven pages, 15 swaps and 18,689 clocks.
The first nine suites passed, including 24 different reports at a
range of Ethernet phases and ACK delays. A damaged first ACK symbol
caused the next prompt poll to go unanswered. The model and Verilog
agreed on the failure at 386,825 clocks across the ten tests.

The retry plan was to keep the payload in OSR and Y through USB CRC
generation. Save the low word in ISR, restore it at SEND and unroll
the sixteen CRC bits across two pages. A third page dispatches on
the ACK verdict and last PID together. Success advances the PID.
Failure causes a new conversion of precisely those bytes with the
same PID. Conversion still accepts empty polls with NAK. No timeout
that drops data. Ignore incoming Ethernet frames while a report is
outstanding.

The first retry demonstration passed at 33,517 clocks. The first
three test groups passed. The fourth again missed the first poll
after damage to the first ACK symbol. Total 106,897 clocks.
The address matcher had mistaken part of the damaged handshake for
a new request.

### 7 revised ACK handling and 8 · verify the complete flow

Hold the token matcher during the ACK. SM2 uses the nine remaining
words to look for a first K and wait through the handshake, or
release the matcher after 18 empty probes. SM1 still verifies every
ACK symbol and the exact J independently. With this guard the three
formats and all 57 single-symbol substitutions passed, both stopping
and retrying variants. The directed first-symbol rerun plus the two
suites passed 33 tests, 73 chips and 1,034,585 replay clocks. In
one chain 57 damaged ACKs were followed by the 58th, correct ACK
and a fresh report with the opposite PID. This took 138,344 clocks.
The long UDP retry demonstration took 33,544, of which 32,400 passed
without a single host access. It included a rejected Ethernet FCS,
two other incoming frames during retries, four different ACK faults,
seven DATA offers and three accepted reports. It made 45 page swaps.

The UDP layouts above accept data by position, length and FCS. Next
use SM1 to validate the fixed header while SM0 receives. Generate
one expected 32-bit value per page, linked data as it arrives, and
compare both words with their complements. Require an explicit
all-arrived flag before converting. Hand malformed packets back
to the first header page without changing the DATA PID. Budget
25 pages for the short layout or 27 for the longer one.

The assembler rejected the label `clear`. Renaming it `dropped`
let all six new programs assemble and compare with the external tool.
The first model run returned two reports at 24 page swaps each on
the longer layout, with the expected DATA0 and DATA1. Share the
two-edge Ethernet input, publication and host silence checks across
the reverse-path suites for the longer test.


The external assembler and assembler-disassembler round trip checked
the original six source files and every distinct deployed USB matcher,
compact Ethernet suffix and reverse image. The first filter took the
count to 22 programs and 55 distinct runtime images. The nonstandard
PULL PEEK is spelled `.word 0x80a1` in both passes.

The two layouts passed checksummed foreign flows and recovery.
The long layout took 58,318 clocks, the short one 58,186. In each
56,000 live clocks covered a missed and a damaged ACK, another
validly framed packet during retries of each report, five rejected
packets and three delivered reports. The rejected packets included
an unrelated MAC, an IPv4 ID, another source address, a destination
port and a swap of the mirror's halfwords. All five passed independent
IP and UDP checksum checks and carried correct Ethernet FCS.

### 8a · reduce pages before the full repeat

Share one receiver and verdict page for both PIDs. Read IRQ1 after
a successful verdict to select DATA0 or DATA1. Fold the confirmation
into the second mirror page, using X to distinguish the initial
entry from a verdict wait interrupted by the existing watchdog.
The comparison machine snapshots IRQ4 immediately after accepting
IRQ5. The receiver waits to observe the acknowledgement before
clearing either result. Target 24 pages in the long form, 22 in
the short form, with one fewer swap. Keep all previous interfaces.


The 27-page variant also passed the length and rearm tests in
143,918 and 143,786 clocks for long and short formats. Stop that
superseded run after four completed groups to prioritize the smaller
one. The replacement matched the external assembler across 21 programs
and 52 distinct runtime images. Both CLI model traces passed. The first
filtered trace used 69 swaps and 19,900 clocks and delivered after a
missed ACK, rejecting another UDP port before a new DATA1. The first
overlap trace used the same stuffed report and drove USB for 488
clocks. Align its CLI default with the 476-clock package case, and
make the second filtered report distinct from both the original and
its complement. Both waveform files showed the expected enable
boundaries, 4,344 or 19,900 rising edges and asynchronous RX edges.

Add tests of an IN ending at the exact publication clock, and of a
valid frame 96 nominal bit times after the preceding rejected one.
Repeat the live path with 24 Ethernet phases, USB jitter and ±500 ppm.

### 9 · ranked before building a real UDP checksum

1. Verify a normal unmirrored UDP reply from a live host, including
   a changing IPv4 ID and both checksums, entirely on the receiving
   chip. A judge could send any eight-byte result in the fixed reply
   format and see it accepted without encoding complements. A valid
   Ethernet FCS around a damaged datagram must still fail. Budget
   all 32 pages, at most four queued words, one packet in flight and
   up to 16,000 clocks before polling for DATA. Keep the other drivers.
2. Allowing more fixed templates costs little software, but adds no
   new integrity check. Defer this in favour of actual arithmetic.

A 16-bit one's-complement sum is arithmetic modulo 65,535. Multiplying
by 256 twice leaves it unchanged. Subtract each next incoming byte
with a decrement loop and rotate the 16-bit residual right by eight.
On borrow, decrement once more to account for end-around carry. The
network byte order gives the correct byte weight if the initial value
is swapped. During the IPv4 header use four-bit pieces instead. Four
bounded loops finish the changing identification early enough to
check its associated IP checksum. After the two UDP checksum bytes,
four more words fit in the FIFO while the long subtraction completes.
Check all fixed fields and the ten-byte application marker as well.


### 9 first arithmetic and the corrected rotation

The first instruction sequence shifted in Y once. That moved its
low half into the high half and lost the other byte on rotation.
The observed IP residual for ID 6ce7 was 2000 instead of d449 in
register order. The frame was rejected. Before retrying, insert
a second copy of the low half with a MOV ISR, ISR between the two
shifts. This clears the input count and prevents an accidental push.
Move one subtraction earlier so all 32 pages still fit.

The exact kernel reply in [the control](udp_trial.py) then passed,
including IP checksum 49d4 and UDP checksum cb6a. Model publication
at clock 7,593, 31 swaps, DATA0 f56434d729f1b7e4 acknowledged and
DATA1 armed. The four-entry queue filled while subtracting the
UDP checksum. No FIFO stall, overrun or underrun. Watchdogs still
finish reception and bound the ACK wait. The external tool agreed on
32 assembled programs or fragments and 75 distinct complete images.

The first direct test stopped before playback. Its bus helper had
no read response for the receiver clock setting. Add a checked
read of MRX_CLOCK = 2 rather than assuming it succeeded. On one
reset A RTL then passed 272,704 independently predicted clocks,
eight DATA and thirteen NAK. This includes IP checksum zero, the two
representations of a UDP zero and a fresh FCS surrounding a wrong
IP field or wrong payload. Plan all 480 one-bit body corruptions
with correct FCS and 328 valid cases. Add a standalone waveform
for this format and a pin test with a missed ACK.


The two-state chip package passed the six simultaneous modes on
one reset and one SPI load. The one-shot transfer and 32,400-clock
retry chain also passed. The fifth package script covers unmirrored
UDP separately. A pure arithmetic check of the rotation identity
passed all 65,536 IPv4 IDs and 65,536 checksum inputs. Unlike the
direct frame test it does not execute instructions.

### 10 · rank return-bus cadence before longer sweeps

Prioritize a naturally paced endpoint over additional isolated field
variants. The rapid polls above exercise the boundaries. A separate
run should put full-speed SOF and exactly one interrupt IN on the
wire every 48,000 clocks through the eleven-bit frame number wrap.
Require NAK during reception, a lost ACK, retransmission of precisely
the same DATA0, a new reply with DATA1 and a final NAK. Cost is the
same 32-page configuration, with more than 200,000 clocks per trace.
Check the entire host-silent interval including SOF and ACK levels.


### 10 initial C2 timing

Use the same SOF token and host-level functions as the forwarding
bench. On C2 the first trial passed exactly 247,000 independent RTL
clocks, 240,726 without a host command. The chip saw SOF 2046, 2047,
0, 1 and 2. First K at 47,662, each IN first K 323 clocks later,
both spaced by 48,000. Digital turnaround from the request EOP's
first J to a reply's first K measured 17 clocks for NAK, 19 for DATA.
A second valid Ethernet input occupied the receiver pad during DATA0.
With no returning ACK the next DATA0 was identical, including the
CRC and all output clocks. A fresh report got DATA1, followed by NAK
on the last frame. The two ACKs started 17 clocks after DATA EOP J.
The file is [paced.py](paced.py).

The C2 direct checks also passed 8,618 clocks on five token fields,
79,836 on six Ethernet lengths and 272,704 on the 21 UDP trials.
The latter matched the starting-chip record hash. The next timing
check shifts only the host ACK to 18 clocks for the forwarding bench.


### 10a · ACK timing and reproducible short runs

The 18- and 19-clock ACK variants each passed the same 247,000-clock
C2 RTL check. Only the ACK edges moved. These are the replay records
including expectations, enable, pins, host reads and setup.

| Run | SHA-256 |
|---|---|
| SOF wrap, ACK at 17 | `799e8610144698ba3cb1b09da3c06f3bef2544be8660b7971e675593ed8eae85` |
| SOF wrap, ACK at 18 | `b17026243444b47f70351ff8167632d913605de430fadfe75efe3aed26c6bc5f` |
| SOF wrap, ACK at 19 | `ebe254210061f40cfac3bce7576e057a4cb79d1a7c8f54872b59fa906743687f` |
| Five IN fields | `6028b941e33828be3a334712b80936ff1d9b428575e33f288729595c76f347df` |
| Six Ethernet lengths | `a80a034b8ebb21e4a4532eb06c5a89a023ed9f58f614aa1fa268efac84e6b03f` |
| 8 DATA and 13 NAK | `dd0d5db1e7dba7209842a32579c222a48cfc582fde24f286a83a2fb8c0f261fb` |

From the experiment checkout, after [staging](../README.md) and
building the chip's replay binary, use the matching host library.

```sh
chip="$PWD/../design3-trial"
lab="$PWD/experiments/design3/overlap"
export PYTHONPATH="$lab:$PWD:$chip/sw:$chip/sw/tests:$chip/verif/replay"
export REPLAY_SIM="$chip/verif/replay/obj_dir/Vreplay_top"
python3 -B "$lab/paced.py"
python3 -B "$lab/paced.py" --ack-gap 18
python3 -B "$lab/paced.py" --ack-gap 19
python3 -B "$lab/sweep.py" --quick
python3 -B "$lab/udp_sweep.py" --quick
```

The stopped 27-page run recorded 405,657 clocks including the first
1,449 of a fifth test, `test_every_byte[udp_repeat]`. Only the four
completed groups above counted as passes.

### 10b · chip package through SPI

Run these from the repository root with the simulator's own cocotb
environment. Set `chip` separately for each checkout and keep the
two XML names distinct to reuse a package build.

```sh
OVERLAP_FAST=1 COCOTB_RESULTS_FILE="$PWD/overlap-package.xml" \
  experiments/design3/report/package.sh "$chip" \
  overlap_pins,reverse_pins,retry_pins,filtered_pins
OVERLAP_FAST=1 COCOTB_RESULTS_FILE="$PWD/udp-package.xml" \
  experiments/design3/report/package.sh "$chip" udp_pins,overlap_pins
```

The first command passed all four tests with the starting chip's
two-state Verilator package. The simulated total of 10,153,929.92 ns
includes programming, cold SRAM clear after each reset and inspection.
The six modes used one load and 26,064 silent clocks in total. Their
Ethernet drive was [23, 4271) instead of the direct model's [24, 4272).
Each USB window was identical, and every Ethernet half-bit and all
decoded bytes passed. Verify the starting divider phase separately
in [check_phase.py](check_phase.py). One-shot, retry and filtered
transfers ran 5,900, 32,400 and 56,000 silent clocks respectively.
The filtered group included all five valid-FCS foreign frames.
The second command is the C2 package trial.

### 10c · remove a test-runner dependency from the demo

The host-side ping helpers imported pytest, even for the stand-alone
command. Build the same two frames with [a plain Python peer](wire_ipv4.py)
and keep the original helpers as an independent reference in a new
test. The first command with site packages disabled reached the model,
then failed in setup. The experiment checkout's own library has no
`manchester_rx_clock`. Require the staged chip's library, derive the
example and peer paths from it and diagnose an unstaged run directly.
The checkout and its existing tests stay unchanged.

With `chip` set to the staged C2 root, the following passed.

```sh
lab="$PWD/experiments/design3/overlap"
PYTHONPATH="$chip/sw" python3 -B -S "$lab/demo.py" overlap --vcd /tmp/overlap.vcd
PYTHONPATH="$lab:$PWD:$chip/sw:$chip/sw/tests" python3 -B -m pytest -q "$lab/check_ping.py"
```

The first trace has 4,344 clocks, 476 with USB drive during both
Ethernet bodies. TX and RX digests matched the earlier direct model.
The default report is now the same as in the package test, so its
USB drive hash matches that test too. The second command compared
all 1,455 complete ping requests and all 1,455 replies to the earlier
byte generators, including even and odd lengths. All matched.

### 11 · preserve the actual simultaneous traces

Prioritize a compact machine-readable record over a hand-drawn
timing example. A reader should be able to inspect the host-silent
interval, decode each actual packet from its wire transitions, and
compare the simultaneous case with each quiet peer and each damaged
control. Record the chip drive and enable levels, sliced asynchronous
receive, the launch and the expected and observed packet bytes.
The record is derived from the checked run. It needs no chip resources
and costs one simulated window per case plus a few tens of kilobytes
of JSON. Keep the existing CLI and VCD output unchanged.

The first [export](evidence.py) used the C2 cycle model with no
third-party Python packages.

```sh
PYTHONPATH="$chip/sw" python3 -B -S "$lab/evidence.py" -o /tmp/overlap.json
```

The 35,683-byte UTF-8 file including the newline has SHA-256
`950ec3dca53b38efa99c804d0a1bb343c5cab7ee2340ab6bec1d5e15700e1176`.
There are seven packets, 160 USB, 1,316 TX, 875 RX and three GO
entries counting each initial value. [Reconstructing](check_evidence.py)
the chip samples from these entries reproduced both output digests and
the 476-clock overlap. All packets decoded and matched, including CRCs.
Separately, the checked host script saw a valid ACK, a 65-byte
received frame with good FCS and the transmitted 98-byte reply to
an earlier request. No host accesses in the 4,344-clock window.

One timing convention matters when connecting two chips. In the
direct [paced](paced.py) record each input is applied before the
rising edge, then the output is checked after it. The offsets of 17
and 19 to the first K are record counts. A second synchronous chip
sees that K on the following edge, at 18 and 20 respectively. With a
host ACK at 19 in the direct record, the returning signal would have
been produced by the other chip at 18. The evidence file uses the
separate falling-edge observation convention of the cycle-model VCD.

### 11a · C2 pin-level result

The second package command in 10b passed both tests, 7,799,635.42 ns
in total with host programming. On a fresh reset the unmirrored
datagrams took 4,634,591.22 ns. The 55,900-clock window contained
three consecutive phases with no SPI operation, lasting 20,100,
17,900 and 17,900 clocks. The first delivered DATA0
`f56434d729f1b7e4` twice, with no ACK after its first appearance.
The second rejected an altered UDP payload with correct Ethernet FCS.
The third delivered DATA1 `ffffffffffffffff`. Final status had the
bad-frame bit set, no packet pending and DATA0 armed.

After reset the six overlap controls took 3,165,044.20 ns including
programming. A byte comparison of their JSON records, in order and
including all three digests, matched the earlier starting-package run.
Together the six live windows lasted 26,064 clocks.

### 12 · rank the next checks before building one

1. Give the checked UDP return path a calculable readiness margin for
   every report and IP ID. A judge could tell when one complete report
   will be available without relying on the slowest payload observed.
   Use the assembled paths, FIFO depth, a lower bound on receive-word
   spacing and the cost of each page load. Include the slow carry and
   stuffing cases. Cost is a small host-side arithmetic test and no
   extra page. State any assumptions on the receive timing, host, USB
   and competing traffic explicitly.
2. Review the fixed-layout receive programs for a payload or verdict
   that might survive a bad packet. Prefer a concrete counterexample
   or invariant to additional random trials. Keep the existing checks.
3. The full independent RTL sweeps remain useful for timing coverage
   but take many millions of clocks. Leave those for a quiet machine.

### 12a · publication bound and replay

The [calculation](READINESS.md) gives a sufficient separation of
117 clocks per received word. At 116 the conservative queue budget
misses by ten clocks. That does not mean a transfer fails. At 153
the worst calculated spare time for the next TX FIFO slot is 254
clocks. Allow 7,439 clocks after the verdict request at the end of
the frame. If it occurs by 3,000 there are 1,561 spare before the
check at 12,000. See the calculation for the no-contention and
decoded-input assumptions. The programs occupying all 32 pages
have the same digest on the initial chip and the C2 and D2 models,
`12e8819204dad2670ba66a47c5a92287cc373a463b4ceeeebb447a4c4690e569`.

The first VCD parser run failed an edge assertion. One of 49,884
PC0 values was the initial declaration at time zero and the rest
were on rising edges. Require both conditions. Inspection of the
queue logic also corrected the first TX visibility from PUSH + 1
to PUSH + 2, including the intervening transfer from RX. The slot
condition, all intervals and resulting bound are unchanged.

With the replay simulator built and the earlier staged chip paths,
this short C2 set passed 14 tests, 23 chips and 549,103 clocks.

```sh
export PYTHONPATH="$lab:$PWD:$chip/sw:$chip/sw/tests:$chip/verif/replay"
export REPLAY_SIM="$chip/verif/replay/obj_dir/Vreplay_top"
python3 -B -m pytest -qsx -p no:cacheprovider -p recorder \
  "$lab/check_overlap.py::test_one_pair" \
  "$lab/check_reverse.py::test_demo" \
  "$lab/check_stream.py::test_three[udp_repeat]" \
  "$lab/check_retry.py::test_retries[udp_repeat]" \
  "$lab/check_filtered.py::test_other_flows[udp_repeat]" \
  "$lab/check_udp.py::test_kernel_reply" \
  "$lab/check_demo.py" \
  "$lab/check_publish.py" \
  "$lab/check_filtered.py::test_interpacket_gap[100-udp_repeat]" \
  "$lab/check_filtered.py::test_changed_reports[udp_repeat]" \
  "$lab/check_udp.py::test_rotations" \
  "$lab/check_udp.py::test_longest_loop"
```

The checked UDP VCD in that set has SHA-256
`a1b6f9913f146af6350be6d3fdd42339bde49a04bf33916e4bf3532dd4f062dc`.
Running [readiness.py](readiness.py) on it gave minimum spacing
153 in all three phases. The verdict requests were at 2,800, 2,800
and 2,801. Publications came at 6,651 and 18,059 after the first
start, none on the damaged UDP packet and 6,712 on the fresh DATA1.
The [arithmetic checks](check_readiness.py) passed all three tests.
They pin the assembled bytes, independently enumerate the relevant
poll phases, and cover every possible stuffing count in an 80-bit
suffix. There is no new heavy simulation in this calculation.

### 12b · review receive state before changing it

A complete 32-bit input word takes two clocks from PUSH to visibility
on the checking machine. On rejection the receive machine waits for
the page change before raising the abort flag. That leaves even the
last transferred word visible before the checking machine can see
the abort. The comparison loop drains a nonempty queue before testing
abort. For a complete packet the verifier checks both the final
checksum and the sticky mismatch flag. In the fixed mirror version
the status snapshot on the clock after the matching WAIT sees that
flag before the receiving machine can clear it. The raw versions
have no equal guarantee about address or packet contents.

A separate timing limit may occur when receiving consecutive USB
requests. After a NAK the transmitter clears IRQ0 six clocks after
its SE0-to-J transition. The matcher then fetches four instructions
before waiting on D−. A second transaction at the shortest bus gap
could lose its first symbol. For a data response the transmitter
holds the listener while the ACK is being sampled. It needs to
protect all of that handshake even if the NAK path is shortened.

### 13 · rank minimum-gap work

1. Measure consecutive IN tokens on the return endpoint. Include
   actual NRZI and EOP, a wrong address and silence. Account for the
   direct record convention, clock phase, host rate and clocking both
   lines. Reproduce any loss on the existing recipe before a repair.
2. If the shortest legal timing can miss, preload the match constants
   during the current transaction and leave one WAIT for release.
   Cost one of the unused slots on machine 3. Make it optional.
   Compare every response clock and test proximity to an ACK.
3. Calculate the sampling interval for every stuffed IN length and
   every ACK pair. Quantify what this timing can cover. Leave the
   larger independent sweeps queued for a quieter machine.

### 13a · a missed token on the default program

Direct C2 replay. After NAK, place a new addressed IN at the end
of the shortest bus gap. The gap starts as soon as
the transmitter changes from SE0 to J. The transmitter
drives J for four clocks. Only after it releases the pair does the
peer take over. This is an inter-packet timing test. The actual
interrupt schedule still uses one IN every millisecond.

The second K was launched 8.04 clocks after that J, with the new
source 500 ppm fast. Its first input sample was at 9. Requiring a
NAK failed at replay clock 6,644. The chip stayed quiet instead of
enabling its differential pair. The negative trace had 6,852 clocks
and SHA-256
`689c42de103a3c3f1ee555148a69e148401e4c0572f68aab3e1309941fdebeec`.
Predicting silence passed. With an exact four-clock source, K at
pre-edge 8 also got silence, 9 got a NAK one clock later than normal
and 10 got the usual NAK. A wrong address got silence. Those cases
together with the 500 ppm source launched at 8.04 and 9.04 matched
9,552 C2 clocks, SHA-256
`258fa22649d4a3e455d88739c451555a45a1757694517c0b7b6b6f82d41c3822`.

### 13b · prioritize the repair

1. Move the four constant-fetch instructions before the IRQ0 release
   check. Split IRQ WAIT into an assertion and a WAIT after the loads.
   Keep the previous image as the default. Require the original NAK
   response phase at the minimum legal gap and silence on wrong tokens.
2. Give the optional receiver the 16–18-bit response timeout of USB
   2.0 §7.1.19.1. The current short-path 36-clock guard is too short.
   Change the watchdog to 67 and lengthen the two-clock ACK detector
   loop. No further program words. Test no ACK, a late ACK, a
   damaged ACK, minimum and maximum host-local timing, and a delayed
   arrival at the receiving end. Include rearming after a real ACK.
3. Reuse the existing legitimate SOF and IN schedule on C2 and D2.
   Compare a clean run and negative controls at each boundary. Keep
   the original images, tests and timing checks available.

### 13c · first guard result and a recovery failure

The original [paced](paced.py) five poll schedule at ACK offset 17
matched 247,000 direct clocks on C2 and 247,000 on D2. Both records
have SHA-256
`799e8610144698ba3cb1b09da3c06f3bef2544be8660b7971e675593ed8eae85`.
The default NAK cases in 13a and their deliberately wrong control
reproduced byte for byte on both simulators. The preloading matcher
and a guard with SET X,31 [1] passed 10,831 clocks on each. That
included immediate NAKs after a fast and a slow 8.04-clock launch
and silence on both wrong-address controls. Trace SHA-256
`d44a5f0c595c17c393123ab18a6a96b2bc9206a4484f82cab0216f3b2d1fd57f`.

The [ACK cases](turnaround_check.py) matched on the original program
for 97,417 C2 clocks. It accepted local gaps 8 and 30. A correct
handshake delayed to 64 caused retransmission as expected for this
short guard. The first new image accepted 64. At 69 it saved the
right bytes and PID for a retry but gave no reply to the following
IN. The read of IRQ at 64,912 returned 0x52 and FLEVEL at 64,917
returned 0x01070000, but drive was absent at 65,074. The attempted
96,980-clock trace had SHA-256
`1ad23d3024fc4243fe2f54eb1b735188aa5565364fa05259bc95e3d49f634e1d`.

The guard's last look at the input was 68. The matcher came back
at 73, the second symbol of that late ACK. Entering two symbols
late made it look for SE0 after the handshake had already ended.
It consumed the following token's SE0 instead.

Rank a new instruction layout. Move the release directly after the
last probe. Spend the saved clock on one later probe while keeping
the same first-listen time on silence. Require the same late ACK
to leave the very next retry intact and a near-minimum poll to work
after silence. No extra instruction slot or hardware.

### 13d · release after the last probe

Both direct RTLs passed the six ACK cases. The default used 97,417
clocks, SHA-256
`4cc98e88f00865736aa0db3f1afe8ee4deae276b1744198db092daff513ddbce`.
The new [gate](turnaround.pio) used 96,980 clocks, SHA-256
`cbad4fdc3c796fb35b461fb358fd17c76c848538ba37cb21297c402446d11e9c`.
It accepted incoming K at 8 clocks with a 500 ppm fast source, at
30 clocks and at 64. A handshake at 69, a NAK instead of ACK and
complete silence each caused the same DATA to be offered again.
An IN launched at 72.04 clocks after silence got a prompt NAK
during conversion. The successful ACKs permitted an immediate NAK
on another IN, followed by a fresh DATA packet with the next PID.

Rank two follow-ups before treating the window as characterized.

1. The last explicit probe samples at 69 and the idle matcher comes
   back at 73. Check the fastest narrow first K starting between
   them and a correct response ending just before the watchdog limit.
   Verify a real retry, with no host writes. If the earlier discard
   problem reappears, change when the header is sampled rather than
   delaying the probe again. Keep response phase and program size.
2. Bound every sample mathematically and compare tests spanning
   both extremes of the 160–175 ns source EOP range. Include all
   three token lengths. Require explicit scope for any jitter bound.

The default and the first fall-through guard also matched the
five legitimate SOFs on C2 and D2 with ACK offset 19. The 240,726
service clocks were identical. Trace SHA-256 including setup was
`ebe254210061f40cfac3bce7576e057a4cb79d1a7c8f54872b59fa906743687f`
for the 247,000 default clocks and
`aa9c3f6397d1b31a67e065f8a0b9c5505797405704018aae52ee6e27de1dfa13`
for the 247,005 timed clocks.

### 13e · a three-sample first K after timeout

C2 accepted a handshake at 65. An intentionally late K at 69.001
with a 500 ppm fast source occupied only samples 70, 71 and 72.
The retry status was intact, but the expected drive at 35,677 was
absent. The attempted 65,897-record SHA-256 was
`0684bc45abfd05d9047b3f22b1ce3e7d64f272a3ce6244907705bc0a529f5850`.
The probe samples 69 and the restarted matcher first sees 73.

Move SET X,14 ahead of both waits. Sample the first 16 pairs one
clock earlier and restore the original timing on the successful
branch only. This lets the mismatch path see the second SE0. No
further change to the guard or reply timing. Check the new sample
position and all three token lengths before relying on it.

### 13f · final timing profile and reproduction

[TimedUDP](turnaround.py) is an optional program. Both it and
[CheckedUDP](checked_udp.py) use every SRAM page. The final changes
are confined to one watchdog setting, 30 resident words on machine
3 instead of 29 and a different 32-word gate on machine 2. Hardware,
network checksums and the payload path are unchanged.

From the experiment checkout, set `c2` and `d2` to the two
[staged roots](../README.md) with their replay simulators already
built. The normal interface settings remain at reset values.
Run the two simulators in sequence.

```sh
lab="$PWD/experiments/design3/overlap"
for chip in "$c2" "$d2"
do
    export PYTHONPATH="$lab:$PWD:$chip/sw:$chip/sw/tests:$chip/verif/replay"
    export REPLAY_SIM="$chip/verif/replay/obj_dir/Vreplay_top"
    python3 -B "$lab/paced.py"
    python3 -B "$lab/turnaround_check.py"
done
```

The first command checks the existing schedule at direct ACK offset
17. The second includes that schedule with offset 19 for both
profiles and four groups of timing controls. Use `--only paced` on
the second command for just the two schedule runs. `--only nak`
reproduces the original missed-token control and checks the repair.
The control deliberately predicts a NAK during the known miss and
must report a discrepancy at clock 6,644. It does not count toward
successful replay clocks.

The final cut test passed on both C2 and D2 before the combined
run. Machine 1 accepted the delayed ACK at sample 65. It declined
the three-sample K at 69.001 and offered the correct retry on the
next poll. Both source EOP extremes also passed. The tested
durations are 160 and 175 ns, with the ACK launched at the source's
own 7.5 and two bit-time limits. Samples in the direct replay are
taken just before a clock edge. For a non-integral transition time
the next input sample sees that transition. The output is checked
just after the edge. Actual propagation is outside this model.

| Set | Image | Matched clocks | SHA-256 of the replay input |
| --- | --- | ---: | --- |
| Edge limits, no stuffing | Timed | 6,782 | `6cb114c9d934f21cfd1878d43d4478f712453901ec88c674babc30b84b7cacb9` |
| Edge limits, one inserted zero | Timed | 6,790 | `6c4a75c943734e39e8252ead114761a429f12a070f4f7d6a54d620ddd86b9ab7` |
| Edge limits, two inserted zeros | Timed | 6,798 | `2d5c2d7e036083169b133bec167a7c1a8059caa0e70194c5ce0d31c936ba5892` |
| NAK rearm | Default | 9,552 | `258fa22649d4a3e455d88739c451555a45a1757694517c0b7b6b6f82d41c3822` |
| NAK rearm | Timed | 10,831 | `eadd05d5bad6bc314870f8887a98dd52ebd36cc4f72eedc45f745342eec0eff7` |
| Six ACK cases | Default | 97,417 | `4cc98e88f00865736aa0db3f1afe8ee4deae276b1744198db092daff513ddbce` |
| Six ACK cases | Timed | 96,980 | `999afc9412be600d787f42f037ccd634a303ec14af93d5f75b2a4b4241aa4e7d` |
| Timeout and EOP limits | Default | 66,632 | `6d8276f44f38ed33a73ec60e526702670aea2a4f07e6546afdb6e5134b005ed9` |
| Timeout and EOP limits | Timed | 65,897 | `a997380353368c7c54957872b0a3ac390260751d1a3d3c00922166da534e3fa8` |
| SOF and IN | Default | 247,000 | `ebe254210061f40cfac3bce7576e057a4cb79d1a7c8f54872b59fa906743687f` |
| SOF and IN | Timed | 247,005 | `d2a23f280da2c056860bc77e7031bae7932ed5a68349f4860f5fce734c14186a` |

The C2 and D2 runs each matched all 861,684 positive clocks.
The complete result logs compared byte for byte, including the
predicted disagreement at clock 6,644. In each schedule
the SOF token numbers were 2,046, 2,047, 0, 1 and 2. First K on
SOF was at 47,662, then every 48,000 clocks. First K on IN was
always 323 clocks later. The same report came back on DATA0 twice
because the first attempt got no ACK. A fresh report used DATA1,
and the last poll got NAK. An extra five setup records account for
the additional resident instruction. Both schedules had 240,726
service clocks without host activity.

The arithmetic on the first fall-through image covered every token
field combination. Of 2,048 bit patterns, 1,858, 185 and five need
zero, one and two inserted zeros respectively. The smallest digital
sampling margin was 0.33196598 clock on the longest token's final J.
Moving the first 16 samples forward by one clock leaves their smallest
margin above 0.769 clock. The final J and both SE0 samples stay at
their previous positions. The independent edge cases tested one
address and endpoint in each class, using opposite source phase,
rate, jitter and EOP limits. [The timing notes](README.md#how-much-usb-timing-margin-is-there)
give the assumptions. Arrival at 66 through 68 depends on phase.
These tests make no promise about an arbitrarily late packet,
missing EOP, hub-induced dribble or analog signal integrity.

The arithmetic and separate assembler comparisons can be repeated
with the same paths and the SDK's pioasm on PATH.

```sh
python3 -B "$lab/usb_margins.py"
python3 -B "$lab/check_turnaround.py" pioasm
python3 -B -m pytest -q "$lab/check_turnaround.py" "$lab/check_readiness.py"
```

On D2 the five checks passed in 1.96 seconds. The external assembler
matched seven distinct token programs and one ACK gate. After the
final header change, the smallest digital sampling margins were
0.33196598299149577 clock for IN and 0.767983991995998 clock for ACK.
