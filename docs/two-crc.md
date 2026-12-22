# Two live checks at 48 MHz

## December 22, 2026 · UTC

16:05. Started from 08a804d on a separate branch. The fetch populated
FETCH_HEAD only. Recorded the fetched branch locally and verified
candidate-A peels to 773f7fb. Staging C2 reproduced tree 4554bf95 and
source 5aa1621c. The top-level RTL is the control. The earlier revised
CRC's +1.660450 ns setup and +0.173602 ns hold were for one different
layout before extra delay. No timing credit here.

16:06–16:08. The existing IN example compares a fixed token and sends a
precomputed packet. Instead receive a fresh full-speed OUT with 64 bytes
of DATA0 and decide whether to ACK within 8–30 clocks of the final J.
Capture the Ethernet bytes including FCS and save the verdict at frame
end. No host service during either packet. Use the original C2 and a
simulation overlay made from crc.patch and revision/crcseed.patch. Plain
application failed in five files. Merged around the second match, input
options and cleanup. Kept the direct host enable rule, with auxiliary
result readback zero when disabled. Built both replay simulators.

SM0 consumes Manchester bits and owns profile A (CRC32). With MANCH
set, SM0 alone has the recovered receive input. IRQ2 and IRQ3 are held
low under its IN_BASE to keep the common six-one stuffing rule from
discarding Ethernet data. SM1 matches both wires of a fixed OUT including
CRC5. SM2 can still use NRZI and destuffing on input with profile B
(CRC16). SM3 drives raw two-bit ACK symbols. MANCH forces coded output
to Manchester on every machine. A simultaneous coded NRZI transmitter
or a second independent Manchester receiver is unavailable. There is
only one pair selection and one stuffing policy.

16:08–16:10. The first attempt left the 16-bit header in the shift
count. The USB bytes shifted and the remainder was 0x0004. Cleared ISR
on the enable edge and allowed the forced FIFO reads to retire. Both
links then delivered the bytes. Replaced a potentially unbounded wait
for CRC_OK with a sampled bit. The first 64-byte Ethernet case left
only a few clocks spare. Chose 68 including FCS to sweep both owner
orders and the FCS itself. The first sweep accidentally drove data
during setup. Restored idle until the measurement starts. Endpoints
and five controls passed on both simulators before the full sweep.
No layout started.

16:11:53. Completed 482 consecutive start clocks on both models and both
compiled Verilog images. At 48 MHz the first full clock after Ethernet
starts is 25. The nominal end is 2942.24 clocks. The last ACK sample is
start + 2435. Requiring a whole clock before the end gives 506 as the
last start. Inputs have 100 ppm Ethernet offset and 5 ns edge jitter.
The endpoint and packet length are fixed. Payloads vary at constant
stuffed duration.

| USB start, inclusive | C2 | Two units |
| --- | --- | --- |
| 25–113 (89) | ACK, no good Ethernet verdict | Both |
| 114–506 (393) | Ethernet good, no ACK | Both |

Both saved the payloads. All 482 dual ACKs started 8 clocks from J,
with exact drive and release. The five controls cover each link alone,
bad USB CRC, wrong endpoint address and a damaged Ethernet payload.
The dual design withheld ACK on both USB faults and still answered
on Ethernet damage. With setup and readout this was 1,791,010 C2
and 1,791,984 trial clocks. Every output, enable and read matched RTL.

A different priority cannot restore the lost state. Disabling the
single unit restarts from its configured seed. PIO cannot load a saved
arbitrary remainder. At start 506 even an ideal one-bit-per-clock
replay of Ethernet after the USB check needs 544 clocks with fewer
than 100 left before frame end. Replaying USB after Ethernet misses
ACK. Fixed comparisons cannot handle arbitrary payloads. The earlier
software recurrence costs 32 clocks per bit against four available.
This rules out those workarounds, without claiming a lower bound for
all possible programs. The measured live requirement justifies routing.

16:12. Staged the combined circuit as variant two. Source eaa793b2,
tree c9343a0a. Also mask inactive auxiliary control readback after
switching back from a nonzero route. Repeating the sweep and checking
the inactive case separately. Requested 50%, 51%, 52% in parallel
with the same 20.833333 ns clock and a second pass using thresholds
0.330/0.400 ns. Count only distinct actual placements. Each must reach
+0.50 ns setup and +0.15 ns hold, with +0.30 ns hold preferred.
