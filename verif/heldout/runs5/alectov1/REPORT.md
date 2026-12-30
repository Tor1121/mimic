# Alecto V1 on frozen Mimic

## Declaration before tests

Send temperature type 0, battery low 0, button 0, +213 tenths of a degree Celsius, humidity 47 percent. Eight copies yield one reading per burst. The logical ID alone varies. For i = 0,1,2,3 the SHA-256 rule in BRIEF5.md gives 16,39,16,63. Skip i = 2. Expected messages, in order, with time and protocol omitted:

```json
[
  {"model":"AlectoV1-Temperature","id":16,"channel":2,"battery_ok":1,"button":0,"temperature_C":21.3,"humidity":47,"mic":"CHECKSUM"},
  {"model":"AlectoV1-Temperature","id":39,"channel":1,"battery_ok":1,"button":0,"temperature_C":21.3,"humidity":47,"mic":"CHECKSUM"},
  {"model":"AlectoV1-Temperature","id":63,"channel":3,"battery_ok":1,"button":0,"temperature_C":21.3,"humidity":47,"mic":"CHECKSUM"}
]
```

Receive uses the same common keys. Model identifies the sensor format, id is the logical unsigned byte, channel is the two-bit wire channel, battery_ok is 1 for good, button is the transmitted button bit and mic names the integrity method. Temperature uses signed temperature_C in degrees Celsius and humidity in percent. AlectoV1-Rain uses rain_mm for accumulated millimetres. AlectoV1-Wind uses wind_avg_m_s and wind_max_m_s for speed and gust in metres per second and wind_dir_deg for direction in degrees. No additional rounding. Key spellings are the reporting convention adopted here where the brief gives only field meanings.

## Scope and reproducibility

I submit both directions for full independent judging. Locally the three intended sends match and the three damaged sends fail the same pin checker. Three synthetic receive cases match and all three controls fail the same message comparison. No partial claim, no assertion of a hardware bound. The exact external decoder, real recordings and their verdicts remain with the organiser.

I worked alone, offline in the supplied Mimic export at `2e17f740fb854a58653172cb1c84a499c2916902`. The two fenced texts in BRIEF5.md matched the stated SHA-256 values, including their final linefeeds. I used the four required manuals and the packaged Python APIs. No external reference, capture, decoder, generator or earlier submission was used.

Commands from the export root, with CPython 3.12.14 and the supplied `mimic.asm.assemble` and `mimic.sim.Sim` (default store, four SMs, direct register bus):

```sh
python3 --version
python3 -m pytest --version
/usr/bin/python3 -m pytest --version
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=sw python3 -u -m unittest discover -v -s verif/heldout/runs5/alectov1 -p test_alectov1.py
```

Neither interpreter had pytest (`No module named pytest`). I used pytest-discoverable unittest cases and ran them with the standard library, without installing anything. Equivalent pytest command where available:

```sh
PYTHONPATH=sw python3 -m pytest -s verif/heldout/runs5/alectov1/test_alectov1.py
```

Development checks included assembly and instruction counts in a Python heredoc, a send-to-receive loopback of my own ID 16 signal resampled at 4 clocks per TX tick, `python3 -u test_alectov1.py` from the run directory with sw on PYTHONPATH (4 methods, 59.127 s, OK), and a dedicated threshold test (6.198 s, OK). The loopback returned the first expected dictionary. The initial assembly of the trailer failed with `program 'trailer' has 33 instructions; the maximum is 32`. Aligning the expected nibble in the verify page brought trailer to 32. The initial gap counter reached 225 and 322 clocks for the longer thresholds. I moved these sampling points to exactly 224 and 320, then added the boundary test. No failed signal comparisons were omitted.

Both setups read back STORE_BANK = 0x0 (host, TX, RX/lookup and pages all lower). PIO_COMPAT = 0, divider INT = 1, FRAC = 0 for every active machine. INPUT_SYNC_BYPASS = 0, normal two-clock synchroniser, no extra input stage. No loopback setting, line coder, edge synchronisation, watchdog, CRC unit, PIN_MATCH, FIFO join, four-line host I/O, store streams, addressed data access, lookup or host STORE_DATA read. CRC_EN stays low. All FIFO transfers are 32-bit, shifts manual, threshold 32. A new chip starts each case. Setup uses sm_init including restart and an initial jump. Within a multiple-burst case only PIO handles reset gaps and rearming.

## Send evidence

TX_HZ = 8,000. Three machines use 62 instructions and zero store words. SM0 pack (21) takes ID, 213, 7 and 4 from its TX queue. Right-shifting INs insert the ID, four zero flag bits, twelve signed temperature bits and the two BCD digits. Earliest bit ends at bit 0. SM0 copies the payload to OSR, shifts out eight low nibbles and decrements X from 15 by each value, including through zero. Those nibbles are the four-bit reversals of the groups seen MSB first on paper. The low four result bits, sent LSB first, cover exactly the 32 preceding bits. No CRC or parity bits. The second wire byte is 0x0A in all three messages. It is nonzero and cannot select rain.

