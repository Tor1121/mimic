# A no-pin check of IRQ release time

This supporting experiment (D3K) has **no Pico reading yet**. The
[D3Y shared pin result](irqwait/README.md) shows that a peer's write
survives IRQ WAIT. Its final snapshots of completed waits cannot show
the first issue clock.
[The stopped-machine experiment](../interruption/README.md) tests
release by the host. Here a running peer clears the flag, with
no host action between starting the pair and stopping it.

## The observable

Two machines start in sync with divider one and X set to all ones.
The first instruction issues on tick 0. The peer executes a NOP with
three delay ticks, clears IRQ4 on tick 4 and enters its decrement loop
on tick 5. The other machine executes one instruction then loops too.

```text
0   irq wait 4 [D]       4   nop [3]
1   jmp x--, 1           5   irq clear 4
2   jmp 2                6   jmp x--, 6
3   jmp 3                7   jmp 7
```

Both machines stop on the same edge before either counter can wrap.
The measured quantity is the waiting machine's X minus its peer's X.
The common stop time cancels. Try both assignments of SM0 and SM1.

| Word at address 0 | Issue on first clear tick | Spend one tick seeing clear |
| --- | ---: | ---: |
| NOP [4] | 0 | 0 |
| NOP [5] | 1 | 1 |
| IRQ WAIT 4 | 0 | 1 |
| IRQ WAIT 4 [1] | 1 | 2 |
| IRQ WAIT 4 [31] | 31 | 32 |

Both NOP controls must agree. A third pattern stays visible as
`other`. The result measures total latency from the peer clear.
It cannot distinguish an internal polling tick from an extra clock
of inter-machine flag transport.

## Repeat

The standalone [script](peer.py) assumes a spare RP2040 after a fresh
boot. No wires. Keep PIO0 free, with no interrupt or DMA clients.
It overwrites all its program memory and the first two machines'
scratch, divider phase and execution state. It restores readable
configuration and PCs, clears the program and leaves PIO0 disabled.
No pin mux, output or direction writes are used. Restart the board
afterwards. Keep the clock fixed and let it run uninterrupted.

The script checks for existing users it can detect before writing,
rejects wrap-sized intervals, checks that both counters advanced
at least 64 times, checks both final PCs and checks IRQ clear. Run it
in MicroPython and keep exactly the 22 lines from `D3K RP2040 1`
through `D3K END 020`. The [reader](peercheck.py) uses raw counters
and checks both assignments and controls.

```sh
lab=experiments/design3/merge
python3 -BS "$lab/peercheck.py" --capture capture.txt
```

Without a board, omit `--capture` for the synthetic tests. To include
uncut RTL use the [staged trees](../README.md) and build the ordinary
replay targets. The RTL sees the same eight program words, fixed
160-tick runs and direct counter reads. The model instead exercises
the exact board entry point, including FIFO reads, a signed memory
interface, busy-board rejection and cleanup after failures.

```sh
set -e
lab=experiments/design3/merge
for v in c2 e1 e2; do make -C "$work/$v/verif/replay"; done
python3 -BS "$lab/peercheck.py" --rtl "$work" > "$work/peer.json"
cmp "$work/peer.json" "$lab/peer.json"
```

[C2, E1 and E2](peer.json) reproduced the rightmost column over
2,014 clocks each. The E1 and E2 tapes were byte-identical.
An immediate-issue prediction first failed on clock 605 when reading
X. The two synthetic hypotheses and 15 adverse cases passed. These exercises do not settle the real device's timing.
