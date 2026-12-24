# E1 handover · 24 December 2026

**No new layout started.** The one extra 49% pilot is still unused.
The requested tool is now **LibreLane 3.1.0**. Do not launch rc1 or
another dev4 layout. Work on a separate branch. Leave `exp/design3`
and draft #159 alone. No merge, changes to `src/`, changes to existing
tests, reductions in checks or other densities.

The source for this handover is `d5e4eff66e3859c11a674298237f89ad3af02116`.
The handover adds this file only. The [ledger](codex-experiment-3.md)
has the earlier attempts. The
[rc1 report](../experiments/design3/layout/rc1/README.md) covers the
first failed layout. This page supersedes its pending status.

## Stop point · 05:15 UTC

**The rc1 connectivity test passed. The comparison job failed.
The 3.1.0 compatibility check was skipped.** Run 51514381403,
job 159203123368, is finished. The job ran 32 passing checks,
replayed three original archives and produced `CONNECTED rc1`.
Both the earlier export and the fresh read found 43,356 nets
connected directly and 527 connected through continuous pin
metal. That accounts for all 43,883 guided nets with zero
unresolved and zero missed contacts. There are 536 pin links.
518 of the 527 had two groups and nine had three.

```text
receipt/saved/witness.json.gz receipt/rc1/witness.json.gz differ: byte 10, line 1
```

Byte 10 is the gzip OS header field. The two `pins.json` files
compared equal, including the SHA-256 of the canonical witness
data (`f0ab6d9a689323a932c2b9ae992ef97d9b44267f50e19dfd2c5626fafa33875b`).
The path inventory hash was
`b71a81fdd2f56c784498cb0b3c340421a3d4c64a79646e36bad8f7379501e08a` in both reads.
No direct comparison of the decompressed files has run yet.
Do that first. Repeating the old compressed-byte comparison in
`.github/workflows/design3.yaml` will hit the same stop. Keep
ZIP integrity checks and compare the decompressed contents of
both witness pairs, with `gzip -t` first.

### Next command on the continuation branch

Use a full checkout containing this handover, from its root, with
Python 3.11, PyYAML, pytest, an authenticated `gh` with Actions read
access, Bash, unzip and Docker. The commands use a new scratch
directory and never run placement, track assignment or detailed
routing. No changes to the frozen checkout are needed.

```sh
set -euo pipefail
git merge-base --is-ancestor d5e4eff66e3859c11a674298237f89ad3af02116 HEAD
root=$PWD
lab=$root/experiments/design3/layout
GH_REPO=$(gh repo view --json nameWithOwner -q .nameWithOwner)
export GH_REPO
work=$(mktemp -d)
echo "$work"
git show 33cdce2e3d9819edf98f3d61df03607b8c1d1d65:verif/layout/obstacle.py >"$work/obstacle.py"
(cd "$lab" && python3 -B -m pytest -q --tb=short check_rc1_*.py)
cd "$work"
python3 -B "$lab/rc1/inspect_stop.py" saved --fetch --planner obstacle.py
python3 -B "$lab/rc1/review_guides.py" --fetch
python3 -B "$lab/guides/stage.py" obstacle.py preserved
python3 -B "$lab/guides/stage.py" obstacle.py preserved --check
gh api 'repos/{owner}/{repo}/actions/artifacts/17739940722/zip' >paths.zip
echo 'c19f95a4988fbd191efb11e251e01f0333d79900e1c920d7dbbdd1780ca5174e  paths.zip' | sha256sum -c -
unzip -q paths.zip -d receipt
gzip -t receipt/{saved,rc1}/witness.json.gz
cmp receipt/{saved,rc1}/pins.json
cmp <(gzip -dc receipt/saved/witness.json.gz) <(gzip -dc receipt/rc1/witness.json.gz)
grep -Fx 'CONNECTED rc1' receipt/rc1/log
PYTHONPATH="$lab/rc1" python3 -B - <<'PY'
from pathlib import Path
from all_guides import digest
import gzip, json
for folder in ("saved","rc1"):
    p = Path("receipt")/folder
    data = json.loads(gzip.decompress((p/"witness.json.gz").read_bytes()))
    assert digest(data) == "f0ab6d9a689323a932c2b9ae992ef97d9b44267f50e19dfd2c5626fafa33875b"
    assert len(data) == 527
PY
bash "$lab/rc1/paths.sh" release
grep -Fx 'CONNECTED final' receipt/release/log
for f in projected.json pins.json
do
    cmp "receipt/rc1/$f" "receipt/release/$f"
done
for f in paths witness unresolved
do
    gzip -t "receipt/rc1/$f.json.gz" "receipt/release/$f.json.gz"
    cmp <(gzip -dc "receipt/rc1/$f.json.gz") <(gzip -dc "receipt/release/$f.json.gz")
done
PYTHONPATH="$lab/rc1" python3 -B - <<'PY'
import gzip
from pathlib import Path
from pin_paths import certify
for name in ("rc1","release"):
    result = certify(Path("receipt")/name, Path("verified")/name)
    assert gzip.decompress((Path("receipt")/name/"witness.json.gz").read_bytes()) == gzip.decompress((Path("verified")/name/"witness.json.gz").read_bytes())
    assert result["unresolved"] == 0
    assert result["direct"] + result["through_pin"] == 43883
PY
```

A pass requires all 43,883 guided nets connected, all 145,363
contacts present, zero unresolved groups and zero disallowed spans.
No signal routing on Metal1. All 110 protected nets must be
unchanged. On the saved copy the release must move exactly two
short links on the first invocation and zero on the second.
Both databases must reproduce the same complete net and guide
inventory, every selected path, and every physical pin witness.
A tool error, missing result or mismatch means stop before a layout.
Do not exempt the 527 nets or substitute an unrestricted box graph.


## What is frozen

* E1 leads and C2 is the fallback. Stage with
  `python3 -B experiments/design3/stage.py /absolute/new/path --variant e1`.
  The staged tree is `7b1f0c7a9351f63507c05f35999b32d04a915a90`.
  Its `src/` tree is `7239f6f45000627f9e97f9d0e987a4254d120329`.
  The branch checkout by itself is not the staged layout.
* On the [measurement record](../experiments/design3/pico/measured/),
  E1 matches 1,011 of 1,036 rows. The differences are 23 unsupported
  widths and two host restarts. Keep IRQ WAIT's single side-set
  assertion. [Fair paging](../experiments/design3/fair/) has a
  quiet-host bound of 397 clocks through release. The combined
  interface demonstration overlaps transmission for 78 clocks.
* Nothing qualifies for submission yet. Require all checks at three
  densities of one build with at least +0.50 ns setup and +0.15 ns
  hold at every corner. Prefer +0.30 ns hold. Keep positive-slack
  exploratory results separately. Only the one 49% trial is in scope.
  The eventual comparison against candidate-A and main is pending.

## Layout outcomes and failed approaches

### 3.1.0rc1 · run 51494483092 · job 159137994664

Frozen E1, 49% requested and initial, 65.52% last placement target.
The first attempt used main's layout support at
`b28388b3b1e3d49fcabc32c83ba64a982abfddc4` with no guide pass.
The stripe extension and SRAM grid check passed with zero errors
on VPWR and VGND. Global routing took 413.383 s. Metal3 demand was
219,746 / 243,591 (90.21%), with 7,964 overflow and 8,161 overall.
Metal1 signal demand and capacity were both zero. The build ran
1,069 seconds, or 20 min 43 s including setup and uploads.

```text
[DRT-0218] Guide is not connected to design for net _16068_
```

This was the probe's first detailed route. There is no completed
routing error count, no extraction before or after repair, no setup,
hold or signed skews at any corner, no repair list and no final GDS
or SPEF. The saved DEF, ODB, netlists and SDC are inputs to repair.
The ODB SHA-256 is
`ca8773a3fb0799480705f87748bca92741fdbedbd142a02e528c633b1b28ee45`.

### 3.1.0.dev4 · separate evidence

* Run 51454922147 ended on its own at the 337-minute limit in
  `Project.RepairRouting`. Collection raised
  `ValueError: Incomplete project-repairrouting`. Grid passed.
  Global routing took 375.203 s with Metal3 at 94.58%, 9,518
  excess on Metal3 and 9,737 overall. After resizing the last
  call was 95.25%, 10,116 and 10,414 respectively. The first
  detailed route finished iterations 0–37, totalling 17,347 s.
  The last complete count was 2,524 markers. Iteration 38 was
  open. No extracted timing. The saved-guide estimate of
  +1.159801 ns setup and +0.144320 ns hold cannot qualify a layout.
  See the [readback](../experiments/design3/layout/routing/e1-49-hosted-groups8-s7-readback.json).
