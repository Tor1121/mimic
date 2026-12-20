# Seven-segment display · non-blind second attempt

**Speaks part of it** under the tutorial. All ten digits decode with a closed 9. The tutorial's open 9 still reads as q.

The host uses the round's three-instruction LOOK program on one
machine, changing only store entries 9 and 25. Lighting segment d
changes 0x67 to 0x6f before applying the point and polarity. The
[truth table](https://www.electronics-tutorials.ws/blog/7-segment-display-tutorial.html)
leaves d off. Nothing on the chip prevents either glyph.

Each of the three original sequences (seed 712) now ends in `9` and
`9.`. The judge reports both literally for both common anode and common
cathode. The SPI setup test also checks all 32 input codes. Output
still changes every six clocks, about 6.7 million changes per second at
40 MHz. As in the first test, driving only six bits turns 8 into 0.
