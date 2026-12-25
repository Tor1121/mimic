"""Check one saved eight-channel PulseView session. Standard library only."""
import configparser
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sigrok(path, *args):
    result = subprocess.run(['sigrok-cli', '-i', str(path), *args], capture_output=True)
    require(result.returncode == 0, result.stderr.decode(errors='replace'))
    return result.stdout


def read(path):
    # Single device and byte packing checks adapted from board/capture-check.
    meta = configparser.ConfigParser(interpolation=None)
    with zipfile.ZipFile(path) as archive:
        meta.read_string(archive.read('metadata').decode())
        require([s for s in meta if s.startswith('device ')] == ['device 1'], 'expected one device')
        d = meta['device 1']
        require(d.getint('unitsize') == 1 and d.getint('total probes') == 8 and
                all(d.get(f'probe{i}') for i in range(1, 9)), 'save all eight probes in order')
        rate = re.fullmatch(r'(\d+(?:\.\d+)?)\s*([km]?)hz', d['samplerate'].lower())
        require(rate and float(rate[1]) * {'': 1, 'k': 1000, 'm': 1000000}[rate[2]] == 24000000,
                'expected 24 MHz')
        require(archive.testzip() is None, 'bad session CRC')
    raw = sigrok(path, '-O', 'binary')
    require(len(raw) > 100, 'short capture')
    return raw


def edges(raw, bit):
    levels = raw.translate(bytes((x >> bit) & 1 for x in range(256)))
    return [m.start() for m in re.finditer(b'\x00+|\x01+', levels)][1:]


def uart(raw, bit, period, expected):
    line = raw.translate(bytes((x >> bit) & 1 for x in range(256)))
    pos = 0
    decoded = []
    while (start := line.find(b'\x00', pos)) >= 0:
        require(start >= 4 and start + 10 * period - 2 <= len(line), 'incomplete UART')
        bits = [line[start + i * period + period // 2] for i in range(10)]
        require(bits[0] == 0 and bits[9] == 1, 'UART framing')
        for i, value in enumerate(bits):
            span = line[start+i*period+2:start+(i+1)*period-2]
            require(span.count(value) == len(span), 'UART timing')
        decoded.append(sum(v << i for i, v in enumerate(bits[1:9])))
        pos = start + 10 * period - 2
    require(bytes(decoded) == expected, f'UART got {bytes(decoded).hex(" ")}')
    return '8N1 ' + expected.hex(' ')


def usb(raw):
    # LS J = 2, K = 1. Ignore long resets and keepalives outside packets.
    bus = raw.translate(bytes(x & 3 for x in range(256)))
    packets = []
    for match in re.finditer(b'\x02{8}(\x01[\x01\x02]+)(\x00{24,40})(?=\x02)', bus):
        start, end = match.span(1)
        if end - start < 240:
            continue
        prev = 2
        bits = []
        for run in re.finditer(b'\x01+|\x02+', match[1]):
            width = len(run[0])
            n = round(width / 16)
            require(1 <= n <= 7 and abs(width - 16*n) <= 4, 'USB line timing')
            bits.extend([int(prev == run[0][0])] + [1]*(n-1))
            prev = run[0][0]
        require(bits[:8] == [0]*7+[1], 'USB SYNC')
        pid = sum(v << i for i, v in enumerate(bits[8:16]))
        require((pid ^ (pid >> 4)) & 15 == 15, 'USB PID complement')
        packets.append((pid, start, match.end(), len(bits)))
    gaps = []
    for i, (pid, start, end, size) in enumerate(packets):
        # Host SETUP then DATA0 (8-byte request), then device ACK.
        if pid == 0x2d and i+1 < len(packets) and packets[i+1][0] == 0xc3:
            require(i+2 < len(packets), 'missing SETUP answer')
            _, data_start, data_end, data_size = packets[i+1]
            require(96 <= data_size <= 112 and 0 < data_start-end < 160, 'bad SETUP data')
            reply, sop, _, length = packets[i+2]
            require(reply == 0xd2 and length == 16, 'expected ACK')
            gap = sop - data_end
            require(32 <= gap <= 104, f'ACK {gap}/16 bit times outside 2..6.5')
            gaps.append(gap)
    require(gaps, 'no complete SETUP/DATA0/ACK')
    return f'{len(gaps)} ACK, max {max(gaps)}/16 = {max(gaps)/16:g} bits'


def compare(raw, ref):
    mask, initial, channels = ref
    require(raw[0] & mask == initial, 'wrong idle level')
    actual = {b: edges(raw, int(b)) for b in channels}
    anchor = min((xs[0] for xs in actual.values() if xs), default=0)
    require(anchor >= 4, 'missing trigger or pretrigger')
    for bit, groups in channels.items():
        times = actual[bit]
        count = sum(n for n, _ in groups)
        require(len(times) >= count, f'D{bit} missing edges')
        last = anchor
        idx = 0
        for n, ticks in groups:
            expected = ticks * 0.6
            for _ in range(n):
                delta = times[idx] - last
                require(abs(delta-expected) <= 1.5 + 0.001*expected,
                        f'D{bit} edge {idx+1} interval {delta}, expected {expected:g}')
                last = times[idx]
                idx += 1
    # Ignore later repetitions, never ignore extra edges inside the checked burst.
    end = max(actual[b][sum(n for n, _ in groups)-1] for b, groups in channels.items() if groups)
    require(end + 3 < len(raw), 'truncated tail')
    for bit, groups in channels.items():
        n = sum(k for k, _ in groups)
        require(len(actual[bit]) == n or actual[bit][n] > end+1, f'D{bit} extra edge')
    return f'{end-anchor} samples between first and last checked edges'


def check(name, path):
    raw = read(path)
    if name == 'uart':
        return uart(raw, 0, 32, bytes.fromhex('00 ff 55 aa 4d 69 6d 63'))
    if name == 'usb':
        return usb(raw)
    refs = json.loads(Path(__file__).with_name('edges.json').read_text())
    result = compare(raw, refs[name])
    if name == "digit":
        start = edges(raw, 0)[0]
        require(raw[start+2:start+102] == bytes([0x3f]) * 100, 'expected stable glyph 0 (3f)')
        return 'glyph 0 (3f) stable for 100 samples'
    if name == 'dual':
        result += ' / ' + uart(raw, 4, 48, b'U')
    return result


if __name__ == '__main__':
    try:
        print('PASS', check(*sys.argv[1:]))
    except Exception as error:
        print('FAIL', error)
        sys.exit(1)
