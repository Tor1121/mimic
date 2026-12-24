# Two live checks at 48 MHz

## December 22, 2026 · UTC

16:05. Started from 08a804d on a separate branch. The fetch populated
FETCH_HEAD only. Recorded the fetched branch locally and verified
candidate-A peels to 773f7fb. Staging C2 reproduced tree 4554bf95 and
source 5aa1621c. The top-level RTL is the control. The earlier revised
CRC's +1.660450 ns setup and +0.173602 ns hold were for one different
layout before extra delay. No timing credit here.

16:06–16:08. The existing IN example compares a fixed token and sends a
precomputed packet. Instead receive a fresh full-speed OUT with 64 bytes
of DATA0 and decide whether to ACK within 8–30 clocks of the final J.
Capture the Ethernet bytes including FCS and save the verdict at frame
end. No host service during either packet. Use the original C2 and a
simulation overlay made from crc.patch and revision/crcseed.patch. Plain
application failed in five files. Merged around the second match, input
options and cleanup. Kept the direct host enable rule, with auxiliary
result readback zero when disabled. Built both replay simulators.

SM0 consumes Manchester bits and owns profile A (CRC32). With MANCH
set, SM0 alone has the recovered receive input. IRQ2 and IRQ3 are held
low under its IN_BASE to keep the common six-one stuffing rule from
discarding Ethernet data. SM1 matches both wires of a fixed OUT including
CRC5. SM2 can still use NRZI and destuffing on input with profile B
(CRC16). SM3 drives raw two-bit ACK symbols. MANCH forces coded output
to Manchester on every machine. A simultaneous coded NRZI transmitter
or a second independent Manchester receiver is unavailable. There is
only one pair selection and one stuffing policy.

16:08–16:10. The first attempt left the 16-bit header in the shift
count. The USB bytes shifted and the remainder was 0x0004. Cleared ISR
on the enable edge and allowed the forced FIFO reads to retire. Both
links then delivered the bytes. Replaced a potentially unbounded wait
for CRC_OK with a sampled bit. The first 64-byte Ethernet case left
only a few clocks spare. Chose 68 including FCS to sweep both owner
orders and the FCS itself. The first sweep accidentally drove data
during setup. Restored idle until the measurement starts. Endpoints
and five controls passed on both simulators before the full sweep.
No layout started.

16:11:53. Completed 482 consecutive start clocks on both models and both
compiled Verilog images. At 48 MHz the first full clock after Ethernet
starts is 25. The nominal end is 2942.24 clocks. The last ACK sample is
start + 2435. Requiring a whole clock before the end gives 506 as the
last start. Inputs have 100 ppm Ethernet offset and 5 ns edge jitter.
The endpoint and packet length are fixed. Payloads vary at constant
stuffed duration.

| USB start, inclusive | C2 | Two units |
| --- | --- | --- |
| 25–113 (89) | ACK, no good Ethernet verdict | Both |
| 114–506 (393) | Ethernet good, no ACK | Both |

Both saved the payloads. All 482 dual ACKs started 8 clocks from J,
with exact drive and release. The five controls cover each link alone,
bad USB CRC, wrong endpoint address and a damaged Ethernet payload.
The dual design withheld ACK on both USB faults and still answered
on Ethernet damage. With setup and readout this was 1,791,010 C2
and 1,791,984 trial clocks. Every output, enable and read matched RTL.

A different priority cannot restore the lost state. Disabling the
single unit restarts from its configured seed. PIO cannot load a saved
arbitrary remainder. At start 506 even an ideal one-bit-per-clock
replay of Ethernet after the USB check needs 544 clocks with fewer
than 100 left before frame end. Replaying USB after Ethernet misses
ACK. Fixed comparisons cannot handle arbitrary payloads. The earlier
software recurrence costs 32 clocks per bit against four available.
This rules out those workarounds, without claiming a lower bound for
all possible programs. The measured live requirement justifies routing.

16:12. Staged the combined circuit as variant two. Source eaa793b2,
tree c9343a0a. Also mask inactive auxiliary control readback after
switching back from a nonzero route. Repeating the sweep and checking
the inactive case separately. Requested 50%, 51%, 52% in parallel
with the same 20.833333 ns clock and a second pass using thresholds
0.330/0.400 ns. Count only distinct actual placements. Each must reach
+0.50 ns setup and +0.15 ns hold, with +0.30 ns hold preferred.

16:12–16:15. Pushed 412c0ef. Run 51106160343 accepted all three
requests. Jobs 157814000279 (50), 157813999827 (51), 157814000468 (52)
were queued. Local preparation reproduced all three source trees and
periods with only the requested density changed. The hold jobs take
the six path reports and database from each corresponding ordinary
route. Neither preparation nor a queue entry supplies timing.

The final source repeated all 487 trials and 1,791,984 clocks with
identical observations. There are 58 distinct USB payloads and 58
different CRC16 values in the duration class. Lint and generated
register comparison passed. All 91 focused CRC cases matched Verilog
on 117 chips for 70,876 clocks. The internal handover test passed for
both latch and flip-flop storage. A separate 56-clock case drove the
auxiliary controls and saved result nonzero, released EN and returned
the route to zero. Both previously unused addresses and both virtual
pins read zero again.

