# AUD · non-blind second attempt

**Speaks part of it**. The decoder recovers the completed addresses even when a new branch interrupts a trace. RAM monitor mode still has no independent judge.

With the [first result](../../runs/aud/REPORT.md) known, this attempt
adds the case in the SH7058 F-ZTAT Hardware Manual, Rev. 3.00, section
20.3, figure 20.3 (p. 734). For example, after `12345678` the sender
starts a full address, sends only nibbles 1 and 2, then changes to
header A and sends D, C, B, A. The judge reports `0x12345678` and
`0x1234ABCD`. The partial address never becomes the comparison value.

The host schedules header cycles in advance, shortens each address
against the last complete one and packs two units per store word.
Queuing the count separately keeps the narrow stream below 1,024
words, where its start and end pointers would coincide. One
six-instruction machine outputs up to 2,046 units and then clocks
idle. This is a finite trace. The chip doesn't react
to live CPU branches or measure their delay to the header.

Round one's clock check expects changes on falling AUDCK. Figures
20.2–3 draw them at rising AUDCK. Both programs run the same three
seeds through the same pinned decoder. The falling variant retains the
original clock check. The rising variant checks the opposite edge
separately. At 20 MHz each recovered all 40 addresses per seed with
the prescribed widths. At 2.5 MHz the round's interrupted traces gave
65, 65 and 67 complete addresses from 80 branches each. Every sampled
unit matched the round's generator and the original receiver on a
second chip returned the same addresses. Restricting OUT to four
bits loses sync and fails the decoder comparison.

The unchanged round tests also exercise both RAM monitor roles against
each other. That does not independently verify section 20.4 or show
operation at 10 MHz. The blind verdict and totals are unchanged.