SM1 replay (10) repeats the two SM0 words eight times. SM2 pulse (31) receives them through the second TXLINK. SM3 is disabled. The two FIFO links move 2 then 16 words. Each separator starts with a 4-clock mark and has 32 + 32 + 6 + 2 clocks low. There are eight such separators, one before each row. For data, 3 clocks high plus OUT make 4. Low takes 12 + 1 + 1 + 2 clocks with another 16 for one. The two transition clocks do the padding or word/repeat handling. The checksum word skips its low 28 unused bits internally. There is no transmitted padding. The last mark is 4 clocks, then low for 13 + 1 + 12 × 32 clocks followed by IRQ issue and observation, 400 low clocks in all. The park loop remains low.

The driver writes 108 registers including 62 program words, four logical values and one enable, and reads back the bank once. Setup occupies the first 276 clocks. Thereafter the direct host reads IRQ once a clock through completion (total clocks minus 276 reads). It makes no writes and controls no edges. All external inputs are zero. OE is zero until index 276 (zero based) and exactly 1 from there through the end. Only pad 0 is driven. Every trace has 297 pairs at 500 µs high with 2,000/4,000 µs data spaces, 9,000 µs separator spaces and 50,000 µs final space. The test checks every run, the entire enable history, payload, equality of all eight rows and the checksum. Fastest local TX data is 400 bits/s over consecutive zeros. The table includes all setup and idle clocks.

| ID | First high | Sum | Wire row repeated eight times | Total clocks | Faulty wire row repeated eight times | Fault clocks |
|---|---:|---:|---|---:|---|---:|
| 16 | 412 | 30 | 000010000000101010110000111000101000 | 8592 | 000010000000101010110000111000100000 | 8464 |
| 39 | 436 | 38 | 111001000000101010110000111000101001 | 9128 | 111001000000101010110000111000100001 | 9000 |
| 63 | 463 | 47 | 111111000000101010110000111000100000 | 9155 | 111111000000101010110000111000101111 | 9667 |

TX wrong changes pack PC 10 from `set x, 15` (0xe02f) to `set x, 14` (0xe02e). All three nominal checksums 1, 9, 0 become 0, 8, 15. Each local comparison returns [] for the faulty burst, with all other checks intact.

## Receive evidence

RX_HZ = 32,000. SM0 gaps (30) stays resident. The remaining machines have independent 32-word instruction memories and swap whole pages by SET on virtual outputs 27–31. The initial pages 0, 3 and 8 are also loaded directly into SM1, SM2 and SM3. Page order stays at reset priority. The 17 pages contain 361 instructions and occupy 544 words including fill, lower half 0..543. No data tables. The upper half is unused.

| Machine | Page numbers | Programs in page order with instruction counts |
|---|---|---|
| SM1 | 0–2 | collect 21, verify 26, trailer 32 |
| SM2 | 3–7 | startburst 18, secondthird 27, fourthfifth 30, subsequent 15, discard 10 |
| SM3 | 8–16 | choose 28, pairrows 21, dispatch 19, decimal 27, temperature 27, rainfall 9, wind 25, common 21, remainder 5 |

The three links are TXLINK on SM1, SM2 and SM3. Only SM0 observes pad 0. It waits for high then times low from the falling edge. The two-clock JMP PIN loops make their last observations at low counts 96, 224 and 320. That puts the decision between zero and one at the midpoint 3,000 µs, and the other two at 7,000 and 10,000 µs. A rise seen at a limit stays in the shorter class. The last timeout closes a row and sends a reset token even without another rise. Mark width is not a data field and there is no independent mark-width filter. The input must have resolvable high pulses. The fastest nominal data tested is 400 bits/s. With synthetic jitter the shortest individual bit was 71 clocks (about 451 bits/s for that bit only).

SM1 shifts right, retaining bit 0 first. It requires 32 payload bits, four checksum bits, then a boundary. Padding never enters the comparison. The byte without its battery bit is tested as the seven-bit value 27 because reverse8(0x6C) shifted right one is 27. IRQ4 selects the rain rule via virtual input 20. After eight nibble subtractions the low nibble is either 15 minus the sum or, for rain, the complement of 8 minus the sum, equal to sum plus 7 modulo 16. The two words to SM2 are payload and status. SM2 requires the empty row, nonzero matching IDs through row 6, valid sums on 1 and 5, and a nonzero second byte on 5. It forwards complete rows and signals the end of a candidate with zero, which cannot be a valid payload. A failed prefix cannot produce output before the sixth row.

SM3 selects the first payload and its partner four rows later, waiting for row 6 as well. If direction comes first, SM3 seeks speed, then counts four forward to direction. SM2 continues checking ID on these forwarded rows. SM3 checks wind markers and the zero speed-prefix byte, joins the direction bit to the next eight bits, and extracts speed and gust. For rain it extracts 16 counts. For temperature it checks decimal digits and the 100 limit, computes humidity by ten decrements per tens digit on an inverted accumulator, and sign-extends the 12-bit temperature. The common page outputs the ID, constructs the channel by shifting ID bits 4 then 5 left into a new field, inverts battery low and isolates button.

