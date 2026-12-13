# Lockstep on `hw/window` from seed 5000

**All eight tests passed in both storage modes at `18d749b85e8aa5fe753e5b38ff644a35c0cabf25`.** The model and RTL agreed through 10,951,479 compared clocks per mode, 21,902,958 in total. No seed produced a divergent clock or state, so there was no failing sequence to minimize or fault to attribute.

## Completed runs

The table applies to both flip-flops and functional IHP latches. All ranges are inclusive. The harness uses the loop seed directly for random lockstep and adds a test-specific offset in four other tests.

| Test | Loop seeds | Generator seeds | Compared clocks per mode |
| --- | --- | --- | ---: |
| `reset_state` | — | — | 128 |
| `random_lockstep` | 5000–5199 | 5000–5199 | 4,093,922 |
| `linked_pipelines` | 5000–5099 | 6000–6099 | 2,008,417 |
| `store_under_load` | 5000–5099 | 7000–7099 | 2,432,400 |
| `store_stream_in_to_its_last_word` | — | 4242 (fixed) | 846 |
| `store_looks_words_up` | 5000–5049 | 12000–12049 | 1,207,700 |
| `store_written_at_addresses` | 5000–5049 | 14000–14049 | 1,207,850 |
| `store_write_then_question` | — | — | 216 |

Each mode ran 500 seeded cases at 20,000 main-loop clocks each. The table counts `Lockstep.step` calls, including setup, drains, memory readback and directed cases. For a test started at time zero, I subtracted the initial 61 ns and 80 ns per additional reset from its simulated duration and divided by the 20 ns clock period. The random test's own counter also reported 4,093,922. Repeats and the two earlier regressions are excluded.

## Coverage and follow-up

The seeded runs had identical event summaries in both modes. Per mode, links moved 65,675 words and yielded to the host on 26,092 clocks. The store completed 10,318 swaps under load. The addressed-write test exercised 799 program writes at the host pointer. The directed stream test took all 90 words, and the write-then-question test passed the idle, host, page and rearm cases.

A separate short `store_under_load` run with `SEEDS=4` exercised loop seeds 5000–5001. In both modes the comparisons and memory readbacks completed, then the final coverage assertion failed. There was one `macro: look` and no `engine: look_tx` event. The test requires more than 20 of each. The requested 100-seed runs recorded 1,972 and 1,803 respectively and passed. The short run exposed insufficient event coverage, with no disagreement between the model and RTL.

Both tests in `long_run_finds.py` passed in both modes, covering a page request when side-set moves and a pending second half after Manchester coding is switched off.

## Reproduction

From the repository root with `PDK_CELLS` pointing to the IHP cell Verilog directory, the suite commands are

```sh
make -C verif/lockstep SEED0=5000 SEEDS=200 CYCLES=20000
make -C verif/lockstep SEED0=5000 SEEDS=200 CYCLES=20000 STORAGE=latch
```

I used Icarus 14.0 (c7530dbcc), cocotb 2.1.0.dev0+41564633, Python 3.11.6 and IHP Open PDK `e73adb404573`. The simulations ran in a temporary export of the tested commit. I started both suites, then ran the long tests separately with `COCOTB_TEST_FILTER` to cover all tests in parallel. A temporary Python module logged seed boundaries while yielding the original sequence. I verified the exported source files against the checkout and checked the completed seed lists and simulator results.

Store memory persists across resets. To check carryover between tests, I also ran the unfiltered suite in file order with `SEED0=5000 SEEDS=20 CYCLES=20000`. All eight tests passed together in each mode.

## What I did not check

I did not run all eight tests in a single uninterrupted simulation at `SEEDS=200`. The full ranges preserved memory across seeds within each test. I did not check seeds beyond the listed ranges, physical latch timing, gate-level behavior or specification errors shared by the model and RTL.
