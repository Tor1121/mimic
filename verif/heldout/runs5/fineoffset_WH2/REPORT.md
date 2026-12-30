# Fine Offset WH2

## Declared before simulation

Send one standard type-4 row per call. The fixed fields are sign 0, magnitude 234 tenths of a degree Celsius and humidity 56 percent. No repeats. In seed order the expected messages are

```json
[{"model":"Fineoffset-WH2","id":49,"temperature_C":23.4,"humidity":56,"mic":"CRC"}]
[{"model":"Fineoffset-WH2","id":14,"temperature_C":23.4,"humidity":56,"mic":"CRC"}]
[{"model":"Fineoffset-WH2","id":45,"temperature_C":23.4,"humidity":56,"mic":"CRC"}]
```

For RX, each report names the model and CRC integrity label in `model` and `mic`. The key `id` is the unsigned eight-bit identity. `temperature_C` is exact to the encoded tenth of a degree, without additional rounding. `humidity` is integer percent and is absent for FF. Only TFA-303225 has `battery_ok`, integer one for good and zero for low. Order and duplicates are significant. The type constant, preamble, raw sign and integrity bytes are framing or encoding details.

## Scope and reproducibility

**Send** — Full profile submitted for judging. All three local wire comparisons match and all three controls fail the same comparison.

**Receive** — Full receive implementation submitted for judging. Three local messages match, three local controls differ. The real recordings and external JSON decoder were unavailable by design. Both official verdicts are pending. No partial credit or hardware limit is claimed.

I used the supplied Mimic export identified by the brief as `2e17f740fb854a58653172cb1c84a499c2916902`. I verified the 5,560,517-byte input's SHA-256 and both reference sections against the supplied hashes. Work after input transfer used only that export and local Python. I worked alone. No project code changed. The four required manuals and the supplied device description were the references. The profile completely specifies one row, including the CRC calculation. No repeats, second checksum or parity are specified for the eight-one form. I used the JSON key names above for the logical fields.

