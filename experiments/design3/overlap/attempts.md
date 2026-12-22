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
