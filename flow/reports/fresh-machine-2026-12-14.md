# A fresh Linux run of “Check it yourself” · 2026-12-14

**The one-minute route worked. The afternoon route failed in the local gate simulation.** The CAN test expected the chip to lose the right to send once. It recorded no loss. The same test passed on the Verilog.

I tested [the page at acf953a](https://github.com/Tor1121/mimic/blob/acf953a92dbecea2e78a0064aed8861a3582808d/docs/check-it-yourself.md) on Debian 13, x86-64. I started in an empty directory with a new home, a fresh Python environment and only `/usr/bin` and `/bin` behind it on the search path. I used no existing project tools or downloads.

Times are elapsed seconds, including startup. The full run and individual rows used separate clean clones of the same commit and the same new tools. They overlapped on four CPU cores. After a session interruption I also ran the remaining rows in a separate clone. **Extra** rows show follow-up tests with additional inputs or tools. The machine went offline during the full run, so its time is a lower bound. The individual gate run finished.

| Page row | Command or action | Seconds | What happened |
| --- | --- | ---: | --- |
| Browser | Open [Play](https://tor1121.github.io/mimic/play/), choose an example and press Run | 0.09 | Blocked by this machine's network before the page loaded. See A. |
| Before quick | `python3 -m pip install --no-cache-dir pytest` | 3.88 | Installed pytest 9.2.0 in a new Python 3.12.14 virtual environment. |
| A minute | `git clone https://github.com/Tor1121/mimic && cd mimic && python3 check.py quick` | 57.95 | As predicted, 2 passed, 0 failed, 1 left out. Six demos and 191 tests passed in 23 and 31 seconds. No Pico tools yet. |
| Before setup | `python3 -m pip install --no-cache-dir cmake` | 4.17 | Installed CMake 4.5.1. The system had Git 2.47.3, curl, tar, make and g++ 14.2. |
| An afternoon | `tools/setup_env.sh` | 65.30 | Installed the June 1 suite, cell files, assembler and both example sets. Used 2.59 GB on disk after unpacking. The suite download showed 680M. |
| Activate | `source ~/mimic-tools/env.sh` | 0.013 | Worked in Bash. Switched to Python 3.11.6, pytest 9.0.0, cocotb 2.1.0.dev0+41564633, Icarus 14.0 development, Verilator 5.049, Yosys 0.65+71 and SBY 0.65. |
| All | `python3 check.py` | ≥31,050 | Reached gate test 31 of 38. CAN had already failed at test 24. No final summary or exit code recovered. See D. |
| List | `python3 check.py --list` | 2.14 | Listed 12 checks, commands and estimates. Only missing requirements appear. See B. |
| Printed example | `python3 check.py quick` | 73.84 | 3 passed, 0 failed, 0 left out. The checks took 29, 35 and 9 seconds here versus 19, 22 and 3 in the example. |
| Pico programs | `python3 check.py pico` | 8.10 | 100 tests passed. I counted 34 programs in 24 official files and 22 in 11 third-party files using pioasm's JSON output. The word comparison leaves out the latter files. |
| Emulator | `python3 check.py emulator` | 0.05 | Left out, exit 1. See B. |
| Flip-flops | `python3 check.py lockstep` | 770.76 | All 8 passed. The random test compared 89,379 cycles across 20 seeds. |
| Latches | `make -C verif/lockstep STORAGE=latch` | 361.65 | All 8 passed with the cell model. Same random count. |
| Proofs | `python3 check.py formal` | 1,280.44 | Passed for all ten blocks. The seven `FATAL:` lines at the end came from deliberately broken copies. |
| Lint | `python3 check.py lint` | 2.41 | Passed with the Makefile's warning settings. |
| Chip pins | `python3 check.py chip` | 3,816.11 | All 38 passed through the pins. |
| Protocols | `python3 check.py software` | 6,111.77 | Both runs had 1,796 passes and 69 skips. See B. |
| Kernel ping | `python3 check.py linux` | 0.12 | Left out, exit 1. See B. |
| Physical layout | Fork and push for `gds` and `precheck` | — | Skipped. Hours of external build work. |
| Gates | `python3 check.py gates` | 24,764.30 | Failed on CAN, 37 of 38 passed. Exit 1 stopped the latch command. See D. |
| Routed circuit | `verif/equiv/run.sh /tmp/routed.v "$PDK_LIB"` | 279.41 | Passed with the two placeholders filled in. The comparison matched 5,345 inputs and 18,603 outputs. |
| FPGA simulation | `python3 check.py fpga` | 2,198.20 | All six tests passed without hardware. |
| Demo text and pictures | `python3 check.py demos` then `python3 check.py docs` | 44.97 + 87.64 | All six ran and 191 tests passed. |
| Document numbers | `python3 check.py docs` | 102.09 | 191 passed. The test does not count protocol families. |
| Browser examples | `web/build.py` then `node web/check.mjs` | 0.034 + 0.006 | Exit 126 and 127. See C. |
| Full fault sweep | `gh workflow run mutation.yaml -f n=2000` | — | Skipped. Hours on twelve machines. The 1,343 figure is historical. `python3 verif/mutation/mutate.py list` counts 1,817 candidates now. |
| One fault | `python3 verif/mutation/mutate.py one mimic_fifo.v:61:53` | 55.78 | `mimic_fifo.v:61:53 1'b0 -> 1'b1 -> lockstep` |
| Real Pico | `verif/silicon/pio_corner_cases.py` | — | Skipped. Needs a Pico running MicroPython. |
| Real FPGA and USB | Scripts in `sw/board/` | — | Skipped. Needs the board and host. The saved records were tested by `software`. |
| Held-out protocols | No repeat command | — | A one-time draw. No new round run. |
| Manufactured chip | No command | — | No physical chip to test. |
| **Extra** third-party words | `cd sw && PIO_EXAMPLES="$PIO_THIRD_PARTY" python3 -m pytest -q tests/test_asm_vs_pioasm.py` | 1.83 | 55 passed including local files. |
| **Extra** emulator | `python3 check.py emulator` with Node 22.16.0 and npm 10.9.2 | 111.41 | 3,000 random cases, 352,268 instructions, zero mismatches. No example run. |
| **Extra** protocols | `python3 check.py software` with sigrok-cli 0.7.2, decoders 0.5.3 and MicroPython 1.25.0 | ≈6,130 | Interrupted at 96%. A repeat of just the 68 affected cases passed in 265.20 s using `python3 -m pytest -q -rs` with their test IDs. |
| **Extra** replay | `make -C verif/replay` then `cd sw && python3 -m pytest -q -rs tests/test_replay.py` | 88.75 + 2.34 | All five passed including the previously skipped test. |
| **Extra** latch check | `make latches` after gate synthesis | 2.79 | Passed for 2,761 latches and 161 distinct enables. |
| **Extra** wrong gate | `python3 verif/equiv/plant.py /tmp/routed.v /tmp/wrong14.v` then `verif/equiv/run.sh /tmp/wrong14.v "$PDK_LIB" /tmp/wrong14` | 0.11 + 237.92 | Correctly failed on the copy. The two circuits gave 0 and 1 for `u_core.g_sm[0].u_fifo.mem[4][6].ff_d`. |
| **Extra** web shorthand | `python3 web/build.py` then `node web/check.mjs` with Node installed | 0.14 + 0.10 | Both failed. See C. |
| **Extra** [web instructions](../../web/README.md) | `mkdir /tmp/pyo && (cd /tmp/pyo && npm install pyodide@314.0.8)`<br>`python3 web/build.py /tmp/site --pyodide /tmp/pyo/node_modules/pyodide`<br>`node web/check.mjs /tmp/site` | 2.61 + 0.20 + 93.99 | All eight examples passed. |
| **Extra** local browser | Serve `/tmp/site` on loopback, choose `square` in Chromium and press Run | 9.25 | `Done: 237 clocks in 0.1 s.` No further request observed during Run. |

## What a reader would trip over, most serious first

1. **The local gate test fails after hours of work.** The ordinary Verilog passed `test.can_node`. The same test on the locally built gates failed at [line 1301](../../test/test.py#L1301) in three runs including the full command. All four acknowledgements arrived. The only difference in the printed state was `lost` (0 instead of 1). This does not establish a cause or a failure of the routed circuit. Add a warning to the row with the failing test, commit and simulator version. Keep the assertion. Because `make gl && make latches` stops at the first error, give `make latches` separately once the netlist exists.

2. **Running a check changes a tracked file.** In the scratch clones, `gates` wrote new statistics into `flow/reports/chip.stat`. The tracked copy has 29,158 cells. The local build reported 111,264. I restored the scratch copies. In `flow/gl_netlist.sh`, send both the `tee` and the following `grep` to `chip_gl.stat`, already ignored by `flow/reports/chip_*`. This also affects the all-in-one command. Local synthesis leaves out `MIMIC_SRAM_MACRO`, so it builds the memory out of individual cells. Use the routed build for physical counts.

3. **The afternoon row starts too late.** It assumes a clone, the repository root, Bash, x86-64 Linux, network access to GitHub and its release downloads, Git with sparse checkout, curl, tar with gzip, make, CMake and a C++ compiler. The script also uses `nproc`, `find` and ordinary shell utilities. Put the clone and `cd mimic` before both terminal options. On Debian, list `git curl tar gzip build-essential cmake coreutils findutils python3 python3-venv`. The 2.5 GB estimate is close to the final file size (2.51 GB), but setup also holds the archive during extraction. Say “allow at least 3.2 GB for setup, plus space for builds”. Run `source ~/mimic-tools/env.sh` in each new Bash session. Keep the default path or pass an absolute directory without spaces and source its own `env.sh`.

4. **A passing summary can leave out entire kinds of tests.** Setup fetches the third-party files but installs neither `sigrok-cli` nor `micropython`. I counted 59 sigrok skips (58 marked up front and one in `test_store_lookup.py`), nine MicroPython skips and one missing replay build. Add both packages and `make -C verif/replay` before `software`. Suggest `cd sw && python3 -m pytest -q -rs tests` for the reasons. A shallow clone can also skip a witness test that looks up a December commit. The automatic job's explicit check for sigrok skips covers `test_sigrok.py`, while other files also contain decoder tests. Narrow the sentence about that safeguard to the file it checks.

5. **Two checks cannot start after setup alone.** List Node 22 and npm for `emulator` and the web build, with registry access. For `linux`, list `ip`, `ping`, a usable `/dev/net/tun` and permission to create a TAP network device. The wrapper checks `sudo -n true` before trying. This host had `ip` but lacked `sudo`, `ping` and the device. Say that a single omitted check exits 1 when nothing runs, while omissions can coexist with exit 0 in a group.

6. **Neither web command is ready to paste.** The build script has no execute bit. It needs Python, an output directory and the Pyodide directory. The Node command defaults to looking in the current directory. Replace the shorthand with the three tested commands in the table, using an unused temporary directory. The published page needs access to its hosting domain for the initial download. The network error here says nothing about whether the public site works elsewhere.

7. **The local and automatic checks cover different inputs.** Show `python3 check.py pico` once to explain the short names. `PIOASM` points to the assembler, `PIO_EXAMPLES` to the official files and `PIO_THIRD_PARTY` to the other files. In `pico`, the behavior tests use the latter directory, but `test_asm_vs_pioasm.py` reads only local and `PIO_EXAMPLES` files. Add the extra third-party command above. Label `emulator` as 3,000 random cases locally. The workflow uses `make oracle CASES=10000 SEED=1` and separate example runs. The 10,000 figure belongs to that job. The local lockstep default is 20 seeds of 4,000 cycles before extra checks, versus 20 of 5,000 in that job.

8. **The routed file is missing from a clone.** Link the same commit's `gds` artifacts. I used the chip Verilog inside the `tt_submission/` directory of [this build](https://github.com/Tor1121/mimic/actions/runs/49179121327), saved as `/tmp/routed.v`. The workflow itself uses `final/nl/*.nl.v` from `GDS_logs`. Use `"$PDK_LIB"` for the second argument. The local `gates` output is a different circuit file. The printed comparison checks one pair only. Add the `plant.py` and second comparison commands above for the wrong-gate claim. Expect the second to exit 1 and identify a differing output.

9. **Version advice needs limits.** For quick, show a virtual environment and `python3 -m pip install pytest`. The package declares Python 3.9 or later. After sourcing, check `python3 -m pytest --version` because the suite takes precedence. `test/requirements.txt` lists pytest 8.4.2 and cocotb 2.0.1, which setup does not install. The workflow for lockstep uses Icarus 13.0, while the chip workflow installs the distribution's version. The setup and verification jobs use PDK commit `89d42ee6`, while the routed comparison fetches `e73adb40`. The two library files had identical SHA-256 hashes. Say which jobs pin which tools instead of claiming every version is fixed.

10. **Document tests do not count protocol families.** I could reconcile 35 by grouping repeated roles, counting DHT11 and AM2302 together and separating the two USB speeds (22 project families, nine additional official ones and four more external ones). The decoder table gives 24 after combining roles and excluding the logic analyser. These are manual counts. `test_docs.py` has no assertion for either total. Remove “and of protocols” from that row or add a test. The other three families on the protocols page have emulator comparisons only.

11. **The time estimates need a reference machine.** Software took 102 minutes alone and 108 minutes within the full run, against 23 listed. FPGA took 37 minutes against 15. Lockstep took about 13 minutes against five, formal 21 against two and chip 64 against ten. Gates ran for 6 h 53 min against 30 min. The standalone demos, docs, pico, emulator and lint times were 45, 102, 8, 111 and 2 seconds against 15, 25, 60, 60 and 5 listed. Say that the estimates vary with the computer and the checks that actually run. Add a note that deliberate faults in `formal` can print `FATAL` even on success.

## Exact output for the gaps

### A. Hosted page

Chromium stopped before a selection was possible.

```text
playwright._impl._errors.Error: Page.goto: net::ERR_TUNNEL_CONNECTION_FAILED at https://tor1121.github.io/mimic/play/
```

### B. Checks left out or partly run

These lines from `--list` explain the two individual results.

```text
emulator  1 min   The model does what an emulator of the real RP2040 does, on random programs  [not here: node, npm]
linux     20 s    The Linux kernel of this machine pings the model of the chip over Ethernet  [not here: sudo]

check     result      time  what it shows
emulator  LEFT OUT      0s  The model does what an emulator of the real RP2040 does, on random programs  (needs node, npm)

0 passed, 0 failed, 1 left out (left out is not passed: see --list for what each needs)

check     result      time  what it shows
linux     LEFT OUT      0s  The Linux kernel of this machine pings the model of the chip over Ethernet  (needs sudo)

0 passed, 0 failed, 1 left out (left out is not passed: see --list for what each needs)
```

The two software summaries are followed by the replay skip reason and the result for the 68 optional tests.

```text
1796 passed, 69 skipped in 6480.25s (1:48:00)
1796 passed, 69 skipped in 6109.04s (1:41:49)
SKIPPED [1] tests/test_replay.py:86: the replay simulation is not built (make -C verif/replay)
68 passed in 263.91s (0:04:23)
```

### C. Web commands

The first two lines came from the Bash timer. The remaining output is from explicitly invoking Python and installing Node before retrying.

```text
/tmp/base14: line 3: web/build.py: Permission denied
/tmp/base14: line 3: node: command not found
usage: build.py [-h] --pyodide PYODIDE out
build.py: error: the following arguments are required: out, --pyodide
node:internal/modules/esm/resolve:275
    throw new ERR_MODULE_NOT_FOUND(
          ^

Error [ERR_MODULE_NOT_FOUND]: Cannot find module '/tmp/extra14/mimic/pyodide/pyodide.mjs' imported from /tmp/extra14/mimic/web/check.mjs
    at finalizeResolution (node:internal/modules/esm/resolve:275:11)
    at moduleResolve (node:internal/modules/esm/resolve:860:10)
    at defaultResolve (node:internal/modules/esm/resolve:984:11)
    at ModuleLoader.defaultResolve (node:internal/modules/esm/loader:780:12)
    at #cachedDefaultResolve (node:internal/modules/esm/loader:704:25)
    at ModuleLoader.resolve (node:internal/modules/esm/loader:687:38)
    at ModuleLoader.getModuleJobForImport (node:internal/modules/esm/loader:305:38)
    at onImport.tracePromise.__proto__ (node:internal/modules/esm/loader:643:36)
    at TracingChannel.tracePromise (node:diagnostics_channel:344:14)
    at ModuleLoader.import (node:internal/modules/esm/loader:642:21) {
  code: 'ERR_MODULE_NOT_FOUND',
  url: 'file:///tmp/extra14/mimic/pyodide/pyodide.mjs'
}

Node.js v22.16.0
```

### D. Gate failure

The failing test and the final lines of `python3 check.py gates` are copied below. The intervening tests passed.

```text
30365822.02ns INFO     cocotb.regression                  running test.can_node (24/38)
                                                            The chip as a CAN node at
33720162.02ns WARNING  cocotb.task.Test can_node          {'acked': [True, True, True, True], 'bad': 1, 'lost': 0, 'own': 4}
                                                        assert {'acked': [True, True, True, True], 'bad': 1, 'lost': 0, 'own': 4} == {'acked': [True, True, True, True], 'bad': 1, 'lost': 1, 'own': 4}
                                                        Traceback (most recent call last):
                                                          File "/tmp/remain14/mimic/test/test.py", line 1301, in can_node
                                                            assert state == {"acked": [True] * 4, "lost": 1, "own": 4, "bad": 1}, state
                                                        AssertionError: {'acked': [True, True, True, True], 'bad': 1, 'lost': 0, 'own': 4}
                                                        assert {'acked': [True, True, True, True], 'bad': 1, 'lost': 0, 'own': 4} == {'acked': [True, True, True, True], 'bad': 1, 'lost': 1, 'own': 4}
33720162.02ns WARNING  cocotb.regression                  test.can_node failed
```

```text
                                                        ** TESTS=38 PASS=37 FAIL=1 SKIP=0                                         52984605.52       24496.03       2162.99  **
                                                        **********************************************************************************************************************
FST info: dumpfile tb.fst opened for output.
make[2]: *** [/tmp/dec14/mimic-tools/oss-cad-suite/lib/python3.11/site-packages/cocotb-2.1.0.dev0+41564633-py3.11-linux-x64.egg/cocotb_tools/makefiles/simulators/Makefile.icarus:67: results.xml] Error 1
make[2]: Leaving directory '/tmp/remain14/mimic/test'
make[1]: *** [/tmp/dec14/mimic-tools/oss-cad-suite/lib/python3.11/site-packages/cocotb-2.1.0.dev0+41564633-py3.11-linux-x64.egg/cocotb_tools/makefiles/Makefile.inc:17: sim] Error 2
make[1]: Leaving directory '/tmp/remain14/mimic/test'
make: *** [Makefile:46: gl] Error 2

check     result      time  what it shows
gates     FAIL      24763s  The same tests on a netlist of the process's cells, and every latch enable checked

0 passed, 1 failed, 0 left out
```

The same assertion appeared in `python3 check.py` before the connection was lost.

```text
                                                          File "/tmp/empty14/mimic/test/test.py", line 1301, in can_node
                                                            assert state == {"acked": [True] * 4, "lost": 1, "own": 4, "bad": 1}, state
                                                        AssertionError: {'acked': [True, True, True, True], 'bad': 1, 'lost': 0, 'own': 4}
                                                        assert {'acked': [True, True, True, True], 'bad': 1, 'lost': 0, 'own': 4} == {'acked': [True, True, True, True], 'bad': 1, 'lost': 1, 'own': 4}
33720162.02ns WARNING  cocotb.regression                  test.can_node failed
```