Commands from the Mimic root, with CPython 3.12.14 and the assembler and Sim from that export

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/sw"
cd verif/heldout/runs5/fineoffset_WH2
python3 -m mimic.asm fineoffset_WH2.pio
time python3 -u test_fineoffset_WH2.py
```

The unittest cases are also pytest tests. The equivalent invocation with pytest available is `python3 -m pytest -q -s -p no:cacheprovider test_fineoffset_WH2.py`. Neither the default nor system Python had pytest, and there was no pytest executable. I used the direct invocation above, with no installations.

Both directions use a new, unmodified store-enabled Sim for each case, standard direct StoreBus accesses, four 32-word instruction memories and 2,048 words of 16-bit store. Each active divider has INT 1 and FRAC 0. PIO_COMPAT is zero, including INPUT_STAGE and MEASURED. INPUT_SYNC_BYPASS is zero, so the pad passes through two synchroniser clocks. No inversion, loopback, line coder, PIN_MATCH, second comparator, four-line FIFO traffic, FIFO joins, look-up, addressed stream writes, wide transfers or TX stream. The physical pin is number 0 with a low pull when released. Normal 32-bit FIFO width. Every store bank selection is read back and enforced.

## Send evidence

`TX_HZ = 8000`. SM0 alone uses 32 instructions, with no pages or store data. Accepted STORE_BANK is 0x8, selecting the upper half for unused page fetches. Three FIFO writes carry only the identity, magnitude and humidity. PIO inserts the type, positive sign and eight leading ones. The payload shifts left, most significant bit first. CRC unit 0, set A, has polynomial 0x31000000 left-aligned, initial zero, no inversion or reflection. It sees 32 single-bit OUTs from the type through humidity. The preamble is side-set only. When the OSR is exhausted, CRC_SEND supplies eight more OUTs, top bit first. The owner clears CRC_EN and parks. There is no handover.

One tick is 125 µs. A one drives high for four ticks and a zero for twelve. The eight low ticks between marks include the next OUT where applicable. Starting at the last falling edge, the tail reaches IRQ 0 after 7 + 8 + 8 + 25 × 15 = 398 ticks. The direct bus sees the flag on the next clock, completing exactly 400 ticks of low. Pad 0 is actively driven throughout the final space. All external inputs stay zero. For every tested image the output is low during setup, OE is zero for clocks 0–143, then exactly 1 until the end. The first rising edge is at zero-based clock 162. The test checks the complete retained trace including OE, every mark and low, absolute edge rounding, payload fields and an independent byte-wise CRC.

The seed digest is SHA-256 of UTF-8 `5:fineoffset_WH2:i`, interpreting the bytes big-endian modulo 63 and adding one. Indices 0, 1, 2 gave 49, 14, 45 with no duplicates. Hex below includes the preamble. All rows have 48 mark/space pairs. Each final low is 50,000 µs.

| ID | Wire | Total clocks | IRQ reads | Faulty wire | Faulty clocks | Faulty reads |
|---|---|---:|---:|---|---:|---:|
| 49 | FF4310EA383C | 1322 | 201 | FF4310EA3800 | 1354 | 233 |
| 14 | FF40E0EA385A | 1322 | 201 | FF40E0EA3800 | 1354 | 233 |
| 45 | FF42D0EA3880 | 1338 | 217 | FF42D0EA3800 | 1346 | 225 |

Setup through enable is 151 clocks, 58 writes and two reads, including the bank check, pin configuration and three data words. After 970 silent clocks, the host polls IRQ 0 only during the final low. Even 48 long marks and 47 ordinary gaps require just 952 clocks after the first rise. No bus operation changes the generated waveform. The fastest full nominal rows, IDs 49 and 14, take 95 ms through the last fall (505.26 bits/s) and 145 ms including the final low (331.03 bits/s). The shortest ordinary symbol lasts 1.5 ms.

**TX fault** — SM0 instruction 14 changes from `set pins, 1 side 0 [5]` (F501) to `set pins, 0 side 0 [5]` (F500). The CRC never sees the data, so the eight CRC bits are zero. All three have correct timing and disagree with the nonzero expected CRC. No local exception or assertion is used as the fault signal.

## Receive evidence

`RX_HZ = 200000`, or 5 µs per clock. The driver never sees the callback or pad samples. No output or direction bits are written on physical pads. The tests check zero OE and output for every clock from setup to readout.

| SM | Resident image | Additional page images | Task |
|---|---|---|---|
| 0 | widths 30 | none | Discriminate marks and delimit rows |
| 1 | prefix 26 (page 0) | body 20 (1), check_crc 21 (2), trailer 32 (3) | Count leading ones, clock CRC, check row length |
| 2 | classify 23 (page 4) | wh_five 19 (5), extra_byte 25 (6) | Check type, model, range and optional sum |
| 3 | fields 19 | none | Extract one FIFO word per field |

There are 98 initially resident instructions and 215 receiver instructions across all images. The seven pages occupy 224 words including padding in the upper bank at offsets 0–223. The accepted mask is 0x9 during page installation, then 0x8. SET at base 27 supplies all five page bits. SM1 and SM2 wrap at 31 across page changes. TXLINK carries each preceding RX FIFO to the next TX FIFO. No host reads compete for those words.

SM0 detects rising edges with WAIT GPIO. For a synchronised rise at tick 0, a normal short mark is still high at 67 and low by 132, or 340–660 µs inclusive. A long mark remains high through 267 and is low by 332, or 1340–1660 µs. The loops check for early falls too. A malformed mark invalidates that row. Low timing uses the exact watchdog on WAIT, reached six clocks after the detected falling sample. Its 235th stalled tick is at offset 240. A rise then can still succeed. Continued low emits a separator. Long idle can emit redundant separators, which the prefix state ignores. This is sampled timing. Fall detection in each window can lag by up to two ticks at its start, otherwise by at most one. An edge during separator handling can be recognised a few clocks late. Extremely close threshold cases, glitches between samples and unusually short gaps are not certified.

SM1 accepts exactly 7, 8 or 9 leading ones and uses the next zero as the first bit of type. Its single-bit INs step CRC unit 0 with the same settings as TX over 32 data bits and eight received CRC bits. Dispatch uses five-bit OUTs, which leave CRC untouched. Input 24 must indicate zero residue. Side-set clears CRC_EN before another row. SM2 holds the tentative data word until the matching verdict arrives, including a cancellation on any failed trailer or CRC. The four-bit type must be 4. Nine and eight leading ones select TelldusProove and WH2 respectively. Seven without the extra byte select WH5, with unsigned values 0–1000 accepted. With the extra byte, ordinary humidity selects WH2A. Humidity FF selects TFA and requires the extra byte minus the CRC and all four body bytes to be zero modulo 256. PIO performs that subtraction by decrementing. The WH5 and TFA temperatures use a 400-tenth offset. Other temperatures use the sign flag and 11-bit magnitude.

SM3 emits model code, humidity, temperature number, flag and identity as separate words. The host names the model, converts units and flags, and omits unavailable humidity. STREAM_RX stores the low 16 bits of each word at lower-bank offsets 0–1019, for up to 204 complete reports in one recording. Longer bursts exceeding this buffer are outside the demonstrated capacity. No FIFO get, empty read, or host reservation is involved. No host service occurs while the recording runs.

Setup uses 896 clocks including eight final idle clocks, 391 writes and two reads. After all requested cycles the driver spends a fixed 9,044 clocks (45.22 ms) draining. First it allows 7,000 clocks for the last delimiter, page swaps, checks and FIFO transfers. The longest range check uses at most 1,001 iterations of four instructions, and the separate sum path takes at most 1,275 byte decrements plus loop overhead. Then one read measures stream progress and one write stops the quiescent stream. STORE_PTR is written before reading only the N transferred words. This takes 2 + 2N clocks. Padding adds 2 × (1020 − N) clocks. No length-based decoding or selection occurs.

**RX fault** — Page 4 and its initial SM2 image change instruction 4 from `set y, 4` (E044) to `set y, 5` (E045). The same comparator now rejects type 4. The normal and faulty drivers use identical inputs, readout and comparison. A fabricated type-5 message exercises the faulty comparator in the opposite direction.

Each of the three independently constructed nominal rows produced the exact ordered list declared above. Input lengths were 29,000, 29,000 and 29,400 clocks including 50 ms low. Each faulty result was `[]`. The other local cases include length errors, malformed preambles, invalid type, CRC corruption, out-of-range WH5, bad TFA sum, invalid widths, a reset between bits, valid timing endpoints, immediate end after a mark, duplicates and recovery. The fastest tested RX row through its last fall takes 15,654 clocks (78.27 ms, 613.26 bits/s) with marks of 340/1340 µs and spaces of 850 µs. These rates describe actual examples, not hardware bounds.

## Additional local results and development record

The final six tests passed in 57.242 seconds (57.491 s wall time). The following are the other complete RX outputs. The ordered eight-row input used 157,800 clocks. Its last row ended at the falling edge.

```json
[{"model":"Fineoffset-WH2","id":255,"temperature_C":-19.7,"mic":"CRC"},{"model":"Fineoffset-WH2","id":255,"temperature_C":-19.7,"mic":"CRC"},{"model":"Fineoffset-TelldusProove","id":3,"temperature_C":1.1,"mic":"CRC","humidity":100},{"model":"Fineoffset-WH5","id":61,"temperature_C":-40.0,"mic":"CRC","humidity":0},{"model":"Fineoffset-WH5","id":1,"temperature_C":60.0,"mic":"CRC","humidity":52},{"model":"Fineoffset-WH2A","id":0,"temperature_C":-0.1,"mic":"CRC","humidity":10},{"model":"TFA-303225","id":2,"temperature_C":-9.9,"mic":"CRC","battery_ok":0},{"model":"TFA-303225","id":70,"temperature_C":10.7,"mic":"CRC","battery_ok":1}]
```

The 319,421-clock rejection and recovery sequence returned only its last two rows.

```json
[{"model":"Fineoffset-WH2","id":127,"temperature_C":0.1,"mic":"CRC","humidity":90},{"model":"Fineoffset-WH2","id":127,"temperature_C":0.1,"mic":"CRC","humidity":90}]
```

The 19,000-clock type-5 diagnostic FF57F0015AE1 yielded these normal and faulty lists respectively.

```json
[]
[{"model":"Fineoffset-WH2","id":127,"temperature_C":0.1,"mic":"CRC","humidity":90}]
```

Development failures retained below. None count as a control rejection.

* First assembly returned `fineoffset_WH2.pio: program 'trailer' has 33 instructions; the maximum is 32`. The final page uses a decrementing branch to turn 3 into 2 during the jump and fits 32.
* With the original 1,200-clock delay before IRQ polling, the initial send traces had the same wire words and internal spaces shown in the send table. The end observations were late in five cases. In seed order, normal (total clocks, low ticks) were (1352,430), (1352,430), (1352,414). Faulty observations were (1354,400), (1354,400), (1352,406). The revised 970-clock silent period lets the host see the IRQ on time.
* An earlier five-test run passed in 49.199 s with an RX mutation that unconditionally took the CRC failure path. I replaced it with the type comparator fault to demonstrate that the altered receiver still works for a different constant. An initial substitution for `set y, 4` matched two instructions. The setup guard reported `ValueError: ambiguous instruction change` in the mutation check, the live-mutant case and the three faulty RX cases. That run ended `FAILED (errors=5)` after 48.546 s. The final substitution identifies just the type comparator. Assembly comparison verifies that only the specified instruction changes in each direction.

Total elapsed work was about nine minutes from input verification to packaging, including local simulations. No 40 MHz run, SPI timing test, RTL test, physical test or external decoder run was performed. A physical build needs an accurate clock, a low pull and compatible logic levels, plus a suitable demodulated input or transmitter interface if used over radio. Host SPI configuration and readout need hardware-specific timing. In particular the direct-bus completion poll and fixed readout budget describe this simulation. The PIO holds TX idle low after completion. Real electrical noise, clock error and receiver threshold behaviour remain unmeasured.
