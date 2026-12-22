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