The direct whole-core proof was still solving its first fill after
three minutes. Stopped it after a two-step proof succeeded. Compared
all 236 CRC state bits and outputs for arbitrary inputs, then used
the equivalent CRC in C2. The first split run checked that the added
header symbols were unused by the unit. Repeated with the exact C2
header in both unit proofs. Both versions passed with zero and one
fill. The second step matches 5,608 original state bits by alias, edge
and reset, compares their updates, all outputs and the SRAM interface.
It holds four route bits and three auxiliary control bits at reset,
leaving the other 233 extra bits free. All addresses remain legal
except a direct write setting a route bit. Each fill includes a legal
input witness and an enabling write that breaks the invariant. This
uses flip-flop storage and compares the instruction selectors separately
from their consumers. See [reproduction steps](../experiments/two_crc).

16:15–16:16. Added a second sweep with a new Ethernet sequence, payload,
FCS and jitter seed at every starting clock. Run clean, with an FCS
bit changed, and with a USB CRC bit changed at equal stuffed duration.
Tightened the original C2 check to require the exact ownership boundary.

Notes for follow-up. Keep the ordinary and held reports separate. Check
the actual placement in the ordinary log, then use the minimum of all
three setup and hold corners independently for its held route. A
missing or repeated placement still needs another build. Check the
latch census against the new netlist before qualification. The existing
C2 certificate reader hardcodes 2,963. Do not reuse that count blindly.

After timing passes, use the staged candidate-A source 9ee3be29 for
the full mutation inventory and cross-check the CRC delta against
5aa1621c. The tagged top-level source is the control. Preserve all
original tests, isolate the two newly added software test files when
reproducing the original common total, and report the new files
separately. Require all 39 held-out files and the original six expected
failures. No fault or full replay credit from the focused checks.

16:18. All 1,446 varying-frame cases matched Verilog for 5,321,280
clocks. Every clean pair passed. On each of 482 USB CRC errors the
device withheld ACK and accepted Ethernet. On each of 482 FCS errors
it rejected Ethernet and delivered the exact ACK on time. Repeated
all 487 C2 cases with the exact split required, again 1,791,010 clocks.
The five final trial controls also passed for 18,224 clocks. The three
layout jobs are still queued. No physical result yet.

## December 22 · first 50% placement stopped before detailed routing

17:08:42 UTC. Run 51106160343, job 157814000279, step 47.
Mimic.AvoidSRAM raised “a special net or a pin would be disturbed”
in detour(). This is an incomplete layout with **no post-route
timing result**. The [report receipt](../experiments/two_crc/evidence/50-stopped.json)
identifies the original archive. The six jumper insertions on five
nets in the antenna log cannot identify the responsible guide.

18:59 UTC. The archive contained hashes of the five repair inputs but
no ODB. The command-line download failed. Retrieved artifact 17570979430
through the repository connection and verified the staged source and
merged configuration against the local 50% preparation. Started a local
rebuild using the pinned image, process files, four threads and the same
48 MHz configuration through Project.RepairRouting. Left the two other
jobs running.

19:24. The local metrics matched through step 40. Only runtime fields
differed through 44. Neither the initial global guides nor those after
antenna repair showed any deep protected crossing. The first lookup
assumed a flat step 44 directory. Read its nested ODB from the following
step's input manifest instead.

19:33:46. The [52% attempt](../experiments/two_crc/evidence/52-stopped.json)
in the same run, job 157814000468, stopped at exactly the same check at
step 47, line 141. Its database digest begins 1c18eec4. The error alone
does not identify its net. 51% remains in progress.

19:47:56. **Reproduced 50%.** All five hashes match the archived
repair input, including ODB
`1e8f89f5a211826585e2876cc8dd7e5e53182e3356432af3c0dbccf4dcb8c011`.
The old callback raised on the first of these two ordinary signal nets.
Both flags are terminal only. Neither net is special and neither guide
is a jumper. Coordinates are in database units, 1,000 per micrometre.

| Net | Driver to SRAM input | Layers | Terminal rectangle (x, y, X, Y) |
| --- | --- | --- | --- |
| net17931 | hold17935/X to A_ADDR[2] | Metal2–Metal3 | 122400, 338400, 129600, 345600 |
| net17941 | hold17945/X to A_ADDR[5] | Metal2 | 122400, 338400, 129600, 352800 |

The post-global timing repair introduced these crossings. The old test
inspected the entire blocked rectangle on any net reaching the interior.
It caught a legitimate pin on the rim because another part of that
net crossed the interior. The [new planner](../experiments/two_crc/guides/rim.patch)
keeps the rim objects, retains one grid cell of each approach and bends
the interior path outside the macro. Each protected plan must keep all
exterior layer cells and form one connected graph using explicit vias.
If this fails, or the net is special, a supply, has a jumper or has
a deep terminal, neither guide pass touches the net. Diagnostics give
net, layers, box and all three flags. No underlying wire or pin changes.

