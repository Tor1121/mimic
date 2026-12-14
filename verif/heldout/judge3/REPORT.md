# Third held-out round · judge log

I ran the 23 branch tips listed in [results.tsv](results.tsv) against the frozen chip. The run files gave **184 passes, six expected failures, zero other failures and zero skips**. Caliper accounts for three distance mismatches and cJTAG for three decoder errors. The other 21 files passed every test. The reports claim “Speaks it” 19 times, “Speaks part of it” three times and “Not done” once. Those labels belong to the reports.

Every run sent three seeded contents from Sim pads to its named decoder. With an empty decoder directory, all 23 suites failed. Across the same 190 tests, 140 failed and 50 passed. The checks compare decoded content with expectations from the input cases, independently of the PIO and decoder output. The exceptions and limits below matter when interpreting those comparisons. Every test file includes a deliberate program fault and showed a mismatch. Each also refused a separate one-word fault I tried. Five of my faults failed directly at a decoder comparison (dsi, ir_sirc, pjdl, qi and stepper_motor). The rest failed a pad, timing, driver or peer check. A failing suite alone does not establish which check detected a fault.

The recorder logged **190 tests, 223 chip simulations and 55,620,948 chip clocks**. It reported zero differences and no excluded models. Nine test calls contributed no new simulation. Three caliper comparisons reused captures recorded under the pad tests, four rc_encode cases validated inputs, one Qi case checked lengths and errors, and one stepper_motor case checked encoding limits. The six expected failures are included in the 190.

All 23 branches descend from `6051781fcac273a38c239e579b31788640acaf34`. I checked the paths in branch history and the diff from that base. Each added only the four requested files. The registration checks passed, including both frozen hashes. Every assembled image has at most 32 words and every chip uses at most four machines. The SDK assembler comparison passed for every file. I counted paged or reloaded programs separately from simultaneous machines, and separate chips separately.

I found no replacement or patch of `mimic.model`, `store`, `isa`, `asm` or Sim internals in any test or driver. The benches drive inputs and read traces. CEC (38, 209), cJTAG (45), PJDL (23–28) and SDQ (29, 169) also read model pad outputs or enables for wiring. Caliper (165–167) copies samples and clears trace lists between timing chunks. CEC (239) temporarily lowers a driver buffer limit. Miller (93–94) assigns a word in a locally assembled faulty program. The replay plugin itself wraps model calls to record them.

## How to read the log

I used Python 3.12.14, pytest 8.4.2, sigrok-cli 0.7.2, libsigrok 0.5.2, libsigrokdecode runtime 0.5.3 and Verilator 5.049 devel (v5.048-166-ge965fb92d). `SIGROKDECODE_DIR` pointed to the unedited `decoders/` of libsigrokdecode `71f451443029322d57376214c330b518efd84f88`. With an empty directory the CLI listed no decoders. The remaining passing tests in those controls did not need the decoder.

I used a separate Git archive per branch. Times are wall seconds for the report's default command under concurrent load. Five commands included ten registration checks each, counted separately. Morse ran as a script calling four tests, also collected individually in replay. I ran the CEC and SIRC full-clock selections separately. The table gives their results alongside the default runs. Rates describe the demonstrated settings and timing checks at 40 MHz, with other clocks identified where relevant. Decoder observations are condensed excerpts, mostly hexadecimal.

Line references are one-based in `verif/heldout/runs3/<run>/test_<run>.py` unless marked otherwise. The waveform column traces acquisition through the decoder call. All use `sw/tests/sigrok.py` except SWIM, which packages the same input samples as a native session before invoking the CLI. The extra mutation column gives the source line in the PIO file and the next column the zero-based PC and encoded change. I assembled each variant outside the branch archives and verified exactly one changed word. I ran the original checks against it, stopping at the first failure. For the long EM4305 and Qi cases I used focused pytest selections with plain assertions for the recorded failures. The two corresponding full-file mutation runs hit my 450-second limit.

The tested rates and seeded decoder results matched the reports within the stated limits. I could not repeat two exploratory trials described below, and the Microwire test time differed.

I built `verif/replay` once from the shared sources. From each archive's `sw/` I ran `python3 -m pytest -q -p recorder` on that branch's test file, with the replay directory and current directory on `PYTHONPATH`, adding `tests` for helper imports. I supplied the simulator via `REPLAY_SIM` and a separate `REPLAY_LOG` per run. A tee preserved CLI stdout for inspection. Totals use the default test files only. A separate SIRC 40 MHz replay matched for one chip and 7,280,212 clocks. Replay compares driven levels, enables and host read data at the chip boundary.

## ac97

