# Which chip would I send?

The [reader](compare.py) compares one circuit at a time against the
two references. The three columns in each group are different starting
placements. A request of 40% can start at 46% or 48%. The report shows
both the requested setting and the actual starting density. Use the
requested setting to reproduce a run.

The references use the completed short-path repair layouts. The new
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
python3 -B ../stage.py --variant d2 "$trial"
python3 -B qualify.py "$results" d2 "$trial" "$out" "$first" "$second" "$third"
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
python3 -B page.py "$results/mimic.pdf" --recommend D2 "$@"
python3 -B -m pytest -q check_compare.py
```

Change the recommendation to C2 for that circuit, or to candidate-A
to keep the reference. To inspect exploratory routes, use the three
corresponding files in [the routing notebook](../layout/evidence) with
`--preview` on both commands and `--recommend candidate-A` on the second.
The preview omits check marks and labels the new timing data preliminary.
