// SPDX-License-Identifier: Apache-2.0
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs"), {join} = require("node:path");
const {gunzipSync} = require("node:zlib");
const {createHash} = require("node:crypto");
const hash = data => createHash("sha256").update(data).digest("hex");
function file(folder,name) {
  const data = fs.readFileSync(join(__dirname,"../tx/evidence",folder,name));
  return name.endsWith(".gz") ? gunzipSync(data) : data;
}
function original(folder) {
  const tape = file(folder,"pins.gz");
  const info = JSON.parse(file(folder,"plan.json.gz"));
  const receipt = JSON.parse(file(folder,"receipt.json"));
  assert.equal(hash(tape),receipt.pins);
  assert.equal(info.start,receipt.first_input);
  assert.equal(info.disconnected,receipt.disconnected);
  assert.equal(info.commands.length,receipt.accesses);
  return {tape,info,receipt};
}
function transmitters() {
  const {info:good} = original("clean"), {info:bad} = original("changed");
  assert.equal(good.start,bad.start);
  assert.equal(good.commands.length,bad.commands.length);
  assert.deepEqual(good.commands.filter((row,i)=>row[1]!==bad.commands[i][1]),
                   [[192012,"900440","f00000"]]);
  assert.deepEqual(bad.commands[576],[192012,"904440","f00000"]);
  function plan(info) {
    return {start:info.start,commands:info.commands.map(([start,tx])=>[start,8,tx])};
  }
  return {tx:plan(good),altered:plan(bad)};
}
module.exports = {original,transmitters,hash};
