#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run from the staged build. Use the installed support Python environment
# with the matching layout bindings. Give only the deck runner a container.
set -euo pipefail
lab=$(realpath "$(dirname "$0")/../design3/layout")
export PDK=ihp-sg13cmos5l
export PDK_ROOT=${PDK_ROOT:?pinned process kit root}
export DEV4_SCRIPT=$(realpath "$(dirname "$0")/dev4.sh")
python3 -B "$(dirname "$DEV4_SCRIPT")/dev4.py" overlaps
export BUILD=$PWD
export RESULT=$(realpath -m "${1:?new output directory under build}")
[[ $RESULT == "$BUILD"/* ]]
mkdir "$RESULT"
mkdir "$RESULT/bin" "$RESULT/submission"
bundle="$RESULT/submission"
run=runs/wokwi/final
top=$(python3 -c 'import json; print(json.load(open("runs/wokwi/resolved.json"))["DESIGN_NAME"])')
cp info.yaml "$run/gds/$top.gds" "$run/lef/$top.lef" "$bundle/"
cp "$run/nl/$top.nl.v" "$bundle/$top.v"
sha256sum "$bundle/"* >"$RESULT/submission.sha256"
cat >"$RESULT/bin/klayout" <<'RUN'
#!/usr/bin/env bash
set -eu
source "$DEV4_SCRIPT"
exec docker run --rm --network none "${image_args[@]}" -v "$PDK_ROOT:$PDK_ROOT:ro" -v "$BUILD:$BUILD:ro" \
    -v "$PWD/reports:$PWD/reports" -w "$PWD" "$image" klayout "$@"
RUN
chmod +x "$RESULT/bin/klayout"
export PATH="$RESULT/bin:$PATH"
cd tt/precheck
test ! -e reports/results.xml
klayout -v
python3 precheck.py --gds "$bundle/$top.gds" --tech "$PDK" 2>&1 | tee "$RESULT/precheck.log"
cp reports/results.* "$RESULT/"
python3 -B "$lab/prechecks.py" "$RESULT/results.xml" | tee "$RESULT/names.json"
grep -F 'Minimum DRC enabled: false' "$RESULT/precheck.log"
grep -F 'nodrc_drw has 0 polygons' "$RESULT/precheck.log"
