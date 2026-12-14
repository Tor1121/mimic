# International Morse code

**Verdict claimed — Speaks it.** The unmodified `morse` decoder at
`71f451443029322d57376214c330b518efd84f88` read all three seeded messages
from output pad 12 of `mimic.sim.Sim`. Both deliberately faulty programs
failed the same word comparison. I used the decoder's CLI and annotations
without reading its source.

I used [ITU-R M.1677-1 (10/2009)](https://www.itu.int/dms_pubrec/itu-r/rec/m/R-REC-M.1677-1-200910-I!!PDF-E.pdf),
Annex 1, Part I §§1–2 for the alphabet and timing, and Part II for the
call, reply and closing signals. The output represents the key, high
during a mark and low at rest.

## Program and rate

| Program | Machine | Instructions | Job |
| --- | --- | ---: | --- |
| `morse_tx` | 0 | 15/32 | Key one pad from character codes |
| `morse_rx` | 1, optional | 18/32 | Measure marks and spaces on input 4 |

Both assemblers (`mimic.asm` and the SDK's `pioasm`) produced the same
33 words. Transmission alone takes one machine. The host prepends the
starting signal, packs each character into one 16-bit store word and
starts STREAM_TX. The low three bits hold the element count minus one.
Then come the elements in transmission order, a one for a dash, and a
bit for a word break. The PIO program generates every duration. The
stream allows up to 1,023 characters including the start signal, because
equal start and end addresses select an empty stream. There is no lookup,
machine-initiated addressed write, PIN_MATCH or four-line host transfer.

**Fastest shown at 40 MHz — 625,000 dot units/s**, divider 1. A dot is
64 clocks (1.6 µs) and a dash is 192 (4.8 µs). The two 32-tick instructions
at mark onset make the dot. A dash takes two more trips around a 64-tick
loop. The low interval within a character is 32 + 31 + 1 ticks. Between
characters the branch, delay loop and next fetch add 128. Between words a
further 32 + 8 × 28 ticks bring the total to 448. A final empty pull
leaves the key up. The test checks every mark and interior gap exactly
and requires at least seven dots of trailing silence.

## What sigrok printed

With seed 1677, `Sim(spi=True)` loaded each transmission over ordinary SPI
before the timed output. The host then stayed silent. The test passed
`sim.wave(12)` unchanged at 40 MS/s, with `timeunit=0.000001600000`. Each
line below lists all `morse=word` annotations of one capture in order.

```
['START', 'sioo', '=', '29208/9', '+', 'k', 'EOW']
['START', 'ltpccl', '=', '54873/1', '+', 'k', 'EOW']
['START', 'pflqpszj', '=', '31345/0', '+', 'k', 'EOW']
```

For the same first message, replacing `jmp !y space` with `jmp space`
turned all dashes into dots. Separately, replacing `jmp !y letter` with
`jmp letter` shortened every word gap to a letter gap. The decoder ran
successfully in each case and returned the following wrong contents.

```
['5', 'siss', '5', '5555555', '5', 's', '......']
['STARTsioo=29208/9+kEOW']
```

A further capture at divider 2 covered the Part I §1.1 signals, including
the eight-dot error. Multiplication shares X and invitation shares K.

```
['START', 'abcdefghijklmnopqrstuvwxyz', '1234567890', 'é', '.', ',', ':', '?', '’', '-', '/', '(', ')', '“ ”', '=', '+', '@', 'UNDERSTOOD', 'ERROR', 'WAIT', 'EOW']
```

## Answering and limits

A second Sim received that repertoire and also answered a call. Its PIO
program distinguishes dots from dashes at about two units and separates
characters and words at about two and five units of silence. A leading
one preserves initial dots in the received bits. A zero FIFO word means
a word break. The host read the call, checked the destination and sent
the reply using the received call signs in reverse order. Sigrok read
both pad recordings.

```
['START', 'ab1', 'de', 'cd2', 'k']
['START', 'cd2', 'de', 'ab1', 'k']
```

Part II §1.1 calls for hand speed. I chose 64 ms dots for that exchange,
modelling a 1 kHz chip clock at divider 1. At 40 MHz the corresponding
divider would be 40,000. I did not simulate the full 40 MHz clock count
for the slow call. The receiver tests use direct host register access,
an ideal input and a known speed. They do not establish tolerance to
hand-keying variation or sustained SPI readout at maximum speed.

This is a baseband keyer and reader. A radio would require an external
transmitter and demodulator. The host supplies on-air spelling (including
the special forms in Part I §§3–4) and decides when to call or answer.
There is no automatic telegram formatting, rate estimation or station
management. I found no missing chip feature for the demonstrated roles.

## Reproduction

From the repository root, with `sigrok-cli` on PATH and the pinned
libsigrokdecode checkout at `$JUDGE`, run the following. I used
sigrok-cli 0.7.2 with the libsigrokdecode 0.5.3 runtime and the pinned
decoder directory.

```sh
test "$(git -C "$JUDGE" rev-parse HEAD)" = 71f451443029322d57376214c330b518efd84f88 &&
export SIGROKDECODE_DIR="$JUDGE/decoders" &&
python3 verif/heldout/runs3/morse/test_morse.py
```

Elapsed time was about seven minutes from checkout through report and
verification, plus about two minutes for environment startup.
