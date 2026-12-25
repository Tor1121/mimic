#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Magic's design-rule check on a finished build, in a job of its own.
#
#     verif/layout/magic.sh runs/wokwi
#
# The check takes over an hour because Magic finds errors by the hundred
# thousand inside the memory macro, and a job on GitHub ends after six hours.
# So the build leaves it out (RUN_MAGIC_DRC 0), and this does it afterwards:
# the same LibreLane step, version, settings and process files, on the layout
# that will be manufactured. The report goes to the same check as before
# (macro_supply.py drc): one error outside the macro fails.
set -euo pipefail
run=$(realpath "${1:?the run directory}")
cd "$(dirname "$0")/../.."
test "$run" = "$PWD/runs/wokwi"          # the files of the run name each other by full path

say() { python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); [d:=d[k] for k in sys.argv[2:]]; print(d)' "$@"; }
version=$(say "$run/resolved.json" meta librelane_version)
pdk=$(say "$run/resolved.json" PDK)
kit=$(say "$run/resolved.json" PDK_ROOT)                     # .../ciel/ihp-sg13/versions/<commit>
gds=$(ls "$run"/final/gds/*.gds)
want=$(sha256sum <"$gds")
pip install -q "librelane==$version"

find "$run" -name drc.magic.rpt -delete                      # only this check's report may be found
before=$(ls "$run")
librelane --pdk-root "${kit%/ciel/*/versions/*}" --docker-no-tty --dockerized --pdk "$pdk" --run-tag wokwi \
    --force-run-dir runs/wokwi --hide-progress-bar -c RUN_MAGIC_DRC=1 \
    --from Magic.DRC --to Checker.MagicDRC src/config_merged.json
step=$(comm -13 <(sort <<<"$before") <(ls "$run" | sort) | grep -- '-magic-drc$')
test "$(wc -l <<<"$step")" = 1
test "$(sha256sum <"$(say "$run/$step/state_in.json" gds)")" = "$want"
mapfile -t reports < <(find "$run/$step" -name drc.magic.rpt)
test "${#reports[@]}" = 1
grep COUNT "${reports[0]}"
python3 verif/layout/macro_supply.py drc "$run"/final/def/*.def "${reports[0]}" verif/layout/*.supply.json
