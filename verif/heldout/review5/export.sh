#!/usr/bin/env bash
# From the review checkout. Supply a fresh directory outside the repository.
set -euo pipefail
cd "$(dirname "$0")/../../.."
work=$(realpath "$1")
base=2e17f740fb854a58653172cb1c84a499c2916902
tip=cead8f6bb80344785020f25c9199155a7eeada99
h=verif/heldout
mkdir "$work"/{first,second}
for dir in first second; do
    git archive "$base" | tar -xf - -C "$work/$dir"
done
git archive "$tip" "$h/runs5" | tar -xf - -C "$work/first"
runs="$work/second/$h/runs5"
mkdir "$runs"
git archive "$tip" "$h/second5" | tar -xf - -C "$runs" --strip-components=3 --wildcards "$h/second5/*/*"
for name in acurite_th esun_en2053 gt_wt_02; do
    cp -R "$work/first/$h/runs5/$name" "$runs/"
done
for dir in first second; do
    (cd "$work/$dir/$h/runs5" && printf '%s\n' */driver.py | cut -d/ -f1 | LC_ALL=C sort) > "$work/$dir.names"
done
test "$(wc -l < "$work/first.names")" = 31
test "$(wc -l < "$work/second.names")" = 15
