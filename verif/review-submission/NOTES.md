# How to read this review

The reviewed main commit is `85e05c86bf2a0789aac0328f0d33286ae5e7eb01`. After fetching all branches and tags, `git diff --exit-code f891c237 85e05c86 -- src/` was empty. Both `git rev-parse` calls on `:src` returned `8fa76a1753fe7b1f971c7ec8e3acde125ec1a2e3`. The build commit is `f891c23715122c33a98cf5411b691e5e40e9d334`. Equality here covers source in that directory. Flow, test and documentation changes still matter.

[Claims](claims.tsv) uses the first relevant source line. Read adjacent lines for context. I treated labels, alt text, generated captions and meaningful numeric comments as claims. I excluded style, coordinates, indices, paths and unasserted implementation constants. The 212 card rows at index.html line 329 cover the loaded **test claims**. General descriptions of what consumer products do are outside this hardware review. Exact device operations are in [inventory.tsv](inventory.tsv). Paths after a comma can be relative to the preceding directory. Job numbers refer to this repository's Actions logs.

“Ran” means I exercised the relevant case, sometimes with saved inputs. It does not imply I repeated the full historical experiment or used a physical board. “Recomputed” covers counting or comparing records. “Read only” includes inspecting code, logs and witnesses. “Holds” means within the scope in the note. A statement of absence can be supported by the published record without establishing what happened in private. Rules checked against the [announcement and FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/) on January 1, 2027.

## Counting examples

Run `python3 -B verif/review-submission/recount.py` with full history, Python 3.10+ and the frozen source. Only inventory.tsv is rewritten. The script takes operations and role pairs from the protocol tables, joins blind verdicts to nonzero replay rows, checks round-five programs and negative controls, and reads the invented score and processor review. Aliases and row ranges are explicit for this snapshot. The two public lists are cross-checks after selection. No site generator is used. The most useful columns are scope, the reason for excluding a row when applicable, and count (1 or 0). Source names refer to docs/ or verif/invented/. Ranks use Unicode casefold order including punctuation. Every tenth from 1 gives 7 + 4 + 4 + 4 + 4 = 23 [samples](samples.tsv).

| Group | Listed | Narrower | Reason |
|---|---:|---:|---|
| Wire | 64 | 63 | Group speeds of the same USB device |
| Device | 39 | 39 | A distinct device transaction counts even on a shared bus |
| Earlier | 38 | 36 | Keep the original required meaning on retries |
| Last | 31 | 31 | Allow known recordings and corrected conversion, disclosed below |
| Invented | 40 | 25 | Require clear processor compliance and delivered interrupt setup |
| Total | 212 | 194 | Distinct demonstrated examples, including codes and device roles |

The raw catalogue is reproducible. There are no repeated display names. A rate-only merge gives 211. Excluding two altered goals gives 209. Requiring unassisted operation everywhere would answer a different question. The competition allows hosts. I apply the processor restriction only where the project set it. A 0 does not mean the hardware cannot do it.

### Pairs and close relatives

- **USB low/full** use the same device source, with adjusted loop, extra receive instructions and rate settings (protocols.md:513–514). Group as one, as for SPI modes. USB-C power uses CC messaging, not USB device data.
- **AM2302/DHT22 and DHT sensors**, **EM4100 and the blind EM4100** were already folded. Early arithmetic is 4 + 7 + 19 blind successes, two revised tasks, minus those two repeats, plus four IR and four other entries. DHT11 host and DHT22 sensor do not prove both roles on each model.
- **1-Wire/SDQ/HDQ** are close. SDQ even shares reset, presence and ROM commands with 1-Wire. Retain the tested BQ2022A memory exchange as a device example, like DS2408, DS2433 and DS28EA00. HDQ uses break then direct register command. **JTAG/EJTAG/STM32 JTAG-DP** share scans but test different registers. **SWD** is a separate transfer. **AVR ISP/PDI** have different programming wires.
- **UART/MIDI/DMX512/Modbus RTU/LIN/S.BUS** reuse serial characters. Count separately for decoded messages, breaks, checksum, header or inversion and packing. **SPI/Microwire** overlap electrically but selection, length and transfer rules differ. I2C and I3C share some signalling, here with a distinct broadcast command. **TDM/I2S/AC’97** use different frame timing or slot definitions.
- **Manchester/differential Manchester/HDB3/64 kbit/s codirectional/Miller** are codes. Bit and violation rules differ. Ethernet and DALI add framing. DSI brightness frames differ from DALI addressed exchanges. **SENT/servo PPM** reuse programs but have different frame and check rules. **ISO 7816 T=0/chip card** test byte exchanges and synchronous memory commands respectively.
- **HD44780/ST7920** share a four-bit display interface. Count device operations, including status read versus writes. **APA102/WS2801/WS2812** distinguish framed clocked, RGB clocked and pulse-width output. **DS1307/PCF8563**, **PCA9571/TCA6408A/MCP23017**, **XFP/CFP** are similar functions with different registers or buses. The gameport pads in protocols.md:77–80 differ in edge and lane rules.
- **Radio and remote families** can share encodings. EM4100 repeats a tag frame, EM4305 and T55xx exercise different reader commands. For round five I accepted the family boundaries in held-out-5.md:172–207 and review5.tsv. For example the PT2262 overlap was screened out. This cannot establish unique physical signalling for all 31.

