# SPDX-License-Identifier: Apache-2.0
# Source only for two-dev4. Image manifest, linux/amd64 ID and bundled ihp-sg13 revision.
dev4=$(realpath "$(dirname "${BASH_SOURCE[0]}")")
image=ghcr.io/librelane/librelane@sha256:af2405f5d48d8fe14d406ecce913811177a95e365e3b625859677307cace2469
image_id=sha256:0ee0c29375b52a4b4e5b567d18ce37f4e6d85207f5b27e6990fed347cd3e9b15
id=$image_id
pdk_ref=89d42ee6d2fd9b50b86a1aada6fee6673c3e6008
pdk_manifest=$dev4/pdk.sha256
grid_step=Mimic.CheckPowerGrid

verify_dev4_pdk() (
    set -eo pipefail
    cd "${PDK_ROOT:?}"
    test -z "$(find ihp-sg13cmos5l -type l -print -quit)"
    actual=$(find ihp-sg13cmos5l -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum)
    test "${actual%% *}" = 8b72e6362d281e91bdc7b83d9700606979585e551ed1b50750652dd99e260f96 || {
        echo "Incorrect dev4 PDK tree: $actual" >&2
        exit 1
    }
    # The five-layer DRC deck reads its defaults from the shared rules.
    defaults=ihp-sg13g2/libs.tech/klayout/tech/drc/rule_decks/sg13g2_tech_default.json
    echo "07930b016cdffe14c2cb82b47fbec193643347607db6d44aa1abfdece056cd2f  $defaults" | sha256sum -c --quiet -
    printf '%s\n' "$pdk_ref"
)
