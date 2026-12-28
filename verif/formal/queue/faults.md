# One edit at a time

Run `python3 verif/formal/queue/faults.py` from the root. The list column
gives the first mismatching cycle (zero based) of 2,048 Icarus cycles.
Routing uses arbitrary inputs at the combinational cut in the four-machine
core, including shared bus, sequencer, FIFO and configuration signals.
A SAT counterexample here distinguishes port functions. It need not be
a reachable SPI transaction. The unmodified controls must pass first.

Six edits preserve the queue contract for the chip's four-word banks.
In lines 56 and 57 both replication lengths give all zeros, zero extended
to four bits. On line 62 only joined RX changes. Adding seven modulo
eight permutes its slots identically on write and read, with no other
user of either bank. On lines 98 and 99 only bits above bit three
change. On line 123 reset changes empty storage, which is overwritten
before any occupied slot can be read. Empty data pins can differ.
The decrement on line 109 timed out in initial elaboration. The separate
index check finds the second generated address is −1.

| File and line and column | Edit | Result |
| --- | --- | --- |
| mimic_fifo.v:49:35 | `+ -> -` | list at 0 |
| mimic_fifo.v:50:26 | `<< -> >>` | list at 0 |
| mimic_fifo.v:56:42 | `+ -> -` | zero extension |
| mimic_fifo.v:56:46 | `1'b0 -> 1'b1` | list at 256 |
| mimic_fifo.v:57:42 | `+ -> -` | zero extension |
| mimic_fifo.v:57:46 | `1'b0 -> 1'b1` | list at 128 |
| mimic_fifo.v:60:43 | `1'b1 -> 1'b0` | list at 133 |
| mimic_fifo.v:60:53 | `1'b0 -> 1'b1` | list at 13 |
| mimic_fifo.v:60:71 | `1'b1 -> 1'b0` | list at 3 |
| mimic_fifo.v:61:43 | `1'b1 -> 1'b0` | list at 258 |
| mimic_fifo.v:61:53 | `1'b0 -> 1'b1` | list at 9 |
| mimic_fifo.v:61:71 | `1'b1 -> 1'b0` | list at 3 |
| mimic_fifo.v:62:43 | `1'b0 -> 1'b1` | slot permutation |
| mimic_fifo.v:64:5 | `assign tx_empty = ~(...)` | list at 0 |
| mimic_fifo.v:64:31 | `== -> !=` | list at 0 |
| mimic_fifo.v:65:5 | `assign tx_full = ~(...)` | list at 0 |
| mimic_fifo.v:65:31 | `>= -> <` | list at 0 |
| mimic_fifo.v:66:5 | `assign rx_empty = ~(...)` | list at 0 |
| mimic_fifo.v:66:31 | `== -> !=` | list at 0 |
| mimic_fifo.v:67:5 | `assign rx_full = ~(...)` | list at 0 |
| mimic_fifo.v:67:31 | `>= -> <` | list at 0 |
| mimic_fifo.v:69:31 | `& -> \|` | list at 1 |
| mimic_fifo.v:69:33 | `~ removed` | list at 2 |
| mimic_fifo.v:70:31 | `& -> \|` | list at 2 |
| mimic_fifo.v:70:33 | `~ removed` | list at 2 |
| mimic_fifo.v:71:31 | `& -> \|` | list at 2 |
| mimic_fifo.v:71:33 | `~ removed` | list at 1 |
| mimic_fifo.v:72:31 | `& -> \|` | list at 2 |
| mimic_fifo.v:72:33 | `~ removed` | list at 4 |
| mimic_fifo.v:75:38 | `+ -> -` | list at 4 |
| mimic_fifo.v:76:38 | `+ -> -` | list at 4 |
| mimic_fifo.v:80:51 | `& -> \|` | list at 780 |
| mimic_fifo.v:80:53 | `~ removed` | list at 257 |
| mimic_fifo.v:80:84 | `& -> \|` | list at 51 |
| mimic_fifo.v:80:86 | `~ removed` | list at 2 |
| mimic_fifo.v:81:51 | `& -> \|` | list at 168 |
| mimic_fifo.v:81:84 | `& -> \|` | list at 63 |
| mimic_fifo.v:94:5 | `assign tx_rdata = ~(...)` | list at 2 |
| mimic_fifo.v:94:32 | `& -> \|` | list at 129 |
| mimic_fifo.v:95:5 | `assign rx_rdata = ~(...)` | list at 1 |
| mimic_fifo.v:95:32 | `& -> \|` | list at 269 |
| mimic_fifo.v:95:34 | `~ removed` | list at 257 |
| mimic_fifo.v:98:31 | `4'd0 -> 4'd1` | discarded bits |
| mimic_fifo.v:99:31 | `4'd0 -> 4'd1` | discarded bits |
| mimic_fifo.v:100:5 | `assign tx_level = ~(...)` | list at 0 |
| mimic_fifo.v:101:5 | `assign rx_level = ~(...)` | list at 0 |
| mimic_fifo.v:109:23 | `< -> >=` | list at 1 |
| mimic_fifo.v:109:40 | `+ -> -` | generate index outside 0..7 |
| mimic_fifo.v:110:26 | `< -> >=` | list at 1 |
| mimic_fifo.v:110:42 | `& -> \|` | list at 3 |
| mimic_fifo.v:110:53 | `== -> !=` | list at 2 |
| mimic_fifo.v:111:42 | `& -> \|` | list at 3 |
| mimic_fifo.v:111:53 | `== -> !=` | list at 1 |
| mimic_fifo.v:112:35 | `< -> >=` | list at 1 |
| mimic_fifo.v:123:21 | `! removed` | list at 1 |
| mimic_fifo.v:123:37 | `32'd0 -> 32'd1` | empty storage |
| mimic_fifo.v:124:22 | `if (load) -> if (1'b0)` | list at 1 |
| mimic_fifo.v:124:22 | `if (load) -> if (1'b1)` | list at 2 |
| mimic_fifo.v:126:13 | `assign mem = ~(...)` | list at 1 |
| mimic_fifo.v:141:13 | `! removed` | list at 0 |
| mimic_fifo.v:145:13 | `if (do_tx_push) -> if (1'b0)` | list at 3 |
| mimic_fifo.v:145:13 | `if (do_tx_push) -> if (1'b1)` | list at 2 |
| mimic_fifo.v:146:33 | `+ -> -` | list at 6 |
| mimic_fifo.v:146:35 | `1'b1 -> 1'b0` | list at 3 |
| mimic_fifo.v:146:41 | `& -> \|` | list at 6 |
| mimic_fifo.v:147:13 | `if (do_rx_push) -> if (1'b0)` | list at 3 |
| mimic_fifo.v:147:13 | `if (do_rx_push) -> if (1'b1)` | list at 4 |
| mimic_fifo.v:148:33 | `+ -> -` | list at 4 |
| mimic_fifo.v:148:35 | `1'b1 -> 1'b0` | list at 3 |
| mimic_fifo.v:148:41 | `& -> \|` | list at 4 |
| mimic_fifo.v:149:13 | `if (do_tx_pop) -> if (1'b0)` | list at 6 |
| mimic_fifo.v:149:13 | `if (do_tx_pop) -> if (1'b1)` | list at 2 |
| mimic_fifo.v:150:33 | `+ -> -` | list at 6 |
| mimic_fifo.v:150:35 | `1'b1 -> 1'b0` | list at 6 |
| mimic_fifo.v:150:41 | `& -> \|` | list at 6 |
| mimic_fifo.v:151:13 | `if (do_rx_pop) -> if (1'b0)` | list at 4 |
| mimic_fifo.v:151:13 | `if (do_rx_pop) -> if (1'b1)` | list at 1 |
| mimic_fifo.v:152:33 | `+ -> -` | list at 4 |
| mimic_fifo.v:152:35 | `1'b1 -> 1'b0` | list at 4 |
| mimic_fifo.v:152:41 | `& -> \|` | list at 4 |
| mimic_fifo.v:153:30 | `+ -> -` | list at 2 |
| mimic_fifo.v:153:37 | `1'b0 -> 1'b1` | list at 1 |
| mimic_fifo.v:153:57 | `- -> +` | list at 6 |
| mimic_fifo.v:153:64 | `1'b0 -> 1'b1` | list at 1 |
| mimic_fifo.v:154:30 | `+ -> -` | list at 1 |
| mimic_fifo.v:154:37 | `1'b0 -> 1'b1` | list at 1 |
| mimic_fifo.v:154:57 | `- -> +` | list at 4 |
| mimic_fifo.v:154:64 | `1'b0 -> 1'b1` | list at 1 |
| mimic_fifo.v:155:13 | `if (flush) -> if (1'b0)` | list at 128 |
| mimic_fifo.v:155:13 | `if (flush) -> if (1'b1)` | list at 1 |
| mimic_core.v:190:40 | `&& -> \|\|` | routing SAT counterexample |
| mimic_core.v:190:48 | `&& -> \|\|` | routing SAT counterexample |
| mimic_core.v:190:59 | `== -> !=` | routing SAT counterexample |
| mimic_core.v:192:46 | `+ -> -` | routing SAT counterexample |
| mimic_core.v:193:44 | `&& -> \|\|` | routing SAT counterexample |
| mimic_core.v:193:52 | `&& -> \|\|` | routing SAT counterexample |
| mimic_core.v:193:63 | `== -> !=` | routing SAT counterexample |
| mimic_core.v:193:76 | `&& -> \|\|` | routing SAT counterexample |
| mimic_core.v:193:79 | `! removed` | routing SAT counterexample |
| mimic_core.v:194:13 | `assign rx_held = ~(...)` | routing SAT counterexample |
| mimic_core.v:194:40 | `&& -> \|\|` | routing SAT counterexample |
| mimic_core.v:194:51 | `== -> !=` | routing SAT counterexample |
| mimic_core.v:195:13 | `assign rx_miss = ~(...)` | routing SAT counterexample |
| mimic_core.v:195:38 | `&& -> \|\|` | routing SAT counterexample |
| mimic_core.v:195:49 | `== -> !=` | routing SAT counterexample |
| mimic_core.v:195:57 | `&& -> \|\|` | routing SAT counterexample |
| mimic_core.v:195:60 | `! removed` | routing SAT counterexample |
| mimic_core.v:197:46 | `&& -> \|\|` | routing SAT counterexample |
| mimic_core.v:197:57 | `&& -> \|\|` | routing SAT counterexample |
| mimic_core.v:197:68 | `== -> !=` | routing SAT counterexample |
| mimic_core.v:198:37 | `&& -> \|\|` | routing SAT counterexample |
| mimic_core.v:198:56 | `!= -> ==` | routing SAT counterexample |
| mimic_core.v:202:42 | `+ -> -` | routing SAT counterexample |
| mimic_core.v:202:49 | `- -> +` | routing SAT counterexample |
| mimic_core.v:203:42 | `+ -> -` | routing SAT counterexample |
| mimic_core.v:204:13 | `assign rx_head = ~(...)` | routing SAT counterexample |
| mimic_core.v:209:13 | `assign link_en = ~(...)` | routing SAT counterexample |
| mimic_core.v:209:39 | `!= -> ==` | routing SAT counterexample |
| mimic_core.v:209:45 | `& -> \|` | routing SAT counterexample |
| mimic_core.v:210:13 | `assign fifo_flush = ~(...)` | routing SAT counterexample |
| mimic_core.v:211:13 | `assign host_txf = ~(...)` | routing SAT counterexample |
| mimic_core.v:212:13 | `assign host_rxf = ~(...)` | routing SAT counterexample |
| mimic_core.v:213:13 | `assign link_move = ~(...)` | routing SAT counterexample |
| mimic_core.v:213:47 | `& -> \|` | routing SAT counterexample |
| mimic_core.v:213:49 | `~ removed` | routing SAT counterexample |
| mimic_core.v:213:65 | `& -> \|` | routing SAT counterexample |
| mimic_core.v:213:67 | `~ removed` | routing SAT counterexample |
| mimic_core.v:214:36 | `& -> \|` | routing SAT counterexample |
| mimic_core.v:214:38 | `~ removed` | routing SAT counterexample |
| mimic_core.v:214:51 | `& -> \|` | routing SAT counterexample |
| mimic_core.v:214:53 | `~ removed` | routing SAT counterexample |
| mimic_core.v:214:69 | `& -> \|` | routing SAT counterexample |
| mimic_core.v:214:71 | `~ removed` | routing SAT counterexample |
| mimic_core.v:215:36 | `& -> \|` | routing SAT counterexample |
| mimic_core.v:215:38 | `~ removed` | routing SAT counterexample |
| mimic_core.v:215:53 | `& -> \|` | routing SAT counterexample |
| mimic_core.v:215:55 | `~ removed` | routing SAT counterexample |
| mimic_core.v:263:36 | `\| -> &` | routing SAT counterexample |
| mimic_core.v:267:78 | `\| -> &` | routing SAT counterexample |