19:50. [Database replay](../experiments/two_crc/evidence/50-guides.json)
found 20 detours including both address nets, 365 boxes replaced by 140,
zero short links moved. All 241,150 terminal associations across
45,396 nets and 132,063 terminal or jumper guides matched. The new
regression failed on the original planner. All three new tests and all
43 unchanged layout tests passed. The independent graph check covers
32 bend indices and both actual output paths. This fix is reusable by
C2 and the double store where they share the same planner, grid and
rim problem. No physical improvement is assumed for either.

19:51. Retrying 50% and 52% only, with repair inputs archived, variant
two-rim, tree 77349115. Source eaa793b2, clock and final checks remain
unchanged. Connectivity of guides is preliminary. Require the final
antenna, route, LVS, supply, timing and other checks before acceptance.

19:51–19:53. Run 51154017100 accepted just the 50% and 52% retries
at ccdd6fd. The 51% job in 51106160343 was still running. Do not
repeat it unless it fails in the same guide guard.

The actual step-47 callback completed on the local copy and wrote
ODB 14d1470b. The first independent readback rejected a via in the
last grid row on net15758. This row is 12,240 units tall. The second
attempt used the grid lines but missed the upper die edge 710640.
Including that edge as the last boundary fixed the reader. No further
planner change. [All 20 edited nets](../experiments/two_crc/evidence/50-readback.json)
had a single connected guide component before and after. For net17931
the edit replaced three interior guides with seven, and for net17941
seven with seven. See [reproduction](../experiments/two_crc/guides).

### LibreLane 3.1.0rc1 · preliminary only

21:35 UTC. The tool recommendation changed. The original 50% and 52%
stops in 51106160343 remain guide failures. The 51% route started at
18:48:53 and was left running. Cancelled 51154017100 while **both**
replacement routes were still queued (157981717218 at 50% and
157981716895 at 52%). Neither produced a timing result. Supersede them
with dev4 after compatibility checks. All earlier builds in this
notebook used rc1. No rc1 measurement counts toward the final set.

### LibreLane 3.1.0.dev4 · compatibility

21:36–21:39. Pulled the [pinned image](../experiments/two_crc/dev4/toolchain.sh).
The first two inspections preceded container creation. Once running,
the image reported 3.1.0.dev4 and selected ihp-sg13
`89d42ee6d2fd9b50b86a1aada6fee6673c3e6008` in its own pdk_hashes.yaml.
Verified [four release archives](../experiments/two_crc/dev4/pdk.sha256)
and the expanded tree. The LEF digest begins a3eb8384. The system Python
lacked the geometry module. The layout environment verified the SRAM
supply map against this LEF and GDS.

Staged `two-dev4`, tree 9f8d6548, src 63878ae2. All RTL matches two-rim.
The [flow patch](../experiments/two_crc/dev4/flow.patch) keeps stripe
extension and uses Mimic.CheckPowerGrid with tool errors propagated.
IR-drop is explicitly on. IR and Magic extraction run their built-in
steps. No temporary LEF, master exchange, error waiver or change to
routing. The generic push build is excluded on this experiment branch
to prevent additional rc1 builds. Use the versioned experiment workflow
only after reviewing the pilot.

21:39:52. The first preparation hit a read-only synthesis cache at
`/home/agent/.cache/YoWASP`. Retried in the installed tools environment.
Started **one** local 50% pilot. Measured initial density 0.5000.
At step 21, before the SRAM stripes, the tool printed
`[PSM-0069] Check connectivity failed on VPWR.` and the same for VGND.
Step 22 added 11 stripes on each rail. At step 23 both nets reported
all shapes connected and both error files were blank. Step 32 passed.
[Grid states](../experiments/two_crc/evidence/dev4/pilot-grid.json)
include the pre-extension counts carried into step 22. These are separate
from the zero readings after extension.

21:41–21:47. In parallel, checked compatibility on a previously routed
reference at 996ecfef. Used its DEF, SDC, powered netlist and parasitics,
without carrying over metrics, rerouting or using any timing numbers.
[Inputs and results](../experiments/two_crc/evidence/dev4/reference.json).
The first copy lacked the template (`Path provided for variable
'FP_DEF_TEMPLATE' is invalid`). Restored the template. Then
`SpiceExtraction: missing required input 'gds'` because the archive
ended at STA. Both stream-outs completed. Used the primary GDS.
Read the original LEFs and DEF into a new dev4 database. Both rails
passed Mimic.CheckPowerGrid. The first IR replay used the SPEF directory
name and failed with `No SPEF file found for the default corner.`
Restored the actual STA key `nom_*`. [IR report](../experiments/two_crc/evidence/dev4/reference-irdrop.rpt)
passed on both rails, VPWR 0.214880 mV and VGND 0.159863 mV worst drop.
No top-level voltage-source locations supplied. These are block estimates.

**Blocked at Checker.IllegalOverlap.** Magic used the original LEF and
DEF. The [exact error](../experiments/two_crc/evidence/dev4/reference-error.log)
is `12 Magic Illegal Overlap errors found. - deferred`. The flow exited
2 even though LVS finished with `Final result: Circuits match uniquely.`
and zero device, pin, net, property or total LVS errors. The
[12 entries](../experiments/two_crc/evidence/dev4/reference-feedback.txt)
all read `Illegal overlap between obsm4 and metal4 (types do not connect)`.
The existing geometry checker placed them on nine stretches of supply
stripe over empty layout inside the SRAM. This is separate from the
OpenROAD connectivity check. The same issue may affect C2 and the
double store. Keep the original LEF and stock overlap checker enabled.
Reported the failure before any additional layout. No further starts.

