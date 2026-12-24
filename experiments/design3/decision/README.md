# Which chip would I send?

The [reader](compare.py) compares one circuit at a time against the
two references. Each timing row identifies one placement and its
LibreLane version. A request of 40% can start at 46% or 48%. The report shows
both the requested setting and the actual starting density. Use the
requested setting to reproduce a run.

The references use the completed historical 3.1.0rc1 short-path
repair layouts. Only 3.1.0.dev4 using its selected PDK and the unmodified
SRAM LEF can qualify a new circuit. The new
circuit must pass [the same numerical thresholds and final checks](../layout)
on the layouts being recommended. A positive initial route or a later
improvement with incomplete checks can appear only as a preview.
The reader pins the saved measurements and the RTL that produced them.
It uses the minimum setup and hold values across all three process
corners before rounding. The two minima can come from different
placements. Within a qualifying design, prefer the placement with
the most hold margin, using setup as a tie breaker.

| Group | Pinned revision | Source |
| --- | --- | --- |
| main | `6034bc5cc17e9226092f7fc50cb24db48e83c659` | `63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb` |
| candidate-A | `773f7fb7de14f41ede6586c1e976e08766734a80` | `9ee3be291a15e3c1265f8ba729b41dde86263eca` |
| new circuit | This experiment | [Staged source IDs](../identity.json) |

## Regenerate

To make the decision from raw data, prepare the ten [digital check
folders](../checks) and one folder per [post-layout collection](../layout).
The first command uses a fresh staging. The second rereads every job,
creates a certificate per layout and compares the qualifying group
against both frozen references. The output directory must be new.

```sh
python3 -B ../stage.py --variant e1 "$trial"
python3 -B qualify.py "$results" e1 "$trial" "$out" "$first" "$second" "$third"
python3 -B -m pytest -q check_*.py
```

The decision lists the selected layout, all the individual certificates,
and SHA-256 digests of the digital record, layout records and figures.
Extra completed placements may follow the third argument for layouts.
The reader never selects across two variants, duplicate placements or
incomplete plans. Failed attempts remain in the notebook.

### Render the page from the certificates

Run in this directory with a full Git history containing both pinned
objects and three JSON certificates for the **same circuit**. Use
Python 3.11 or later. The PDF generator uses ReportLab and the regular
and bold Noto Sans fonts installed under `/usr/share/fonts/truetype/noto`.
All page content comes from local files. The JSON retains the numerical
precision and source hashes used for the decision.

```sh
set -- "$results/a.json" "$results/b.json" "$results/c.json"
python3 -B compare.py "$@" > "$results/figures.json"
python3 -B page.py "$results/mimic.pdf" --recommend E1 "$@"
python3 -B -m pytest -q check_compare.py
```

Change the recommendation to C2 for a qualifying fallback. To
inspect exploratory routes, use the three
corresponding files in [the routing notebook](../layout/evidence) with
`--preview` on both commands and `--recommend candidate-A` on the second.
The preview makes no submission choice. It separates every rc1 timing
row from dev4. For offline inspection of fully checked rc1 archives,
both `layout/certify.py` and `layout/assess.py` need `--historical`.
The qualification command always requires three checked dev4 placements
of one circuit and rejects a mixture of toolchains.

The comparison recomputes [the board totals](../pico/measured) from
the complete row ledger. It retains the timing calibration controls,
reports the 736 individual observations and shows the totals including
300 results inferred from an older aggregate. The unattended row counts differences in
supported programs only. The separate measurement table gives the
counts for host activity, reserved words and oversized pin widths.
The numerical companion includes the SHA-256 of the exact ledger.

To regenerate the [searchable ledger](../measured/pico.html)
from the same input, run the commands below here. The browser check
uses Python Playwright with Chromium in offline mode. It exercises
each profile, checks both inclusion rules for inferred results, and
compares the complete TSV download byte for byte with the input.

```sh
python3 -B board.py --current "$out/pico.html"
cmp "$out/pico.html" ../measured/pico.html
python3 -B current_browser.py --html "$out/pico.html" --chromium /usr/bin/chromium

# Reproduce the snapshot before D3Y, unchanged.
python3 -B board.py "$out/readings.html"
cmp "$out/readings.html" ../measured/readings.html
python3 -B browser.py --html "$out/readings.html" --chromium /usr/bin/chromium
```

### While the dev4 clock trials are running

The [interim sheet](progress.py) reads the same six archived
reference layouts and the complete measurement ledger. It
also verifies the [local routing measurements](../layout/routing)
at 49%. The four clock rows share one input placement.
The grouped Metal1 trial stopped at the first clock in the
repair list. The [seven-sink trial](../layout/routing#what-did-the-seven-sink-pilot-measure)
passed that guard. Its two rows in amber show the extracted
timing after repair and the change from the first extraction.
The historical deltas cover the later hold pass. The dev4
numbers are from a rejected layout. They stay outside the
selection groups. No final DEF exists for the 13 overlap
entries. The early geometry check only explains those markers.
The hosted marker count uses the last complete
iteration at the time of the stop. The sheet leaves missing
measurements as dashes and cannot issue a certificate.

```sh
python3 -B progress.py review.pdf --as-of 2026-12-23
```

Add `--work "$work"` for extracted timing from that local
placement. With `--probe` the reader accepts only the first
detailed route, before repair. The page never compares
different stages. It uses the raw temporary reports if saved,
and validates the same clock settings as the comparison
reader. Generate the decision page from certificates once a
circuit has three qualifying placements.
