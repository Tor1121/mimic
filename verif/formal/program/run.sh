#!/bin/sh
# Run from any directory. Each CI job is also a local command.
set -eu
cd "$(dirname "$0")/.."
if [ "$#" -eq 0 ]; then set -- covers sm0 sm1 sm2 sm3 core faults; fi
for part in "$@"; do
    case "$part" in
        covers)
            python3 program/word_formats.py
            python3 program/replay.py
            python3 program/restart.py
            python3 program/host.py
            python3 program/irq_side.py
            sby -f every.sby
            ;;
        sm[0123])
            MACHINES=${part#sm} sh program/decode.sh
            MACHINES=${part#sm} sh program/tick.sh
            MACHINES=${part#sm} sh program/tick.sh off
            ;;
        measured)
            yosys -Q -T -s program/measured_idle.ys
            sh program/tick.sh measured
            sh program/tick.sh measured-cover
            for rule in exec carry split; do
                MACHINES=0 sh program/tick.sh "without-$rule"
            done
            python3 program/tick_faults.py --measured
            ;;
        core)
            yosys -Q -T -s program/store.ys
            python3 program/starvation.py
            python3 program/isolate.py --faults
            ;;
        faults)
            python3 program/tick_faults.py
            ;;
        *) echo "Unknown task $part" >&2; exit 2 ;;
    esac
done
