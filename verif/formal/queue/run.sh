#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p work
# Add monitors only to temporary copies. GNU sed inserts before endmodule.
sed '/^endmodule/e cat order.vh' ../../../src/mimic_fifo.v > work/fifo.sv
sby -f --prefix work/order order.sby
(cd .. && sby -f -d queue/work/gates fifo.sby gates)
python3 link.py
sed '/^endmodule/e cat narrow.vh' ../../../src/mimic_spi.v > work/narrow.v
sby -f -d work/narrow narrow.sby
sh machines.sh
sed '/^endmodule/e cat store.vh' ../../../src/mimic_store.v > work/store.v
sby -f --prefix work/port store.sby prove
