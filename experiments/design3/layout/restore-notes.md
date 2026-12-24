# Checking timing reports after download

## 22 December, 14:37 UTC. Plan before changing the reader

1. Check the digest of `final/metrics.json` against the original
   manifest. For each corner compare setup, hold, all six counters and
   the total number of unannotated drivers with the STA state and
   the final metrics. Keep negative slack and nonzero error counts
   visible. Qualification remains a separate decision.
2. Preserve the detailed report checks when the reports exist. Test
   the early archive format with damaged copies of each source. A
   partially missing set of detailed reports must fail. Keep failed
   runs openable for diagnostics.
3. Restore the B1 50% and C2 40% downloads into separate scratch
   directories from the already prepared inputs. Compare the results
   with the earlier measurements. No new placement or routing.

The old reader compared the hashes in `corners.json` to the STA
state and netlist. Without the annotation logs, a summary field such
as typical hold could still be wrong. The two early downloads have
no annotation logs or per-corner worst-slack summaries. Both retain
the numeric values and the original final metrics digest.

## Attempts

1. Before changing `restore.py`, a new test added 1 ns to typical
   hold in a synthetic early summary, leaving the STA state, hashes
   and final metrics untouched. The expected rejection failed. One
   failed, 77 deselected. The reader had accepted the changed value.
2. Added the manifest check and a three-way comparison at each
   corner. The count of all unannotated drivers must equal the
   unused clock outputs plus the unconnected enable input. Kept the
   existing checks on driver names when detailed reports survive.
   Require all nine files if any detailed report is present. The
   synthetic cases change the summary, final metrics, STA state and
   individual reports, including changes followed by a fresh digest.
3. The updated reader and dependent fixtures passed 97 cases in
   90.53 seconds under pytest. This includes one mutation per corner
   per summary field, missing and partial reports, malformed numbers,
   unchanged optional header recovery, guide checks and the stopped
   run path. Run in this directory with Python 3.11 and pytest.

   ```sh
   python3 -B -m pytest -q -p no:cacheprovider check_restore.py check_explore.py check_headers.py
   ```
4. B1 50% restored on the first attempt. Its record matched the
   previous one exactly. The C2 scratch copy then failed before
   restoration on unreadable, container-generated `__pycache__`
   bytecode from an earlier header recovery. A second scratch copy
   omitted that cache only. The indexed source and the archived
   reports remained unchanged.
5. The second C2 copy restored successfully. The six original views
   (`def`, `nl`, `gds`, `lef`, `odb`, `sdc`) matched the previous
   digests. The earlier record included three generated views
   (`pnl`, `vh`, `json_h`) missing from the original database download.
   Omitting just those three digest entries from the previous record
   gave an exact match.

## Original archive checks

| Run | Requested density | Initial density | Worst setup (ns) | Worst hold (ns) |
| --- | ---: | ---: | ---: | ---: |
| B1 | 50% | 50% | +1.1147190153120854 | +0.1742180893305455 |
| C2 | 40% | 48% | +1.3559305173561726 | +0.18476332098358214 |

Both archives report 16 unannotated drivers per corner, consistent
with 15 unused clock outputs and the unconnected enable input. The
filtered counts were zero at all three corners. The early downloads
lack the individual driver names needed to repeat that filtering.
This verifies the saved measurements and their provenance. It does
not repeat signoff.

For each run start with a fresh copy of the prepared inputs, before
any header recovery. Point the arguments at the unpacked downloads.
The C2 check also supplied the paths archive.

```sh
python3 -B restore.py "$B1_WORK" "$B1_REPORTS" "$B1_PHYSICAL" --database "$B1_DATABASE"
python3 -B restore.py "$C2_WORK" "$C2_REPORTS" "$C2_PHYSICAL" --database "$C2_DATABASE" --paths "$C2_PATHS"
```

| Run | SHA-256 of `final/metrics.json` | SHA-256 of `evidence/verified.json` |
| --- | --- | --- |
| B1 | `f4ec0221471fa9cebb5a88d63bb0bd7117da35f6e23a287b7e8053bd74a916b3` | `3522f7cfcea44ff5ac9ef52774a647003d44c9ea3c456e6d7f9d2425418dcac4` |
| C2 | `d626920b9abfdb596e54750eaf7084b8266d75c85702d482a262c3840c1174ee` | `557668bc9a0d2e2ff5be7cd7e9316a109cbaa3716e0ccbe27fc0879cd835049f` |
