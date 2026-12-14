# USB Power Delivery, round 3

**Verdict claimed — Speaks it** for the digital CC physical layer. At
40 MHz, the pinned USB PD decoder read all three seeded messages from
the model's pad, including all data objects and CRCs. A second port
received each message, returned GoodCRC in time and was heard by both
the decoder and the first port. A one-instruction fault left the data
intact and earned a bad CRC warning.

I used the supplied [USB PD revision 2.0, version 1.0 PDF](https://xdevs.com/doc/Standards/USB%203.1/usb_31_030215/USB%20Power%20Delivery/USB_PD_R2_0%20V1.0%20-%2020140807.pdf),
chapter 5, particularly table 5-1, figure 5-2, §§5.6–5.8.1 and §5.8.3.
Chapter 6 of the same file supplies the examples' headers, objects and
GoodCRC timing. BMC on CC is the baseband alternative in §5.2 and
the input to this judge. The claim is for sending and receiving packets
on that channel. There is no power supply or policy engine in the test.

## Program and host

Three machines per port, 94 instructions. The fourth machine is free.
The two assemblers, Mimic's and the SDK's pioasm, agreed word for word.

| Machine | Instructions | Work |
| --- | ---: | --- |
| SM0, pd_encode | 30 | Read raw bytes from the store, compute CRC-32, look up symbol pairs and write them back in place |
| SM1, pd_bmc_tx | 32 | Check for quiet, drive BMC on bidirectional pad 0, terminate and release it |
| SM2, pd_bmc_rx | 32 | Recover the bits at each boundary, collect them for the host and find the end by stall watchdog |

The host loads the programs, a 256-word table at 256–511 and EOP at
address 0. It supplies a count, 64 alternating preamble bits starting
with zero, the chosen four K-codes, the unencoded message bytes and
four tagged CRC slots. The last slot is at 1023. SM0 walks forward
using the complement of its down-counter. One-bit shifts feed Mimic's
CRC unit with polynomial 04C11DB7 and all-ones initial state. In send
mode SM0 reads each complemented CRC bit from virtual pin 25 before
advancing the unit. All bytes including the CRC use the same table,
low nibble first, bit 0 of each symbol first.

SM0 uses LOOK for both reads per byte and WRITES for addressed writes.
IRQ 0 tells the host to start STREAM_TX to SM1, wrapping to word 0 for
the five-bit EOP. Reset signaling uses just the preamble and ordered set
at 512–521. No page swaps, PIN_MATCH, four-line SPI, FIFO links or
hardware Manchester coder. The store lets a whole packet go out without
timed host writes.

SM1 toggles at each boundary and again eight of its sixteen ticks later
for a one. Its ISR holds the polarity. Direction side-set starts driving
low at the first boundary. A rising trailing edge adds one high UI
before going low. Both paths hold low for at least three UI and release
within 23 µs. The test checks every edge to within one chip clock,
output enable, both endings, the 32-bit sliding rate and the 0.25%
drift limit. In an earlier trial a one-UI low hold before release to
the high bias gave no decoder output. The longer hold separates release
from data edges and meets table 5-25.

IRQ 4 suppresses reception of the port's own transmission. SM2 runs at
24 ticks per nominal UI. It compares the initial and second-half levels,
then waits for the closing transition. Each RX FIFO word starts with a
one followed by up to 31 bits. A timeout pushes a short last word.
The host drains the FIFO during reception, validates the preamble and
ordered set, reverses 4b5b, checks length and EOP and verifies CRC with
zlib. A test hides the entire first low UI and checks reacquisition.
The host preloads the constant part of a GoodCRC before listening.
After validation it writes the header byte containing MessageID and
starts the same encoder.

## Measurements and judge

Independent Source Capabilities examples use seed 71, one to seven
fixed PDOs starting at 5 V, with randomized currents and MessageIDs.
Each source runs on Sim. Its recorded CC line feeds another Sim with
5 MHz SPI transaction costs. The sink uses the same programs, with a
nominal 300 kbit/s transmitter. Each returned waveform also goes back
through the source receiver. Both models see their own driven levels.

| Objects | TX divider | Bit/s at 40 MHz | EOP end to GoodCRC start |
| ---: | ---: | ---: | ---: |
| 1 | 9 + 65/256 | 270,156 | 5,536 clocks, 138.40 µs |
| 3 | 8 + 85/256 | 300,047 | 5,617 clocks, 140.425 µs |
| 7 | 7 + 148/256 | **329,897** | 5,740 clocks, 143.50 µs |

These exceed the 25 µs minimum gap and finish the first reply bit
within 195 µs (§§6.3.1 and 6.5.1). Sim charges SPI wire time but no
host CPU time. At the longest observed gap a host would have about
48 µs of additional budget through completion of that bit.

Selected annotations from the pinned decoder, grouped by packet.
The tests require exact header, type, object, checksum and ending
annotations, including the absence of warnings.

```
SOP | H:1b61 | (r2) SRC[5]: SOURCE CAP | [0]000190b4 | CRC:13428bb3 | EOP
SOP | H:0a41 | (r2) SNK[5]: GOOD CRC | CRC:486e85a5 | EOP
SOP | H:3161 | (r2) SRC[0]: SOURCE CAP | [0]00019075 | [1]0001e059 | [2]0002d104 | CRC:23307831 | EOP
SOP | H:0041 | (r2) SNK[0]: GOOD CRC | CRC:a8bb6cbb | EOP
SOP | H:7761 | (r2) SRC[3]: SOURCE CAP | [0]00019075 | [1]0001e048 | [2]0002d065 | [3]000320b5 | [4]0003c040 | [5]0004b0ca | [6]00064063 | CRC:5d573ff1 | EOP
SOP | H:0641 | (r2) SNK[3]: GOOD CRC | CRC:41d8c98e | EOP
SOP' | H:104f | (r2) SNK[0]: VDM | [0]ff008001 | CRC:5ba71df0 | EOP
SOP" | H:104f | (r2) SNK[0]: VDM | [0]ff008001 | CRC:5ba71df0 | EOP
#1    (0.055250ms): HRST
#1    (0.055225ms): CRST
SOP | H:0165 | (r2) SRC[0]: PING | CRC:2e54bd8b | EOP
```

For the two cable Discover Identity examples, the judge labels bit 8
as a power role. It means origin at a port (0) or cable plug (1) for
these ordered sets under §6.2.1.7.

The negative test reassembles SM0 with `out null, 2` at `feed` in
place of `out null, 1`. The byte was already saved, but the two-bit
shift never clocks the CRC. The receiver also rejects this packet.

```
SOP | H:1b61 | (r2) SRC[5]: SOURCE CAP | [0]000190b4 | Bad CRC 00000000 != 13428bb3 | CRC:00000000 | EOP
```

## Limits

- This is a digital model with a high idle bias. A board needs a CC
  front end with the specified swing, slew limiting, impedance and
  receiver filtering. The model cannot establish eye masks or BER.
  The alternative BFSK carrier on VBUS would need a different analog
  interface and was outside this baseband run.
- The transmit guard samples high every quarter UI for 16 UI before
  driving. A low sample discards the packet. A busy-line test verifies
  no drive and a successful subsequent Ping. This is conservative on
  quiet high links. It does not implement the exact sliding transition
  count for noisy or low-idle links or defer discard notification until
  idle. There is no simultaneous-start collision test.
- The receiver requires all four K-codes. There is no claim for all
  mask extremes or damaged ordered sets. Reset waveforms were sent and
  received from idle. Mid-packet reset preemption, BIST modes, debug
  sets, retries, contract negotiation and changes to VBUS were not
  implemented. GoodCRC here answers SOP messages under host control.
  No extra digital hardware was needed for the demonstrated cases.
  I have no proof that the unimplemented digital features require any.

## Reproduction

Use Python with pytest, sigrok-cli and libsigrokdecode. From the
repository root, point SIGROKDECODE_DIR at the decoders directory of
an unmodified libsigrokdecode checkout at
`71f451443029322d57376214c330b518efd84f88`. I verified the revision
and the path opened by sigrok-cli without reading the decoder source.

```sh
python3 -m pytest -q -s verif/heldout/runs3/usb_power_delivery/test_usb_power_delivery.py sw/tests/test_heldout_3.py
```

Five protocol tests and ten registration checks passed. Work began
with the checkout at 06:07:52 UTC on 14 December 2026 and took about
13 minutes through testing and reporting, excluding environment startup.