21:48. Default Python lacked pytest. In the layout environment 86
unchanged measurement, grid and archive tests passed. Three new
regressions rejected substituted check views, disabled checks and
mixed IR versions. Checked the actual step environments for the
original macro LEF. The pilot is still running. No dev4 timing result.

21:49. Removed whitespace-only context padding in the patch. A fresh
stage reproduced the pilot tree and src digests. All 43 unchanged
layout tests, three SRAM pin regressions and the combined 89 reader
and flow tests passed. The pilot reached clock-tree synthesis.

22:19. Push 25ab219 started no layouts. Checked the dev4 database
bindings for the guide, terminal, jumper, congestion and special-net
methods. All are present. The pilot is in global routing at step 41.
The router disabled nondefault spacing on pairs of clock nets and
repeated the congestion iterations. No step 47 result yet.

Compared the saved reference DEF to both pilot DEFs, after
Project.ExtendPowerStripes (step 22) and post-CTS repair (step 39).
The complete section from `SPECIALNETS ` through `END SPECIALNETS`
inclusive was identical in all three files, 1,734,610 bytes, SHA-256
`5d861ae8547e37dc93bf34c54bd811e35e3356633ce0ade0e550220032bf64aa`.
The shape reader found the same 10,895 VPWR and 10,745 VGND shapes,
including vias. The step 39 geometry check found 22 supply stripes
and nine gaps. Replaying the **reference** feedback on that DEF again
placed all 12 entries on the nine gaps. The pilot has yet to produce
its own extraction. Keep the other densities and extra hold pass on
hold pending resolution of the overlap checker. The preliminary 51%
rc1 route remains active.

### December 22, 22:34 UTC · dev4 overlap decision

The accepted procedure keeps the original SRAM LEF, keeps the raw
Magic count and uses the placed geometry to judge every entry. The
earlier hard stop remains recorded above. The pilot is still in step
41 with the original configuration. Keep its routing work, then replay
the affected checks with the new setting.

22:35. Staged tree 1784d19d, src 5416af35. Compared the merged config
with the pilot. The only change is `ERROR_ON_ILLEGAL_OVERLAPS: false`.
The post-stripe check, IR, LVS, antenna and other settings are identical.
Every ordinary and held route must pass `macro_supply.py overlaps`
with its own extraction feedback and final DEF. Check the entry count
against both extraction and final metrics. Recheck on archive restore
and retain hashes of the feedback, extraction state, DEF and metal map.
The workflow includes ten prechecks for both passes at each remaining
density. The pilot will be checked locally.

22:35:58–22:37:53. Replayed Magic extraction through the LVS checker
on the saved reference using the new config. Exit 0. The original LEF
was supplied. Magic warned `12 Magic Illegal Overlap errors found.`
The new extraction's feedback matched the earlier file byte for byte.
The geometry check on its own DEF and feedback passed all 12 entries
on nine gaps. The LVS report was identical, with zero differences.
[Reference replay evidence](../experiments/two_crc/evidence/dev4/reference-geometry.json).
This establishes the procedure only. No credit toward pilot sign-off.

22:38–22:40. The first direct test invocation lacked a main entry point.
Added it and ran the three new tests. Mutating the first box rejected
a different kind, a box outside the SRAM, one between stripes and one
on real Metal4. Missing or repeated entries and a different DEF also
failed. The first combined invocation used a nonexistent test filename.
Corrected it to test_margin_decision.py. All 149 tests passed.
Started generating the reference top-level LEF for a local precheck.

22:40–23:11. Reference precheck, same dev4 PDK and top-level files.

* First run passed eight of ten. The local installation had unpacked
  only the five-layer directory. DRC reported `Error reading default
  DRC rules` for `sg13g2_tech_default.json` with `No such file or directory`.
  The Verilog reader reported the submission .v file `not found or is
  a directory`. A symlink led outside its input mount. Restored the
  shared rules from the verified common archive and used file copies.
  Added a check for the shared rule digest. CI unpacks the full archive.
* Second run passed DRC and syntax but moving the previous report directory
  left the pin-label check without an output directory. It reported
  `Unable to open file` on `reports/drc_pin_label.xml (errno=2)`.
  Restored that directory. The local repeat wrapper first stopped at
  `top: unbound variable`. Set the same top name and verified the
  [four inputs](../experiments/two_crc/evidence/dev4/reference-precheck.sha256).
* Third full invocation [passed all ten](../experiments/two_crc/evidence/dev4/reference-precheck.xml)
  in one run. Local precheck used the installed support environment
  with the dev4 image's KLayout 0.30.12 executable. This is the saved
  reference. Require a separate report per actual layout.

23:11. The 50% pilot has spent 78 minutes in global routing, including
16 clock-net spacing relaxations by the router. No new placements
released. The preliminary rc1 job remains in progress.

23:45 UTC. The foreground log stopped updating when the outer client
closed. Confirmed the dev4 process and router are alive inside the
container. The pilot's internal flow log shows 22 clock-net spacing
relaxations, still in step 41. At this pace the six-hour hosted job
limit could matter for the next two placements. No final timing
measurement. The 51% rc1 route is also still active.

