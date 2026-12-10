"""TDM audio (Cirrus Logic AN301): host drivers for tdm_audio.pio.

Three roles, one machine each:

  TdmTx       the chip makes SCLK and FSYNC and sends the channel blocks
              (programs tdm_tx and tdm_tx_wide);
  TdmRx       somebody else makes the clocks and sends; the chip listens
              (program tdm_rx);
  TdmTxSlave  somebody else makes the clocks; the chip sends its blocks
              (program tdm_tx_slave).

Words: a *sample* is the audio word (two's complement, `word` bits); a
*block* is the `block` bits a channel has in the frame; the sample is at
the top of its block, most significant bit first, and the rest of the
block is zero (AN301, "Channel Block"). A frame is `channels` blocks.

`fmt` is where the first block lies: "delayed", one SCLK period after the
rising edge of FSYNC (the Cirrus format, Figures 4 and 5), or "aligned",
with that edge (the generic interface, Figure 2)."""
import pathlib
import sys

_SW = pathlib.Path(__file__).resolve().parents[4] / "sw"
if str(_SW) not in sys.path:
    sys.path.insert(0, str(_SW))

from mimic import regs as R             # noqa: E402
from mimic.asm import assemble          # noqa: E402
from mimic.host import SMConfig         # noqa: E402

PROGRAMS = assemble((pathlib.Path(__file__).parent / "tdm_audio.pio").read_text())


def block_of(sample, word, block):
    """A sample (signed or unsigned, `word` bits) as its channel block."""
    return (sample & ((1 << word) - 1)) << (block - word)


def sample_of(blk, word, block, signed=True):
    """The sample at the top of a channel block; the pad below it is ignored
    ("the receiver will ignore the trailing 8-bits")."""
    v = (blk >> (block - word)) & ((1 << word) - 1)
    return v - (1 << word) if signed and v >> (word - 1) else v


class TdmTx:
    def __init__(self, host, sm, sdata, sclk, channels=8, block=32, word=24, fmt="delayed",
                 fsync_high=1, clkdiv=1.0, programs=PROGRAMS):
        """sdata: the pad of SDATA. sclk: the pad of SCLK; FSYNC is the next
        pad up. fsync_high: how many SCLK periods FSYNC stays high (1, or
        2 to frame - 2: `block` for a pulse one channel block wide,
        channels * block // 2 for half the frame). SCLK = f_clk / (2 * clkdiv)."""
        assert fmt in ("delayed", "aligned") and 1 <= word <= block <= 32
        self.host, self.sm = host, sm
        self.channels, self.block, self.word = channels, block, word
        frame = channels * block
        if fsync_high == 1:
            prog, head = programs["tdm_tx"], [frame - 2]
        else:
            assert 2 <= fsync_high <= frame - 2
            prog, head = programs["tdm_tx_wide"], [fsync_high - 2, frame - fsync_high - 2]
        self.prog = prog
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(sdata, 1).set_sideset_pins(sclk)
        c.set_out_shift(False, True, block)          # shift left: most significant bit first
        c.set_fifo_join("tx")                        # eight words: a whole frame of eight channels
        c.set_clkdiv(clkdiv)
        host.sm_init(sm, c, initial_pc=prog.public[fmt])
        mask = (1 << sdata) | (3 << sclk)
        host.sm_set_pins(sm, 0, mask)                # all three wires low at rest
        host.sm_set_pindirs(sm, mask, mask)
        for w in head:                               # the frame's lengths, before the machine runs
            host.put(sm, w)
        host.set_enabled(1 << sm)

    def send_frame(self, samples):
        """One frame: a sample for every channel. Blocks until queued."""
        assert len(samples) == self.channels
        for s in samples:
            self.host.put_blocking(self.sm, block_of(s, self.word, self.block) << (32 - self.block))

    def send_blocks(self, blocks):
        """Whole channel blocks as they are (for a part that uses the pad
        bits too, as the CS8421 does)."""
        for b in blocks:
            self.host.put_blocking(self.sm, (b & ((1 << self.block) - 1)) << (32 - self.block))

    def play(self, frames, room=None, hold=False, burst=1):
        """Frames one after another, `burst` of them in one transfer on
        the host port, when the queue has come down to `room` words. The
        default, what leaves room for the whole burst, can never overrun
        the queue, but SCLK may pause between bursts. With a `room` chosen
        for the rates (see the tests over SPI) the stream is unbroken: the
        machine empties the queue while the burst fills it. The first
        burst is queued with the machine stopped, so that the stream
        starts with a queue in hand.

        hold: every burst is queued with the machine stopped, when the
        queue is empty. It then goes out in one piece at any SCLK, however
        slow the host port, and SCLK stands still between bursts."""
        frames = list(frames)
        room = 8 - burst * self.channels if room is None else room
        assert burst * self.channels <= 8 and room >= 0
        stream = getattr(self.host.bus, "write_stream", None)
        for n in range(0, len(frames), burst):
            samples = [s for f in frames[n:n + burst] for s in f]
            assert len(samples) % self.channels == 0
            words = [block_of(s, self.word, self.block) << (32 - self.block) for s in samples]
            stop = hold or n == 0
            while self.host.tx_level(self.sm) > (0 if stop else room):
                pass
            if stop:
                self.host.set_enabled(1 << self.sm, False)
            if stream:
                stream(R.sm_reg(self.sm, R.SM_TXF), words)
            else:
                for w in words:
                    self.host.put(self.sm, w)
            if stop:
                self.host.set_enabled(1 << self.sm)

    def overran(self):
        """A word was written to a full queue (and lost) since the start."""
        return bool(self.host.bus.read(R.FDEBUG) >> (16 + self.sm) & 1)


