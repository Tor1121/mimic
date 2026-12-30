# WT0124-Pool · round 5

## Declaration before testing

I use one pool-temperature message per burst, with one leading short
pulse in its own row. No repeats. The send power-up code is 0xA7 and
the temperature is +23.5 °C, giving 235 + 0x990 = 0xA7B, hence ID
0xAA (170). The raw two-bit channel carries its logical number directly.
SHA-256 over the specified UTF-8 strings gives 3 3 3 3 2 3 2 2 2 2 1
after reduction, hence the following first occurrences and complete
expected JSON lists, excluding time and protocol.

* i = 0, channel 3, bytes 5A 7A 7B BF E4 F4, then one
  `[{"model":"WT0124-Pool","id":170,"channel":3,"temperature_C":23.5,"mic":"CHECKSUM"}]`
* i = 4, channel 2, bytes 5A 7A 7B AF F4 F3, then one
  `[{"model":"WT0124-Pool","id":170,"channel":2,"temperature_C":23.5,"mic":"CHECKSUM"}]`
* i = 10, channel 1, bytes 5A 7A 7B 9F C4 B3, then one
  `[{"model":"WT0124-Pool","id":170,"channel":1,"temperature_C":23.5,"mic":"CHECKSUM"}]`

Receive uses exactly these keys. model is the device label, id is the
unsigned concatenation of the power-up and encoded temperature high
nibbles, channel is the unsigned two-bit field, temperature_C is degrees
Celsius in tenths, and mic names the integrity check. No additional
rounding. Power-up bits below the high nibble contribute to the checks
but are not a separate reported field. Every complete valid burst yields
a separate dictionary in order, even for equal readings.

## Scope and verdicts

* **Send** — full profile submitted. Three local exact waveform and
  reading matches, three local comparison rejections. Independent decoder
  verdict pending.
* **Receive** — full profile submitted. Three independent local inputs
  matched and their three controls failed the same reading comparison.
  Hidden recordings and independent verdict pending.
* No partial subset or hardware-limit claim. The only device reference
  used was BRIEF5.md. The constants, two check bytes, bit order, prefix,
  separator and final pulse suffice to construct complete messages.
  No outside comparison was run. The determinations below are local only.

## Common bench and checks

Frozen Mimic export `2e17f740fb854a58653172cb1c84a499c2916902`.
Read docs/start-here.md, docs/tutorial.md, docs/isa.md and
docs/registers.md. Used the supplied mimic.asm.assemble and the ordinary
direct register bus on fresh store-equipped mimic.sim.Sim instances.
No change to project code. The driver only opens its PIO source.

Both clocks are 100,000 Hz, or 10 µs per clock. All active machines use
divider INT 1, FRAC 0. Reset PIO_COMPAT = 0 (INPUT_STAGE and MEASURED
clear), INPUT_SYNC_BYPASS = 0 (two input flops), no inversions, no
loopback. Pad 0 is active high with passive low when released. No coder,
PIN_MATCH, second comparator, watchdog, IRQ pad, four-line FIFO, FIFO
join or narrow host mode. Each FIFO is four 32-bit entries. TXLINK
moves whole words along adjacent machines. No host access to linked
queues during operation.

STORE_BANK written and read back as **0x0** in both directions. All
users select the lower half. Of 2,048 × 16 bits, 64 words are reserved,
addresses 0–31 and 32–63, including padding. Two store_page calls each
write STORE_PTR and 32 words. No host STORE_DATA reads, streams, lookup,
addressed writes or bank changes. SM2 initially has page 0 in IMEM.
SET on virtual outputs 27–31 requests page 1 then page 0, all five
bits each time. No other machine requests pages. The two swaps cost
about 100 clocks apiece without contention. Both preserve registers
and FIFOs. The next burst starts with a fresh CRC run.

| Direction | Machines | Resident instructions at start (SM0, SM1, SM2, SM3) | Alternate SM2 | Distinct total |
|---|---:|---|---|---:|
| Send | 3 | unused, pack_fields 14, checks 29, pulse_tx 28 | tx_finish 5 | 76 |
| Receive | 4 | pulse_rx 31, rows 32, checks 29, fields 32 | rx_finish 5 | 129 |

The initial 124 RX words fit in the four independent memories. The five
extra instructions replace SM2's page, so no machine exceeds 32 slots.
Each setup uses 70 common register writes (bank, CRC and two store
pages) and one bank read. Each active machine adds one IMEM pointer
write, one write per initial instruction and 12 sm_init writes.
These counts include the restarts and forced initial jumps.

### Integrity arithmetic and deliberate fault

SM2 forwards the first four bytes as one word. It also clocks their 32
bits out MSB first, one at a time, into primary CRC set A, width 8,
polynomial 0x01 (x⁸ + 1), zero start, no inversion. Each byte rotates
the register eight positions and XORs in that byte. Only SM2 owns it,
with optional side-set on CRC_EN at 24. CRC_SEND stays low. During
multi-bit OUTs the unit holds the XOR. Eight one-bit INs from CRC_BIT
at 25 feed its own top bit back, making feedback zero and copying
the XOR into ISR. CRC_EN then goes low until the next body, including
both page switches. No ownership transfer or second CRC.

