"""Key and read International Morse code. The host supplies on-air spelling."""
from mimic import regs
from mimic.host import SMConfig

# ITU-R M.1677-1, Annex 1, Part I, §1.1. K also means invitation to transmit.
CODE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "É": "..-..",
    "F": "..-.", "G": "--.", "H": "....", "I": "..", "J": ".---", "K": "-.-",
    "L": ".-..", "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-",
    "R": ".-.", "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--",
    "X": "-..-", "Y": "-.--", "Z": "--..",
    "1": ".----", "2": "..---", "3": "...--", "4": "....-", "5": ".....",
    "6": "-....", "7": "--...", "8": "---..", "9": "----.", "0": "-----",
    ".": ".-.-.-", ",": "--..--", ":": "---...", "?": "..--..", "'": ".----.",
    "-": "-....-", "/": "-..-.", "(": "-.--.", ")": "-.--.-", '"': ".-..-.",
    "=": "-...-", "+": ".-.-.", "@": ".--.-.",
    "<START>": "-.-.-", "<UNDERSTOOD>": "...-.", "<ERROR>": "........",
    "<WAIT>": ".-...", "<END>": "...-.-",
}

# The receiver preserves leading dots with a leading 1 bit.
READ = {int("1" + code.replace(".", "0").replace("-", "1"), 2): name
        for name, code in CODE.items()}
READ[0] = " "


def encode(text):
    """Prepend the starting signal. Named procedural signs take a word each."""
    words = text.upper().replace("×", "X").split()
    if not words:
        raise ValueError("empty transmission")
    data = []
    for word in ["<START>"] + words:
        chars = [word] if word in CODE else word
        for index, char in enumerate(chars):
            if char not in CODE:
                raise ValueError("no Morse signal for " + repr(char))
            pattern = CODE[char]
            bits = sum((mark == "-") << i for i, mark in enumerate(pattern))
            if index == len(chars) - 1:
                bits |= 1 << len(pattern)  # word break after this character
            data.append((bits << 3) | (len(pattern) - 1))
    if len(data) > 1023:   # equal start and end would mean an empty stream
        raise ValueError("transmission exceeds the store stream limit")
    return data


class MorseTx:
    """One machine and the TX stream, starting at store address zero."""

    def __init__(self, host, prog, pin, sm=0, divider=1):
        self.host, self.sm = host, sm
        self.idle_pc = prog.public["idle"]
        host.load_program(prog, sm)
        cfg = SMConfig.for_program(prog)
        cfg.set_set_pins(pin, 1).set_out_shift(True, False, 32).set_clkdiv(divider)
        host.sm_init(sm, cfg)
        host.sm_set_pins(sm, 0, 1 << pin)
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)

    def idle(self):
        return (not self.host.stream_left()[1] and self.host.tx_empty(self.sm)
                and self.host.bus.read(regs.sm_reg(self.sm, regs.SM_ADDR)) == self.idle_pc)

    def send(self, text):
        """Queue a complete transmission. No further host service is needed."""
        data = encode(text)
        if not self.idle():
            raise RuntimeError("transmission in progress")
        self.host.store_write(0, data)
        self.host.stream_tx(self.sm, 0, len(data))


class MorseRx:
    """Read a keyed input at the same configured dot length as MorseTx."""

    def __init__(self, host, prog, pin, sm=1, divider=1):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        cfg = SMConfig.for_program(prog)
        cfg.set_in_pins(pin).set_jmp_pin(pin).set_in_shift(False, False, 32)
        cfg.set_fifo_join("rx").set_clkdiv(divider)
        host.sm_init(sm, cfg)
        host.set_enabled(1 << sm)

    def poll(self):
        """Return available characters, including a space after a trailing pause."""
        result = []
        while not self.host.rx_empty(self.sm):
            result.append(READ[self.host.get(self.sm)])
        return "".join(result)