Reran 149 archive, measurement and decision tests, three pin
regressions and all 43 unchanged layout tests on the updated staging.
All passed. Scheduled hourly follow-up on this pilot for the next
48 hours alongside the daily notebook task. Require its own complete
sign-off before the 51% and 52% release. The reference checks alone
cannot release those jobs.

## December 23, 2026 · UTC

### LibreLane 3.1.0rc1 · 51% preliminary, incomplete

00:35–00:37. Run 51106160343, job 157813999827 finished before the
queue check. The [51% archive](../experiments/two_crc/evidence/51-stopped.json)
shows that repair completed. The job stopped during step 66, Magic DRC.
The exact annotation was `The action 'Build the staged circuit at 48 MHz' has timed out after 337 minutes.`
There is no step 66 output state or final metrics file. This run never
completed extraction, LVS or the extra hold pass.

The ordinary route's step 59 output matches the IR input. At an initial
51% the slow setup slack was +1.524864 ns and fast hold +0.196504 ns.
These rc1 figures are diagnostic only. With all routes finished and all
three holds still queued, requested cancellation. Verified cancelled
status on 158167738749 (50%), 158167738699 (51%) and 158167738854
(52%). No rc1 rerun.

### LibreLane 3.1.0.dev4 · 50% pilot

00:37. Global routing finished in 1:55:46.657 and antenna repair
completed. Step 45, post-global-route timing repair, is active.
Step 44 output and step 45 input are byte-identical. Recorded and
rechecked the [checkpoint hashes](../experiments/two_crc/evidence/dev4/pilot-45-input.sha256)
for both states and all ten input files. About 3.6 GiB free.
No pilot sign-off yet. Neither remaining density has launched.

04:48–04:49. The pilot ran CTS with `CTS_APPLY_NDR="half"` and global
routing with `GRT_OVERFLOW_ITERS=50`. The step configurations and Tcl
inputs agree. Step 41 took 1:55:46.657 and logged 22 clock spacing
relaxations. Step 45 took 4:58:41.440 and logged another 52. After
step 46, step 47 stopped in `Mimic.AvoidSRAM` at obstacle.py line 165,
before the editor could visit any net.

```text
AttributeError: 'dbBlock' object has no attribute 'getDb'. Did you mean: 'getDft'?
```

05:00–05:03. Reported the stop. Saved the original logs, configuration,
failed step and [input hashes](../experiments/two_crc/evidence/dev4/pilot-47-input.sha256).
Step 46 output, repair input and guide input matched. The earlier API
probe checked guide and net methods and missed the block lookup. The
dev4 reader already supplies the technology object. Passed it directly
to the [editor](../experiments/two_crc/dev4/reader.patch). This also
applies to C2 and the double store if using the same lookup on dev4.
The new reader regression reproduced the missing method on the old
script and passed with the fix. A direct replay on the saved database
rerouted 14 nets, replacing 128 guide boxes with 106. No short links moved.

05:03–05:06. With the flow stopped and only the idle container left,
renewed it from the identical pinned image to cover detailed routing.
The first launch saw the old container name still in use. Retried
after removal completed. Rechecked the PDK and source hashes. Resumed
the pilot at `Project.RepairRouting` from its saved state at 05:06:26,
tree `c7cbc277`. Preserved placement, CTS, global routing and steps
1–46. The only difference in the resolved configuration is the approved
`ERROR_ON_ILLEGAL_OVERLAPS=false`. Require the geometry check on the
pilot's own feedback. The guide step passed and its output matched the
direct replay byte for byte. [Step 47 evidence](../experiments/two_crc/evidence/dev4/pilot-47.json).
The provisional detailed route is running. No final timing yet.

### LibreLane 3.1.0.dev4 · clock spacing for new layouts

05:05–05:09. Prepared configurations only. Compared the merged files
and checked both options through the pinned version's variable parser.
The first parser probe tried an unavailable `Classic` import. The CTS
and global routing step classes provided both definitions directly.

| Configuration | CTS_APPLY_NDR | GRT_OVERFLOW_ITERS | Status |
| --- | --- | ---: | --- |
| Existing 50% pilot | half | 50 | Reconstructed source hashes matched |
| Fresh 50%, 51%, 52% | none | 50 | Configuration checked only |
| Fallback at 50% | half | 5 | Configuration checked only |

The default for new two-CRC layouts changes only the clock rule. No
other setting or check changed for this trial. Use `DEV4_CLOCK=pilot`
for archive reconstruction and the 50% pilot's extra hold pass, which
inherits its clock tree. For each pass the [clock report](../experiments/two_crc/dev4/clock_report.py)
records both settings and the signed setup and hold skews with the two
slacks at each extracted corner. Check the final metrics against the
outer post-route timing state again when unpacking the archive.

Compare overflow only at identical settings, including the control.
Review final setup, hold and skew after detailed routing. Separate
density effects from changes in spacing. If timing gets worse, report
it and retry that density with `DEV4_CLOCK=half5`, keeping all other
settings and checks. No timing or overflow comparison made yet.

