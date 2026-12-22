# SPDX-License-Identifier: Apache-2.0
# Source from the build and verification launchers. Use the published
# image normally, or its read-only store on machines with the VFS driver.
image=ghcr.io/librelane/librelane@sha256:af2405f5d48d8fe14d406ecce913811177a95e365e3b625859677307cace2469
image_args=()
if [[ -n ${DEV4_STORE_ROOT:-} ]]; then
    image=local/double-store:dev4-shell
    test "$(docker image inspect --format '{{index .RootFS.Layers 0}}' "$image")" = sha256:51681d34e19fca8b6987cbec4001a4f9148c8669323b8928aef631bb9777676c
    test "$(sha256sum "$DEV4_STORE_ROOT/image.env" | cut -d' ' -f1)" = 522744186637a3de604f3bb1b87313679f0581ed7cf45e46303f02dd53456e58
    image_args=(--env-file "$DEV4_STORE_ROOT/image.env" -v "$DEV4_STORE_ROOT/root/nix/store:/nix/store:ro")
else
    test "$(docker image inspect --format '{{.Id}}' "$image")" = sha256:0ee0c29375b52a4b4e5b567d18ce37f4e6d85207f5b27e6990fed347cd3e9b15
fi
pdk=$(realpath "${PDK_ROOT:?dev4 process kit root}")
test "$(basename "$pdk")" = 89d42ee6d2fd9b50b86a1aada6fee6673c3e6008
test -s "$pdk/ihp-sg13cmos5l/libs.tech/librelane/config.tcl"
