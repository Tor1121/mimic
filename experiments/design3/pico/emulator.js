// SPDX-License-Identifier: Apache-2.0
// Stopped state machines only. Feed the pinned package the actual PIO
// bus transactions. Do not change its OUT/SET behaviour or its pin state.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { createRequire } = require('node:module');
const load = createRequire(path.join(__dirname, '../../../verif/oracle/package.json'));
const entry = load.resolve('rp2040js');
const version = JSON.parse(fs.readFileSync(path.join(path.dirname(entry), '../../package.json'), 'utf8')).version;
if (version !== '1.4.4') throw new Error('need rp2040js 1.4.4');
const { RP2040 } = load('rp2040js');
const pio = new RP2040().pio[0];
const reads = [];
for (const [offset, value] of JSON.parse(fs.readFileSync(0, 'utf8'))) {
  if (value === undefined) {
    reads.push(pio.readUint32(offset) >>> 0);
  } else {
    if (offset === 0 && (value & 15)) throw new Error('cannot step live programs here');
    pio.writeUint32Atomic(offset, value >>> 0, 0);
  }
}
process.stdout.write(JSON.stringify(reads));
