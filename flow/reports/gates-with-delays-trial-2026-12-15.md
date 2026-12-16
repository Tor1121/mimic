# One UART test with routed delays · 2026-12-15

**Yes. Icarus applied cell and wire delays, and `test.uart_transmit` passed at
both corners at 25 ns.** UART TX changed 4.059–4.317 ns after the rising
edge at slow and 2.086–2.201 ns at fast. This trial used one delay per
SRAM output bus, lost conditional delay variants and enforced no timing
checks. It covers one waveform at the block pins.

## What Icarus accepted

Per corner, **98,128 cell paths matched readback, 57,168 conditional
variants were refused and all 100,845 wire paths were created**. No
unconditional path in the adapted SDF failed to match. Each refused
`COND` had an unconditional path for the same instance and pin pair.
Icarus applied that common delay across the matching specify entries.
The count is one per SDF path, with rise and fall together. Drive strengths
are grouped here and listed separately by `check.py`.

| Cell family | Applied | Refused |
|---|---:|---:|
| a21o | 1,635 | 2,725 |
| a21oi | 10,092 | 10,092 |
| a221oi | 5,170 | 17,578 |
| a22oi | 8,184 | 12,276 |
| o21ai | 11,181 | 3,727 |
| and2 / and3 / and4 | 1,214 / 240 / 128 | 0 |
| or2 / or3 / or4 | 732 / 183 / 104 | 0 |
| nand2 / nand2b / nand3 / nand3b / nand4 | 5,776 / 1,490 / 2,130 / 204 / 1,280 | 0 |
| nor2 / nor2b / nor3 / nor4 | 5,962 / 1,092 / 2,001 / 628 | 0 |
| mux2 | 6,417 | 4,278 |
| mux4 | 2,640 | 3,520 |
| xor2 | 596 | 1,192 |
| xnor2 | 890 | 1,780 |
| buf / inv / dlygate4sd3 | 7,153 / 1,462 / 6,164 | 0 |
| dfrbpq flip-flop | 5,096 | 0 |
| dlhrq latch | 8,283 | 0 |
| SRAM, adapted bus | 1 | 0 |

The raw file had 155,311 IOPATH records. Replacing 16 indexed SRAM
records with one left 155,296. The 16 originals could not be parsed
individually and are outside the refusal column. Tie cells, fill,
decoupling and antenna cells had no IOPATH records.

After `$sdf_annotate`, `audit.c` read the specify delays through VPI.
The checker compared every matching copy with the selected SDF values
within half the models' 10 ps precision. Of the 98,128 matches, 5,309
were zero reset paths (empty rise, zero fall). For wires, the checker
matched each SDF line to Icarus's verbose path creation and delay writes.
26,047 slow and 27,228 fast wire records contained only zeros. This
verifies the wire writes, without independently measuring every net.

## Changes to temporary copies

- Renamed 2,826 escaped instances in the flat netlist to simple unique identifiers because Icarus aborted in VPI port lookup on escaped hierarchy.
- Used the same names in SDF INSTANCE and INTERCONNECT references so both cell and wire lookups resolved.
- Replaced the 16 indexed SRAM A_CLK → A_DOUT paths with one vector path because Icarus rejected the bit selects and the model declares one bus path.
- Removed the SRAM TIMINGCHECK block because its indexed arguments also caused an SDF syntax error.

No connectivity, cell model, wire value or other delay entry was
edited. I checked parser behavior on an older layout and isolated
cells before the fresh route finished. All trial counts and waveforms
above and below use the fresh build.

## What had timing

- **SRAM** ran the PDK behavioral core with its timed wrapper. For each transition separately I took the maximum across bits at slow and the minimum at fast. The bus read back 7.19/7.07 ns rise/fall at slow and 2.63/2.59 ns at fast. Bit skew is lost. BIST is tied off and its unused clock path retains the model default. The UART pass does not establish memory timing.
- **Latches** ran the timed PDK models. All 2,761 had D→Q and GATE→Q delays. RESET_B→Q was zero, as it was on all 2,548 flip-flops.
- **Pads** were absent. The routed block ends at digital ports. No pad model ran, even functionally. The measured times include routed output connections and exclude pad, package and board delay.

