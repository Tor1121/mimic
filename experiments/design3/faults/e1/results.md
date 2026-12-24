# E1 observations by edit

Source lines and columns refer to the staged E1 files. Each edit starts from
the same unmodified chip. The [procedure](README.md), [independent checks](anchors.tsv)
and [receipts](evidence.json) give the inputs and the limits of the comparison.

Of 120 edits, the checks detected **117**.
Of those, 98 first disagreed at a hand-calculated read. The remaining
19 first disagreed at a pin write. The recorded commands
let us check those pin values independently after the sweep.
Build failures account for 2 edits. The conditional equivalence
proof covers edit 80. Unresolved edits total 0.

Clocks start at zero and include reset. Register addresses and observed
values are hexadecimal. A case labelled D3 identifies the probe in progress.
A wrong intermediate value can stop the run before its parked observation.

| ID | Source edit | Result | Clock | Test or check | E1 → edit |
| ---: | --- | --- | ---: | --- | --- |
| 1 | `mimic_core.v:548:51 24'd0 -> 24'd1` | caught | 2 | `mode-readback` | `read 0x6a 00000000 → 00000100 (literal)` |
| 2 | `mimic_core.v:570:13 ! removed` | build |  | `process-top` | `ERROR: Async reset \rst_n yields non-constant value 8'mmmmmmmm for signal \pio_compat.` |
| 3 | `mimic_core.v:570:43 8'd0 -> 8'd1` | caught | 2 | `mode-readback` | `read 0x6a 00000000 → 00000001 (literal)` |
| 4 | `mimic_core.v:571:14 if (wr_compat) -> if (1'b0)` | caught | 4 | `mode-readback` | `read 0x6a 000000df → 00000000 (literal)` |
| 5 | `mimic_core.v:571:14 if (wr_compat) -> if (1'b1)` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 6 | `mimic_core.v:571:56 & -> \|` | caught | 4 | `mode-readback` | `read 0x6a 000000df → 000000ff (literal)` |
| 7 | `mimic_regs.vh:168:38 32'h000000DF -> 32'hde` | caught | 4 | `mode-readback` | `read 0x6a 000000df → 000000de (literal)` |
| 8 | `mimic_sm.v:222:37 != -> ==` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 9 | `mimic_sm.v:222:43 && -> \|\|` | caught | 182 | `irq-legacy-held` | `read 0x23 00000000 → 00000001 (literal)` |
| 10 | `mimic_sm.v:223:37 != -> ==` | caught | 390 | `mov-pins-and-dirs-81` | `directions 00000000 → 00000002` |
| 11 | `mimic_sm.v:223:43 && -> \|\|` | caught | 322 | `mov-pins-and-dirs-01` | `directions 00000002 → 00000000` |
| 12 | `mimic_sm.v:224:28 & -> \|` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 13 | `mimic_sm.v:224:30 ~ removed` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 04012000 (literal)` |
| 14 | `mimic_sm.v:224:38 & -> \|` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 15 | `mimic_sm.v:224:49 & -> \|` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 16 | `mimic_sm.v:225:28 & -> \|` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 17 | `mimic_sm.v:225:30 ~ removed` | caught | 43 | `irq-paused-a042` | `read 0x2d 04022000 → 0e012000 (literal)` |
| 18 | `mimic_sm.v:225:38 & -> \|` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 19 | `mimic_sm.v:225:40 ~ removed` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 04012000 (literal)` |
| 20 | `mimic_sm.v:225:50 & -> \|` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 21 | `mimic_sm.v:225:59 != -> ==` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 22 | `mimic_sm.v:225:62 5'd0 -> 5'd1` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 23 | `mimic_sm.v:226:28 & -> \|` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000002 (literal)` |
| 24 | `mimic_sm.v:226:30 ~ removed` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 25 | `mimic_sm.v:226:40 & -> \|` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000002 (literal)` |
| 26 | `mimic_sm.v:226:42 ~ removed` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 27 | `mimic_sm.v:234:40 && -> \|\|` | caught | 465 | `fifo-00-peek0-1` | `read 0x2c 00000000 → fe102345 (literal)` |
| 28 | `mimic_sm.v:234:47 == -> !=` | caught | 500 | `fifo-00-peek1-0` | `read 0x03 00000000 → 00000001 (literal)` |
| 29 | `mimic_sm.v:234:50 8'hA1 -> 8'ha0` | caught | 500 | `fifo-00-peek1-0` | `read 0x03 00000000 → 00000001 (literal)` |
| 30 | `mimic_sm.v:407:17 1'b0 -> 1'b1` | caught | 43 | `irq-paused-a042` | `read 0x2d 04022000 → 0e022000 (literal)` |
| 31 | `mimic_sm.v:407:43 & -> \|` | caught | 711 | `exec-a087-40` | `read 0x21 8001f000 → 0001f000 (literal)` |
| 32 | `mimic_sm.v:407:52 & -> \|` | caught | 711 | `exec-a087-40` | `read 0x21 8001f000 → 0001f000 (literal)` |
| 33 | `mimic_sm.v:407:75 1'b0 -> 1'b1` | caught | 1091 | `pull-with-watchdog-0` | `read 0x21 8001f000 → 0001f000 (literal)` |
| 34 | `mimic_sm.v:418:9 if (poll_irq) -> if (1'b0)` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 00002000 (literal)` |
| 35 | `mimic_sm.v:418:9 if (poll_irq) -> if (1'b1)` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 36 | `mimic_sm.v:419:21 1'b1 -> 1'b0` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 04002000 (literal)` |
| 37 | `mimic_sm.v:420:18 if (evaluate) -> if (1'b0)` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 00012000 (literal)` |
| 38 | `mimic_sm.v:420:18 if (evaluate) -> if (1'b1)` | caught | 46 | `irq-paused-a042` | `read 0x29 00000000 → 00000019 (literal)` |
| 39 | `mimic_sm.v:442:30 != -> ==` | caught | 332 | `wait-jmppin-01` | `read 0x21 8001f000 → 0001f000 (literal)` |
| 40 | `mimic_sm.v:442:41 && -> \|\|` | caught | 400 | `wait-jmppin-81` | `read 0x21 0001f000 → 8001f000 (literal)` |
| 41 | `mimic_sm.v:442:44 ! removed` | caught | 332 | `wait-jmppin-01` | `read 0x21 8001f000 → 0001f000 (literal)` |
| 42 | `mimic_sm.v:442:49 && -> \|\|` | caught | 332 | `wait-jmppin-01` | `read 0x21 8001f000 → 0001f000 (literal)` |
| 43 | `mimic_sm.v:442:61 == -> !=` | caught | 400 | `wait-jmppin-81` | `read 0x21 0001f000 → 8001f000 (literal)` |
| 44 | `mimic_sm.v:442:64 2'd3 -> 2'd2` | caught | 400 | `wait-jmppin-81` | `read 0x21 0001f000 → 8001f000 (literal)` |
| 45 | `mimic_sm.v:509:17 if (idx != 5'd0 && !peek && (!measured \|\| cf) -> if (1'b0)` | caught | 465 | `fifo-00-peek0-1` | `read 0x2c 00000000 → fe102345 (literal)` |
| 46 | `mimic_sm.v:509:17 if (idx != 5'd0 && !peek && (!measured \|\| cf) -> if (1'b1)` | caught | 319 | `mov-pins-and-dirs-01` | `levels 00000002 → 00000000` |
| 47 | `mimic_sm.v:509:25 != -> ==` | caught | 319 | `mov-pins-and-dirs-01` | `levels 00000002 → 00000000` |
| 48 | `mimic_sm.v:509:28 5'd0 -> 5'd1` | caught | 319 | `mov-pins-and-dirs-01` | `levels 00000002 → 00000000` |
| 49 | `mimic_sm.v:509:33 && -> \|\|` | caught | 319 | `mov-pins-and-dirs-01` | `levels 00000002 → 00000000` |
| 50 | `mimic_sm.v:509:36 ! removed` | caught | 465 | `fifo-00-peek0-1` | `read 0x2c 00000000 → fe102345 (literal)` |
| 51 | `mimic_sm.v:509:42 && -> \|\|` | caught | 319 | `mov-pins-and-dirs-01` | `levels 00000002 → 00000000` |
| 52 | `mimic_sm.v:509:46 ! removed` | caught | 465 | `fifo-00-peek0-1` | `read 0x2c 00000000 → fe102345 (literal)` |
| 53 | `mimic_sm.v:509:56 \|\| -> &&` | caught | 465 | `fifo-00-peek0-1` | `read 0x2c 00000000 → fe102345 (literal)` |
| 54 | `mimic_sm.v:548:21 3'd3 -> 3'd2` | caught | 322 | `mov-pins-and-dirs-01` | `directions 00000002 → 00000000` |
| 55 | `mimic_sm.v:548:32 ! removed` | caught | 322 | `mov-pins-and-dirs-01` | `directions 00000002 → 00000000` |
| 56 | `mimic_sm.v:561:26 if (phase && !measured) -> if (1'b0)` | caught | 185 | `irq-legacy-held` | `read 0x23 00000001 → 00000000 (literal)` |
| 57 | `mimic_sm.v:561:26 if (phase && !measured) -> if (1'b1)` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 00012000 (literal)` |
| 58 | `mimic_sm.v:561:36 && -> \|\|` | caught | 76 | `irq-paused-c005` | `read 0x04 00000030 → 00000010 (literal)` |
| 59 | `mimic_sm.v:561:39 ! removed` | caught | 76 | `irq-paused-c005` | `read 0x04 00000030 → 00000010 (literal)` |
| 60 | `mimic_sm.v:569:33 ! removed` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 61 | `mimic_sm.v:569:55 1'b1 -> 1'b0` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 00012000 (literal)` |
| 62 | `mimic_sm.v:569:75 ! removed` | caught | 1174 | `legacy-first-stall` | `read 0x23 00000006 → 00000000 (literal)` |
| 63 | `mimic_sm.v:668:30 && -> \|\|` | caught | 319 | `mov-pins-and-dirs-01` | `levels 00000002 → 00000003` |
| 64 | `mimic_sm.v:668:36 == -> !=` | caught | 348 | `mov-pins-and-dirs-41` | `levels 00000003 → 00000000` |
| 65 | `mimic_sm.v:668:46 && -> \|\|` | caught | 314 | `mov-pins-and-dirs-01` | `levels 00000003 → 00000000` |
| 66 | `mimic_sm.v:668:52 == -> !=` | caught | 353 | `mov-pins-and-dirs-41` | `levels 00000003 → 00000002` |
| 67 | `mimic_sm.v:668:55 3'd0 -> 3'd1` | caught | 353 | `mov-pins-and-dirs-41` | `levels 00000003 → 00000002` |
| 68 | `mimic_sm.v:669:5 assign allow_write = ~(...)` | caught | 314 | `mov-pins-and-dirs-01` | `levels 00000003 → 00000000` |
| 69 | `mimic_sm.v:669:26 ! removed` | caught | 353 | `mov-pins-and-dirs-41` | `levels 00000003 → 00000002` |
| 70 | `mimic_sm.v:669:44 \|\| -> &&` | caught | 314 | `mov-pins-and-dirs-01` | `levels 00000003 → 00000000` |
| 71 | `mimic_sm.v:670:56 != -> ==` | caught | 314 | `mov-pins-and-dirs-01` | `levels 00000003 → 00000000` |
| 72 | `mimic_sm.v:670:66 \|\| -> &&` | caught | 314 | `mov-pins-and-dirs-01` | `levels 00000003 → 00000000` |
| 73 | `mimic_sm.v:767:5 assign wdt_fire = ~(...)` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 00022000 (literal)` |
| 74 | `mimic_sm.v:767:33 \| -> &` | caught | 221 | `irq-watchdog-0` | `read 0x23 00000006 → 00000001 (literal)` |
| 75 | `mimic_sm.v:767:45 & -> \|` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 00022000 (literal)` |
| 76 | `mimic_sm.v:767:53 & -> \|` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 00022000 (literal)` |
| 77 | `mimic_sm.v:767:66 & -> \|` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 00022000 (literal)` |
| 78 | `mimic_sm.v:767:75 & -> \|` | caught | 43 | `irq-paused-a042` | `read 0x2d 04022000 → 00012000 (literal)` |
| 79 | `mimic_sm.v:788:13 ! removed` | build |  | `process-sm` | `ERROR: Async reset \rst_n yields non-constant value 3'mmm for signal \wait_index.` |
| 80 | `mimic_sm.v:789:27 3'd0 -> 3'd1` | conditional |  | `IRQ index` | `Phase clear on entry to measured mode` |
| 81 | `mimic_sm.v:790:30 1'b0 -> 1'b1` | caught | 340 | `mov-pins-and-dirs-41` | `read 0x21 0001f000 → 8001f000 (literal)` |
| 82 | `mimic_sm.v:792:13 if (measured && evaluate && op == OP_IRQ && ) -> if (1'b0)` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 00022000 (literal)` |
| 83 | `mimic_sm.v:792:13 if (measured && evaluate && op == OP_IRQ && ) -> if (1'b1)` | caught | 43 | `irq-paused-a042` | `read 0x2d 04022000 → 00012000 (literal)` |
| 84 | `mimic_sm.v:792:26 && -> \|\|` | caught | 43 | `irq-paused-a042` | `read 0x2d 04022000 → 00012000 (literal)` |
| 85 | `mimic_sm.v:792:38 && -> \|\|` | caught | 49 | `irq-paused-a042` | `read 0x2d 00022000 → 00002000 (literal)` |
| 86 | `mimic_sm.v:792:44 == -> !=` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 00022000 (literal)` |
| 87 | `mimic_sm.v:792:54 && -> \|\|` | caught | 43 | `irq-paused-a042` | `read 0x2d 04022000 → 00012000 (literal)` |
| 88 | `mimic_sm.v:792:60 == -> !=` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 00022000 (literal)` |
| 89 | `mimic_sm.v:792:63 3'd1 -> 3'd0` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 00022000 (literal)` |
| 90 | `mimic_sm.v:794:13 if (restart \|\| force_valid) -> if (1'b0)` | caught | 1061 | `clear-stopped-child` | `read 0x21 0001f000 → 8001f000 (literal)` |
| 91 | `mimic_sm.v:794:13 if (restart \|\| force_valid) -> if (1'b1)` | caught | 711 | `exec-a087-40` | `read 0x21 8001f000 → 0001f000 (literal)` |
| 92 | `mimic_sm.v:794:25 \|\| -> &&` | caught | 1061 | `clear-stopped-child` | `read 0x21 0001f000 → 8001f000 (literal)` |
| 93 | `mimic_sm.v:795:34 1'b0 -> 1'b1` | caught | 1061 | `clear-stopped-child` | `read 0x21 0001f000 → 8001f000 (literal)` |
| 94 | `mimic_sm.v:796:18 if (evaluate) -> if (1'b0)` | caught | 711 | `exec-a087-40` | `read 0x21 8001f000 → 0001f000 (literal)` |
| 95 | `mimic_sm.v:796:18 if (evaluate) -> if (1'b1)` | caught | 1059 | `clear-stopped-child` | `read 0x21 8001f000 → 0001f000 (literal)` |
| 96 | `mimic_sm.v:797:45 & -> \|` | caught | 128 | `irq-forced-disabled` | `read 0x21 0001f000 → 8001f000 (literal)` |
| 97 | `mimic_sm.v:797:53 & -> \|` | caught | 128 | `irq-forced-disabled` | `read 0x21 0001f000 → 8001f000 (literal)` |
| 98 | `mimic_sm.v:797:55 ~ removed` | caught | 711 | `exec-a087-40` | `read 0x21 8001f000 → 0001f000 (literal)` |
| 99 | `mimic_sm.v:830:13 if (evaluate \|\| poll_irq) -> if (1'b0)` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 100 | `mimic_sm.v:830:13 if (evaluate \|\| poll_irq) -> if (1'b1)` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 101 | `mimic_sm.v:830:26 \|\| -> &&` | caught | 38 | `irq-paused-a042` | `read 0x23 00000001 → 00000000 (literal)` |
| 102 | `mimic_sm.v:860:40 && -> \|\|` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 0c022000 (literal)` |
| 103 | `mimic_sm.v:860:50 && -> \|\|` | caught | 43 | `irq-paused-a042` | `read 0x2d 04022000 → 0c022000 (literal)` |
| 104 | `mimic_sm.v:861:21 if (!(measured && forced)) -> if (1'b0)` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 04002000 (literal)` |
| 105 | `mimic_sm.v:861:21 if (!(measured && forced)) -> if (1'b1)` | caught | 43 | `irq-paused-a042` | `read 0x2d 04022000 → 04002000 (literal)` |
| 106 | `mimic_sm.v:861:25 ! removed` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 04002000 (literal)` |
| 107 | `mimic_sm.v:861:36 && -> \|\|` | caught | 39 | `irq-paused-a042` | `read 0x2d 04022000 → 04002000 (literal)` |
| 108 | `mimic_sm.v:862:44 \|\| -> &&` | caught | 985 | `delay-04` | `read 0x2d 00002000 → 00072000 (literal)` |
| 109 | `mimic_sm.v:862:55 && -> \|\|` | caught | 956 | `delay-00` | `read 0x2d 00072000 → 00002000 (literal)` |
| 110 | `mimic_sm.v:862:82 5'd0 -> 5'd1` | caught | 690 | `disabled-a087-00` | `read 0x29 00000015 → 00000000 (literal)` |
| 111 | `mimic_sm.v:896:17 if (!measured) -> if (1'b0)` | caught | 1107 | `force-pending-0` | `read 0x2d 0a002000 → 0a032000 (literal)` |
| 112 | `mimic_sm.v:896:17 if (!measured) -> if (1'b1)` | caught | 43 | `irq-paused-a042` | `read 0x2d 04022000 → 00002000 (literal)` |
| 113 | `mimic_sm.v:896:21 ! removed` | caught | 43 | `irq-paused-a042` | `read 0x2d 04022000 → 00002000 (literal)` |
| 114 | `mimic_sm.v:896:47 1'b0 -> 1'b1` | caught | 1107 | `force-pending-0` | `read 0x2d 0a002000 → 0e002000 (literal)` |
| 115 | `mimic_sm.v:896:62 5'd0 -> 5'd1` | caught | 1107 | `force-pending-0` | `read 0x2d 0a002000 → 0a012000 (literal)` |
| 116 | `mimic_sm.v:897:28 24'd0 -> 24'd1` | caught | 1073 | `forced-budget` | `read 0x21 8001f000 → 0001f000 (literal)` |
| 117 | `mimic_sm.v:904:5 assign cur_instr = ~(...)` | caught | 663 | `exec-a087-00` | `read 0x24 000020c2 → 0000df3d (literal)` |
| 118 | `mimic_sm.v:905:5 assign exec_stalled = ~(...)` | caught | 128 | `irq-forced-disabled` | `read 0x21 0001f000 → 8001f000 (literal)` |
| 119 | `mimic_sm.v:905:34 \| -> &` | caught | 332 | `wait-jmppin-01` | `read 0x21 8001f000 → 0001f000 (literal)` |
| 120 | `mimic_sm.v:905:46 & -> \|` | caught | 128 | `irq-forced-disabled` | `read 0x21 0001f000 → 8001f000 (literal)` |