* Run 51417143192 used Metal1 for signals. Even with zero final
  router markers, +0.027377 ns setup and +0.243365 ns hold, it
  failed physical checks including 233,706 Metal1 spacing errors.
  Do not repeat that approach or infer signoff from zero markers.

### What the guide checks found

1. Run 51507497893 verified 43,886 nets and 514,833 guides.
   The exact original `verif/layout/obstacle.py` from
   `33cdce2e3d9819edf98f3d61df03607b8c1d1d65` stopped at line
   141 with `ValueError: a special net or a pin would be disturbed`.
   It never reached `sideways`. Run 51508285282 reproduced both
   the native DRT-0218 on the untouched input and that planner stop.
2. The only offending net was `net16502`. Three guides reached
   inside the inset, with an SRAM `A_DIN[4]` terminal on the rim.
   Use the existing [preserve entry point](../experiments/design3/layout/guides/README.md).
   It keeps all 110 protected nets intact and refuses deep supply
   crossings. It retains the original rc1 lookup
   `block.getDb().getTech()`. Do not copy the dev4 lookup or
   delete the guard. Overlay SHA-256 is
   `c20a00686ac31f416b3fc328b65fe8664f3e133f8a7a28584819546c2fc3ddbb`.
3. Run 51508613501 changed only `_16068_` and `net16912`.
   The former has 97 guides instead of 95. The previous short
   horizontal Metal2 link moved to Metal3 with two vias. The
   native reader accepted all 514,836 guides. The strictly
   box-by-box test still flagged 57 unchanged nets and failed.
   Every guided pin had contact.
4. Run 51512647554 exported the native preferred-direction paths
   in memory. All original 59 flagged nets and the protected SRAM
   input had a single component. The span-only graph found 43,356
   connected nets and 527 others. There were 367,939 spans, zero
   illegal spans and zero uncovered pins. It stopped with
   `ValueError: Incomplete preferred-direction guide graph`.
   A pin can meet multiple groups. Never connect groups merely
   because they touch, have the same pin name or share a corner.
5. Run 51514381403 uses [pin_paths.py](../experiments/design3/layout/rc1/pin_paths.py)
   to require a continuous piece of the same terminal on the same
   layer, with positive contact to both groups. The archive replay
   passed on all 527. Each of the 43,883 guided nets must have one
   path through its pins. There are 43,217 signals, 666 clocks and
   145,363 guided terminals. Only two separate supplies and one net
   with fewer than two terminals lack guides. These checks never
   call track assignment or detailed routing.

## Additional verification

* Run 51507497893's independent readback passed the layout suites
  (24, 43 and 43 checks) and 1,192 experiment checks. Run
  51512647554 also reproduced all three archived rc1 inspections.
* The unchanged host test failed in jobs 159197498528 and
  159203122507. Both passed 5/5 with IPv6 off. With seven
  extra IPv6 packets each answered requests 1, 3, 4 and 5 of 5.
  The first replies took 1,466 ms and 1,092 ms. Earlier runs
  passed. Preserve these failures. No cause was proved and no
  test or circuit change was made. Do not claim green CI.
* CI snapshot at 05:15:32 UTC on `d5e4eff6`. Docs 51514381437
  passed and GDS 51514381423 was skipped. The two regular tests
  in 51514381400 were in progress. In 51514381515, Linux failed
  as above and FPGA, replay, lockstep, formal and software were
  in progress. Check `gh run view 51514381400` and
  `gh run view 51514381515` for later results. These pre-existing
  checks are independent of the stopped guide job.

## Settings for the unused pilot

* Use 3.1.0 with its own selected kit `e73adb4045731ddec21634146d536380057f6a26`.
  The release manifest is
  `ghcr.io/librelane/librelane@sha256:7ef59cbef9f3285e519f94ae394147614e0cdf10c65f0b9635d98be2860e0830`.
  Check `lln-26.4.post5`. The reference for the release defaults
  is main's successful run 51454031363 at the same support revision.
  Its +0.892 ns slow setup, +0.178 ns fast hold and zero routing errors
  belong to main. E1 has no 3.1.0 layout result.
* Keep the main repair policy, native timing log, half clock spacing,
  automatic grouping, 20.833333 ns clock, 49% initial placement,
  five router threads, 50 global overflow iterations, 60 detailed
  iterations, Metal2–4 for signals, six antenna repair iterations and
  15% margin. Leave clock overrides unset. The release uses its own
  default detailed seed of −1 and has a separate post-route antenna
  step. Record counts before and after that step. Keep the step on.
* Keep the SRAM check-only LEF in the three build checks as on main,
  stripe extension before the grid check, both rail reports, routing
  and electrical checks, latch audit, extraction, DRC, antenna, LVS,
  precheck, equivalence and gate tests. No dev4 timing recorder.
  Insert the same protected guide pass before both detailed routes,
  including after any incremental global rerouting. Cover the branch
  with no timing repairs too. Do not import the older plugin wholesale.
  Its `reserve=True` changes the repair policy. Keep the internal
  signal guard that rejects clock nets.
* Retain the final DEF, GDS, netlists, SDC and SPEF, the ODB, LEF,
  resolved configuration, both guide receipts, reports and hashes.
  Run the [separate dev4 recheck](../experiments/design3/layout/rc1/recheck.sh)
  on a finished layout with the original LEF and dev4 kit, reloading
  the DEF. Require the grid, IR drop, extraction, LVS and feedback
  geometry checks to pass. A diagnostic recheck cannot certify a
  failing native layout. A recheck supplies no new timing.
* Record every attempt and failure. Compare all three corners before
  and after repair, setup, hold and both signed skews, routing errors,
  Metal3 resource, demand and overflow, and elapsed times against
  the stopped first attempt. Keep each tool version separate and
  distinguish missing measurements from a zero count.

## Recovered working drafts

No unpushed layout, local-only design database, measurement file
or PDK installation needs copying. All persistent results were
pushed earlier or are listed below. The only unpublished implementation
work was a **draft** for staging, measuring and rechecking the release
pilot. It is preserved as text at the end of this file. No part of
that patch is installed by the handover commit.

To recover the draft in a **disposable checkout on your own branch**
based on this handover, use the following commands. The first pass
only checks the patch. It does not start a workflow.

```sh
set -euo pipefail
git merge-base --is-ancestor d5e4eff66e3859c11a674298237f89ad3af02116 HEAD
patchfile=$(mktemp)
python3 - "$patchfile" <<'PY'
from pathlib import Path
import sys
doc = Path("docs/design3-handover.md").read_text()
fence = chr(96)*3
raw = doc.split("\n"+fence+"diff\n",1)[1].split("\n"+fence+"\n",1)[0]
Path(sys.argv[1]).write_text("".join((line or " ")+"\n" for line in raw.split("\n")))
PY
git apply --stat "$patchfile"
git apply --check "$patchfile"
```

Only after reviewing it, `git apply "$patchfile"` restores 11
scratch files and changes, including a **disabled** workflow draft.
It uses `REPLACE_WITH_OWN_BRANCH` and `RELEASE_PARENT` placeholders.
The published workflow is restricted to `exp/design3`. Do not try to
trigger it from the continuation branch. The patch was assembled in
memory. Its text was compared to the intended edits. Neither an
actual Git apply nor its tests, flow steps or build were run here.
The draft cannot be used for a launch as supplied.

The missing draft input `experiments/design3/layout/release/paths.json`
can only be populated **after** a successful release readback.
It must hold `archive` (the new joint ZIP manifest row with
`folder`, `name`, `run`, `head`, `id`, `bytes`, `sha256`),
`counts` and `inventory` from `rc1/projected.json`, and
`physical` from `rc1/pins.json`. Save the entire verified
`receipt/` tree in that ZIP with `rc1/`, `release/` and
`manifest.json` at its root. Run
`python3 -B experiments/design3/layout/release/approve.py --fetch`
from the repo root to verify it. Artifact 17739940722 lacks
`release/` and cannot serve as that approval. The release step,
the draft verifier and the inactive workflow still need validation.
No layout command is the next step.

The rehearsal command in the draft is
`bash experiments/design3/layout/release/pilot.sh prepare trial tools3 saved`.
It needs a new `trial`, the verified `saved` directory and the
same support checkout at `a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd`
in `tools3` with its requirements, pytest and the layout bindings
installed. Run it from the scratch checkout root and replace the
`saved` argument with the absolute `$work/saved` path from the
readback above. It should compare the first input manifest byte for byte,
check that only the guide entry point and repair wrapper change,
resolve the real router options, move two links at the first call
and zero at the second, write two audits and leave no `runs/`
directory. This checks repeat application to a copy. It cannot predict
what an actual incremental route will change.

## Artifact locations