The 12.288 MHz bit clock and 48 kHz frame rate used **24.576 MHz** chips. At 40 MHz I saw the reported 10 MHz and 39,062.5 frames/s. Both passed the slot comparison. The report identifies the latter timing as outside the specification. The controller and codec ran in separate simulations.

## caliper

All three comparisons at lines 91–99 reached the strict distance xfail. For example, −86,354 and −82,426 counts imply about −4.2165 and −4.0247 inches. The judge gave `-11.95in` and `-15.8785in`. Changing the first count from 20,480 to 53,248 still gave `409.6mm` with the second held at −20,480. The SPI cross-check read both raw words. The broken program produced one measurement, but the original also failed the named distance comparison. I reproduced the optional normal interval at 40 MHz exactly.

## cjtag

The seven-change capture stayed in `FOUR_WIRE`, showed `SHIFT-IR` and `None`, then raised a base-two conversion error on `0b0NoneNone`. Lines 131–139 xfail that error. The successful IR and DR comparisons used the six-change diagnostic at lines 114–127. The test checks that both traces agree from activation onward. The missing-inversion control gets its decoder mismatch on that diagnostic.

## dsi

The decoder labelled the start `Startbit: 0` on all three frames. Lines 29–33 extract only data bytes. The separate edge check uses a high start cell. Both observations match the report.

## em4305

The successful command checks set `w_zero_on_min=14`. With the default minimum the first write lost bits and the Write word annotation. In a separate address 7 read, the pad check accepted `010011110001` and the decoder returned `01001111000`. The three scored writes included all bits.

## ir_rc6

At 40 MS/s I got all 66 bits, but only the last address and data labels (`CC`, `92`). The final header appeared twice. Lines 113–120 require the bits at this clock. The 576 kHz table runs also check the field labels and allow duplicate headers.

## lfast

The three controls passed at 5 Mbit/s with the test's assumed header `01` (line 21). The 320 MBaud text describes a decoded command. It does not measure a transmission at that rate.

## microwire

I reproduced the 11 run passes, ten registration passes and the data. The command took 162.063 seconds here versus the reported 75. The seeded read/write test ran at 250 kHz. The 5 MHz result comes from a separate transfer test.

## pjdl

The three seeded frames use a 1 µs preamble. For `00 ff 5a 81` I reproduced the missing first byte at 130 and 5 µs. I could not repeat the exploratory 3 µs trial through the submitted driver. Lines 27–28 of `driver.py` reject that value before transmission.

## qi

The three odd-length cases ended in `Checksum OK`. Lines 125–129 check the framed bytes and checksum status while leaving the description unchecked. The separate even-length case printed `20 e9 40` without `89`. Line 148 allows that omission. The listener and pad checks cover the complete packet.

## rc_encode

Shortening the sync loop at PIO line 20 left the symbol and Sync comparison at line 68 passing. The first sync low lasted 60,800 clocks instead of 99,200. Line 41 refused it.

## sae_j1850_vpw

Shortening the delay at PIO line 31 preserved all three decoded 1× frames including CRC. Line 67 measured a 4,000-clock pulse where it required 5,120.

## sdq

The expected traffic comes from the input images and blocks. Lines 17 and 96–97 reuse the driver's `crc8` for expected checksums. This is separate from the PIO and sigrok, but the test and host share a CRC calculation. I independently divided the seeded bit strings by the polynomial 0x131 and reproduced all six header and six data CRCs. The profile control decoded `aa` instead of `55`.

## seven_segment

Seeded comparisons cover 0–8 in both polarities. The exhaustive check at lines 86–95 requires the two mismatches `9 → q` and `9. → q.` in each polarity. They therefore count as passes.

## sle44xx

The decoder printed 256 or 125 processing clocks where the pad check counted 255 or 124 falling edges. Line 59 expects the extra count. The times were 5.08 and 2.46 ms. I also reproduced the separate 256-byte read from address zero.

## stepper_motor

Discarding direction produced negative positions. The second supplied fault shortened STEP high to 70 clocks without changing the rises. The decoder comparison passed and the pad assertion caught the short high (111–118). The last pulse has no following interval and is excluded from the expected annotations.

## usb_power_delivery

The submitted program produced the three reported Source Capabilities and GoodCRC pairs. The report also mentions an earlier one-unit low hold giving no decoder output. That earlier version was absent from the run, so I could not reproduce that historical result from the submission.

## What I did not check

I did not independently audit the specifications, establish maximum achievable rates, test physical devices or analog timing, compare internal RTL state, or verify task durations, source-reading history or other development history. I did not replay my added faults or all optional settings on Verilog.