The 32-bit counter X starts at −1 after the 32nd counting jump. For
each byte Y of the same word, decrement X once per nonzero Y and
decrement Y until done. Thus X holds the bitwise complement of the
integer sum S. Copy its inverse to OSR, take the top 24 bits (S >> 8)
and decrement X by that amount once. Finally decrement by the saved XOR
byte. Append the low eight bits of the inverted accumulator to the XOR
in ISR. This gives (S + (S >> 8) + XOR) mod 256 with no second fold.
S for the three send cases is 0x20E, 0x1FE and 0x1EE.

In both directions wrong=True changes only SM2 page 0 instruction 26,
`mov x, !x` (0xA029) to `mov x, x` (0xA021). The assembler comparison
checks the exact delta. This complements the last checksum byte for
every input. TX still produces a complete waveform. RX compares the
wrong prediction with an unchanged incoming check word. Test stimuli,
pad checks, timing checks and reading comparison are identical. Neither
a thrown exception nor a missing result from a judge counts as a rejection.

## Send evidence

SM1 takes three host FIFO words (167, 2683, channel), in that order.
The host converts tenths to offset units only. SM1 shifts in 5:4,
power:8, offset temperature:12, 10₂:2, channel:2, F:4, yielding the
first four bytes. SM2 supplies the two check bytes and appends the
final one, left-aligning this 17-bit word. SM3 sends the prefix itself
and uses MSB-first autopull at 32 for the 49 bits. The second word is
ready well before the first 32 marks finish.

Setup including the three inputs and enable is 184 writes and one
read, 442 clocks. After enable the host is silent for 13,000 clocks
and then only reads IRQ until SM3 signals completion. The poll does
not change any edge or pin direction. The bench includes every setup,
idle and read clock. Using zero-based indices, OE is zero through 460,
then exactly 1 from 461 through the end. Pad output is zero until
clock 466. External input is zero throughout. The test compares all
OE and output samples, every high and low length, the 49-bit row,
the six bytes, the last one and the interpreted fields.

* Prefix high is 4 + 32 + 32 = 68 clocks. Its low is 9 + 1 + 19×31
  + 1 = 600 including the first OUT.
* A short mark takes 32 + 32 + 4 = 68 clocks. Long takes 32 + 32 +
  1 + 4×30 = 185. Interior spaces take 3×32 + 3 + 1 = 100 clocks.
* Final low takes 99 + 4 + 5×(1 + 30×32 + 18) + 2 = 5,000 clocks,
  including IRQ issue and observation. The pad then stays driven low.
  All times are exact multiples of 10 µs, including the final 50,000 µs.
  There are 50 mark/space pairs, one reading and no repeated row.
  The shortest ordinary symbol is 1,680 µs (595.24 symbols/s).
  Fastest complete valid profile here is 156.72 ms from first rise to
  end of final space, about 6.38 such bursts/s excluding setup.

| Channel | Fault | All clocks | IRQ reads | Six bytes before final 1 | Local reading |
|---|---|---:|---:|---|---|
| 3 | off | 16255 | 2813 | 5a7a7bbfe4f4 | i = 0 as declared |
| 3 | on | 16489 | 3047 | 5a7a7bbfe40b | [] |
| 2 | off | 16138 | 2696 | 5a7a7baff4f3 | i = 4 as declared |
| 2 | on | 16606 | 3164 | 5a7a7baff40c | [] |
| 1 | off | 16489 | 3047 | 5a7a7b9fc4b3 | i = 10 as declared |
| 1 | on | 16723 | 3281 | 5a7a7b9fc44c | [] |

## Receive evidence

Arm during low idle takes 248 writes, one read, 626 clocks. The only
FIFO input is a static set of four timing counts for SM0's PULL PEEK,
not message data. No physical pin writes. All OE samples in all local
RX cases are zero. The callback begins supplying the recording on the
first clock after arm. Only Sim samples it.

SM0 polls the synchronised pad with WAIT GPIO and JMP PIN. It classifies
the mark near the 1,265 µs midpoint between 680 and 1,850 µs. The first
high poll is four ticks after WAIT, then every two ticks up through
tick 122. In-row WAIT normally follows detection of the rise by four
ticks. Still high after the early loop means zero. A further 76 polls
reject a mark still high at about 2.8 ms, including a 10 ms sync pulse,
as an invalid symbol. A 199-poll low loop and a further 1,298 polls
separate ordinary spaces, gaps and reset at about 4 ms and 30 ms.
Quantisation and branch overhead give a few clocks of uncertainty.
These are receiver implementation choices for the supplied widths.
No exact boundary or noise immunity claim.