The 213 archive, measurement, decision and dev4 tests passed, as did
the reader regression, three guide tests and all 43 unchanged layout
tests. The pilot still needs both routes and the remaining physical
checks. The 51% and 52% jobs await pilot sign-off.

### LibreLane 3.1.0.dev4 · 50% pilot stopped after the provisional route

14:47:45. The resumed `half` / 50 run exited 1 at step 47. Its provisional
route reached zero routing and antenna violations. Two errors prevent
using the result. [Errors, measurements and file hashes](../experiments/two_crc/evidence/dev4/pilot-strength-stop.json).

* The disconnected-pin step reported `Some inputs of instance 'u_core.g_sm\[1\].u_fifo.g_word\[3\].u_gate' are not connected- add it to IGNORE_DISCONNECTED_MODULES if this is intentional`.
  The count was two, one critical. The netlist really lost the FIFO gate's
  CLK input between detailed placement and CTS. The input was already
  absent before the guide editor. No exception was added.
* The sizing planner then stopped in strength.py line 67 with
  `ValueError: Expected units, a corner and three libraries`. The
  provisional directory was temporary. Its metrics and the outer log
  survived, but the temporary database and timing reports did not.
  A subsequent failed probe now keeps its directory. No final timing
  or sign-off from this attempt.

15:35–15:40. Reported both errors. Verified the image, PDK and
[step 36 placement checkpoint](../experiments/two_crc/evidence/dev4/pilot-36.sha256).
Replayed CTS alone with `none` and 50 overflow iterations configured.
It lost exactly the same input. Nine clock leaves had four gates each,
and clknet_leaf_2_clk had three. The added gate check restores the
missing input only for a unique vacancy. It checks all 40 paths through
non-inverting buffers to clk and compares the original signal connections.
The netlist diff contained one added line, `.CLK(clknet_leaf_2_clk),`.
The unchanged disconnected-pin step reported two pins, one critical,
before the repair and one pin, zero critical, after it.

15:36–15:43. Independently ran dev4 post-route STA on the saved
reference. The log echoes define_corners but prints library messages
instead of read_liberty commands. There is no resolved.sdc per corner.
The [dev4 adaptation](../experiments/two_crc/dev4/postcts.patch) checks
the slow corner, three library paths and constraint path against the
step configuration and reuses the corner's Tcl environment and base
constraints. It retains the 0.0002 ns reproduction check. The sizing
replay reproduced −2.9301362166 ns as −2.930136 ns on the reference.
A second run traced the 57 proposed changes. The diagnostic estimate
after repeated cell swaps was −7.645994 ns, while the last selected
worst path reported −0.761119 ns. These two queries disagreed on the
modified graph. The estimate does not select changes or supply a final
result. Require fresh extraction on the rerouted design.

For disk space, compressed the preliminary 50% run and the diagnostic
runs separately. Checked each archive against its files and retained
checksums. The first duplicate cleanup hit read-only directories and
sudo was unavailable. Rechecked the remaining files and used their
owning container for cleanup. The pilot's earlier steps and stop47
remain available. The second failed attempt is saved in stop-strength.

### LibreLane 3.1.0.dev4 · restarted 50% pilot

15:43:17. Restarted from the last intact placement, step 36, on tree
`aac85515`, without repeating placement. The original run had exited.
The only resolved differences are `CTS_APPLY_NDR="none"` and the added
gate check after CTS. `GRT_OVERFLOW_ITERS=50`. Keep `DEV4_CLOCK=none`
for this pilot's reconstruction and extra hold pass. The old pilot
instructions above apply only to the failed run.

15:44. Steps 37 and 38 completed. Both netlist hashes match their
respective isolated replays. The new clock connection is the only
change, and the corrected state entered step 39. All 43 unchanged
layout tests, four new clock and sizing tests and 213 archive,
measurement and dev4 tests passed. The gate check and timing reader
also apply to C2 and the double store where they use the same flow
and clock structure. No other density released.

### Dec 23 · dev4 timing records for the repair planner

The first 50% run (half, 50 iterations) already exited 1 at 14:47:45 UTC
with `ValueError: Expected units, a corner and three libraries`. The
15:43:17 restart (none, 50 iterations, tree `aac85515`) was in step 46
when the fix arrived. It has the earlier independent reader. I left
the process and its files alone. Neither run contains `92d4f51b`.

Cherry-picked `92d4f51b` as `ec2593d`. The staged plugin has an extra
import for the guide step, so the original three-line context failed a
dry application at line 9. Applied the same changes with one line of
context and pinned the resulting layer in the two-dev4 manifest. Only
the provisional post-route STA step receives the new Tcl file.
The planner retains the independent library, constraint and reference
slack checks. Existing tests and circuit files are unchanged.

Prepared 50%, 51% and 52% without launching a layout. Each copy has
tree `8f7d250614b55d226028803a5e8a6d4927174c02` and src
`30f0f43d0247a458f899fb45de223dbbc2b2fd90`. Only the repair plugin,
`corner.tcl` and its new test differ from the running tree. Checked the
reverse patch on each copy, compared circuit files and verified that
the merged configuration differs from the pilot only by density.
All 25 checkout layout tests and all 44 layout tests in each staged
copy passed. The clock, guide and pin checks and 213 further tests
passed as well.

