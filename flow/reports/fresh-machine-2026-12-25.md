No, a stranger could not reproduce every result on this installation. All 11 requested groups reported a pass after setup, including all 66 RTL pin tests. Missing sigrok-cli, pinned decoders and MicroPython left 142 software tests unrun. The quick route worked as documented.

## Fresh checkout and setup

| Step and command | Seconds | Passed / failed / skipped | Evidence |
| --- | ---: | --- | --- |
| `git clone https://github.com/<owner>/mimic` | 4.86 | — | Full history, default tip 979dd1c1 |
| `cd mimic && git checkout --detach 49fe66de15e1633b7c4ee00e29d21606865d1d35` | 0.052 | — | Required pin. `git rev-parse HEAD:src` returned `b0841dcb7fb8258fb819c07806b8d01dd1a71741`, matching build 51821489180. |
| `cd sw && python3 examples/demos.py` | 20.73 | 6 / 0 / 0 | Six ok lines, about six seconds over the README estimate. |
| `python3 - < ../../uart.py` | 0.326 | — | README Python block verbatim. Inspected TX transitions in uart.vcd. |
| `cd .. && python3 -m venv ../mimic-venv` | 2.63 | — | Private environment created. |
| `source ../mimic-venv/bin/activate` | 0.005 | — | Activated in Bash. |
| `python3 -m pip install pytest` | 2.82 | — | Installed pytest 9.2.0. |
| `timeout 3h python3 check.py quick` | 59.64 | 2 / 0 / 1 | Six demos (26 s), 400 tests (33.03 s). Pico LEFT OUT, needs PIO_EXAMPLES and PIOASM. Matches the guide before setup. |
| `python3 check.py --list` | 0.645 | — | Listed all 12 groups. CAD tools and Pico paths missing before setup. |
| `autoreconf --version` | 0.002 each | — | Command missing twice, exit 127. |
| `mimic-venv/bin/python3 -m pip install cmake` from clone parent | 3.21 | — | Installed CMake 4.5.1 for the assembler build. |
| `npm install --prefix "$HOME/node" node@22` from clone parent | 8.54 | — | Node 22.24.0 selected with `export PATH="$HOME/node/node_modules/.bin:$PATH"` for web and group runs. |
| `tools/setup_env.sh` | 65.83 | — | Built pioasm, fetched the examples and wrote env.sh. Installed size 2.5 GiB. |
| `source ~/mimic-tools/env.sh` | 0.011 | — | Python changed from 3.12.14 to 3.11.6. |
| `python3 -m pytest --version` | 0.322 | — | pytest 9.0.0, as in the guide. |
| `make -C verif/replay` | 47.60 | — | Verilator built 10 modules. Checked that obj_dir/Vreplay_top exists and is executable. |
| `work=$(mktemp -d)` then `(cd "$work" && npm install pyodide@314.0.8)` | 2.91 | — | Three packages added. Time excludes temporary directory creation. |
| `python3 web/build.py "$work/site" --pyodide "$work/node_modules/pyodide"` | 0.214 | — | Page written. |
| `node web/check.mjs "$work/site"` | 90.69 | 8 / 0 / 0 | Eight ok lines, including all six demos. No live browser test. |

The test clone started in an empty directory with a new, empty HOME on x86-64 Debian 13. The preinstalled project tool bundle was outside the test environment. The report branch was a separate checkout. The clone URL has its owner removed. I inserted the detached checkout before running the README examples because the default tip differed. The UART block ran on standard input. TX went low at 10,626 ns, then sent the low bit first with bits 0 and 6 high, consistent with A.

Times measure the commands, excluding directory changes and log inspection. A dash means no test tally was emitted. Some setup steps and the web check overlapped. Each new Bash session for the groups activated the same private environment, selected Node 22 and sourced the newly built env.sh.

## Checks after setup

Each command ran at the pinned root with a three-hour limit. Counts here refer to runner groups. The evidence column gives the underlying results. Some groups ran concurrently on four shared CPUs, so elapsed seconds include contention. The guide's estimates are historical.