### Partial work

Each inventory row specifies the scope. In particular a finite waveform, decoder match or register transaction says little about conformity, analogue performance, sustained throughput or a whole device. Controller and device tests can use different programs. I matched all 39 names to passing decoder test parameters. For the 39 I used the three qualifying tables, not each repeated role or the 19 excluded candidates at protocols.md:137. A decoder need only recognise the tested traffic.

- **Caliper** converts positions to another format. The original scale still decodes wrongly. **7-segment** uses a closed 9. The specified open 9 reads as q. See both reports in verif/heldout/second/ and held-out-3.md:580,583. Passing these tests proves the narrower examples.
- **Epson, Xiaomi and Humax** needed changes to how presses were presented to the decoder. **PXX1** recovers the payload and CRC with a warning after ID 62. See second4/README.md:10–25,99–106. I kept these because the target data were recovered. Final IR evidence is hash comparison, not a new external decode.
- **Round five** has 93 receive recordings and 93 generated sends. No live radios. The original JSON flags give 27/16. Remove the disallowed Regency field split for 26/15. In the 16 second tries, the converter removed a pulse whose two edges mapped to one clock in each of three captures (Acurite, Esun EN2053, GT-WT-02), six results changed form and seven programs changed reception. Reuse of recordings makes this a regression check.
- **Invented** has 200 passing batches of 40. The count uses the saved processor review, whose decisive reasons are included for each disputed name. It removes 10 BREAKS and 4 UNCLEAR. With the interrupt taken from the output pin, Nighthawk (#16) and Birch Delta (#49) fail the additional first-run check as delivered. Enabling IRQ_PIN_EN fixes both. Only #16 is an additional subtraction. See extra.tsv and docs/invented.md:55–75.

## Fresh starts

In an empty directory I ran the three README lines in order with the default Python 3.12.14. The public clone landed at the requested revision. `python3 examples/demos.py` printed six successes in 22.120 s. `cd .. && python3 check.py quick` finished in 24.147 s, exit 0. Demos passed. Docs needed pytest. Pico needed pytest, PIO_EXAMPLES and PIOASM. The user sees **1 passed, 0 failed, 2 left out**. This tests the demos twice. Network access needed permission here.

In a separate fresh clone at the same revision I ran the four lines of check-it-yourself.md:94–97 verbatim, including the new virtual environment and unpinned pytest install. Demos and docs passed, Pico was left out for the two missing paths, exactly as the guide says. **2 passed, 0 failed, 1 left out**. The document step reported 575 passes in 268.84 s. Total 325.534 s with concurrent work. The README time is an estimate, not a failure of either procedure. A separate bare Python 3.9.25 repeat also worked, taking 103.637 s and 218.088 s under load, again leaving out two groups.

## Browser

Served web/front locally with `python3 -m http.server 8765 --bind 127.0.0.1 --directory web/front`. A headless Chromium 156.0.8078.79 session exercised both [1280×900](1280.png) and [390×844](390.png) with real clicks. No horizontal page overflow or JS error. Rebuilt data with `python web/front/make.py` in the test clone. Byte comparison with data.json passed.

- All, Wire, Chips, Earlier, Last, Invented returned 212, 64, 39, 38, 31, 40. usb and USB gave 3, I2C gave 2, wire gave 28. I²C missed. Try I2C then zzzzzz. No results, but the old I2C proof remains (index.html:319–329).
- Both widths selected 1-Wire, CAN, both USB speeds, AD5626, PCF8563, 7-segment, FlexRay, Acurite and Nighthawk. Four wire links open the whole catalogue. Device links point at a section that does not contain all the selected devices. Nighthawk points at code alone. Use the exact result and test. Link 372/556 directly to verif/real/followup/comparison.tsv. The adjacent bench record concerns other runs.
- Selected Serial port, USB keyboard, Ethernet and CAN, then SPI, machines 0–3, pins, store, CRC, coder, receiver and watchdog. Text and highlights respond. USB keyboard leaves the store dark (71 words, running-together.md:199). All three larger examples omit the watchdog (sw/mimic/drivers/usb_device.py:477, ethernet.py:118, can.py:164). Small diagram labels wrap tightly. Identify the specific configuration.
- Flipped bit 1 and bit 80, tried random damage and repair. Silence after damage, ACK after 3.2 bit times on repair. Bit 80 colours just one button. On mobile the bit buttons are about 20 by 44 pixels. Their accessible labels retain the old value after inversion. The drawing only shows the packet tail. An earlier disturbance can be off the graph.
- Switched SPI, Manchester, APA102, differential Manchester and square wave. The five curves match both readings and the earlier prediction. Mobile shows 64 of 128, correctly labelled. These are selected traces. Git shows 17d3f203 is an ancestor of 4ea9765c.
- A public Pages fetch was refused here. I do not infer a broken deployment. I did not run the separate online playground or 3D viewer.

## Checks from saved files

- The seven generated fault batches have 102, 371, 371, 371, 371, 371 and 370 edits. I joined by edit text. Batch zero has 98 direct detections, two outside detections (`verif/formal/one_taker.py`) and two proofs (`prove.py`). The 2,225 remaining rows in `raw.tsv` have 2,132 catches, 78 survivors covered by `proofs.tsv` and 15 invalid builds. Total 2,327 = 2,232 + 80 + 15. This is coverage of generated single edits. The proof claims depend on the saved judgments.
- `verif/heldout/final/replay.tsv` has 981 distinct test IDs, 1,177 instances and 409,698,293 compared clocks. Every verdict is identical. 49 rows have zero clocks. The 981 break down into 279 + 264 + 190 + 20 + 41 original round rows, 135 + 50 retry rows and two board-limit tests. A replay can reproduce an intentional failure. It establishes agreement between models on exercised signals. The 32 + 4 + 4 in the README include retries and two names counted elsewhere.
- `python3 -B verif/review-submission/pico.py CACHE` runs the current model with the repository's bus and capture helpers. Use an absolute scratch directory with network access for the first fetch. This repeats the scoring, so a shared scoring bug could survive. Three sets of 2,048 plus 800 refill, 4,200 pairs, 270 public and 3,000 changed give 14,414 after excluding controls. I matched both repeats on all scored fields at PIO_COMPAT 0x50 (bits 4 and 6). The public test uses the original eligibility mask and weak-pull exclusions. All 270 score stepped state, 245 score pin samples and 174 score full-speed state. 38 raw pairs differ from one another. For 74 cases at least one raw field differs from the current model. The original scored prediction was 269/270, with case 120 since addressed. See `verif/silicon/public/README.md` and `changed/README.md`. Neither the protocol suite nor Pico playback measures timing of a manufactured Mimic.
- From job 162499549469 for the build of record I divided cell area 669,470 by core 1,208,170 and die 1,225,260, and macro 140,183 by core. The three rounded percentages check out. The positive setup and hold margins are for different corners. Run 52417529541 passed on attempt 2. The global memory check was replaced with containment. A separate check repeated three steps with the original outline. I found evidence for the power connections. I cannot predict acceptance of this procedure. The later delay experiment (52895748988) is separate. I counted PASS in each of the first three result columns of `flow/reports/final-chip-52417529541-pins.csv`.

## Repeating the sample

Tests used a clean clone at the specified commit. All temporary builds, source downloads, decoder installs and transcripts were outside the reviewed tree. The sample column in inventory.tsv is picked before looking at outcomes. The first eleven names use the same pytest invocation as the suite, including the selected device decoder environment.

**Earlier rounds.** Build with `make -C verif/replay`. Use the pinned device environment below. From the checkout root, with a new log path, I used

```sh
export PYTHONPATH=.:sw:sw/tests:verif/replay PYTHONDONTWRITEBYTECODE=1
for t in second/seven_segment runs2/flexray runs3/morse runs3/swim
do
    REPLAY_LOG="$RUNNER_TEMP/sample.tsv" python -m pytest -q -rs -p recorder verif/heldout/$t/test_*.py
done
```

All 63 fresh replay rows were present unchanged in the final replay record. The seven-segment result concerns the revised glyph.

**Round five.** In a separate work directory I used the fetch and build commands of `verif/heldout/build5.sh`. CMake was missing from the initial PATH, so I completed the two CMake commands with the tool environment active. In another export directory I linked `sw` and, under `verif/heldout/runs5`, the four program directories from `second5` where present (Regency and WT450) or `runs5` otherwise. With those absolute directory paths run

```sh
python verif/heldout/second5/judge5_second.py "$WORK" "$EXPORT" acurite_th gt_wt_02 regency_fan wt450
```

I checked the strict verdict and its negative control for each of three sends and three receives per name. Acurite and GT-WT-02 are the original programs with corrected conversion.

**Invented.** From `verif/invented` with replay built, the scoring calls were equivalent to

```python
import json
import tempfile
from pathlib import Path
import invented as i

r = i.beacon(json.loads(Path("drand.json").read_text()))
assert i.deliveries(Path("delivered")) == i.registered()
for n in (15, 44, 16, 24):
    z = "hidden-hard2.zip" if n > 40 else "hidden-v3.zip"
    with tempfile.TemporaryDirectory() as d:
        h = i.unpack(Path("sealed") / z, z, d)
        print(n, i.score(r, h, Path(f"delivered/{n:02}.zip"), n))
```

The boolean returned alongside the five scores means autonomous operation. False means host help. The scoring harness runs the model alongside Verilog. I read the separate processor and interrupt reviews.

## Software job

I ran one pass over the Python suite in another checkout, separate from the two visitor runs. `.github/workflows/verify.yaml` was the recipe. Local CPython 3.12.14, pytest 8.4.2, Pico SDK 2.3.1 pioasm, pico-examples sdk-2.3.1, pinned third-party files, Verilator replay, Icarus Verilog, Tcl, MicroPython and the standard sigrok tools were present or prepared. I used Node 24 instead of 22 for the extra comparison. The existing main job 164329123190 ran on Python 3.11. Its log identifies the exact reviewed SHA.

I used the workflow's grep for `MIMIC_DECODERS` and imports of `pinned` from test_device_protocols. With `sw` as working directory I split the remaining sorted test files across four processes by one-based file number modulo four, retaining one execution per file. The 4 pinned files ran together with the matching CLI and decoder directory. Each invocation was `python -m pytest -v -rs --color=no` with the selected files. First collection and the visitor checks are excluded from totals. The checkout had full history for the witness tests.

The standard CLI was 0.7.2 and libsigrokdecode 0.5.3. For the second environment, the stock setup required unavailable build tools. I compiled the CLI at `f44dd913` and libsigrokdecode at `71f45144` directly with GCC, local build headers and the system libraries in scratch, with the pinned decoders selected. The sandbox blocked libusb initialization, so the decoder tests ran with that restriction lifted. No sampled test was dropped for a missing tool.

| Test files | Passed | Failed | Skipped | Expected failures |
|---|---:|---:|---:|---:|
| Standard set | 3,940 | 0 | 0 | 32 |
| Pinned device set | 123 | 0 | 0 | 0 |
| Combined sw/tests | 4,063 | 0 | 0 | 32 |
| Separate verif/layout step | 52 | 0 | 0 | 0 |

The four standard groups had 636, 1,178, 791 and 1,335 passes respectively. Together with layout there were 4,115 passes. No ordinary skips. All 32 expected failures are in `sw/tests/test_open_drain.py`. The tests run and reproduce known conditions. The reasons are given at lines 18–48 and 90–118.

- 21 trace cases drive high or need external interfaces. I2C setup 1, GPIB 3, SDA2506 1, LIN 2, DALI 2, CAN 3, VPW 1, USB power delivery 1, MDIO 1, Wiegand 1, PJDL 1, compact JTAG 1, Maple 1, AVR PDI 2. Some drive a transceiver input by design.
- 8 I2C controller cases drive SDA and SCL high during setup. They cover both modes with 0, 100, 300 and 1,000 ns delays.
- 3 fast I2C timing cases. At 0 and 100 ns the low interval is short. At 1,000 ns the rise exceeds the specification, high time is short and the repeated start is missed. These findings concern the tested programs. Other I2C programs use different timing.

**Separate checks.** The tutorial DMX demo recovered `[0,255,128,0,64,32]`. Pointing PIO_EXAMPLES at the third-party checkout for test_asm_vs_pioasm.py passed 72 cases. I did not double count or repeat the workflow's standalone third-party and sigrok subsets. The existing job recorded 26 and 45 passes there. With `make oracle CASES=10000 SEED=1` and `verif/oracle/differential.py --examples` for the two sets I obtained

| Corpus | Cases | Compared instructions | Mismatching cases | Reached instruction limit |
|---|---:|---:|---:|---:|
| Random | 10,000 | 1,194,029 | 0 | 5,659 |
| Official, 34 programs | 3,400 | 609,513 | 0 | 2,840 |
| External, 22 programs | 3,000 | 500,226 | 0 | 2,443 |

The tool applies `out32` and `exec16` corrections to rp2040js. It can stop on known differences, starvation or deadlock. Zero mismatches means agreement on compared steps. It cannot establish full protocol behaviour of every program. The independent local totals agree with the existing job.