The table gives the original run, artifact ID, ZIP byte count,
SHA-256 and UTC expiry date. The location of each ZIP in this
repository is `actions/runs/RUN/artifacts/ID`. For example,
`gh api 'repos/{owner}/{repo}/actions/artifacts/17731712845/zip' >partial.zip`
retrieves the original bytes. Verify before unpacking. The counts
and hashes refer to the ZIPs, not their contents.

| ZIP name | Run | Artifact ID | Bytes | SHA-256 | Expires |
| --- | ---: | ---: | ---: | --- | --- |
| `d3-e1-49-reports` | 51454922147 | 17736049220 | 734260 | `767e88229d84eb91cec1081dbdb956c4b61741f8ddbeb4934b703828ac73b3df` | 2027-03-23 |
| `d3-e1-49-diagnostics` | 51454922147 | 17736298188 | 11619423 | `3fecfe7f846f35085621f60cf9bc4182c0635b9637ac8028c5e227a316b03fb3` | 2027-03-23 |
| `d3-placement-e1-49` | 51454922147 | 17736362992 | 12514301 | `68d6b4da5d727bcb2a482678ea29b7dba442bb8234cc440d97f62dd240e420c3` | 2027-03-23 |
| `d3-e1-49-capture` | 51454922147 | 17736636516 | 9430167 | `cde50c238d427e686f932c43c10595eff75ef6f72e1a5b4b9d3293c667b66da9` | 2027-03-23 |
| `rc1-e1-49-reports` | 51494483092 | 17731333561 | 9534829 | `4cca3a7db91e0ad110e6ef12b9bf154f08b3199003a642d3a2d3babea338acc6` | 2027-01-23 |
| `rc1-e1-49-partial` | 51494483092 | 17731712845 | 11431934 | `21c954903fdded422521dd1b9b2a1dbf115872e033aeabe0433214fec6e47ba0` | 2027-01-23 |
| `rc1-e1-49-inspection` | 51499368374 | 17731134795 | 3081 | `9c4e6697d741d2dcfa14dadc74814b7ff37a90f5141e099dcd8eb04a522f9675` | 2027-03-24 |
| `rc1-full-guide-scan` | 51507497893 | 17737150351 | 607 | `1a053af7890eadec35e78ee1093a547c9ea8e834ea4ebde8584712d4573f5c8d` | 2027-03-24 |
| `d3-guide-estimate` | 51507497893 | 17737860182 | 674295 | `fed29676fa095d48052ca4d4f763e9427732443ff874ea2f9e18dffd335a8578` | 2027-03-24 |
| `rc1-native-guide-reader` | 51508285282 | 17738120378 | 2455 | `4bbfea4f29df787deb94775e1e0cd2f47dbe3311bbcb5bc3f62c2456137bf99d` | 2027-03-24 |
| `rc1-protected-guide-inventory` | 51508613501 | 17738281086 | 2063751 | `aa042ad50c6a2cda772f88e7d9223d2a3ca69a11f2e8006660e80b56d3dbf850` | 2027-03-24 |
| `native-guide-paths` | 51512647554 | 17738133273 | 2039473 | `2669e224e5179148732a2b3353c197552e6ae076abf78f5d35c3894f516c9cd5` | 2027-03-24 |
| `native-guide-paths` | 51514381403 | 17739940722 | 2084465 | `c19f95a4988fbd191efb11e251e01f0333d79900e1c920d7dbbdd1780ca5174e` | 2027-03-24 |

<details>
<summary>Unrun release support patch · for review only</summary>

