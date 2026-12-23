## 23 December 2026, 00:13 UTC. Ranked E1 plan before execution

The separate E1 study starts from C2. D2 and its receipts remain
unchanged. All listed times are in UTC.

| Rank | Observable result | Scope and cost |
| ---: | --- | --- |
| 1 | Every new line and generator edit has a source coordinate and digest. | Two independent walks of the exact C2 to E1 patch and checks of each planted source. Reuse the unchanged generator and core bench. |
| 2 | A judge can see a wrong pin, direction, status bit, data word or program counter on a named clock. | Exercise interrupted IRQ WAIT, delayed issue, EXEC children, gated MOV writes and ordinary nonzero FIFO encodings. Compare the E1 model and selected independent literal results with actual four-machine RTL. Start each suite with an unmodified control. |
| 3 | Count complete simulations, explicit build failures and open cases separately. | Try every edit serially where time permits. Run the four named families first. Keep exact commands, logs and a digest-bound restart point and list any omitted IDs. |
| 4 | A new stimulus or a proof can explain an initially unchanged run. | Only pursue survivors using a different input sequence or a conservative circuit argument. Report inconclusive cases as open. |

### Attempts for 23 December

| Time (UTC) | Attempt and outcome |
| --- | --- |
| 00:18 | The two patch walks agree on 66 added or replaced E1 lines across three files. The unmodified generator provided 120 edits. Checked each changed file digest against the planted source plus the clean control in 53.786 seconds. |
| 00:20 | Early model-only rehearsal matched the selected 168 parked readings from 22 December. The 62 interruption, 30 child-branch, 44 movement and IRQ side-set, and 32 FIFO readings span 10,495 simulated clocks. Separate option, interrupt, child and delay groups passed 178 hand-calculated read checks in 699 clocks. |
| 00:20 | The independent mode, indexed-transfer, restart and watchdog controls passed 91 more literal reads in 477 clocks. Pinned the full trace length to 11,671 clocks, with 269 literal reads and 168 captured snapshots. |
| 00:21 | Started one local worker at nice 14. It must pass a fresh full control before attempting any edit. Each source is rebuilt independently. |
| 00:24 | Clean Slang elaboration passed. Identified a specific possible survivor before reading fault outcomes. Edit 80 changes the saved IRQ index at reset. If the trace cannot distinguish it, compare exact elaborations and prove that a newly armed wait always replaces the stale index. Require a phase clear when switching into measured mode. Seek a counterexample if that rule is relaxed. |
| 00:26 | Prepared an additional control for the possible IRQ-index survivor. Compare the documented stop, restart, mode switch sequence with a deliberately unsupported switch in the middle of a held legacy IRQ WAIT. A failure confined to the unsupported sequence must stay separate from the primary count. |
| 00:47 | The unedited E1 control passed all six steps. Slang, top, state-machine and store process checks, Icarus compilation and simulation took 1,446.906 seconds combined at low priority. The simulator completed every one of 11,671 clocks without a mismatch. Began the four priority groups. |
