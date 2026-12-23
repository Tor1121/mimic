#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
root=$(realpath "${IMAGE_DIR:?directory containing rootfs and image.json}")
lab=$(realpath "$(dirname "$0")")
cd "${1:?staged directory}"
source experiments/two_crc/dev4/toolchain.sh
verify_dev4_pdk
echo "${image_id#sha256:}  $root/image.json" | sha256sum -c -
sha256sum -c --quiet source.sha256
mkdir -p "$root/rootfs"/{dev,proc} "$root/rootfs$PWD" "$root/rootfs$PDK_ROOT"
args=()
while IFS= read -r line; do
    args+=(--setenv "${line%%=*}" "${line#*=}")
done < <(jq -r '.config.Env[]' "$root/image.json")
runner=(bwrap --die-with-parent --unshare-net --unshare-pid --ro-bind "$root/rootfs" / \
    --dev /dev --proc /proc --tmpfs /tmp --tmpfs /root --clearenv --setenv HOME /root \
    "${args[@]}" --ro-bind "$PDK_ROOT" "$PDK_ROOT" --bind "$PWD" "$PWD" --chdir "$PWD" \
    python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
    --run-tag wokwi --force-run-dir runs/wokwi --hide-progress-bar -j 2 \
    src/config_merged.json --override-config CTS_APPLY_NDR=none)
case ${2:-measure} in
    measure)
        test ! -e flow.log
        "${runner[@]}" --to OpenROAD.GlobalRouting >flow.log 2>&1 ;;
    restart)
        test ! -e flow.log
        "${runner[@]}" --from OpenROAD.CTS --to OpenROAD.GlobalRouting \
            --with-initial-state "$PWD/runs/wokwi/36-openroad-detailedplacement/state_out.json" >flow.log 2>&1 ;;
    repair)
        state=(runs/wokwi/[0-9]*-openroad-stamidpnr-3/state_out.json)
        test -s "${state[0]}"
        python3 -B "$lab/watch.py" "${runner[@]}" --from Project.RepairRouting \
            --with-initial-state "$PWD/${state[0]}" ;;
    detail)
        python3 -B "$lab/report.py" "$PWD" >global.json
        state=(runs/wokwi/[0-9]*-openroad-globalrouting/state_out.json)
        test -s "${state[0]}"
        python3 -B "$lab/watch.py" "${runner[@]}" --from OpenROAD.CheckAntennas \
            --with-initial-state "$PWD/${state[0]}" ;;
    *) exit 2 ;;
esac
