#!/usr/bin/env bash
# Run from the root of the candidate checkout or its archive.
set -eu
dest=${1:?give a new directory for the Pico files}
mkdir "$dest" "$dest/mimic" "$dest/mimic/drivers"
cp sw/mimic/{__init__,isa,regs,program,host,spi}.py "$dest/mimic/"
cp sw/mimic/drivers/{__init__,ethernet,usb_device,usb_keyboard,usb_reports}.py "$dest/mimic/drivers/"
cp sw/board/{eth_ping,keyboard_demo,pico_fpga,programs,witness}.py "$dest/"
cp experiments/design2/board/{board48,pace48,ping48}.py "$dest/"