Icarus warned that it ignored 5,309 remaining TIMINGCHECK blocks. It
does not enforce setup, hold, recovery, removal or pulse width here.
Delayed timing-check inputs become copies of their sources. A passing
decode cannot rule out metastability, races at other phases or failures
on unexercised paths. Keep static timing analysis. The separate flow
report showed four maximum-capacitance violations at each corner and
three slow and one fast maximum-slew violations.

## Waveform and cost

The runner imports only the existing UART test from `test/test.py`.
It sets the module clock period from `src/config.json`, starts low and
resumes reset and host waits 5 ns before the next rising edge. SPI
intervals remain integral cycles. The original rising-edge sampler
decoded `55 A3 00 FF 4D` in both runs. I checked 8,390 rises spaced
25 ns apart and all 1,812 input changes after initialization at a 5 ns
lead in each run.

| Corner | UART TX, uo_out[4] ↑ / ↓ | SPI MISO, uo_out[3] ↑ / ↓ | Test | Compile + run |
|---|---:|---:|---|---:|
| Slow, max | 4.317 / 4.059 ns | 2.497 / 2.467 ns | PASS | 23 min 44.6 s |
| Fast, min | 2.201 / 2.086 ns | 1.325 / 1.315 ns | PASS | 23 min 42.5 s |

Times are from the preceding rising edge at the testbench clock to
each observed pin change after reset release. TX rose 15 times and fell
14 times. MISO rose 29 times and fell 28 times. No other output changed
after release and there were no X/Z transitions in that interval. Both
runs ended at 209,757.5 ns. The first log check missed a clock line
split by the cocotb summary. I fixed the reader and verified both
original logs without repeating either test.

The corners ran concurrently on a four-CPU quota. Cocotb reported
1,395.78 s slow and 1,392.64 s fast, including time-zero annotation.
The path readback file first appeared about 23 min 19 s after launching
each script. Most elapsed time went into startup and annotation.

At the UART cost, 38 fresh processes per corner would take about
**15 hours per corner, 30 hours serially** plus layout. Long tests can
cost much more. First reuse one annotated simulation per corner and
check reset and state isolation between tests. Audit each test's clock
assumptions, input phase and sampling point, especially tests that
deliberately sweep edges. The adapter here is UART-specific. For full
timing coverage, restore per-bit SRAM paths, conditional delays and
timing checks with tool and model support, and include the pad ring if
external pin timing matters.

## Reproduction

Built main `ac3ebee7c3ffd77e802f6d101240c4278e8689ac` from a clean
archive, source tree `2f49d62ef0befa55fd6bce5e3b818359d9a2f67b`.
The cached build differed in seven source files. The new layout took
7,691 s through LibreLane 3.1.0rc1 OpenROAD.STAPostPNR. I used
tt-support-tools `a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd`
and IHP PDK `e73adb4045731ddec21634146d536380057f6a26`.

In the build copy with the support tools at `tt/`, a mounted PDK root
and the flow environment, run

```sh
./tt/tt_tool.py --create-user-config --pdk ihp-sg13cmos5l
python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
  --run-tag wokwi --force-run-dir runs/wokwi -j 4 src/config_merged.json \
  --to OpenROAD.STAPostPNR
```

The flow's OpenSTA 3.1.0 read the step 54 routed netlist, step 56
nominal SPEF, constraints and standard-cell, I/O and SRAM Liberty
files. Step 57 used `write_sdf -include_typ -divider . -corner` for each
corner. Slow was 1.08 V at 125 °C. Fast was 1.32 V at −40 °C with
the flow's −55 °C SRAM library. Both use the same extracted wires.

With Icarus 14 devel `s20260301-174-gc7530dbcc-dirty`, cocotb
`2.1.0.dev0+41564633` and a C compiler on PATH, run from the checkout
with BUILD pointing at the archive directory

```sh
runner=$PWD/flow/sdf/run.sh
final=$(realpath "$BUILD/runs/wokwi/final")
ref=$(realpath "$PDK_ROOT/ihp-sg13cmos5l/libs.ref")
for corner in slow fast; do
    out=$(mktemp -d)
    echo "$corner $out"
    (cd "$out" && "$runner" "$final" "$ref" "$corner") &
done
wait
```

The runner uses `-gspecify -ginterconnect`, `-Tmax` or `-Tmin`, and
`-sdf-verbose`. Each directory retains the adapted files, `run.log`,
`paths.txt` and `results.xml`.

**Unchecked** — the other 37 tests, other corners and input phases,
individual SRAM bit timing, physical pads, hardware and full sign-off.
