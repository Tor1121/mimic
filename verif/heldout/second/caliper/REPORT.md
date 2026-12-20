# Caliper · non-blind second attempt

**Not done** for the registered format. The decoder reads the converted positions in mm and inches, but still misreads the original scale.

[Chinese Scales](https://shumatech.com/support/chinese_scales.htm) specifies
two signed 24-bit words at 20,480 counts per inch, sampled on falling
edges. The [round's test](../../runs3/caliper/test_caliper.py) still
finds three incorrect pairs. This is a format mismatch. The chip can
generate and receive those words.

The new test also feeds each of those pad captures to the round's
27-instruction receiver. The host reads both positions, rounds them to
hundredths of a millimetre and sends them through a second machine.
The four-instruction sender clocks one 16-bit magnitude and eight flag
bits per position, LSB first, at 90 kHz. The sign is bit 20 and inches
are bit 23. These assignments and the units come from probing the pinned
decoder after reading the first results. The registered document does
not describe this alternative.

Here are the two direct sender runs over the SPI model. Both use the
round's seed 0xCA11 and unchanged distance comparison (within 0.0005 inch).
The receiver-to-sender test repeats the metric column.

| Input counts | Metric annotations | Inch annotations |
| --- | --- | --- |
| −86354, −82426 | −107.1 mm, −102.23 mm | −4.2165 in, −4.0245 in |
| −44928, 77255 | −55.72 mm, 95.81 mm | −2.194 in, 3.772 in |
| 12226, 20883 | 15.16 mm, 25.9 mm | 0.597 in, 1.0195 in |

Changing OUT to consume two bits leaves 24 rising edges instead of 48
and fails the same comparison. There is no claim about continuous updates
or the electrical interface of another caliper.
