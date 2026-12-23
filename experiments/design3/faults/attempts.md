# Fault coverage notebook

## Ranked plan, 22 December 2026 at 12:16 UTC

Compare the exact candidate-A RTL at `9ee3be291a15e3c1265f8ba729b41dde86263eca`
with D2 at `3e76f18373550e7f4598937064d26abf276e0f7a`. These checks
only add verification code. They cost zero chip area or timing margin.

| Rank | What the judge can see | Cost and limits |
| ---: | --- | --- |
| 1 | A concrete failing pin, direction or register assertion for a single changed RTL expression, with the same stimulus passing clean D2. Show a released overlay, an interrupted instruction and a rotating page grant. | A focused core-bus simulation per detected edit, after build checks. Hundreds of short, serial jobs expected. A bus witness need not be reachable from an SPI transaction at every phase. |
| 2 | A reproducible inventory of every existing mutation operator on every added or replaced RTL line, including the generated register header and multi-line expressions. Distinguish failure to build, tool error, timeout and missing witness. | Scan the exact two trees, verify the diff independently and hash each changed file. Copy one tree at a time. The census covers one RTL edit at a time, not physical faults or combinations. |
| 3 | Machine proofs for silent changes, using all-state checks or induction with explicit reset and a deliberately wrong control. | Extra solver time for survivors. Keep open anything that only has a bounded pass, presumed unreachable state or an unproved assumption. |
| 4 | Close surviving gaps with a different directed sequence or a narrower proof. Give each retry a reason and preserve the original result. | One low-priority worker. Bound temporary files below 750 MB. Leave open any site without positive evidence. |

The [earlier campaign](../../design2/faults/README.md) similarly counted
build rejects separately and required positive evidence for every verdict.
Its totals and proofs apply to its original lines. This inventory starts
again from the diff above. The initial file review found 50 added or
replaced core lines, 10 header lines, 79 machine lines and 18 store lines.
No build preceded this plan.

## Attempts

All times UTC on 22 December unless stated otherwise.

