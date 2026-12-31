// npm install --prefix .work @noble/curves@1.9.7
const { bls12_381: bls } = require('./.work/node_modules/@noble/curves/bls12-381.js')
const { createHash } = require('node:crypto')
const { execFileSync } = require('node:child_process')
const assert = require('node:assert/strict')
const chain = '52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971'
const get = path => JSON.parse(execFileSync('curl', ['-fsS', 'https://api.drand.sh/' + chain + '/' + path]))
const info = get('info')
const answer = get('public/35279212')
console.log(JSON.stringify(info), JSON.stringify(answer))
assert.deepEqual(answer, require('../drand.json'))
assert.equal(info.hash, chain)
assert.equal(info.schemeID, 'bls-unchained-g1-rfc9380')
assert.equal(info.metadata.beaconID, 'quicknet')
assert.equal(answer.round, 35279212)
const digest = data => createHash('sha256').update(data).digest()
const times = Buffer.alloc(12)
times.writeUInt32BE(info.period)
times.writeBigUInt64BE(BigInt(info.genesis_time),4)
assert.equal(digest(Buffer.concat([times, Buffer.from(info.public_key + info.groupHash, "hex"),
  Buffer.from(info.metadata.beaconID)])).toString("hex"), chain)
const round = Buffer.alloc(8)
round.writeBigUInt64BE(BigInt(answer.round))
const message = digest(round)
const sig = Buffer.from(answer.signature,'hex')
assert.equal(digest(sig).toString('hex'), answer.randomness)
const options = {DST:'BLS_SIG_BLS12381G1_XMD:SHA-256_SSWU_RO_NUL_'}
assert(bls.verifyShortSignature(sig, message, info.public_key, options))
round[7] ^= 1
assert(!bls.verifyShortSignature(sig, digest(round), info.public_key, options))
console.log(new Date(1000*(info.genesis_time + info.period*(answer.round-1))).toISOString(),
            'chain hash and API match, randomness match, BLS verified, changed round rejected')
