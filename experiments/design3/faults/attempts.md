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