First use of the recorder was an isolated timing replay in
`corner-stage`. The initial attempt at 16:25:35 failed before timing
with `Path provided for variable 'FP_DEF_TEMPLATE' is invalid`.
Linked the required template directory and reran on the saved
extraction from 16:25:55 to 16:29:21 UTC. Exit 0. Each of the three
corners logged the units, corner and three matching library paths,
and wrote an 8,384-byte `resolved.sdc` with the clock constraint.

In the pinned dev4 image I exercised the staged plugin's configuration
logic with all nine tool calls stubbed. Only `OpenROAD.STAPostPNR`
received `STA_EXTRA_CORNER_TCL_FILE`. The caller's configuration was
unchanged. The real timing replay above used that setting directly.
The original staged reader from `c7cbc277` consumed the recorded
commands and SDC and reproduced the saved slow setup value of
−2.9301362166 ns as −2.930170 ns, within the unchanged 0.0002 ns
tolerance. This is a diagnostic reference, separate from pilot timing.
The current staged reader reproduced −2.930136 ns. Both selected
the same 57 changes (sorted JSON SHA-256
`75af0701c49834087b38564a22e59332e64ab753ea403c54655752beef507ec5`).
Saved `corner-timing.tar.zst` and its checksum. A second archive
comparison under another user namespace reported different ownership.
Rechecked in the original namespace and matched every file by SHA-256
before removing duplicate replay outputs.

At 16:32 UTC the 50% restart was still active in step 46. No full
layout has started with the recorder. Record the first actual run
with the fix separately from this diagnostic. Use the pinned layer
for every new copy. Keep the running pilot's original identity for
evidence checks. The hold flow replaces the repair step. The 51% and
52% releases still depend on a complete, checked pilot.

### Dec 23 · correction and clock nets in the repair list

Reverted the extra recorder and its staging layer in `3be07f7`.
This supersedes the instructions above to carry `92d4f51b` forward.
No full layout ran with that change. Kept the independent dev4 reader.
A fresh 50% preparation reproduced the active pilot's tree `aac85515`,
source hashes and settings. All 24 checkout layout tests, 43 staged
layout tests and four clock and timing reader tests passed. The
existing checks and the active pilot are unchanged.

**Yes, the electrical repair list includes clock nets.** I checked
the saved dev4 50% full provisional route (half, 50 iterations).
The temporary routed database is gone. The outer log retains the
output of `electrical.explain` at each extracted corner. I matched
each reported fanout driver to its net in the step 45 netlist, used
the saved step 47 guide database for signal types and checked the
counts against `trial-metrics.json`. All three corners agree.

* Of 113 fanout failures per corner, 112 are CLOCK nets. Only
  `net17047` is a data signal. The clock loads range from 10 to 18.
  All three standard cell libraries specify `default_max_fanout : 8`.
  The reported limit is 8 even though the design constraint is 10.
* `electrical.explain` maps a failed output pin to a net without
  checking the signal type. It sorts by priority and then name.
  Fanout comes first, placing `clknet_leaf_0_clk_regs` first.
  `repair.plan` appends delay nets and calculates sizes afterward.
  The earlier reader error interrupted sizing before `repairs.json`
  could be written. The clock selection precedes sizing and hold.
* The restarted 50% pilot (none, 50 iterations) has the same 112
  clock violations after CTS and again immediately before detailed
  routing. All 114 register leaf connections are identical before
  and after the gate fix. At leaf 0, `clkbuf_leaf_0_clk_regs/X` drives
  11 register CLK inputs and `clkload28/A` from step 37 onward. Even
  without the dummy load, 11 exceeds 8. The CTS log reports a
  clustering size of 8, yet only 114 leaves for 1,523 original sinks.
  The overload already exists before the first routing round.
* Replayed the unchanged `split_signal` procedure on the separate
  saved routed reference ODB. The same named net had a wire, no
  boundary pins, no special wiring and type CLOCK. The only failed
  condition was the signal type. The exact error was
  `expected a routed internal signal on clknet_leaf_0_clk_regs`.
  No clocks were excluded or treated as data signals.

The current pilot entered step 48 at 16:38 UTC. Leave its route
running and preserve the resulting evidence. Its own extracted
repair list and stop status remain pending.

#### Isolated CTS replay, 16:43:01–16:46:34 UTC

Verified the step 36 checkpoint hashes. Replayed just CTS, the
unchanged gate check and the first post-CTS STA step in a fresh
directory. The sole resolved setting change after normalizing the
working directory was `CTS_SINK_CLUSTERING_SIZE` from automatic to 7.
Both used `CTS_APPLY_NDR=none`, `GRT_OVERFLOW_ITERS=50`. Exit 0.
[Measurements and input hashes](../experiments/two_crc/evidence/dev4/clock-fanout.json).

| dev4 post-CTS, 50% | Register leaves | Loads per leaf | Clock fanout failures |
| --- | ---: | ---: | ---: |
| Automatic | 114 | 7–18 | 112 |
| Explicit 7 | 265 | 3–7 | 0 |