class TdmRx:
    def __init__(self, host, sm, sdata, channels=8, block=32, word=24, fmt="delayed", programs=PROGRAMS):
        """sdata: the pad of SDATA; SCLK is the next pad up and FSYNC the one
        after. The machine runs at the chip's clock."""
        assert fmt in ("delayed", "aligned")
        self.host, self.sm = host, sm
        self.channels, self.block, self.word = channels, block, word
        prog = programs["tdm_rx"]
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(sdata)
        c.set_in_shift(False, True, block)           # shift left, a word per block
        c.set_clkdiv_int_frac(1)
        host.sm_init(sm, c, initial_pc=prog.public[fmt])
        host.put(sm, channels * block - 2)
        host.set_enabled(1 << sm)

    def blocks(self):
        """The channel blocks received so far (the RX FIFO holds four: read
        often). On the SPI port: one look at the level, then one burst."""
        mask = (1 << self.block) - 1
        stream = getattr(self.host.bus, "read_stream", None)
        if stream:
            n = self.host.rx_level(self.sm)
            return [w & mask for w in stream(R.sm_reg(self.sm, R.SM_RXF), n)] if n else []
        out = []
        while not self.host.rx_empty(self.sm):
            out.append(self.host.get(self.sm) & mask)
        return out

    def lost(self):
        """A block came while the RX FIFO was full, and the machine had to
        wait: bits of the stream have been missed since the start."""
        return bool(self.host.bus.read(R.FDEBUG) >> self.sm & 1)

    def samples(self, signed=True):
        return [sample_of(b, self.word, self.block, signed) for b in self.blocks()]


class TdmTxSlave:
    def __init__(self, host, sm, sdata, sclk, channels=8, block=32, word=24, fmt="delayed", programs=PROGRAMS):
        """sdata: the pad the chip sends on. sclk: the pad SCLK comes in on;
        FSYNC is the next pad up. Queue at least one block before the frame
        pulse the sending is to start at."""
        assert fmt in ("delayed", "aligned")
        self.host, self.sm = host, sm
        self.channels, self.block, self.word = channels, block, word
        prog = programs["tdm_tx_slave"]
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(sclk).set_out_pins(sdata, 1)
        c.set_out_shift(False, True, block)
        c.set_fifo_join("tx")
        c.set_clkdiv_int_frac(1)
        host.sm_init(sm, c, initial_pc=prog.public[fmt])
        host.sm_set_pins(sm, 0, 1 << sdata)
        host.sm_set_pindirs(sm, 1 << sdata, 1 << sdata)
        host.set_enabled(1 << sm)

    def send_frame(self, samples):
        assert len(samples) == self.channels
        for s in samples:
            self.host.put_blocking(self.sm, block_of(s, self.word, self.block) << (32 - self.block))