The FIFO report consists of three scalar slots, a sensor code, ID, channel, battery OK and button. Slots are humidity and signed tenths plus zero for code 1, rain counts and two zeros for 2, or speed, direction and gust for 3. The host labels, interprets signed 32-bit scalar representation and scales by 10, 4 or 5 as appropriate. Only the chip validates and frames. SM3 consumes the rest through reset, so identical rows yield one reading and separate identical bursts remain separate.

Setup takes 1,528 clocks including 715 writes (17 pointer writes and 544 page words, four instruction pointers and 97 instructions, 48 SM initialisation writes, two settings, two timer constants, one enable) and one bank read. The recording starts immediately thereafter. Each receive call advances exactly the supplied clock count plus 4,096 (128 ms), including all direct-bus status and data reads. In each 512-clock span, shortened at the end, up to the final 16 clocks are available for eight rx_empty/get pairs. An empty check ends service in that span. Unused time runs silently. No writes after arm. Eight successful FIFO reads per reading, each preceded by a nonempty test. No other reader competes. Across all local cases OE remained zero throughout setup, input and drain, and the test compared the complete input history against the requested clocks plus low drain.

RX wrong changes verify PC 21 from `nop` (0xa042) to `jmp x-- reduce` (0x0056). The target is the next instruction, so X decrements unconditionally. This damages both checksum formulas by one. All three local controls returned [] with unchanged inputs, lengths, readout and comparison.

### Synthetic cases and verbatim results

Each row below is written first bit first. Test recordings start with the separator and have the same PPM timing, 9000 µs separations and final mark plus idle as the send profile unless explicitly varied.

| Case | Rows | Input clocks | Input plus drain |
|---|---|---:|---:|
| T | 011101011001101111011111000110100101 × 8 | 38352 | 42448 |
| R | 100010101110110010011100000011000110 × 8 | 35280 | 39376 |
| W | 101101100110100000000000111010001011 × 4 then 101101100110111101101001100011000010 × 4 | 35792 | 39888 |

In T, R, W order each returned one dictionary:

```json
[
  {"id":174,"channel":1,"battery_ok":0,"button":1,"mic":"CHECKSUM","model":"AlectoV1-Temperature","humidity":58,"temperature_C":-6.7},
  {"id":81,"channel":2,"battery_ok":0,"button":0,"mic":"CHECKSUM","model":"AlectoV1-Rain","rain_mm":3086.25},
  {"id":109,"channel":1,"battery_ok":1,"button":0,"mic":"CHECKSUM","model":"AlectoV1-Wind","wind_avg_m_s":4.6,"wind_dir_deg":301,"wind_max_m_s":9.8}
]
```

Additional tests, each with one new chip:

* 128487 clocks plus drain, four direction rows before W then two T bursts, with low variation ±360 µs and opposite mark variation ±90 µs before clock quantisation. Last idle supplied by drain. Returned W, T, T in order.
* 349952 clocks plus drain. The first eight bursts separately damage checksum 1, checksum 5, ID 6, row length 3, second byte 5, ID zero, humidity 101 or burst length. None produced a reading. A burst with bad sums only in rows 2, 3, 4 and 6 and then a clean burst returned T, T.
* 76889 clocks plus drain. Gap widths of 96, 97, 224, 225, 320, 321 clocks exercised transitions and rearming. Returned `{"id":174,"channel":1,"battery_ok":0,"button":1,"mic":"CHECKSUM","model":"AlectoV1-Temperature","humidity":99,"temperature_C":-204.8}` then R.

Final full local run, including setup, positive and faulty programs, and extra cases, took 67.586 seconds for five test methods, all OK. Elapsed development and verification was approximately 12 minutes in the workspace.

## Limits and hardware

The device description suffices for the selected temperature profile. Receive targets 36-bit rows and requires complete rows through the sixth, including the rows used only for ID. It can therefore reject a truncated or overlong repeat even if its first byte survives. The selected first row supplies the common fields. The humidity convention accepts A0 only as the endpoint 100. No claim about unspecified noise handling, conflicting repeats, other humidity encodings, or arbitrary pulse widths. Hidden comparisons, actual JSON spelling and behaviour on real recordings have not been observed.

No 40 MHz test, SPI timing test, RTL run or board measurement. These simulations use the two fixed low clocks and direct register accesses. Real hardware needs a stable clock, a pulled-low compatible digital pad and an OOK transmitter or demodulating receiver for radio use. Serial host traffic at these bench clocks cannot reproduce one direct register access per tick. A board implementation would need appropriate clock/divider and SPI service budgeting, FIFO latency checks, completion detection and independent measurement of pad timing. TX signal generation itself is autonomous. The host's polling rate affects how much parked idle is observed.