The replay reported zero fanout, capacitance and slew violations.
The existing gate check repaired the same missing gate input. My
first connectivity diagnostic compared net names across an inverter
renamed by CTS and stopped at `_54218_/CLK`. Tracing through buffers
and inverters with polarity preserved verified both trees against the
original placement for all 2,803 register, 40 gate and two memory
clock inputs. All 40 gated outputs still drive their original nets.

The explicit size is a candidate for a retry if the pilot stops.
The test ended before routing. It establishes neither extracted
timing nor final electrical closure. No production setting changed
and no new long layout started.

### Dec 23 · 50% dev4 repair stopped on a routed clock

19:56:59 UTC. The automatic clustering run (none, 50 iterations)
exited 1 at step 48. The exact error was
`Error: mimic_repair.tcl, 266 expected a routed internal signal on clknet_leaf_0_clk_regs`.
I reported the failure before starting the retry.

The independent timing reader completed. I matched the 145 nets in
`repairs.json` to the actual pre-fill database supplied to the split
step. Of those nets, 112 were clocks and 33 were data signals. The
first was a clock with 12 loads, a wire, no boundary pins and no
special wiring. The type check correctly rejected it. The provisional
route had zero DRC errors, antenna violations and critical disconnected
pins. There is no final timing or physical sign-off from this attempt.
[Failure, settings and hashes](../experiments/two_crc/evidence/dev4/pilot-clock-stop.json).

Kept both logs, the repair plan, trial metrics and input configuration
in `stop-clock`. Compressed steps 37–48 including the complete provisional
route, extraction and failed split, compared the archive with the
originals before removing duplicate files and retained the digest
`25a8c48c4e40ddca65212e54536a314dc40301bac97172f30b1ddba345f41469`.
The earlier seven-sink and reference diagnostics are in a separate
verified archive. The original placement and earlier stops are intact.

### Dec 23 · 50% dev4 retry with seven sinks

20:38:20 UTC. Verified the step 36 checkpoint, dev4 image, pinned PDK
and shared rules. Restarted at CTS from the existing placement, tree
`aac85515`. Only `CTS_SINK_CLUSTERING_SIZE` changed, from automatic to 7.
The merged file matches the isolated replay. Kept `CTS_APPLY_NDR=none`,
`GRT_OVERFLOW_ITERS=50`, the original LEF and all checks. No clocks
were filtered out. Future dev4 builds use the same clustering size.
The clock report checks it against the merged file, CTS step and
inherited hold settings.

The CTS netlist and the first post-CTS electrical report matched the
isolated replay byte for byte. Step 38 passed. Step 39 reported zero
fanout, capacitance and slew violations before routing.
The 43 staged layout tests and 213 layout, archive and measurement
tests passed. I also checked that inconsistent clustering settings
are rejected. The 51% and 52% runs still await the full pilot checks.

Added the missing notebook entry to the document index in `8593bcd`.
All 237 tests in `sw/tests/test_docs.py` passed unchanged.

### Dec 24 · 50% dev4 pilot, first provisional route

16:49 UTC. Step 48 is still running. The initial placement target in
step 30 was 0.5000 at 20.833333 ns. The resumed pilot uses
`CTS_APPLY_NDR=none`, `GRT_OVERFLOW_ITERS=50` and
`CTS_SINK_CLUSTERING_SIZE=7`. Rechecked all 11 checkpoint hashes,
the step 36 to 37 state handoff, the pinned PDK with shared rules
and the SRAM LEF against the staged original.

* Step 47 had one fanout violation at the typical corner. The output
  `_28601_/X` drove nine loads against a limit of eight on `_02606_`,
  a SIGNAL net. No clock exceeded the limit in that report. The
  extracted repair plan is still pending.
* Compared the step 46 database with the output of `Mimic.AvoidSRAM`.
  All 45,281 nets retained their types, all 240,372 instance terminals
  and 45 ports retained their connections, and the 132,032 guides
  marked as terminal connections or jumpers retained their boxes,
  layers and flags. The step changed 31 nets, including one short link.
* At 08:26 UTC the first 60 iterations ended with 92 shorts and
  21 spacing violations. Of the [113 reported boxes](../experiments/two_crc/evidence/dev4/seven-round0.drc),
  108 lie near the SRAM's upper right corner, within x 238.460–258.875
  and y 340.520–364.260 µm. The other five lie at y 431.860–432.660 µm.
  Nine entries mention a net whose guides changed. Seven separate
  entries are Metal3 shorts on `delaynet_4_clk`. Its guides did not
  change. These counts alone cannot establish the cause of congestion.
* Preserved the first route and report in `seven-route/round0.tar.zst`.
  Both extracted files matched their source hashes. The ODB SHA-256 is
  `b54b6012dfd6abc849481432a5d051b68b978ff470191e7a6a65140c165d6bee`.
  The antenna check found 42 nets and 43 pins in violation. The flow
  inserted 49 diodes and began another detailed route at 08:27 UTC.
  At the daily check it had reached 90% of iteration 58 with 196
  provisional violations. Left the router running.

The first detailed route alone took 11 h 05 min 41 s here, longer than
the remote build step's 337-minute budget. Runtime on the remote
machines is unknown. No final routing, antenna, extracted timing, skew
or hold result yet. The 51% and 52% dev4 builds remain gated on the
pilot checks. No rc1 jobs remain queued or running.
