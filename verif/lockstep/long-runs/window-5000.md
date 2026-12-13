# Lockstep on `hw/window` from seed 5000

Tested commit `18d749b85e8aa5fe753e5b38ff644a35c0cabf25`.

**No model/RTL mismatch in the completed ranges below.** The flip-flop runs covered 3,300,000 main-loop clocks and the latch runs covered 5,340,000. These counts exclude setup, drains, readback, directed tests and partially completed seeds. There is no divergent clock or state to reduce or attribute.

## Completed coverage

Each range gives inclusive loop seeds with all 20,000 iterations and any end-of-seed checks complete. Add the offset to get the actual random generator seed. A check mark means the whole test passed, including its final coverage assertions.

| Test | Target seeds per mode | RNG offset | Flip-flops | IHP latches |
| --- | ---: | ---: | --- | --- |
| `random_lockstep` | 200 | +0 | 5000–5043 | 5000–5057 |
| `linked_pipelines` | 100 | +1000 | 5000–5035 | 5000–5061 |
| `store_under_load` | 100 | +2000 | 5000–5030 | 5000–5046 |
| `store_looks_words_up` | 50 | +7000 | 5000–5024 | 5000–5049 ✓ |
| `store_written_at_addresses` | 50 | +9000 | 5000–5028 | 5000–5049 ✓ |

The three other tests passed in both modes. `reset_state` checked reset and probed all 128 addresses. `store_stream_in_to_its_last_word` used its own seed 4242 and the engine took 90 words. `store_write_then_question` passed the idle, host, rearm and page cases. Both regressions in `long_run_finds.py` also passed in both modes.

A separate short `store_under_load` run with `SEEDS=4` exercised loop seeds 5000–5001 in each mode. Both completed the comparisons and memory readbacks, then failed the aggregate event check. Each counted one `macro: look` and zero `engine: look_tx` events against a requirement of more than 20 each. This measures stimulus coverage. Neither side produced a conflicting value. The table counts those seeds only once.

## Reproduction

From the repository root with the tool environment loaded and `PDK_CELLS` set to the IHP Verilog models, the suite commands are

```sh
make -C verif/lockstep SEED0=5000 SEEDS=200 CYCLES=20000
make -C verif/lockstep SEED0=5000 SEEDS=200 CYCLES=20000 STORAGE=latch
```

I used Icarus 14.0 (c7530dbcc), cocotb 2.1.0.dev0+41564633, Python 3.11.6 and IHP Open PDK `e73adb404573` with functional cell models. I started both suites, then split the work by test with `COCOTB_TEST_FILTER` in separate simulations. A temporary Python module logged the seed loop boundaries while yielding the original range in order. The RTL, model, stimuli and checks were unchanged. Store memory persisted between seeds within each test.

## What I did not check

Seeds after the reported endpoints and final assertions on unfinished tests remain unchecked. I did not verify store contents carried between different tests in one uninterrupted simulation, physical latch timing, or whether the model and RTL share a specification error.
