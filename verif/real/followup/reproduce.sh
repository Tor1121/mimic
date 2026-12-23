#!/bin/sh
# Use an external directory populated by the original run.sh.
set -eu
cd "$(dirname "$0")"
work=${1:?supply an absolute path to the previous run}
test -d "$work/work"
make -C ..
python3 split.py | diff - split.tsv
python3 test_patterns.py
for half in choose evaluate; do
    python3 compare.py "$work" "$half" > "$work/$half.tsv"
    diff -q "$work/$half.tsv" "$half.tsv"
done
python3 report.py "$work" "$work"
for name in comparison causes totals; do
    diff -q "$work/$name.tsv" "$name.tsv"
done
python3 verify.py "$work"
