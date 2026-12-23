# Frozen before decoding

Base d369219d12dfeaa5d33544c8aad8f9f680310ed1. Use the two revisions in
fetch.py. plan.tsv covers the entire upstream tree except NEWS and Makefile,
including support files so that unknown formats cannot disappear. Each
select row is one trial, even a snippet, duplicate export, empty capture,
deliberate error or synthetic test. A missing reader for a file format or
missing reference decoder stays in the denominator. Include target and
verification programs, even ones with restrictive profiles. A controller
that would have to generate its own clock or command to read a reply
isn't a receiver for a recording of that controller. Use the primary bus
or its underlying transport, once per file. No generic logic analyser.

Folder review used the root public domain default and local notes. The
CAN text describes the transmitted payload. The JTAG binary has its own
terms and is not a recording. No recording override found. The nearest
note and its hash are in the inventory. Hardware means evidence of physical
acquisition in that note, including bench patterns and extracts. Explicit
artificial traffic takes precedence. Without evidence use unclear. Keep
separate totals. Prior use includes the initialization transcript in the
reserve report as well as the two directly sampled sessions.

Use published pins, polarity, mode and rate, then labels, then edge timing
(short repeated widths rounded to standard rates) and idle levels. For
multiple equivalent input lines use the most active named data wire,
lowest index on ties. Record settings independently of reference output.
Never hunt for a passing setting. Sample held levels on a uniform chip
clock up to 40 MHz, preserving edges to clock resolution. Constant idle
in a settled wait may be skipped. No re-framing, filtering, picking a
clean window or replacing the received stream with decoded bytes.

Compare the entire incoming stream at the interface the program exposes.
For instance compare SPI MOSI bytes, I2C starts and nine-bit words including
ACK, UART accepted bytes and framing errors. No credit for matching
silence. Count complete units only. Keep ordered duplicates. Full means
nonempty exact data and applicable error agreement. Part means only a
proper ordered subset, wrong includes extra or substituted output and
wrong error verdicts. No usable output or no comparison means not read,
distinguishing untested from a silent receiver. Retain both streams'
counts and hashes. Investigate differences with original sample numbers,
wire levels and independent sampling. Only an unambiguous wire verdict
can override the reference. Damage at least one input per protocol with
a nonempty match and require loss of the original match. Do not expect
a checksum alarm on a bus without a checksum. Freeze the baseline before
any fixes. Test changes separately on the same inputs.