```diff
diff --git a/experiments/design3/layout/release/prepare.py b/experiments/design3/layout/release/prepare.py
new file mode 100644
--- /dev/null
+++ b/experiments/design3/layout/release/prepare.py
@@ -0,0 +1,119 @@
+# SPDX-License-Identifier: Apache-2.0
+"""Add the pinned, pin-preserving guide pass to both inputs to detailed routing."""
+import hashlib
+from pathlib import Path
+import json
+import subprocess
+import sys
+
+HERE = Path(__file__).resolve().parent
+sys.path.insert(0,str(HERE.parent))
+from guides import stage
+from rc1.inputs import BASIS, require
+
+ORIGIN = "33cdce2e3d9819edf98f3d61df03607b8c1d1d65"
+OVERLAY = "c20a00686ac31f416b3fc328b65fe8664f3e133f8a7a28584819546c2fc3ddbb"
+PLUGIN = "src/librelane_plugin_mimic_repair.py"
+SCRIPT = "verif/layout/obstacle.py"
+
+
+def get(revision,name):
+    return subprocess.check_output(["git","show",revision+":"+name],cwd=HERE)
+
+
+def replace(s,a,b):
+    require(s.count(a)==1,"Expected one occurrence of "+a[:44])
+    return s.replace(a,b)
+
+
+def plugin(base,guide):
+    """Retain main's probe, planner parameters, Tcl, sizing and all checks."""
+    old = base.decode()
+    reference = guide.decode()
+    entry = "@Step.factory.register()\nclass RepairRouting"
+    first = reference.index("@Step.factory.register()\nclass AvoidSRAM")
+    avoid = reference[first:reference.index(entry,first)]
+    require("outputs = [DesignFormat.ODB]" in avoid and SCRIPT in avoid,
+            "Wrong guide step")
+    preamble = "from librelane.steps.openroad import GlobalRouting, OpenROADStep\n"
+    src = replace(old,preamble,preamble+
+                  "from librelane.steps.odb import OdbpyStep\nfrom shutil import copyfile\n")
+    src = replace(src,entry,avoid+entry)
+    probe = "    def probe(self, state, build):"
+    src = replace(src,probe,'''    def guided(self, state, label):
+        step = AvoidSRAM(self.config, state)
+        return step.start(toolbox=self.toolbox, step_dir=str(Path(self.step_dir) / label))
+
+    def finish(self, state, views):
+        guided = self.guided(state, "guides-final")
+        views[DesignFormat.ODB] = guided[DesignFormat.ODB]
+        return views, {}
+
+'''+probe)
+    # Keep evidence that would disappear with the temporary probe, including on failure.
+    src = replace(src,"            state = step.start(toolbox=self.toolbox, step_dir=str(directory))",
+                  '''            try:
+                state = step.start(toolbox=self.toolbox, step_dir=str(directory))
+            finally:
+                if cls in (OpenROAD.DetailedRouting, OpenROAD.STAPostPNR):
+                    dest = Path(self.step_dir) / ("probe-" + directory.name)
+                    dest.mkdir()
+                    for pattern in ("state_*.json", "*.log", "config.json", "runtime.txt"):
+                        for file in directory.glob(pattern):
+                            copyfile(file, dest / file.name)''')
+    src = replace(src,"            routed = self.probe(state_in, build)",
+                  '''            probe_in = self.guided(state_in, "guides-probe")
+            routed = self.probe(probe_in, build)''')
+    src = replace(src,"                return {}, {}","                return self.finish(state_in, {})")
+    src = replace(src,"            return {fmt: result[fmt] for fmt in self.outputs}, {}",
+                  "            return self.finish(result, {fmt: result[fmt] for fmt in self.outputs})")
+    require(src.count("plan(build, strengthen=True, hold=True, follow=True)")==1 and
+            "reserve=True" not in src and "strength_setup" not in src and
+            "verify_buffers(before, after, nets, sizes, delays)" in src and
+            src.count("self.finish(")==2,"Changed repair policy or missed a return")
+    compile(src,PLUGIN,"exec")
+    return src.encode()
+
+
+def hashfile(path):
+    return hashlib.sha256(path.read_bytes()).hexdigest()
+
+
+def stage_release(work,saved):
+    chip = work/"chip"
+    out = work/"evidence"
+    for name in ("source.sha256","config_merged.json","frozen.sha256","stage.txt","flow-revision"):
+        if saved:
+            require((out/name).read_bytes()==(saved/name).read_bytes(),"Different first input "+name)
+    original = get(BASIS,PLUGIN)
+    path = chip/PLUGIN
+    require(path.read_bytes()==original and not (chip/SCRIPT).exists(),"Unexpected initial plugin")
+    before = out/"source.sha256"
+    table = {}
+    for line in before.read_text().splitlines():
+        sha,name = line.split("  ",1)
+        require(name not in table and hashfile(chip/name)==sha,"Wrong baseline file "+name)
+        table[name] = sha
+    require(PLUGIN in table and SCRIPT not in table,"Different flow manifest")
+    (out/"original.sha256").write_bytes(before.read_bytes())
+    original_script = out/"original-obstacle.py"
+    original_script.write_bytes(get(ORIGIN,SCRIPT))
+    overlay = out/"guide-overlay"
+    digest = stage.stage(original_script,overlay)
+    require(digest["overlay"]==OVERLAY and digest==stage.stage(original_script,overlay,True),
+            "Different guide definitions or guard")
+    (chip/SCRIPT).write_bytes((overlay/"obstacle.py").read_bytes())
+    path.write_bytes(plugin(original,get(ORIGIN,PLUGIN)))
+    (out/"release-plugin.py").write_bytes(path.read_bytes())
+    table[PLUGIN] = hashfile(path)
+    table[SCRIPT] = hashfile(chip/SCRIPT)
+    before.write_text("".join(sha+"  "+name+"\n" for name,sha in table.items()))
+    for name,sha in table.items():
+        require(hashfile(chip/name)==sha,"File changed after staging "+name)
+    print("RELEASE INPUTS",json.dumps(dict(basis=BASIS,guide=ORIGIN,overlay=table[SCRIPT],
+          plugin=table[PLUGIN],config=table["src/config_merged.json"],files=len(table),
+          checked_against_saved=saved is not None)))
+
+
+if __name__=="__main__":
+    stage_release(Path(sys.argv[1]).resolve(),Path(sys.argv[2]) if len(sys.argv)>2 else None)
diff --git a/experiments/design3/layout/release/resolve.py b/experiments/design3/layout/release/resolve.py
new file mode 100644
--- /dev/null
+++ b/experiments/design3/layout/release/resolve.py
@@ -0,0 +1,71 @@
+# SPDX-License-Identifier: Apache-2.0
+"""Build real release steps and exercise only the two guide calls on a saved database."""
+from pathlib import Path
+import json
+import sys
+
+sys.path.insert(0,str(Path.cwd()))
+from librelane import __version__
+from librelane.common import Path as View, Toolbox
+from librelane.flows import Flow
+from librelane.plugins import discovered_plugins
+from librelane.state import State, DesignFormat
+from librelane.steps import OpenROAD
+
+
+def main(kit,odb,work):
+    if __version__!="3.1.0" or kit.name!="e73adb4045731ddec21634146d536380057f6a26":
+        raise ValueError("Unexpected release or PDK")
+    path = Path("src/config_merged.json").resolve()
+    raw = json.loads(path.read_text())
+    cls = Flow.factory.get("Classic").Substitute(raw["meta"]["substituting_steps"])
+    flow = cls([str(path)],pdk_root=str(kit),pdk="ihp-sg13cmos5l")
+    names = [s.id for s in flow.Steps]
+    order = ["Project.ExtendPowerStripes","Mimic.SRAMCheckPowerGrid","Project.RepairRouting",
+             "OpenROAD.DetailedRouting","OpenROAD.RepairAntennasPostDRT","OpenROAD.RCX",
+             "OpenROAD.STAPostPNR","Mimic.OpenROAD.IRDropReport","Mimic.Magic.SpiceExtraction",
+             "Netgen.LVS","Checker.LVS"]
+    positions = [names.index(k) for k in order]
+    if positions!=sorted(positions) or positions[3]!=positions[2]+1:
+        raise ValueError("Wrong route or check order")
+    cfg = flow.config
+    for key in ("RUN_DRT","RUN_SPEF_EXTRACTION","RUN_MCSTA","RUN_MAGIC_STREAMOUT",
+                "RUN_IRDROP_REPORT","ERROR_ON_PDN_VIOLATIONS","RUN_LVS","RUN_MAGIC_DRC",
+                "RUN_ANTENNA_REPAIR","ERROR_ON_TR_DRC","ERROR_ON_LVS_ERROR","ERROR_ON_ILLEGAL_OVERLAPS"):
+        if cfg[key] is not True:
+            raise ValueError("Missing check "+key)
+    expect = dict(CTS_APPLY_NDR="half",CTS_SINK_CLUSTERING_SIZE=None,OPENROAD_THREADS=5,
+                  DRT_OPT_ITERS=60,DRT_SEED=-1,DRT_ANTENNA_REPAIR_ITERS=6,DRT_ANTENNA_REPAIR_MARGIN=15,
+                  RT_MIN_LAYER="Metal2",RT_MAX_LAYER="Metal4",GRT_OVERFLOW_ITERS=50,
+                  PL_TARGET_DENSITY_PCT=49,RUN_POST_GRT_RESIZER_TIMING=False)
+    observed = {k:cfg[k] for k in expect}
+    if observed!=expect:
+        raise ValueError("Unexpected resolved settings "+str(observed))
+    state = State({DesignFormat.ODB:View(str(odb))})
+    repair = flow.Steps[positions[2]](cfg,state)
+    probe = OpenROAD.DetailedRouting(repair.config,state)
+    final = flow.Steps[positions[3]](cfg,state)
+    if dict(probe.config)!=dict(final.config) or probe.config["DRT_OPT_ITERS"]!=60:
+        raise ValueError("Probe and final routing options differ")
+    print("RELEASE SETTINGS",json.dumps(dict(version=__version__,kit=kit.name,steps=positions,
+          settings=expect)),flush=True)
+    repair.step_dir = str(work)
+    repair.toolbox = Toolbox(work/"toolbox")
+    planned = repair.guided(state,"guides-probe")
+    views,updates = repair.finish(planned,{})
+    if updates or set(views)!={DesignFormat.ODB} or not Path(views[DesignFormat.ODB]).is_file():
+        raise ValueError("Wrong planner result")
+    for name,source in (("guides-probe",odb),("guides-final",planned[DesignFormat.ODB])):
+        folder = work/name
+        audit = json.loads((folder/"guide-audit.json").read_text())
+        if audit["status"]!="applied" or audit["counts"]["preserve"]!=110:
+            raise ValueError("Missing audit")
+        if json.loads((folder/"state_in.json").read_text())["odb"]!=str(source):
+            raise ValueError("Unmatched input")
+        if name=="guides-probe" and audit["input_odb"]!="ca8773a3fb0799480705f87748bca92741fdbedbd142a02e528c633b1b28ee45":
+            raise ValueError("Wrong saved file")
+        print("RELEASE GUIDE",name,audit["overlay"],audit["input_odb"],flush=True)
+
+
+if __name__=="__main__":
+    main(*map(Path,sys.argv[1:]))
diff --git a/experiments/design3/layout/release/observed.py b/experiments/design3/layout/release/observed.py
new file mode 100644
--- /dev/null
+++ b/experiments/design3/layout/release/observed.py
@@ -0,0 +1,49 @@
+# SPDX-License-Identifier: Apache-2.0
+"""Bind both planner runs to the ODBs actually consumed by the two routers."""
+from pathlib import Path
+import re
+import sys
+
+HERE = Path(__file__).resolve().parent
+from release.prepare import OVERLAY
+from restore import digest, load, require
+
+
+def bindings(out):
+    sys.path.insert(0,str(HERE.parent/"guides"))
+    import verify
+
+    parent, = out.glob("*-project-repairrouting")
+    probe = parent/"probe-01-openroad-detailedrouting"
+    outer, = out.glob("*-openroad-detailedrouting")
+    incoming = load(parent/"state_in.json")
+    after = load(parent/"state_out.json")
+    apply = parent/"apply/state_out.json"
+    final = load(apply) if apply.is_file() else incoming
+    result = {}
+    for label,start,router in (("probe",incoming,probe),("final",final,outer)):
+        plan = parent/("guides-"+label)
+        old = load(plan/"state_in.json")
+        new = load(plan/"state_out.json")
+        require(old["odb"]==start["odb"] and old["odb"]!=new["odb"],"Wrong "+label+" guide input")
+        require(new["odb"]==load(router/"state_in.json")["odb"],"Planner output not consumed")
+        if label=="final":
+            require(new["odb"]==after["odb"],"Wrong final repair state")
+        before = Path(old["odb"])
+        used = Path(new["odb"])
+        require(used.parent.name=="guides-"+label,"Wrong guide step name")
+        audit = plan/"guide-audit.json"
+        check = verify.load(audit)
+        verify.validate(check)
+        require(check["input_odb"]==digest(before) and check["overlay"]==OVERLAY and
+                check["original"]==verify.stage.ORIGINAL,"Different planner or repair input")
+        cfg = load(router/"config.json")
+        require(cfg["DRT_OPT_ITERS"]==60 and cfg["DRT_SEED"]==-1 and
+                cfg["RT_MIN_LAYER"]=="Metal2" and cfg["RT_MAX_LAYER"]=="Metal4",
+                "Changed routing bounds")
+        log, = plan.glob("*.log")
+        moved, = re.findall(r"Moved (\d+) short links to horizontal tracks\.",log.read_text())
+        result[label] = dict(input=check["input_odb"],output=digest(used),audit=digest(audit),
+                             short_links=int(moved),counts=check["counts"],sha256=check["overlay"])
+    print("GUIDE INPUTS",result)
+    return result
diff --git a/experiments/design3/layout/release/pilot.sh b/experiments/design3/layout/release/pilot.sh
new file mode 100644
--- /dev/null
+++ b/experiments/design3/layout/release/pilot.sh
@@ -0,0 +1,77 @@
+#!/usr/bin/env bash
+# SPDX-License-Identifier: Apache-2.0
+# One 3.1.0 build from the same main revision and the exact frozen E1 circuit.
+set -euo pipefail
+here=$(realpath "$(dirname "$0")")
+lab=$(dirname "$here")
+work=$(realpath -m "${2:?work directory}")
+kit=e73adb4045731ddec21634146d536380057f6a26
+image=ghcr.io/librelane/librelane@sha256:7ef59cbef9f3285e519f94ae394147614e0cdf10c65f0b9635d98be2860e0830
+export PDK_ROOT="$work/pdks/$kit" PYTHONDONTWRITEBYTECODE=1
+case "${1:?prepare, build or restore}" in
+    prepare|restore)
+        # Restore only. This prepares the same files as before the first
+        # layout, with the shared kit. It runs neither tool image.
+        bash "$lab/rc1/pilot.sh" restore "$work" "${3:?tools checkout}"
+        if [[ "$1" == restore ]]; then
+            python3 -B "$here/prepare.py" "$work"
+            exit 0
+        fi
+        saved=$(realpath "${4:?original reports and partial views}")
+        python3 -B "$here/prepare.py" "$work" "$saved/reports/evidence"
+        cd "$work/chip"
+        sha256sum -c ../evidence/source.sha256 --quiet
+        sha256sum -c ../evidence/frozen.sha256 --quiet
+        python3 -B -m pytest -q verif/layout
+        docker pull "$image"
+        id=$(docker image inspect --format '{{.Id}}' "$image")
+        echo "$id" | tee ../evidence/image.txt
+        docker run --rm --network none "$id" python3 -c '
+from importlib.resources import files
+from librelane import __version__
+import yaml
+kit = yaml.safe_load(files("librelane").joinpath("pdk_hashes.yaml").read_text())["ihp-sg13"]
+print(__version__,kit)
+' | tee ../evidence/selection.txt
+        test "$(cat ../evidence/selection.txt)" = "3.1.0 $kit"
+        docker run --rm --network none "$id" openroad -version | tee ../evidence/openroad.txt
+        grep -Eq '^lln-26\.4\.post5 *$' ../evidence/openroad.txt
+        mkdir "$work/rehearsal"
+        db=$(realpath "$saved"/partial/odb/*.odb)
+        test ! -e runs
+        docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" \
+            -v "$lab:/lab:ro" -v "$db:/saved.odb:ro" -v "$work/rehearsal:/rehearsal" \
+            "$id" python3 -B /lab/release/resolve.py "$PDK_ROOT" /saved.odb /rehearsal \
+            2>&1 | tee ../evidence/rehearsal.log
+        grep -q '^RELEASE SETTINGS ' ../evidence/rehearsal.log
+        grep -q '^RELEASE GUIDE guides-final ' ../evidence/rehearsal.log
+        grep -Fq 'Moved 2 short links' ../rehearsal/guides-probe/*.log
+        grep -Fq 'Moved 0 short links' ../rehearsal/guides-final/*.log
+        test ! -e runs
+        sha256sum -c ../evidence/source.sha256 --quiet
+        sha256sum -c ../evidence/frozen.sha256 --quiet
+        ;;
+    build)
+        cd "$work/chip"
+        test "$(cat ../evidence/selection.txt)" = "3.1.0 $kit"
+        test "$(cat ../evidence/image.txt)" = "$(docker image inspect --format '{{.Id}}' "$image")"
+        test "$(cat ../evidence/flow-revision)" = b28388b3b1e3d49fcabc32c83ba64a982abfddc4
+        test ! -e verif/layout/strength_setup.py
+        sha256sum -c ../evidence/source.sha256 --quiet
+        sha256sum -c ../evidence/frozen.sha256 --quiet
+        grep -q '^RELEASE GUIDE guides-final ' ../evidence/rehearsal.log
+        mkdir -p runs
+        mkdir runs/wokwi
+        date -u +%FT%TZ >../evidence/start
+        rc=0
+        docker run --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$PWD:$PWD" -w "$PWD" \
+            "$image" python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
+            --run-tag wokwi --force-run-dir runs/wokwi --hide-progress-bar -j 4 src/config_merged.json \
+            >flow.log 2>&1 || rc=$?
+        date -u +%FT%TZ >../evidence/end
+        echo "$rc" >../evidence/exit.code
+        tail -55 flow.log
+        exit "$rc"
+        ;;
+    *) exit 2 ;;
+esac
diff --git a/experiments/design3/layout/release/approve.py b/experiments/design3/layout/release/approve.py
new file mode 100644
--- /dev/null
+++ b/experiments/design3/layout/release/approve.py
@@ -0,0 +1,76 @@
+# SPDX-License-Identifier: Apache-2.0
+"""Refuse a launch without both measured path graphs on the pinned database."""
+import gzip
+import json
+from pathlib import Path
+import re
+import sys
+from tempfile import TemporaryDirectory
+
+HERE = Path(__file__).resolve().parent
+sys.path[:0] = [str(HERE.parent),str(HERE.parent.parent/"checks")]
+import archives
+from rc1.all_guides import check, digest, DATABASE, ORIGINAL
+from release.prepare import OVERLAY
+from rc1.pin_paths import certify
+
+
+def load(p):
+    return json.loads(p.read_bytes())
+
+
+def inspect(root,reference,record):
+    check(load(root/"manifest.json")["overlay"]==OVERLAY and
+          load(root/"manifest.json")["original"]==ORIGINAL,"Unexpected guide code")
+    expected = set(reference["screen"]["before_split"]) | set(reference["blocked"])
+    paths = []
+    for key,flag,version in (("rc1","rc1","3.1.0rc1"),("release","final","3.1.0")):
+        folder = root/key
+        check((folder/"version.txt").read_text().strip()=="lln-26.4.post5" and
+              (folder/"selection.txt").read_text().strip()==version+" e73adb4045731ddec21634146d536380057f6a26",
+              "Wrong router or PDK")
+        log = (folder/"log").read_text()
+        check("CONNECTED "+flag in log.splitlines() and "DRT-0179" in log and
+              not re.search(r"\[ERROR |DRT-0218|Traceback",log) and
+              re.findall(r"DRT-0157.*?Number of guides:\s*(\d+)",log)==["514836"],
+              "Unfinished native input")
+        result = load(folder/"projected.json")
+        table = json.loads(gzip.decompress((folder/"paths.json.gz").read_bytes()))
+        check(digest(table)==result["inventory"]==record["inventory"] and
+              result["counts"]==record["counts"] and len(table)==43883,
+              "Different projected paths")
+        check(result["issues"]==527,"Unexpected initial span-only inventory")
+        with TemporaryDirectory() as tmp:
+            dest = Path(tmp)
+            certify(folder,dest)
+            pins = load(dest/"pins.json")
+            check(pins==load(folder/"pins.json")==record["physical"] and
+                  pins["unresolved"]==0 and pins["through_pin"]+pins["direct"]==43883,
+                  "Failed physical pin graph")
+            check(gzip.decompress((folder/"witness.json.gz").read_bytes())==
+                  gzip.decompress((dest/"witness.json.gz").read_bytes()),
+                  "Changed pin evidence")
+        check(result["watched"]=={k:table[k] for k in expected},"Lost an original exception")
+        check(all(v[0]>0 and v[1]>0 and v[2]>=1 and v[4:6]==[0,0] for v in table.values()) and
+              sum(v[3] for v in table.values())==145363,"Connectivity or access failure")
+        paths.append(table)
+    check(paths[0]==paths[1],"Different release guide paths")
+    probe = load(root/"release/probe.json")
+    check(probe==load(root/"rc1/guide-audit.json") and probe["input_odb"]==DATABASE,
+          "Different guide audit")
+    for name,count in (("probe",2),("final",0)):
+        item = load(root/("release/"+name+".json"))
+        check(item["status"]=="applied" and item["overlay"]==OVERLAY and
+              item["counts"]==reference["protected"]["counts"] and item["original"]==ORIGINAL and
+              ("Moved "+str(count)+" short links") in (root/("release/"+name+".log")).read_text(),
+              "Different protected edit set")
+    print("Verified both native graphs and 145363 terminal contacts",record["inventory"])
+
+
+if __name__=="__main__":
+    proof = load(HERE/"paths.json")
+    prior = load(HERE.parent/"rc1/connectivity.json")
+    with TemporaryDirectory() as tmp:
+        root = Path(tmp)/"data"
+        archives.restore([proof["archive"]],root,[],Path.cwd(),"--fetch" in sys.argv)
+        inspect(root/proof["archive"]["folder"],prior,proof)
diff --git a/experiments/design3/layout/check_release.py b/experiments/design3/layout/check_release.py
new file mode 100644
--- /dev/null
+++ b/experiments/design3/layout/check_release.py
@@ -0,0 +1,56 @@
+# SPDX-License-Identifier: Apache-2.0
+"""Keep the one release pilot identifiable and both route counts visible."""
+import pytest
+
+from rc1 import inputs, record
+
+
+def configuration():
+    cfg = dict(inputs.FIXED)
+    cfg.update(meta=dict(flow="Classic",substituting_steps=inputs.STEPS.copy(),
+                         librelane_version=inputs.RELEASE),
+               PDK="ihp-sg13cmos5l",PDK_ROOT="/kit/"+inputs.KIT,
+               PL_TARGET_DENSITY_PCT=49,CTS_APPLY_NDR="half",CTS_SINK_CLUSTERING_SIZE=None,
+               RT_MIN_LAYER="Metal2",RT_MAX_LAYER="Metal4",DRT_SEED=-1,GRT_OVERFLOW_ITERS=50)
+    for k in ("RUN_LVS","RUN_IRDROP_REPORT","RUN_MAGIC_DRC","RUN_ANTENNA_REPAIR",
+              "RUN_DRT","RUN_SPEF_EXTRACTION","RUN_MCSTA","RUN_MAGIC_STREAMOUT",
+              "ERROR_ON_LVS_ERROR","ERROR_ON_PDN_VIOLATIONS","ERROR_ON_TR_DRC","ERROR_ON_ILLEGAL_OVERLAPS"):
+        cfg[k] = True
+    return cfg
+
+
+def test_keep_the_images_separate():
+    cfg = configuration()
+    inputs.check(cfg,True,inputs.RELEASE)
+    with pytest.raises(ValueError):
+        inputs.check(cfg,True)
+    cfg["meta"]["librelane_version"] = inputs.VERSION
+    inputs.check(cfg,True)
+    with pytest.raises(ValueError):
+        inputs.check(cfg,True,inputs.RELEASE)
+    with pytest.raises(ValueError):
+        record.label("3.1.0.dev4")
+
+
+@pytest.mark.parametrize("key,value", [
+    ("DRT_OPT_ITERS",59),("DRT_SEED",42),("DRT_ANTENNA_REPAIR_ITERS",0),
+    ("RUN_DRT",False),("RUN_ANTENNA_REPAIR",False),("RUN_SPEF_EXTRACTION",False),
+    ("RUN_MCSTA",False),("RUN_IRDROP_REPORT",False),("ERROR_ON_ILLEGAL_OVERLAPS",False),
+    ("ERROR_ON_TR_DRC",False),("ERROR_ON_LVS_ERROR",False),("ERROR_ON_PDN_VIOLATIONS",False),
+    ("CTS_SINK_CLUSTERING_SIZE",7),("CTS_APPLY_NDR","none"),("RT_MIN_LAYER","Metal1"),
+    ("RT_MAX_LAYER","TopMetal1"),("GRT_OVERFLOW_ITERS",5),("PDK_ROOT","/kit/other")])
+def test_reject_changed_settings(key,value):
+    with pytest.raises(ValueError):
+        inputs.check(configuration()|{key:value},True,inputs.RELEASE)
+
+
+def test_keep_antenna_pass_separate(tmp_path):
+    for name,count in (("47-project-repairrouting/probe-01-openroad-detailedrouting",3),
+                       ("48-openroad-detailedrouting",2),("49-openroad-repairantennaspostdrt",0)):
+        p = tmp_path/name
+        p.mkdir(parents=True)
+        record.write(p/"state_out.json",{"metrics":{"route__drc_errors":count}})
+    data = record.read(tmp_path,inputs.RELEASE)
+    assert (data["probe_drt"],data["outer_drt"],data["post_antenna_drt"])==(3,2,0)
+    assert data["version"]=="3.1.0" and "before" not in data and "after" not in data
+    assert "post_antenna_drt" not in record.read(tmp_path)
diff --git a/experiments/design3/layout/rc1/inputs.py b/experiments/design3/layout/rc1/inputs.py
--- a/experiments/design3/layout/rc1/inputs.py
+++ b/experiments/design3/layout/rc1/inputs.py
@@ -6,4 +6,5 @@

 VERSION = "3.1.0rc1"
+RELEASE = "3.1.0"
 KIT = "e73adb4045731ddec21634146d536380057f6a26"
 BASIS = "b28388b3b1e3d49fcabc32c83ba64a982abfddc4"
@@ -29,5 +30,6 @@


-def check(cfg, resolved=False):
+def check(cfg, resolved=False, version=VERSION):
+    require(version in (VERSION, RELEASE), "Unrecognised tool version")
     require(cfg["meta"]["flow"] == "Classic" and cfg["meta"]["substituting_steps"] == STEPS,
             "Different repair or memory checks")
@@ -36,8 +38,12 @@
     require(cfg["PL_TARGET_DENSITY_PCT"] == 49, "Wrong density")
     if resolved:
-        require(cfg["meta"]["librelane_version"] == VERSION and Path(cfg["PDK_ROOT"]).name == KIT
-                and cfg["PDK"] == "ihp-sg13cmos5l", "Wrong rc1 image or PDK")
+        require(cfg["meta"]["librelane_version"] == version and Path(cfg["PDK_ROOT"]).name == KIT
+                and cfg["PDK"] == "ihp-sg13cmos5l", "Wrong image or PDK")
+        if version==RELEASE:
+            require(cfg["DRT_SEED"]==-1 and cfg["GRT_OVERFLOW_ITERS"]==50 and
+                    all(cfg[k] is True for k in ("RUN_DRT","RUN_SPEF_EXTRACTION",
+                        "RUN_MCSTA","RUN_MAGIC_STREAMOUT")),"Wrong release defaults or disabled check")
         require(cfg["CTS_APPLY_NDR"] == "half" and cfg["CTS_SINK_CLUSTERING_SIZE"] is None,
-                "Unexpected rc1 clock defaults")
+                "Unexpected clock defaults")
         require(cfg["RT_MIN_LAYER"] == "Metal2" and cfg["RT_MAX_LAYER"] == "Metal4",
                 "Changed signal layers")
@@ -66,9 +72,9 @@
     require(not (chip / "verif/layout/strength_setup.py").exists() and
             "+ read_liberty " in reader and "resolved.sdc" in reader and
-            "strength_setup" not in reader, "Expected rc1 timing reader alone")
+            "strength_setup" not in reader, "Expected native timing reader alone")
     require("expected a routed internal signal on" in (chip / "src/mimic_repair.tcl").read_text(),
             "Missing repair guard")
     p.write_text(configure(p.read_text()))
-    print("Checked main's settings with a single density change to 49, rc1 clock defaults and native timing log")
+    print("Checked main's settings with a single density change to 49, default clocks and native timing log")


diff --git a/experiments/design3/layout/rc1/record.py b/experiments/design3/layout/rc1/record.py
--- a/experiments/design3/layout/rc1/record.py
+++ b/experiments/design3/layout/rc1/record.py
@@ -1,4 +1,4 @@
 # SPDX-License-Identifier: Apache-2.0
-"""Record both extractions, even if an rc1 route fails after the first one."""
+"""Record both extractions, even if a route fails after the first one."""
 from datetime import datetime
 from pathlib import Path
@@ -15,5 +15,5 @@
 import congestion
 import corners
-from rc1.inputs import BASIS, KIT, SOURCE, VERSION, check, require
+from rc1.inputs import BASIS, KIT, SOURCE, VERSION, RELEASE, check, require
 from restore import digest, load

@@ -36,7 +36,13 @@


-def read(out):
+def label(version):
+    require(version in (VERSION,RELEASE), "Unsupported measurement version")
+    return "release" if version==RELEASE else "rc1"
+
+
+def read(out,version=VERSION):
     """Only an explicit post-route STA output may populate the after row."""
-    report = dict(version=VERSION, pdk=KIT, source=SOURCE, layout=BASIS, request=49)
+    label(version)
+    report = dict(version=version, pdk=KIT, source=SOURCE, layout=BASIS, request=49)
     for label in ("start", "end", "exit.code"):
         if (out/label).is_file():
@@ -66,4 +72,13 @@
     for path in sorted(out.glob("*-openroad-detailedrouting/state_out.json")):
         report["outer_drt"] = load(path)["metrics"]["route__drc_errors"]
+    if version==RELEASE:
+        for path in out.glob("*-openroad-repairantennaspostdrt/state_out.json"):
+            report["post_antenna_drt"] = load(path)["metrics"]["route__drc_errors"]
+        for path in out.glob("*-project-repairrouting/probe-01-openroad-detailedrouting/state_out.json"):
+            report["probe_drt"] = load(path)["metrics"]["route__drc_errors"]
+        for path in out.glob("*-project-repairrouting/guides-*/guide-audit.json"):
+            audit = load(path)
+            report[path.parent.name] = {k:audit[k] for k in (
+                "input_odb","status","counts","guide_count","overlay")}
     if (out/"resolved.json").is_file():
         cfg = load(out/"resolved.json")
@@ -102,5 +117,5 @@


-def capture(work):
+def capture(work,version=VERSION):
     out = work/"evidence"
     chip = work/"chip"
@@ -108,4 +123,7 @@
     shutil.copyfile(chip/"flow.log", out/"flow.log")
     for glob in ("*.json", "*.log", "*/state_*.json", "*/config.json", "*/runtime.txt",
+                 "*/guides-*/*.log", "*/guides-*/*.json", "*/probe-*/*.json", "*/probe-*/*.log",
+                 "*/apply/state_*.json", "*/apply/config.json", "*/guides-*/runtime.txt",
+                 "*-openroad-repairantennaspostdrt/*/*.log", "*-openroad-repairantennaspostdrt/*/*.json",
                  "*/trial-metrics.json", "*/repairs.json", "*/apply/*.log", "*/*.log",
                  "*/*-grid-errors.rpt", "*/irdrop.rpt", "*/feedback.txt", "*/cif_scale.txt",
@@ -123,10 +141,10 @@
     if not (final/"metrics.json").is_file():
         preserve_partial(work,run)
-    data = read(out)
-    write(out/"rc1.json", data)
-    print("RC1", json.dumps(data, allow_nan=False))
+    data = read(out,version)
+    write(out/(label(version)+".json"), data)
+    print(label(version).upper(), json.dumps(data, allow_nan=False))


-def checks(work):
+def checks(work,version=VERSION):
     chip = work/"chip"
     run = chip/"runs/wokwi"
@@ -157,13 +175,14 @@
     require(not any(statuses.values()), "At least one route check failed")
     cfg = load(out/"resolved.json")
-    check(cfg, resolved=True)
+    check(cfg, resolved=True, version=version)
     require(cfg["RUN_POST_GRT_RESIZER_TIMING"] is False and
             not list(out.glob("*-openroad-resizertimingpostgrt/state_out.json")),
             "Unexpected post-global timing pass")
-    report = read(out)
-    require(report==load(out/"rc1.json") and report["exit.code"]=="0", "Unfinished native run")
+    report = read(out,version)
+    report_path = out/(label(version)+".json")
+    require(report==load(report_path) and report["exit.code"]=="0", "Unfinished native run")
     require([s.split()[-1] for s in (out/"stage.txt").read_text().splitlines()][-1]==SOURCE and
             (out/"flow-revision").read_text().strip()==BASIS and
-            (out/"selection.txt").read_text().strip()==VERSION+" "+KIT, "Wrong inputs")
+            (out/"selection.txt").read_text().strip()==version+" "+KIT, "Wrong inputs")
     require(report["global"] and all(x["Metal1"]["demand"]==0 for x in report["global"]),
             "Unexpected first-layer routing")
@@ -196,8 +215,16 @@
     require(row["nl_sha256"]==views["nl"] and row["def_sha256"]==views["def"], "Different route")
     print("FINAL", json.dumps(views))
-    write(out/"verified.json", dict(verified_sha256=views, version=VERSION, stage=SOURCE,
-                                    basis=BASIS, timing=row, rc1_sha256=digest(out/"rc1.json")))
+    if version==RELEASE:
+        from release.observed import bindings
+        require(report["probe_drt"]==report["before"]["counts"]["route__drc_errors"] and
+                report["post_antenna_drt"]==0, "Mismatch in route counts")
+        write(out/"guide-bindings.json",bindings(out))
+    stamp = dict(verified_sha256=views, version=version, stage=SOURCE, basis=BASIS, timing=row)
+    stamp[label(version)+"_sha256"] = digest(report_path)
+    write(out/"verified.json", stamp)


 if __name__ == "__main__":
-    {"capture":capture,"checks":checks}[sys.argv[1]](Path(sys.argv[2]).resolve())
+    require(sys.argv[3:] in ([],["--release"]), "Unknown build version")
+    version = RELEASE if sys.argv[3:] else VERSION
+    {"capture":capture,"checks":checks}[sys.argv[1]](Path(sys.argv[2]).resolve(),version)
diff --git a/experiments/design3/layout/rc1/verify_bundle.py b/experiments/design3/layout/rc1/verify_bundle.py
--- a/experiments/design3/layout/rc1/verify_bundle.py
+++ b/experiments/design3/layout/rc1/verify_bundle.py
@@ -6,27 +6,45 @@

 sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
-from rc1.inputs import BASIS, KIT, SOURCE, VERSION, check, require
-from rc1.record import read
+from rc1.inputs import BASIS, KIT, SOURCE, VERSION, RELEASE, check, require
+from rc1.record import read, label
 from restore import digest, load


-def verify(build, evidence):
+def snapshot(build,evidence,version):
+    """Prove identity even for a completed layout with failing signoff."""
     final = build/"final"
-    record = load(evidence/"verified.json")
-    require((record["stage"], record["basis"], record["version"]) == (SOURCE, BASIS, VERSION)
-            and (evidence/"selection.txt").read_text().strip() == VERSION+" "+KIT,
-            "Different rc1 layout inputs")
+    require((evidence/"selection.txt").read_text().strip()==version+" "+KIT and
+            (evidence/"stage.txt").read_text().split()[-1]==SOURCE and
+            (evidence/"flow-revision").read_text().strip()==BASIS,"Different layout inputs")
     require(digest(build/"resolved.json")==digest(evidence/"resolved.json"), "Changed layout config")
-    check(load(build/"resolved.json"), resolved=True)
+    check(load(build/"resolved.json"), resolved=True,version=version)
     hashes = {str(p.relative_to(final)):digest(p) for p in final.rglob("*") if p.is_file()}
     require(hashes==load(evidence/"final-hashes.json"), "Changed layout files")
-    require(digest(evidence/"rc1.json")==record["rc1_sha256"] and
-            load(evidence/"rc1.json")==read(evidence), "Route or timing mismatch")
+    fields = {}
     for kind in ("def","nl","pnl","sdc","spef","lef","gds","odb"):
-        found, = [v for k,v in hashes.items() if k.startswith(kind+"/")]
-        require(found==record["verified_sha256"][kind], "Different view "+kind)
-    return record["verified_sha256"]
+        fields[kind], = [v for k,v in hashes.items() if k.startswith(kind+"/")]
+    require("metrics.json" in hashes,"Missing final metrics")
+    return fields


+def verify(build,evidence,version=VERSION):
+    fields = snapshot(build,evidence,version)
+    record = load(evidence/"verified.json")
+    require((record["stage"],record["basis"],record["version"])==(SOURCE,BASIS,version),
+            "Different certified inputs")
+    path = evidence/(label(version)+".json")
+    require(digest(path)==record[label(version)+"_sha256"] and
+            load(path)==read(evidence,version), "Route or timing mismatch")
+    require(fields==record["verified_sha256"],"Different saved views")
+    return fields
+
+
 if __name__ == "__main__":
-    print("VIEWS", json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2])),sort_keys=True))
+    mode = sys.argv[3:]
+    require(mode in ([],["--release"],["--diagnostic-release"]),"Unknown view check")
+    if mode==["--diagnostic-release"]:
+        print("DIAGNOSTIC VIEWS",json.dumps(snapshot(Path(sys.argv[1]),Path(sys.argv[2]),RELEASE),
+                                            sort_keys=True))
+    else:
+        print("VIEWS",json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2]),RELEASE if mode else VERSION),
+                                 sort_keys=True))
diff --git a/experiments/design3/layout/rc1/recheck.sh b/experiments/design3/layout/rc1/recheck.sh
--- a/experiments/design3/layout/rc1/recheck.sh
+++ b/experiments/design3/layout/rc1/recheck.sh
@@ -10,6 +10,12 @@
 out="$PWD/review"
 rev=d0daca0f856674aab1d52c2136b1fc9a7241882a
+mode=()
+case "${4:-}" in
+    "") ;;
+    --release|--diagnostic-release) mode=("$4") ;;
+    *) exit 2 ;;
+esac
 mkdir "$out" engine
-python3 -B "$here/verify_bundle.py" "$build" "$old" | tee "$out/views.before"
+python3 -B "$here/verify_bundle.py" "$build" "$old" "${mode[@]}" | tee "$out/views.before"
 git archive "$rev" | tar -x -C engine
 test "$(git -C "$tools" rev-parse HEAD)" = a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd
@@ -45,5 +51,5 @@
 status=0
 python3 -B flow/recheck.py report "$build" 2>&1 | tee "$out/report.log" || status=$?
-python3 -B "$here/verify_bundle.py" "$build" "$old" | tee "$out/views.after"
+python3 -B "$here/verify_bundle.py" "$build" "$old" "${mode[@]}" | tee "$out/views.after"
 cmp "$out/views.before" "$out/views.after"
 test "$rc" = 0 && test "$status" = 0 || exit 1
diff --git a/.github/workflows/design3.yaml b/.github/workflows/design3.yaml
--- a/.github/workflows/design3.yaml
+++ b/.github/workflows/design3.yaml
@@ -308,8 +308,13 @@


-  rc1-e1-49:
-    if: github.ref == 'refs/heads/exp/design3' && github.run_attempt == 1 && github.event.before == '0fb723614236a93bbf1d81fe08b4cba3a213c0ab' && startsWith(github.event.head_commit.message, '[one rc1 E1]')
+  release-e1-49:
+    if: github.ref == 'refs/heads/REPLACE_WITH_OWN_BRANCH' && github.run_attempt == 1 && github.event.before == 'RELEASE_PARENT' && startsWith(github.event.head_commit.message, '[one E1 release]')
     runs-on: ubuntu-24.04
     timeout-minutes: 359
+    permissions:
+      contents: read
+      actions: read
+    outputs:
+      complete: ${{ steps.snapshot.outputs.complete }}
     steps:
       - uses: actions/checkout@v6
@@ -326,22 +331,33 @@
         with:
           python-version: '3.11'
-      - name: Verify frozen E1 with main's layout scripts, checks, rc1 image and PDK
+      - name: Check the saved guide evidence, all inputs, both live guide calls and frozen E1
+        env:
+          GH_TOKEN: ${{ github.token }}
         run: |
           set -euo pipefail
           python3 -m pip install --retries 3 -r tools3/requirements.txt pytest klayout
           lab=experiments/design3/layout
+          git show 33cdce2e3d9819edf98f3d61df03607b8c1d1d65:verif/layout/obstacle.py >obstacle.py
+          python3 -B "$lab/rc1/inspect_stop.py" saved --fetch --planner obstacle.py
+          python3 -B "$lab/rc1/review_guides.py" --fetch
+          python3 -B "$lab/release/approve.py" --fetch
+          unset GH_TOKEN
           python3 -B -m pytest -q verif/layout
-          bash "$lab/rc1/pilot.sh" prepare trial tools3
+          bash "$lab/release/pilot.sh" prepare trial tools3 saved
           (cd trial/index && python3 -B -m pytest -q verif/layout)
           (cd "$lab" && python3 -B -m pytest -q --tb=short check_*.py)
           (cd trial/chip && sha256sum -c ../evidence/source.sha256 --quiet)
-      - name: Run the single rc1 comparison at 49% with 60 routing iterations
-        timeout-minutes: 341
-        run: bash experiments/design3/layout/rc1/pilot.sh build trial
+      - name: Run the single 3.1.0 pilot at 49% with both guide passes and 60 routing iterations
+        timeout-minutes: 337
+        run: bash experiments/design3/layout/release/pilot.sh build trial
+      - name: Identify a completed snapshot even if a later check failed
+        id: snapshot
+        if: always() && hashFiles('trial/chip/runs/wokwi/final/metrics.json') != ''
+        run: echo 'complete=yes' >> "$GITHUB_OUTPUT"
       - name: Retain every final view under its original name
         uses: actions/upload-artifact@v7
         if: always() && hashFiles('trial/chip/runs/wokwi/final/metrics.json') != ''
         with:
-          name: rc1-e1-49-layout
+          name: release-e1-49-layout
           path: |
             trial/chip/runs/wokwi/resolved.json
@@ -351,19 +367,31 @@
       - name: Save the unmodified reports and read both extractions
         if: always() && hashFiles('trial/chip/flow.log') != ''
-        run: python3 -B experiments/design3/layout/rc1/record.py capture trial
+        run: python3 -B experiments/design3/layout/rc1/record.py capture trial --release
       - uses: actions/upload-artifact@v7
         if: always() && hashFiles('trial/partial/views.json') != ''
         with:
-          name: rc1-e1-49-partial
+          name: release-e1-49-partial
           path: trial/partial/
           retention-days: 30
           if-no-files-found: error
+      - name: Retain both guide inputs and outputs for independent readback
+        if: always() && hashFiles('trial/chip/runs/wokwi/*-project-repairrouting/guides-*/guide-audit.json') != ''
+        uses: actions/upload-artifact@v7
+        with:
+          name: release-e1-49-guides
+          path: |
+            trial/chip/runs/wokwi/*-project-repairrouting/guides-*/*.odb
+            trial/chip/runs/wokwi/*-project-repairrouting/apply/*.odb
+            trial/chip/runs/wokwi/*-openroad-repairantennaspostgrt/**/*.odb
+            trial/chip/runs/wokwi/*-openroad-repairantennas/**/*.odb
+          retention-days: 30
+          if-no-files-found: error
       - name: Check all corners, latches, DRC, supplies, overlaps and final views
         if: always() && hashFiles('trial/chip/runs/wokwi/final/metrics.json') != ''
-        run: python3 -B experiments/design3/layout/rc1/record.py checks trial
+        run: python3 -B experiments/design3/layout/rc1/record.py checks trial --release
       - uses: actions/upload-artifact@v7
         if: always()
         with:
-          name: rc1-e1-49-reports
+          name: release-e1-49-reports
           path: |
             trial/evidence/
@@ -372,11 +400,12 @@
           if-no-files-found: error

-  rc1-review:
-    needs: rc1-e1-49
+  release-review:
+    needs: release-e1-49
+    if: always() && needs.release-e1-49.outputs.complete == 'yes' && github.run_attempt == 1
     strategy:
       fail-fast: false
       matrix:
         suite: [dev4, logic, precheck, gate]
-    name: 'Review the single rc1 E1 route · ${{ matrix.suite }}'
+    name: 'Review the single 3.1.0 E1 route · ${{ matrix.suite }}'
     env:
       LAB: ${{ github.workspace }}/experiments/design3/layout
@@ -399,22 +428,28 @@
       - uses: actions/download-artifact@v8
         with:
-          name: rc1-e1-49-layout
+          name: release-e1-49-layout
           path: saved
       - uses: actions/download-artifact@v8
         with:
-          name: rc1-e1-49-reports
+          name: release-e1-49-reports
           path: reports
       - name: Confirm every view and both original timing records
         run: |
           python3 -m pip install --retries 3 -r tools3/requirements.txt klayout
-          python3 -B "$LAB/rc1/verify_bundle.py" saved reports/evidence
+          set -euo pipefail
+          mode=--release
+          if [[ '${{ matrix.suite }}' == dev4 && ! -e reports/evidence/verified.json ]]; then
+              mode=--diagnostic-release
+          fi
+          python3 -B "$LAB/rc1/verify_bundle.py" saved reports/evidence "$mode"
+          echo "VIEW_MODE=$mode" >>"$GITHUB_ENV"
       - name: Check the finished layout in dev4 with the original LEF
         if: matrix.suite == 'dev4'
-        run: bash "$LAB/rc1/recheck.sh" saved reports/evidence tools3
-      - name: Restore the same hardware, main checks and rc1 PDK without a layout
+        run: bash "$LAB/rc1/recheck.sh" saved reports/evidence tools3 "$VIEW_MODE"
+      - name: Restore the same hardware, main checks and 3.1.0 PDK without a layout
         if: matrix.suite != 'dev4'
         run: |
           set -euo pipefail
-          bash "$LAB/rc1/pilot.sh" restore trial tools3
+          bash "$LAB/release/pilot.sh" restore trial tools3
           for name in source.sha256 frozen.sha256 stage.txt config_merged.json; do
               cmp "trial/evidence/$name" "reports/evidence/$name"
@@ -458,5 +493,5 @@
         if: always()
         with:
-          name: rc1-e1-49-review-${{ matrix.suite }}
+          name: release-e1-49-review-${{ matrix.suite }}
           path: |
             review/
```

</details>

## Not checked

No release layout was started. The second actual guide input after
timing repair, both detailed routes, routing errors, setup, hold,
skews, Metal3 usage, total runtime, all final physical checks,
precheck, equivalence, gate tests and the independent dev4 recheck
on a finished E1 release layout remain unmeasured. No new density
or alternate circuit was tried.