| Command | Seconds | Passed / failed / left out | Evidence and comparison |
| --- | ---: | --- | --- |
| `timeout 3h python3 check.py quick` | 128.34 | 3 / 0 / 0 | Six ok lines, 400 docs and 117 Pico tests passed. Within 1–3 minutes. |
| `timeout 3h python3 check.py lint` | 4.15 | 1 / 0 / 0 | Verilator processed 11 modules without diagnostics. Estimate 2 s. |
| `timeout 3h python3 check.py docs` | 78.05 | 1 / 0 / 0 | 400 passed, 0 failed, 0 skipped. Estimate 102 s. |
| `timeout 3h python3 check.py demos` | 41.10 | 1 / 0 / 0 | All six printed ok. Estimate 45 s. |
| `timeout 3h python3 check.py pico` | 8.37 | 1 / 0 / 0 | 117 passed, 0 failed, 0 skipped. Estimate 8 s. |
| `timeout 3h python3 check.py emulator` | 101.65 | 1 / 0 / 0 | Seed 1, 3,000 cases, 352,268 instructions compared, 0 mismatching cases. Estimate 111 s. |
| `timeout 3h python3 check.py lockstep` | 1,071.21 | 1 / 0 / 0 | 24 passed, no failures or skips. 20 seeds, 89,379 cycles compared in random lockstep. Estimate 13 min. |
| `timeout 3h python3 check.py formal` | 1,878.66 | 1 / 0 / 0 | 53 explicit SBY passes and six expected counterexamples. Estimate 21 min. |
| `timeout 3h python3 check.py chip` | 6,609.09 | 1 / 0 / 0 | Log and XML both show 66 passed, 0 failed, 0 skipped on RTL. Estimate 64 min. |
| `timeout 3h python3 check.py fpga` | 3,665.15 | 1 / 0 / 0 | XML and logs agree. Six tests at 24 MHz and three at 48 MHz, all passed without skips. Estimate 37 min. |
| `PYTEST_ADDOPTS=-rs timeout 3h python3 check.py software` | 9,442.75 | 1 / 0 / 0 | 3,270 passed, 142 skipped, 32 xfailed. Estimate 102 min. Added -rs to show reasons in the same run. |

## Failures and skips

The first setup diagnostic error was `autoreconf: command not found` (exit 127). Repeating `autoreconf --version` alone gave the same error. The installation also lacked autoconf, automake, libtoolize and pkg-config entries for libsigrok and glib-2.0. No sudo was available. I stopped the decoder instructions at the prerequisite check and continued independent checks. The zero-skip two-pass suite and pinned device replay remain unverified.

The software group printed 3,270 passed, 0 failed, 142 skipped and 32 xfailed. The 32 expected failures are separate from skips. Summing the counts on the pytest SKIPPED lines gives all 142.

| Tests | Reason printed |
| ---: | --- |
| 62 | `sigrok-cli is not installed` |
| 53 | `set MIMIC_DECODERS to the pinned decoders directory (docs/protocols.md)` |
| 27 | `micropython not installed` |

No unexpected test failure remained to rerun. I used the named groups in place of the unfiltered runner and duplicate Makefile targets. The Linux network examples lacked sudo, ping and /dev/net/tun. Local and routed gates, routed equivalence and workflow runs were excluded. Matching the source tree does not recheck the layout. No hardware, live page or external waveform viewer was tested.

## Additional commands from the two pages

| Command | Seconds | Passed / failed / skipped | Evidence |
| --- | ---: | --- | --- |
| `make synth` | 229.92 | — | Core area 3,014,214.978599 in the tool report. This regenerated tracked flow/reports/core.stat in the test clone. Restored it after inspection. |
| `(cd sw && python3 -m pytest -q tests/test_i2c.py)` | 21.11 | 9 / 0 / 0 | Separate controller tests. |
| `(cd sw && PIO_EXAMPLES="$PIO_THIRD_PARTY" python3 -m pytest -q tests/test_asm_vs_pioasm.py)` | 3.16 | 72 / 0 / 0 | Assembler word comparison. |
| `(cd verif/oracle && python3 differential.py --examples "$PIO_EXAMPLES" --cases 3400)` | 137.72 | — | 34 programs from 24 files, 609,513 instructions compared, zero mismatching cases. |
| `(cd verif/oracle && python3 differential.py --examples "$PIO_THIRD_PARTY" --cases 3000)` | 81.89 | — | 22 programs from 11 files, 500,226 instructions compared, zero mismatching cases. |
| `timeout 3h make -C verif/lockstep STORAGE=latch` | 636.97 | 24 / 0 / 0 | XML and log agree. Same 20 seeds and 89,379 random cycles as flip-flops. |

Emulator counts apply only to compared steps. In the random, official and third-party runs respectively, 1,666 / 2,840 / 2,443 cases reached the limit, 1,257 / 274 / 536 stopped at known differences, 49 / 102 / 1 ended in deadlock and 28 / 184 / 20 were starved. The harness reported its built-in out32 and exec16 corrections in all three runs.

Formal's six FAIL summaries were expected. The three injected output faults, the receiver and state machine boundary tasks, and the store comparison with a planted fault at 263:17 all produced counterexamples. The host control printed PASS before seven altered copies printed FATAL. The runner's final table reported one pass.
