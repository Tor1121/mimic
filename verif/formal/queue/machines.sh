#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p work
sed '/^endmodule/e cat machine.vh' ../../../src/mimic_sm.v > work/machine.v
for i in 0 1 2 3; do
    mrx=0
    if [ "$i" = 0 ]; then mrx=1; fi
    sed "/^prep/i chparam -set SM_ID $i -set MRX $mrx -set SUPPORT_COMPAT 1 mimic_sm" machine.sby > "work/sm$i.sby"
    sby -f --prefix "work/sm$i" "work/sm$i.sby"
done
