# D2 single-edit results

Rebuild from [the receipts](evidence.json) using [report.py](report.py).
The [method](README.md) explains the clock numbers, reproduction commands
and proof limits. All register addresses and word pairs are hexadecimal.
Each pair gives the expected value followed by the edited chip's result.

Candidate-A source tree `9ee3be291a15e3c1265f8ba729b41dde86263eca`

D2 source tree `3e76f18373550e7f4598937064d26abf276e0f7a`

| File | Caught | Build rejected | Equivalent | Open | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| mimic_core.v | 41 | 4 | 1 | 0 | 46 |
| mimic_regs.vh | 2 | 0 | 2 | 0 | 4 |
| mimic_sm.v | 142 | 1 | 4 | 0 | 147 |
| mimic_store.v | 27 | 2 | 0 | 0 | 29 |
| Total | 212 | 7 | 7 | 0 | 226 |

| No. | Single change | Verdict | Evidence |
| ---: | --- | --- | --- |
| 1 | `mimic_core.v:114:34 & -> \|` | caught | `reset-options clock 9, read 0d, 00000000 to 0000ffff` |
| 2 | `mimic_core.v:114:36 ~ removed` | caught | `reset-options clock 13, read 0d, 00811379 to 00810000` |
| 3 | `mimic_core.v:114:50 \| -> &` | caught | `reset-options clock 13, read 0d, 00811379 to 00810000` |
| 4 | `mimic_core.v:114:60 & -> \|` | caught | `reset-options clock 11, read 0d, 00810000 to 00811379` |
| 5 | `mimic_core.v:145:33 1'b0 -> 1'b1` | caught | `reset-options clock 9, read 0d, 00000000 to 80000000` |
| 6 | `mimic_core.v:145:50 2'd0 -> 2'd1` | caught | `reset-options clock 9, read 0d, 00000000 to 10000000` |
| 7 | `mimic_core.v:146:65 16'd0 -> 16'd1` | caught | `reset-options clock 15, read 0d, 00000000 to 00010000` |
| 8 | `mimic_core.v:174:52 + -> -` | caught | `direct clock 146, read 39, 00000002 to 00000000` |
| 9 | `mimic_core.v:174:68 + -> -` | caught | `direct clock 141, read 29, 00000001 to 00000000` |
| 10 | `mimic_core.v:174:71 3'd0 -> 3'd1` | caught | `direct clock 141, read 29, 00000001 to 00000000` |
| 11 | `mimic_core.v:261:64 && -> \|\|` | caught | `old-force clock 79, read 29, 00000000 to 00000001` |
| 12 | `mimic_core.v:261:72 && -> \|\|` | caught | `old-force clock 79, read 29, 00000000 to 00000001` |
| 13 | `mimic_core.v:261:82 == -> !=` | caught | `direct clock 141, read 29, 00000001 to 00000000` |
| 14 | `mimic_core.v:261:95 && -> \|\|` | caught | `old-force clock 79, read 29, 00000000 to 00000001` |
| 15 | `mimic_core.v:261:98 ! removed` | caught | `direct clock 141, read 29, 00000001 to 00000000` |
| 16 | `mimic_core.v:262:42 == -> !=` | caught | `rx-attached clock 556, read 21, 8001f000 to 0001f000` |
| 17 | `mimic_core.v:271:53 \| -> &` | caught | `old-force clock 89, read 2d, 00002000 to 00032000` |
| 18 | `mimic_core.v:310:43 16'd0 -> 16'd1` | caught | `direct clock 143, read 24, 0000e431 to 0001e431` |
| 19 | `mimic_core.v:548:51 26'd0 -> 26'd1` | caught | `reset-options clock 8, read 6a, 00000000 to 00000040` |
| 20 | `mimic_core.v:568:27 && -> \|\|` | caught | `reset-options clock 19, read 0d, 00005555 to 00810000` |
| 21 | `mimic_core.v:568:38 == -> !=` | caught | `reset-options clock 15, read 0d, 00000000 to 00810000` |
| 22 | `mimic_core.v:570:13 ! removed` | build | `ERROR: Async reset \rst_n yields non-constant value 6'mmmmmm for signal \pio_compat.` |
| 23 | `mimic_core.v:570:43 6'd0 -> 6'd1` | caught | `reset-options clock 8, read 6a, 00000000 to 00000001` |
| 24 | `mimic_core.v:571:14 if (wr_compat) -> if (1'b0)` | caught | `reset-options clock 15, read 0d, 00000000 to 00810000` |
| 25 | `mimic_core.v:571:14 if (wr_compat) -> if (1'b1)` | caught | `reset-options clock 19, read 0d, 00005555 to 00810000` |
| 26 | `mimic_core.v:578:13 ! removed` | caught | `reset-options clock 24, read 0d, 00005555 to 00000000` |
| 27 | `mimic_core.v:578:36 16'd0 -> 16'd1` | equivalent | `Reset of input_stage, guarded comparison` |
| 28 | `mimic_core.v:582:23 < -> >=` | build | `28 undriven output_modes bits` |
| 29 | `mimic_core.v:582:37 + -> -` | build | `mimic_core.v:582:9: error: generate loop hit maximum step limit; possible infinite loop?` |
| 30 | `mimic_core.v:585:21 ! removed` | build | `ERROR: Async reset \rst_n yields non-constant value 7'mmmmmmm for signal \g_output_mode[3].mode.` |
| 31 | `mimic_core.v:586:29 7'd0 -> 7'd1` | caught | `first-read clock 2, read 21, 0001f000 to 0003f000` |
| 32 | `mimic_core.v:587:22 if (!pio_compat[PIO_COMPAT_OUTPUTS_LSB] \|\| () -> if (1'b0)` | caught | `decode clock 31, read 21, 00000000 to 00fe0000` |
| 33 | `mimic_core.v:587:22 if (!pio_compat[PIO_COMPAT_OUTPUTS_LSB] \|\| () -> if (1'b1)` | caught | `decode clock 38, read 21, 00220002 to 00000002` |
| 34 | `mimic_core.v:587:26 ! removed` | caught | `decode clock 31, read 21, 00000000 to 00fe0000` |
| 35 | `mimic_core.v:587:62 \|\| -> &&` | caught | `decode clock 31, read 21, 00000000 to 00fe0000` |
| 36 | `mimic_core.v:588:37 && -> \|\|` | caught | `decode clock 38, read 21, 00220002 to 00000002` |
| 37 | `mimic_core.v:588:40 ! removed` | caught | `decode clock 56, read 21, 00220002 to 00000002` |
| 38 | `mimic_core.v:589:29 7'd0 -> 7'd1` | caught | `decode clock 31, read 21, 00000000 to 00020000` |
| 39 | `mimic_core.v:590:22 if (sw_setup && sw_sel_sm && (sw_index == g)) -> if (1'b0)` | caught | `decode clock 38, read 21, 00220002 to 00000002` |
| 40 | `mimic_core.v:590:22 if (sw_setup && sw_sel_sm && (sw_index == g)) -> if (1'b1)` | caught | `decode clock 51, read 21, 00220002 to 004c0002` |
| 41 | `mimic_core.v:590:35 && -> \|\|` | caught | `decode clock 51, read 21, 00220002 to 004c0002` |
| 42 | `mimic_core.v:590:48 && -> \|\|` | caught | `decode clock 51, read 21, 00220002 to 004c0002` |
| 43 | `mimic_core.v:590:61 == -> !=` | caught | `decode clock 38, read 21, 00220002 to 00000002` |
| 44 | `mimic_core.v:590:67 && -> \|\|` | caught | `decode clock 51, read 21, 00220002 to 004c0002` |
| 45 | `mimic_core.v:590:78 == -> !=` | caught | `decode clock 38, read 21, 00220002 to 00000002` |
| 46 | `mimic_core.v:592:13 assign output_modes = ~(...)` | caught | `first-read clock 2, read 21, 0001f000 to 00fff000` |
| 47 | `mimic_regs.vh:46:34 7'h6B -> 7'h6a` | caught | `decode clock 33, read 6a, 0000003f to 00000001` |
| 48 | `mimic_regs.vh:160:34 7'h6A -> 7'h6b` | caught | `reset-options clock 15, read 0d, 00000000 to 00810000` |
| 49 | `mimic_regs.vh:167:38 32'h0000003F -> 32'h3e` | equivalent | `Unused mask, identical netlists` |
| 50 | `mimic_regs.vh:168:40 32'h00FE0000 -> 32'hfe0001` | equivalent | `Unused mask, identical netlists` |
| 51 | `mimic_sm.v:219:37 != -> ==` | caught | `direct clock 141, read 29, 00000001 to 00000000` |
| 52 | `mimic_sm.v:219:43 && -> \|\|` | caught | `old-force clock 79, read 29, 00000000 to 00000001` |
| 53 | `mimic_sm.v:221:28 \| -> &` | caught | `old-force clock 80, read 29, 00000001 to 00000000` |
| 54 | `mimic_sm.v:221:37 \| -> &` | caught | `old-force clock 80, read 29, 00000001 to 00000000` |
| 55 | `mimic_sm.v:221:43 & -> \|` | caught | `old-force clock 81, read 2d, 00032000 to 00022000` |
| 56 | `mimic_sm.v:222:28 & -> \|` | caught | `old-force clock 80, read 29, 00000001 to 00000000` |
| 57 | `mimic_sm.v:222:30 ~ removed` | caught | `delayed-fetch clock 117, read 2d, 00002000 to 00022000` |
| 58 | `mimic_sm.v:222:38 & -> \|` | caught | `old-force clock 80, read 29, 00000001 to 00000000` |
| 59 | `mimic_sm.v:222:40 ~ removed` | caught | `delayed-fetch clock 117, read 2d, 00002000 to 00022000` |
| 60 | `mimic_sm.v:222:48 & -> \|` | caught | `old-force clock 81, read 2d, 00032000 to 00022000` |
| 61 | `mimic_sm.v:222:57 != -> ==` | caught | `delayed-fetch clock 116, read 2d, 00012000 to 001f2000` |
| 62 | `mimic_sm.v:222:60 5'd0 -> 5'd1` | caught | `delayed-fetch clock 116, read 2d, 00012000 to 001f2000` |
| 63 | `mimic_sm.v:225:39 & -> \|` | caught | `delayed-fetch clock 118, read 2d, 00022000 to 00032000` |
| 64 | `mimic_sm.v:225:55 \| -> &` | caught | `old-force clock 80, read 29, 00000001 to 00000000` |
| 65 | `mimic_sm.v:225:62 ! removed` | caught | `old-force clock 80, read 29, 00000001 to 00000000` |
| 66 | `mimic_sm.v:225:70 && -> \|\|` | caught | `blocked clock 183, read 29, 00000013 to 00000000` |
| 67 | `mimic_sm.v:225:86 & -> \|` | caught | `old-force clock 80, read 29, 00000001 to 00000000` |
| 68 | `mimic_sm.v:225:100 \| -> &` | caught | `old-force clock 80, read 29, 00000001 to 00000000` |
| 69 | `mimic_sm.v:225:107 ! removed` | caught | `delayed-fetch clock 116, read 2d, 00012000 to 00002000` |
| 70 | `mimic_sm.v:225:115 && -> \|\|` | caught | `direct clock 141, read 29, 00000001 to 00000011` |
| 71 | `mimic_sm.v:225:118 ! removed` | caught | `delayed-fetch clock 116, read 2d, 00012000 to 00002000` |
| 72 | `mimic_sm.v:225:132 & -> \|` | caught | `delayed-fetch clock 116, read 2d, 00012000 to 001f2000` |
| 73 | `mimic_sm.v:264:40 != -> ==` | caught | `old-force clock 88, read 2a, 7fffffff to 00000001` |
| 74 | `mimic_sm.v:264:46 & -> \|` | caught | `old-force clock 84, read 2a, 00000001 to 7fffffff` |
| 75 | `mimic_sm.v:265:35 && -> \|\|` | caught | `old-force clock 84, read 2a, 00000001 to 80000000` |
| 76 | `mimic_sm.v:265:39 ! removed` | caught | `old-force clock 84, read 2a, 00000001 to 80000000` |
| 77 | `mimic_sm.v:265:47 \|\| -> &&` | caught | `old-force clock 88, read 2a, 7fffffff to fffffffe` |
| 78 | `mimic_sm.v:266:27 ^ -> &` | caught | `old-force clock 84, read 2a, 00000001 to 00000000` |
| 79 | `mimic_sm.v:266:40 && -> \|\|` | caught | `old-force clock 84, read 2a, 00000001 to fffffffe` |
| 80 | `mimic_sm.v:266:44 ! removed` | caught | `old-force clock 84, read 2a, 00000001 to fffffffe` |
| 81 | `mimic_sm.v:266:52 \|\| -> &&` | caught | `old-force clock 88, read 2a, 7fffffff to 80000000` |
| 82 | `mimic_sm.v:267:48 != -> ==` | caught | `old-force clock 89, read 2d, 00002000 to 00032000` |
| 83 | `mimic_sm.v:267:54 & -> \|` | caught | `old-force clock 81, read 2d, 00032000 to 00002000` |
| 84 | `mimic_sm.v:482:51 & -> \|` | caught | `coded-0 clock 592, levels, 00000007 to 00000005` |
| 85 | `mimic_sm.v:561:26 if (phase && !inject) -> if (1'b0)` | caught | `irq clock 251, read 23, 00000001 to 00000000` |
| 86 | `mimic_sm.v:561:26 if (phase && !inject) -> if (1'b1)` | caught | `irq clock 245, read 04, 00000001 to 00000000` |
| 87 | `mimic_sm.v:561:36 && -> \|\|` | caught | `irq clock 245, read 04, 00000001 to 00000000` |
| 88 | `mimic_sm.v:561:39 ! removed` | caught | `irq clock 247, read 04, 00000003 to 00000001` |
| 89 | `mimic_sm.v:592:36 & -> \|` | caught | `overlay clock 443, levels, 00000005 to 00000000` |
| 90 | `mimic_sm.v:592:49 & -> \|` | caught | `overlay clock 446, directions, 0000000b to 00000005` |
| 91 | `mimic_sm.v:592:51 ~ removed` | caught | `overlay clock 444, levels, 00000005 to 0000000e` |
| 92 | `mimic_sm.v:592:57 \| -> &` | caught | `overlay clock 446, directions, 0000000b to 00000005` |
| 93 | `mimic_sm.v:592:63 & -> \|` | caught | `overlay clock 444, levels, 00000005 to 0000000e` |
| 94 | `mimic_sm.v:592:65 ~ removed` | caught | `overlay clock 446, directions, 0000000b to 00000005` |
| 95 | `mimic_sm.v:592:73 & -> \|` | caught | `overlay clock 443, levels, 00000005 to 00000000` |
| 96 | `mimic_sm.v:592:75 ~ removed` | caught | `overlay clock 444, levels, 00000005 to 0000000e` |
| 97 | `mimic_sm.v:594:36 & -> \|` | caught | `left-out clock 519, levels, 00000014 to 00000028` |
| 98 | `mimic_sm.v:594:38 ~ removed` | caught | `left-out clock 515, levels, 00000024 to 00000012` |
| 99 | `mimic_sm.v:595:35 6'd2 -> 6'd3` | caught | `coded-1 clock 630, levels, 00000005 to 00000001` |
| 100 | `mimic_sm.v:595:53 3'd0 -> 3'd1` | caught | `overlay clock 461, levels, 0000008f to 0000000f` |
| 101 | `mimic_sm.v:604:34 & -> \|` | caught | `overlay clock 453, levels, 0000008c to 00000000` |
| 102 | `mimic_sm.v:604:36 ~ removed` | caught | `overlay clock 453, levels, 0000008c to 00000000` |
| 103 | `mimic_sm.v:604:50 & -> \|` | caught | `overlay clock 443, levels, 00000005 to 00000000` |
| 104 | `mimic_sm.v:604:52 ~ removed` | caught | `left-out clock 518, levels, 00000014 to 00000000` |
| 105 | `mimic_sm.v:604:59 & -> \|` | caught | `overlay clock 443, levels, 00000005 to 00000000` |
| 106 | `mimic_sm.v:604:61 ~ removed` | caught | `left-out clock 518, levels, 00000014 to 00000000` |
| 107 | `mimic_sm.v:604:81 + -> -` | caught | `left-out clock 518, levels, 00000014 to 00000000` |
| 108 | `mimic_sm.v:617:32 & -> \|` | caught | `old-force clock 79, levels, 00000000 to 00000001` |
| 109 | `mimic_sm.v:617:39 & -> \|` | caught | `old-force clock 79, levels, 00000000 to 00000001` |
| 110 | `mimic_sm.v:617:54 \| -> &` | caught | `overlay clock 443, levels, 00000005 to 00000000` |
| 111 | `mimic_sm.v:617:62 \| -> &` | caught | `overlay clock 444, levels, 00000005 to 0000000e` |
| 112 | `mimic_sm.v:617:72 & -> \|` | caught | `old-force clock 79, levels, 00000000 to 00000001` |
| 113 | `mimic_sm.v:617:74 ~ removed` | caught | `overlay clock 444, levels, 00000005 to 0000000e` |
| 114 | `mimic_sm.v:617:99 32'd0 -> 32'd1` | caught | `delayed-fetch clock 107, levels, 00000000 to 00000001` |
| 115 | `mimic_sm.v:618:32 & -> \|` | caught | `old-force clock 79, directions, 00000000 to 00000001` |
| 116 | `mimic_sm.v:618:39 & -> \|` | caught | `old-force clock 79, directions, 00000000 to 00000001` |
| 117 | `mimic_sm.v:618:54 \| -> &` | caught | `overlay clock 446, directions, 0000000b to 00000000` |
| 118 | `mimic_sm.v:618:64 & -> \|` | caught | `overlay clock 444, directions, 00000000 to 00000005` |
| 119 | `mimic_sm.v:618:90 32'd0 -> 32'd1` | caught | `delayed-fetch clock 107, directions, 00000000 to 00000001` |
| 120 | `mimic_sm.v:662:51 - -> +` | caught | `left-out clock 518, levels, 00000014 to 00000024` |
| 121 | `mimic_sm.v:663:36 & -> \|` | caught | `overlay clock 460, levels, 0000008c to 00000004` |
| 122 | `mimic_sm.v:663:44 == -> !=` | caught | `overlay clock 467, directions, 0000000f to 00000008` |
| 123 | `mimic_sm.v:663:50 \|\| -> &&` | caught | `overlay clock 453, levels, 0000008c to 00000000` |
| 124 | `mimic_sm.v:663:58 < -> >=` | caught | `overlay clock 453, levels, 0000008c to 00000000` |
| 125 | `mimic_sm.v:664:32 == -> !=` | caught | `coded-1 clock 629, levels, 00000006 to 00000007` |
| 126 | `mimic_sm.v:665:46 == -> !=` | caught | `coded-1 clock 629, levels, 00000006 to 00000007` |
| 127 | `mimic_sm.v:665:52 & -> \|` | caught | `coded-2 clock 667, levels, 00000007 to 00000006` |
| 128 | `mimic_sm.v:665:62 & -> \|` | caught | `coded-2 clock 667, levels, 00000007 to 00000006` |
| 129 | `mimic_sm.v:665:64 ~ removed` | caught | `coded-1 clock 629, levels, 00000006 to 00000007` |
| 130 | `mimic_sm.v:666:5 assign allow_write = ~(...)` | caught | `overlay clock 443, levels, 00000005 to 00000000` |
| 131 | `mimic_sm.v:666:26 ! removed` | caught | `overlay clock 460, levels, 0000008c to 00000004` |
| 132 | `mimic_sm.v:666:44 \|\| -> &&` | caught | `overlay clock 443, levels, 00000005 to 00000000` |
| 133 | `mimic_sm.v:666:50 != -> ==` | caught | `overlay clock 443, levels, 00000005 to 00000000` |
| 134 | `mimic_sm.v:666:60 \|\| -> &&` | caught | `overlay clock 443, levels, 00000005 to 00000000` |
| 135 | `mimic_sm.v:674:13 ! removed` | build | `ERROR: Async reset \rst_n yields non-constant value 32'mmmmmmmmmmmmmmmmmmmmmmmmmmmmmmmm for signal \held_data.` |
| 136 | `mimic_sm.v:675:27 1'b0 -> 1'b1` | equivalent | `Reset of held_valid, guarded comparison` |
| 137 | `mimic_sm.v:676:26 32'd0 -> 32'd1` | equivalent | `Reset of held_data, guarded comparison` |
| 138 | `mimic_sm.v:677:25 1'b0 -> 1'b1` | equivalent | `Reset of held_dir, guarded comparison` |
| 139 | `mimic_sm.v:678:25 1'b0 -> 1'b1` | equivalent | `Reset of held_set, guarded comparison` |
| 140 | `mimic_sm.v:680:13 if (restart \|\| !cfg_execctrl[17] \|\| fl_go) -> if (1'b0)` | caught | `overlay clock 498, levels, 00000083 to 0000008c` |
| 141 | `mimic_sm.v:680:13 if (restart \|\| !cfg_execctrl[17] \|\| fl_go) -> if (1'b1)` | caught | `overlay clock 444, levels, 00000005 to 0000000e` |
| 142 | `mimic_sm.v:680:25 \|\| -> &&` | caught | `overlay clock 498, levels, 00000083 to 0000008c` |
| 143 | `mimic_sm.v:680:28 ! removed` | caught | `overlay clock 444, levels, 00000005 to 0000000e` |
| 144 | `mimic_sm.v:680:46 \|\| -> &&` | caught | `coded-1 clock 631, levels, 00000005 to 00000006` |
| 145 | `mimic_sm.v:681:31 1'b0 -> 1'b1` | caught | `overlay clock 498, levels, 00000083 to 0000008c` |
| 146 | `mimic_sm.v:682:18 if ((wp \| wd) && !stall) -> if (1'b0)` | caught | `overlay clock 444, levels, 00000005 to 0000000e` |
| 147 | `mimic_sm.v:682:18 if ((wp \| wd) && !stall) -> if (1'b1)` | caught | `overlay clock 462, levels, 0000008f to 00000004` |
| 148 | `mimic_sm.v:682:26 \| -> &` | caught | `overlay clock 444, levels, 00000005 to 0000000e` |
| 149 | `mimic_sm.v:682:32 && -> \|\|` | caught | `overlay clock 462, levels, 0000008f to 00000004` |
| 150 | `mimic_sm.v:682:35 ! removed` | caught | `overlay clock 444, levels, 00000005 to 0000000e` |
| 151 | `mimic_sm.v:684:13 if (cfg_execctrl[17] && (wp \| wd) && !stall) -> if (1'b0)` | caught | `overlay clock 444, levels, 00000005 to 00000000` |
| 152 | `mimic_sm.v:684:13 if (cfg_execctrl[17] && (wp \| wd) && !stall) -> if (1'b1)` | caught | `overlay clock 445, levels, 00000005 to 00000000` |
| 153 | `mimic_sm.v:684:34 && -> \|\|` | caught | `overlay clock 445, levels, 00000005 to 00000000` |
| 154 | `mimic_sm.v:684:41 \| -> &` | caught | `overlay clock 444, levels, 00000005 to 00000000` |
| 155 | `mimic_sm.v:684:47 && -> \|\|` | caught | `overlay clock 445, levels, 00000005 to 00000000` |
| 156 | `mimic_sm.v:684:50 ! removed` | caught | `overlay clock 444, levels, 00000005 to 00000000` |
| 157 | `mimic_sm.v:763:5 assign wdt_fire = ~(...)` | caught | `blocked clock 179, read 21, 8001f000 to 0001f000` |
| 158 | `mimic_sm.v:763:32 & -> \|` | caught | `blocked clock 179, read 21, 8001f000 to 0001f000` |
| 159 | `mimic_sm.v:763:40 & -> \|` | caught | `blocked clock 179, read 21, 8001f000 to 0001f000` |
| 160 | `mimic_sm.v:763:53 & -> \|` | caught | `blocked clock 179, read 21, 8001f000 to 0001f000` |
| 161 | `mimic_sm.v:763:62 & -> \|` | caught | `blocked clock 181, read 2d, 8a002000 to 80002000` |
| 162 | `mimic_sm.v:763:91 && -> \|\|` | caught | `budget-2 clock 281, read 23, 00000000 to 00000006` |
| 163 | `mimic_sm.v:763:108 == -> !=` | caught | `budget-1 clock 264, read 23, 00000006 to 00000000` |
| 164 | `mimic_sm.v:840:40 \|\| -> &&` | caught | `old-force clock 89, read 2d, 00002000 to 00032000` |
| 165 | `mimic_sm.v:840:51 && -> \|\|` | caught | `old-force clock 81, read 2d, 00032000 to 00002000` |
| 166 | `mimic_sm.v:840:78 5'd0 -> 5'd1` | caught | `old-force clock 89, read 2d, 00002000 to 00012000` |
| 167 | `mimic_sm.v:843:26 if (!exec_valid && !inject) -> if (1'b0)` | caught | `delayed-fetch clock 118, read 2d, 00022000 to 00012000` |
| 168 | `mimic_sm.v:843:26 if (!exec_valid && !inject) -> if (1'b1)` | caught | `direct clock 142, read 23, 00000000 to 00000001` |
| 169 | `mimic_sm.v:843:30 ! removed` | caught | `delayed-fetch clock 118, read 2d, 00022000 to 00012000` |
| 170 | `mimic_sm.v:843:42 && -> \|\|` | caught | `direct clock 142, read 23, 00000000 to 00000001` |
| 171 | `mimic_sm.v:843:45 ! removed` | caught | `delayed-fetch clock 118, read 2d, 00022000 to 00012000` |
| 172 | `mimic_sm.v:875:13 if (inject) -> if (1'b0)` | caught | `direct clock 163, read 2d, 80042000 to 8a002000` |
| 173 | `mimic_sm.v:875:13 if (inject) -> if (1'b1)` | caught | `old-force clock 80, read 29, 00000001 to 00000000` |
| 174 | `mimic_sm.v:878:37 23'd0 -> 23'd1` | caught | `budget-3 clock 299, read 23, 00000000 to 00000006` |
| 175 | `mimic_sm.v:878:55 && -> \|\|` | caught | `targeted later-wait clock 40, read 02, 00000000 to 10000000` |
| 176 | `mimic_sm.v:878:58 ! removed` | caught | `budget-2 clock 282, read 23, 00000006 to 00000000` |
| 177 | `mimic_sm.v:879:29 \|\| -> &&` | caught | `budget-replace-a042 clock 371, read 02, 00000000 to 10000000` |
| 178 | `mimic_sm.v:879:41 \|\| -> &&` | caught | `targeted branch-wait clock 64, read 02, 00000000 to 10000000` |
| 179 | `mimic_sm.v:879:52 24'd0 -> 24'd1` | caught | `budget-replace-0000 clock 345, read 02, 00000000 to 10000000` |
| 180 | `mimic_sm.v:880:26 5'd0 -> 5'd1` | caught | `blocked clock 181, read 2d, 8a002000 to 8a012000` |
| 181 | `mimic_sm.v:881:17 if (stall && !wdt_fire) -> if (1'b0)` | caught | `blocked clock 179, read 21, 8001f000 to 0001f000` |
| 182 | `mimic_sm.v:881:17 if (stall && !wdt_fire) -> if (1'b1)` | caught | `direct clock 163, read 2d, 80042000 to 8a002000` |
| 183 | `mimic_sm.v:881:27 && -> \|\|` | caught | `direct clock 163, read 2d, 80042000 to 8a002000` |
| 184 | `mimic_sm.v:881:30 ! removed` | caught | `blocked clock 179, read 21, 8001f000 to 0001f000` |
| 185 | `mimic_sm.v:883:35 1'b1 -> 1'b0` | caught | `blocked clock 180, read 24, 0000e12d to 00000000` |
| 186 | `mimic_sm.v:883:52 1'b1 -> 1'b0` | caught | `blocked clock 179, read 21, 8001f000 to 0001f000` |
| 187 | `mimic_sm.v:884:26 if (!stall && !forced && !exec_new && !jump) -> if (1'b0)` | caught | `direct clock 163, read 2d, 80042000 to 80002000` |
| 188 | `mimic_sm.v:884:26 if (!stall && !forced && !exec_new && !jump) -> if (1'b1)` | caught | `direct clock 167, read 2d, 80002000 to 80012000` |
| 189 | `mimic_sm.v:884:30 ! removed` | caught | `direct clock 163, read 2d, 80042000 to 80002000` |
| 190 | `mimic_sm.v:884:37 && -> \|\|` | caught | `direct clock 167, read 2d, 80002000 to 80012000` |
| 191 | `mimic_sm.v:884:40 ! removed` | caught | `direct clock 163, read 2d, 80042000 to 80002000` |
| 192 | `mimic_sm.v:884:48 && -> \|\|` | caught | `direct clock 167, read 2d, 80002000 to 80012000` |
| 193 | `mimic_sm.v:884:51 ! removed` | caught | `direct clock 163, read 2d, 80042000 to 80002000` |
| 194 | `mimic_sm.v:884:61 && -> \|\|` | caught | `direct clock 167, read 2d, 80002000 to 80012000` |
| 195 | `mimic_sm.v:884:64 ! removed` | caught | `direct clock 163, read 2d, 80042000 to 80002000` |
| 196 | `mimic_sm.v:889:22 if (force_valid) -> if (1'b0)` | caught | `old-force clock 80, read 29, 00000001 to 00000000` |
| 197 | `mimic_sm.v:889:22 if (force_valid) -> if (1'b1)` | caught | `decode clock 31, read 21, 00000000 to 80000000` |
| 198 | `mimic_store.v:119:37 1'b1 -> 1'b0` | caught | `repeat-round clock 1598, read 1d, 0000000b to 0000000e` |
| 199 | `mimic_store.v:119:44 << -> >>` | caught | `repeat-round clock 1697, read 1d, 00000007 to 0000000d` |
| 200 | `mimic_store.v:119:54 << -> >>` | caught | `repeat-round clock 1598, read 1d, 0000000b to 0000000e` |
| 201 | `mimic_store.v:127:27 >= -> <` | caught | `reset-options clock 11, read 0d, 00810000 to 00000000` |
| 202 | `mimic_store.v:127:43 && -> \|\|` | caught | `first-read clock 2, read 21, 0001f000 to 00000000` |
| 203 | `mimic_store.v:130:25 \|\| -> &&` | caught | `decode clock 71, read 6b, 00000001 to 00000000` |
| 204 | `mimic_store.v:130:35 == -> !=` | caught | `first-read clock 2, read 21, 0001f000 to 00000000` |
| 205 | `mimic_store.v:131:24 \| -> &` | caught | `repeat-fixed clock 837, read 1d, 0000000e to 0000000f` |
| 206 | `mimic_store.v:131:32 && -> \|\|` | caught | `reset-options clock 11, read 0d, 00810000 to 00000000` |
| 207 | `mimic_store.v:187:54 32'd1 -> 32'd0` | caught | `decode clock 71, read 6b, 00000001 to 00000000` |
| 208 | `mimic_store.v:259:36 && -> \|\|` | caught | `repeat-fixed clock 1035, read 1d, 0000000e to 0000000b` |
| 209 | `mimic_store.v:259:47 && -> \|\|` | caught | `repeat-fixed clock 837, read 1d, 0000000e to 0000000d` |
| 210 | `mimic_store.v:259:50 \| -> &` | caught | `repeat-round clock 1598, read 1d, 0000000b to 0000000e` |
| 211 | `mimic_store.v:259:59 & -> \|` | caught | `repeat-round clock 1796, read 1d, 0000000e to 0000000f` |
| 212 | `mimic_store.v:269:27 < -> >=` | caught | `repeat-fixed clock 837, read 1d, 0000000e to 0000000f` |
| 213 | `mimic_store.v:269:41 + -> -` | build | `mimic_store.v:269:13: error: unroll limit of 1024 exhausted [--unroll-limit=]` |
| 214 | `mimic_store.v:270:17 if (n_pend[i] && !n_picked && (!prefer_highe) -> if (1'b0)` | caught | `repeat-fixed clock 837, read 1d, 0000000e to 0000000f` |
| 215 | `mimic_store.v:270:17 if (n_pend[i] && !n_picked && (!prefer_highe) -> if (1'b1)` | caught | `delayed-fetch clock 116, read 2d, 00012000 to 00002000` |
| 216 | `mimic_store.v:270:31 && -> \|\|` | caught | `delayed-fetch clock 116, read 2d, 00012000 to 00002000` |
| 217 | `mimic_store.v:270:34 ! removed` | caught | `repeat-fixed clock 837, read 1d, 0000000e to 0000000f` |
| 218 | `mimic_store.v:270:44 && -> \|\|` | caught | `delayed-fetch clock 116, read 2d, 00012000 to 00002000` |
| 219 | `mimic_store.v:270:48 ! removed` | caught | `repeat-fixed clock 837, read 1d, 0000000e to 0000000d` |
| 220 | `mimic_store.v:270:63 \|\| -> &&` | caught | `repeat-fixed clock 837, read 1d, 0000000e to 0000000d` |
| 221 | `mimic_store.v:367:13 ! removed` | build | `ERROR: Async reset \rst_n yields non-constant value 1'm for signal \fair_pages.` |
| 222 | `mimic_store.v:367:35 1'b0 -> 1'b1` | caught | `reset-policy clock 5, read 6b, 00000000 to 00000001` |
| 223 | `mimic_store.v:368:14 if (h_we && h_addr == A_PAGE_ORDER) -> if (1'b0)` | caught | `decode clock 71, read 6b, 00000001 to 00000000` |
| 224 | `mimic_store.v:368:14 if (h_we && h_addr == A_PAGE_ORDER) -> if (1'b1)` | caught | `decode clock 34, read 6b, 00000000 to 00000001` |
| 225 | `mimic_store.v:368:23 && -> \|\|` | caught | `decode clock 34, read 6b, 00000000 to 00000001` |
| 226 | `mimic_store.v:368:33 == -> !=` | caught | `decode clock 34, read 6b, 00000000 to 00000001` |
