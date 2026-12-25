No, a stranger cannot reproduce every result on this installation. The quick checks work, but the decoder build lacks prerequisites and the board script checks lack MicroPython. Longer checks are in progress.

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
