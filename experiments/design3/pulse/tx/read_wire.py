# SPDX-License-Identifier: Apache-2.0
"""Read one contiguous pulse capture, independently of the program and simulator."""
from binascii import crc_hqx


def need(condition, message):
    if not condition:
        raise ValueError(message)


def check_value(body):
    # A reflected remainder for one byte, recomputed independently of the
    # nibble table with the standard non-reflected byte CRC primitive.
    value = 0
    for b in body:
        address = (value >> 8) ^ b
        backward = int(f"{address:08b}"[::-1],2)
        word = crc_hqx(bytes([backward]),0)
        value = ((value & 255)<<8) ^ int(f"{word:016b}"[::-1],2)
    return value


def parse(wave, rate=48_000_000):
    unit, rest = divmod(rate*8,1_000_000)
    need(unit and not rest and set(wave)=={0,1} and wave[0]==wave[-1]==1,"Expected high idle and pulses")
    transitions = [i for i in range(1,len(wave)) if wave[i-1]!=wave[i]]
    need(len(transitions)%2==0 and len(transitions)>=320,"Incomplete frame")
    need(transitions[0]>=unit and len(wave)-transitions[-1]>=unit,"Not enough idle")
    bits = []
    for n in range(0,len(transitions),2):
        low, high = transitions[n:n+2]
        need(high-low in (unit,2*unit),f"Low interval at {low} lasts {high-low}")
        if n+2 < len(transitions):
            need(transitions[n+2]-high == unit,f"High interval at {high} lasts {transitions[n+2]-high}")
        bits.append(int(high-low == 2*unit))
    need(bits[:8]==bits[-8:]==[0,1,1,1,1,1,1,0],"Opening or closing flag")
    fresh, inserted = [], []
    ones = 0
    for i,bit in enumerate(bits[8:-8],8):
        if ones==5:
            need(bit==0,"Expected stuffed zero")
            inserted.append(i)
            ones=0
        else:
            fresh.append(bit)
            ones=ones+1 if bit else 0
    need(ones<5 and len(fresh)==144,"Wrong number of protected bits or missing last stuff")
    data = int("".join(map(str,fresh)),2).to_bytes(18,"big")
    body, received = data[:16],int.from_bytes(data[16:],"big")
    expected = check_value(body)
    channels = int.from_bytes(body[3:15],"little")
    return dict(first=transitions[0],end=transitions[-1]+unit,
                pulses=len(bits),inserted=inserted,body=body.hex(),model=body[0],
                flags=[body[1],body[2],body[-1]],
                channels=[(channels >> (12*i))&4095 for i in range(8)],
                check=f"{received:04x}",calculated=f"{expected:04x}",valid=expected==received)