The token for each mark includes its bit and trailing space class.
SM1 accepts a solitary short mark with gap, 32 ordinary symbols, 16
more ordinary symbols and a short mark with reset. A bad tail after
the body was pushed causes a sentinel outside the 16-bit range. SM2
sends the body, predicted pair and observed pair to SM3. SM3 first
compares the pair and checks 5, binary 10 and F. Only then does it
shift out the two ID nibbles, the 12-bit offset temperature and the
two-bit channel. These three separate words go to the host, which
groups them, converts units and supplies the fixed labels.

Service every complete 4,096 clocks uses the last eight clocks of
that block, then there is one final service at the end of a fixed
**4,096 extra clocks** after the input. Each service checks RXEMPTY
four times and spends one clock after each check on GET if available
or idle otherwise. Each valid reading takes three GETs. No polling
of input, timestamps, internal state or traces by the driver. With
the final low starting only in the drain, the reset decision takes
about 3,000 clocks. The checksum has been computing since symbol 32.
Even 16 short symbols allow 2,688 clocks, versus at most 2×(796 +
3 + 255) counting steps plus loop overhead and a page swap for a
valid body (0x5F + 0xFF + 0xFF + 0xBF at most). The
remaining drain allows the comparison, extraction and readout.

The following test-only inputs were built independently of send, with
deterministic high jitter up to 150 µs and low jitter up to 180 µs.
The shortest observed symbol in the valid jittered stimuli was 1,350 µs
(740.74 symbols/s instantaneous). Each run covered exactly 626 +
input + 4096 clocks. Each faulty run returned `[]`.

* 52895abf3e33 then 1, 16,337 input clocks, four services
  `[{"model":"WT0124-Pool","id":41,"channel":3,"temperature_C":-5.4,"mic":"CHECKSUM"}]`
* 5feb08af1316 then 1, 16,454 input clocks, five services
  `[{"model":"WT0124-Pool","id":251,"channel":2,"temperature_C":37.6,"mic":"CHECKSUM"}]`
* 5019909f46df then 1, 16,688 input clocks, five services
  `[{"model":"WT0124-Pool","id":9,"channel":1,"temperature_C":0.0,"mic":"CHECKSUM"}]`

Repeated 5a7a7caff3f3 twice (sum 0x1FF), then 52895abf3e33 with
the last low supplied entirely by the drain. Result in order

`[{"model":"WT0124-Pool","id":170,"channel":2,"temperature_C":23.6,"mic":"CHECKSUM"},{"model":"WT0124-Pool","id":170,"channel":2,"temperature_C":23.6,"mic":"CHECKSUM"},{"model":"WT0124-Pool","id":41,"channel":3,"temperature_C":-5.4,"mic":"CHECKSUM"}]`

A separate recovery sequence used missing, wrong and doubled prefix,
wrong stop bit, truncations at 27 and 43 bits, an extra bit, each bad
constant with recomputed checks, each independently damaged check,
then the valid i = 0 burst. Only the i = 0 reading was returned.

## Reproduction, elapsed time and retained failures

Ran offline on Python 3.12.14. The assembler and Sim are the Python
modules in the frozen export above. Equivalent shell commands from
mimic/ follow. The test file is a pytest-collectible unittest suite.

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/sw"
cd verif/heldout/runs5/wt1024
python3 -V
python3 -m pytest --version
/usr/bin/python3 -m pytest --version
time python3 test_wt1024.py
```

Both pytest version checks reported `No module named pytest`. No package
was fetched. The tests ran with unittest directly, without a pytest run.
The initial assembler/count check and local send-to-receive trials for
3, 2, 1 succeeded. I then tightened the prefix row check and rechecked
channel 3. The first complete suite run reported the following failures
in 29.069 s (29.306 s wall).

* test_receive stopped before stimulus on the first packet because
  the test-side interpretation gave ID 40 instead of 41.
* test_send for each good channel 3, 2, 1 gave test-side ID 167 instead
  of 170. The bytes and times were those in the send table. The other
  fields matched the declaration. The three bad sends returned [].
* The repeat, error recovery and instruction/seed tests passed.
  The cause was using byte 1's high nibble (lower power-up bits) in
  the local comparison. I changed that expression from `b >> 4` to
  `b & 15` to use the upper temperature nibble specified in the brief.
  No change to the declaration, stimulus, driver, PIO or fault.

Final run of the same command gave `Ran 5 tests in 42.856s` and `OK`
(43.217 s wall). About 14 minutes of workspace time from the manual
and tool checks through reporting. No 40 MHz run. These are fixed
100 kHz simulations, with no claim of maximum hardware speed. No
RTL, SPI timing, analog front end, RF or physical measurements. Hardware
would need a suitable clock, pad-0 pull-down, compatible logic levels,
a demodulated OOK input or keyed transmitter and provision for host
setup and FIFO service at real bus speeds. Direct-bus register reads
here cost one clock. SPI polling would observe completion later and
need its own service budget.
