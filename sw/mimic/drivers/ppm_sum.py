"""Chosen eight-channel ArduPPM profile. The next frame closes the sync gap."""
from .pulse_pair import PeriodRx, PulseTx


class PpmTx(PulseTx):
    def send(self, channels):
        if len(channels) != 8 or any(not 900 <= t <= 2100 for t in channels):
            raise ValueError("expected eight 900..2100 us intervals")
        for width in channels:
            self.pulse(400, width)
        self.pulse(400, 10900)


class PpmRx(PeriodRx):
    def receive(self):
        """Start at the first marker, or call after consuming sync."""
        channels = [self.period() for _ in range(8)]
        if any(not 900 <= t <= 2100 for t in channels) or self.period() < 2700:
            raise ValueError("bad PPM frame")
        return channels
