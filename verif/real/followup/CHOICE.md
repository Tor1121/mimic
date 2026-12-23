# Choices frozen before evaluation

Use all seven opt-in changes, ranked by newly full hardware files on
choose. UART gained 11, SPI 10, AM230x 9, I2C and DMX four each and
USB power delivery two. Caliper gained seven unclear files. All 14
caliper files are labelled unclear so it cannot earn a hardware gain.
The 40 hardware gains include finite-capture driver and host fixes.

Use the original replay clock and inputs. In SPI use the original profile
below five ticks per clock period, a five-instruction passive loop from
five ticks, and a guarded loop when select is seen high and the period
is at least twelve ticks. Estimate period as in the original resampler.
In I2C use the original profile unless the shortest observed setup and
hold on START each allow six ticks for the pair detector. Keep the
previous result for unchanged implementations. The adapter makes these
choices from levels and timing alone.

On choose, the first SPI watchdog experiment lost nine full and two
partial streams. Removing its timeout still carried clipped bits across
deselect on 799, 801 and 802. The guarded loop resumes the correct
edge and discards those fragments. Always using paired I2C samples lost
284 and 375. The timing bounds above protect short STARTs. No full or
partial loss remains on choose, including the earlier SPI experiment's
successes. The table includes every development file.

Evaluate once without retuning. Apply the loss rule in PLAN.md per
protocol across both halves. A loss rejects the whole protocol change,
never just the failing recording. No special cases by ID or path.