| Time | Attempt and outcome |
| --- | --- |
| 12:16–12:17 | Read the earlier controls and original generator. Its first scan found 226 individual edits on the four files, including two loops that count backwards. Selected Slang's bounded elaboration for loop diagnostics before any unbounded compiler. |
| 12:17–12:18 | An initial calibration command could not start the build because /usr/bin/time was missing. Retried with the shell timer. |
| 12:18–12:22 | Clean full-top Icarus, Slang and Yosys process builds passed. Their wall times under shared load were 44, 124 and 68 seconds. Use the full top for core and header process checks, the containing module for isolated edits and the complete four-machine core in every simulation. The first vector generator expected 0c after a four-pin SET over an earlier eight-pin OUT. The upper nibble stayed at 80. Updated the two hand predictions to 8c and 83. |
| 12:22–12:26 | Both independent changed-line scans agreed. The clean model and unmodified D2 core passed the initial 2,191-clock suite. Including generation and compilation this took four minutes of wall time, 48.5 seconds of CPU. |
| 12:26–12:27 | Inverted one expected EXECCTRL bit in scratch. The checker reported a read assertion on cycle 2, expected 0001f001 and observed 0001f000. The parser matched that assertion to the altered vector. This deliberately broken check earns no fault credit. |
| 12:27–12:34 | Started the serial campaign with representatives of each new feature first. The unmodified control passed bounded loop expansion, three process checks, the Icarus compile and all 2,191 clocks of bus and output checks. The VVP control alone took 225.499 seconds at low priority under load. |
| 12:34–12:35 | First actual fault. Edit 1 turns one AND into OR at core line 114. Both builds succeeded. At zero-based clock 9 the host read of PINS changed from 00000000 to 0000ffff. The bench failed exactly that read. |
| 12:35–12:37 | Separate build rejections. Removing reset inversion in edit 22 made the asynchronous reset of pio_compat nonconstant. Edits 29 and 213 count down under an increasing loop condition. Slang rejected the generate loop at 512 steps and the procedural loop at 1,024 unrolls respectively. These were explicit diagnostics. |
| 12:37–12:39 | Edit 120 added the shift count in the left-going selector. The high-priority layer failed to show its new level on clock 518. Observed 24 instead of 14. |
| 12:39–12:42 | Edit 198 zeroed the mask for higher-numbered page requests. The third PAGE_LOAD release showed 0e instead of 0b on clock 1598. Machine 0 took machine 2's turn. |
| 12:42–12:43 | Edit 51 inverted the immediate execution condition. The first direct write to X was still invisible at the read of address 29 on clock 141. Expected 1 and observed 0. |
| 12:43–12:47 | Edit 28 reversed the loop bound. Slang accepted the resulting empty loop. Yosys found 28 undriven output_modes bits and rejected the design at check -assert. |
| 12:47–13:09 | Removing the reset inversion in edits 135 and 221 gave nonconstant asynchronous reset values on held_data and fair_pages. Edits 16, 127, 104 and 190 failed the receiver, coded selector, left OUT and direct cases at clocks 556, 667, 518 and 167 respectively. Edits 178 and 175 completed the full simulation unchanged. Both affect watchdog accounting. The next stimulus will start one WAIT after another expires, or branch away from a partially consumed program WAIT. |
| 13:09–13:15 | The first checkpoint refused to start because it identified the process group instead of the serial worker's parent. Corrected the identification. An administrative unit run at reduced priority used 11 CPU seconds and hit its 110-second wall limit. No test verdict. The separate audit of the first 16 edits and the control passed against all logs in 40.8 seconds. Eight witnesses, six explicit build rejections and two open cases. The campaign stayed serial. The timer for edit 17 includes these pauses between compiler steps. |
| 13:15–13:21 | Changed the administrative limit to 900 seconds with one low-priority setting. All four unit tests passed in 333.8 seconds, including independent checks of all 226 planted file sets, the complete vector digest and damaged evidence controls. Continued the original serial campaign. |
| 13:21–13:57 | Edits 17 and 68 exposed legacy forcing errors. The delay register was 00032000 instead of 00002000 on clock 89 in edit 17. Edit 134 lost an overlay at clock 443 and edit 208 broke the old page order at clock 1035. Input edits 2–6 all failed the reset-options case between clocks 9 and 13. |
| 13:58–14:02 | Paused after edit 7's process check to run the [independent silicon probe replay](../pico/TIMING.md) on clean D2. It passed separately. The process timer for 7 includes this pause. No mutation credit for the separate run. |
| 14:02–16:15 | Edit 7 exposed a nonzero virtual input on clock 15. Edits 8–10 and 15 exposed direct writes on clocks 141 and 146, 11–14 failed legacy issue at 79 and 18 corrupted the instruction readback at 143. Edits 19–21 and 23 failed the option checks at 8, 19, 15 and 8 respectively. |
| 16:15–16:23 | Preserved all 39 completed edits plus the clean control to prioritize the solver while a separate full campaign queued. The serial run produced 31 assertion failures, six build rejects and two unchanged simulations. Deliberately interrupted the parent after the process step on 24 to avoid overlapping workers. No verdict on 24. The run so far used 1,099 CPU seconds in 235 wall minutes, including that unfinished step and earlier pauses. |
| 16:23–18:03 | The hardware-macro elaboration and core timing-stage relation passed, followed by the held-valid and held-payload comparisons for machines 0 and 1. Each comparison made the required difference possible with the guard true, found a counterexample with the guard removed and proved equal effects and state closure with the guard. Structural checks and remaining machine comparisons are separate requirements for credit. |
| 18:03–20:06 | The same hardware-macro proof completed both guarded comparisons on machines 2 and 3. All nine state checks and their 18 controls passed. Structural checks for edits 27, 49, 50, 136 and 137 also passed. The remaining two structural checks and the independent plain-RAM run are still required. No equivalence credit yet. The serial worker continued at low priority during the new board-log analysis. |
| 20:21–20:34 | The sixth structural comparison, edit 138, passed in the hardware-macro configuration. Received the complete independent primary campaign at 20:33. Its reported totals were 210 detections, seven explicit build rejections and nine unchanged simulations, pending the independent log audit. The nine sites are the seven reset or header edits and the two watchdog cases already identified. |
| 20:34–20:37 | Ranked follow-up. First compare all 39 completed local edits and the clean control with the downloaded receipts and audit every primary command, witness, diagnostic and control. Second target only edits 175 and 178 with independent later-WAIT and taken-branch sequences, retaining the clean control. Third require the structural and induction checks in both hardware and plain-memory configurations before assigning any equivalence. All follow-ups use fresh working folders and leave the primary recipe intact. |
| 20:37–20:42 | The macro-side run finished. Seven structural checks, nine guarded state comparisons and 18 sensitivity controls passed in 258 minutes 50 seconds at low priority. All 40 local receipts including the clean control matched the downloaded results byte for byte. Those 39 shared edits count once. No equivalence credit until the plain-memory run. |
| 20:42–20:51 | Reconstructed and checked all 226 downloaded records with their assertions, compile order, control, command output, vector positions and diagnostics. The new audit agreed byte for byte with the archived audit. It confirmed 210 assertion failures, seven build rejects and nine unchanged simulations. The recorded compiler and simulation stages took 357.2 seconds on the isolated runner. The local independent audit itself took eight minutes seven seconds at reduced priority. |
| 20:51–20:54 | The targeted complementary model accepted both handwritten sequences in 67 clocks. Locked the vector hash before checking any edited circuit. The primary clean run and both watchdog sites are verified again against this separate input. |
| 21:12 | Predicted the changed reads independently before the edited runs. For 175 an immediately expiring direct WAIT leaves a spurious count of one. A later threshold of one should trigger on the first attempt, appearing at read 40. For 178 a direct JMP after two failed program ticks fails to reset the old count. The fourth-attempt handler should fire on the second new attempt, appearing at read 64. Both should expose bit 28 of address 02 before unmodified D2. |
| 21:17–21:22 | A console polling connection closed. The live compiler continued normally and its existing session was reattached. The clean control passed the bounded loop check, top, machine and store checks and all 67 new simulation clocks. |
| 21:22–21:32 | The two edited copies both passed the process and compiler checks. They failed the new assertions exactly at reads 40 and 64. Both returned `10000000` instead of `00000000` at address 02. The total now stands at 212 detected, seven build rejects and seven still subject to the second proof. The serial low-priority recheck of the clean control and both edits took 41 minutes 22 seconds of wall time. |
| 21:32 | Began the independent plain-memory run. Preserved the source digests, raw logs, vector words and commands of the downloaded primary run and both local rechecks separately. |
| 21:55 | After a session refresh the serial worker was still running. Its original files and process were intact. Reattached a log reader and kept the same run. |
| 23:17 | The plain-memory raw log now contained nine successful guarded proofs and all 18 expected counterexamples, matching the hardware-storage run. Seven separate structural comparisons in the plain-memory configuration remain before the final audit. |
| 23:44 | The console was interrupted again. The same solver job continued uninterrupted. The first four of the seven structural comparisons were already complete. |
| 23 December 00:06 | The final three structural comparisons passed. The plain-memory run finished all seven structural checks, nine state proofs and 18 negative controls in 154 minutes 11 seconds of low-priority wall time. Began the independent reconstruction from the raw primary, targeted and solver records. |
| 23 December 00:09 | Reconstructed 226 distinct rows, 210 primary detections plus two later watchdog detections, seven build rejects and seven equivalent edits. The audit checked both clean controls, every original termination, both saved model traces and both sets of structural and solver evidence in two minutes 42 seconds. First mismatches were 148 bus reads, 55 output levels and nine directions. Began the independent portable check, damaged-record tests and exact raw comparison. |
| 23 December 00:17 | Five damaged-record tests passed in 359.974 seconds. The portable reconstruction passed in one minute 19.795 seconds. The final raw comparison passed in 42.819 seconds with identical counts and byte-for-byte results. Both timed campaigns, all structural checks and all guarded proofs are now closed. |

