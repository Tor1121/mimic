"""Chosen SENT profile from SPRAB22, header and two data nibbles."""
from .pulse_pair import PeriodRx, PulseTx


def checksum(header, value):
    crc = 5
    for nibble in (header, value >> 4, value & 15):
        for _ in range(4):
            crc = (crc << 1) ^ (0x1d if crc & 8 else 0)
        crc ^= nibble
    return crc


class SentTx(PulseTx):
    def send(self, header, value):
        """Keep frames queued. The following calibration edge ends the CRC."""
        if not 0 <= header < 16 or not 0 <= value < 256:
            raise ValueError("expected four header bits and a byte")
        self.pulse(15, 168)
        for n in (header, value >> 4, value & 15, checksum(header, value)):
            self.pulse(15, 3 * (12 + n))


class SentRx(PeriodRx):
    def receive(self):
        """Begin at calibration. Estimate the tick from that period."""
        calibration = self.period()
        values = [round(56 * self.period() / calibration) - 12 for _ in range(4)]
        header, hi, lo, crc = values
        value = 16 * hi + lo
        if not 134 <= calibration <= 202 or any(not 0 <= n <= 15 for n in values):
            raise ValueError("bad SENT timing")
        if checksum(header, value) != crc:
            raise ValueError("bad SENT CRC")
        return header, value
