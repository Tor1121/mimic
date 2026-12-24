# SPDX-License-Identifier: Apache-2.0
"""Blind decoding checks using the stored pin samples and independent re-encodings."""
from binascii import crc32
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack
import unittest

from decode import decode

HERE = Path(__file__).resolve().parent
BOTH = (HERE/"both.raw").read_bytes()
ONE = (HERE/"one.raw").read_bytes()
START = 1257


def bits(data):
    return [(value >> k) & 1 for value in data for k in range(8)]


def replace_usb(start, end, pid, payload):
    """Re-stuff and NRZI-encode a body, leaving the old CRC if supplied."""
    result = bytearray(BOTH)
    level, ones = 2, 0
    line = []
    for b in bits(bytes([128, pid])+payload):
        if not b:
            level ^= 3
        ones = (ones+1) if b else 0
        line.extend([level]*4)
        if ones == 6:
            level ^= 3
            line.extend([level]*4)
            ones = 0
    line.extend([0]*8)
    assert start + len(line) <= end+4
    line.extend([2]*(end-start-len(line)))
    for i, d in enumerate(line, start):
        result[i] = (result[i] & 12) | d
    return result


def frame():
    data = bytearray(72)
    for i in range(576):
        high = BOTH[START+round(4.8*(i+0.75))] & 4
        data[i//8] |= bool(high) << (i % 8)
    assert data[:8] == b"\x55"*7+b"\xd5"
    assert crc32(data[8:-4]) == int.from_bytes(data[-4:], "little")
    return data


def replace_frame(data):
    """Make a new, valid FCS and complementary Manchester pair."""
    data[-4:] = crc32(data[8:-4]).to_bytes(4, "little")
    out = bytearray(BOTH)
    for i, b in enumerate(bits(data)):
        for half, level in enumerate((1-b,b)):
            left = round(4.8*i+2.4*half)
            right = round(4.8*i+2.4*(half+1))
            for k in range(START+left, START+right):
                out[k] = (out[k] & 3) | (4 if level else 8)
    return out


def checksum(data):
    s = sum(unpack("!%dH" % (len(data)//2),data))
    return (65535 - (s % 65535)).to_bytes(2,"big")


class SampleTests(unittest.TestCase):
    def test_package_records(self):
        for name, samples in (("pair",ONE),("four",BOTH)):
            expected = json.loads((HERE/(name+".json")).read_bytes())["clean"]
            self.assertEqual(sha256(samples).hexdigest(),expected["recording"])
            self.assertEqual(json.loads(json.dumps(decode(samples))),expected["result"])
        self.assertEqual(replace_frame(frame()), BOTH)

    def test_fault_records(self):
        for name, why in (("negative","differential levels"),("coherent","Ethernet FCS")):
            record = (HERE/(name+".raw")).read_bytes()
            with self.assertRaisesRegex(ValueError,why):
                decode(record)
            dropped = bytes(b & 7 for b in record)
            if name=="negative":
                self.assertEqual(dropped,bytes(b & 7 for b in BOTH))
            else:
                self.assertNotEqual(dropped,bytes(b & 7 for b in BOTH))

    def test_usb(self):
        for a,b,pid,body,why in (
            (686,822,0x69,b"\x8b\x00","CRC5"),
            (836,1236,0xc3,bytes(10),"CRC16"),
            (1251,1323,0xd3,b"","PID complement"),
            (1251,1323,0x5a,b"","USB ACK"),
        ):
            with self.subTest(why=why),self.assertRaisesRegex(ValueError,why):
                decode(replace_usb(a,b,pid,body))

    def test_checks_inside_ethernet(self):
        for index, why in ((20,"EtherType"),(30,"IPv4 header"),(52,"UDP length or checksum")):
            data = frame()
            data[index] ^= 1
            with self.subTest(why=why), self.assertRaisesRegex(ValueError,why):
                decode(replace_frame(data))
        for repaired, why in ((False,"UDP report encoding"),(True,"USB and UDP reports differ")):
            data = frame()
            data[52] ^= 1
            if repaired:
                data[56] ^= 1
            data[48:50] = bytes(2)
            data[48:50] = checksum(data[34:42] + b"\x00\x11" + data[46:48] + data[42:-4])
            with self.subTest(why=why), self.assertRaisesRegex(ValueError,why):
                decode(replace_frame(data))

    def test_size_and_level(self):
        for case in (BOTH[1:],ONE[1:],ONE[:-1]+b"\x08",BOTH[:-1]+b"\x10"):
            with self.assertRaisesRegex(ValueError,"three or four probes"):
                decode(case)
        invalid = bytearray(BOTH)
        invalid[START-1] |= 8
        with self.assertRaisesRegex(ValueError,"Ethernet differential interval"):
            decode(invalid)


if __name__=="__main__":
    unittest.main()