## 23 December 2026, 00:13 UTC. Ranked E1 plan before execution

The separate [E1 study](e1) starts from C2. D2 and its receipts remain
unchanged. Use one local worker at nice 14 with less than 400 MB of
scratch. The time target is 17:00 UTC.

| Rank | Observable result | Scope and cost |
| ---: | --- | --- |
| 1 | Every new line and generator edit has a source coordinate and digest. | Two independent walks of the exact C2 to E1 patch and checks of each planted source. Reuse the unchanged generator and core bench. |
| 2 | A judge can see a wrong pin, direction, status bit, data word or program counter on a named clock. | Exercise interrupted IRQ WAIT, delayed issue, EXEC children, gated MOV writes and ordinary nonzero FIFO encodings. Compare the E1 model and selected independent literal results with actual four-machine RTL. Start each suite with an unmodified control. |
| 3 | Count complete simulations, explicit build failures and open cases separately. | Try every edit serially where time permits. Run the four named families first. Keep exact commands, logs and a digest-bound restart point and list any omitted IDs. |
| 4 | A new stimulus or a proof can explain an initially unchanged run. | Only pursue survivors using a different input sequence or a conservative circuit argument. Report inconclusive cases as open. |

### Attempts for 23 December

| Time (UTC) | Attempt and outcome |
| --- | --- |
