"""Board and simulation loaders. Pass preassembled programs by name."""
from mimic import isa, regs as R
from mimic.drivers.i2c_clone import I2CListener, learn, transfers
from mimic.drivers.i2c_memory import I2CMemory
from mimic.drivers.ethernet import ethernet_fcs
from mimic.host import SMConfig


def listen(host, programs):
    listener = I2CListener(host, programs["i2c_watch"], programs["i2c_listen"], 2)
    listener.buffer()
    return listener


def image(events):
    """Accept pointer/read pairs and unacknowledged probes on a quiet bus."""
    pairs = [t for t in transfers(events) if t.acked]
    if not pairs or len(pairs) % 2:
        raise ValueError("need complete pointer/read pairs")
    table = learn(events)
    if len(table) != 1:
        raise ValueError("more than one responding address")
    address = next(iter(table))
    seen = {}
    for key, values in table[address].items():
        if len(key) != 1:
            raise ValueError("need a one-byte pointer")
        for offset, value in enumerate(values):
            seen[(key[0] + offset) & 255] = value
    # learn() keeps only the last answer per key. Check earlier reads
    # too, preserving any longer suffix and rejecting conflicting bytes.
    for pos in range(0, len(pairs), 2):
        w, r = pairs[pos], pairs[pos + 1]
        if (w.address != address or r.address != address or w.read or not r.read
                or len(w.data) != 1 or not w.data[0][1] or not r.data
                or r.data[-1][1] or not all(ok for _, ok in r.data[:-1])):
            raise ValueError("ambiguous address or incomplete random read")
        for offset, (value, _) in enumerate(r.data):
            index = (w.data[0][0] + offset) & 255
            if seen.get(index, value) != value:
                raise ValueError("conflicting observations")
            seen[index] = value
    data = bytearray(b"\xff" * 256)
    for index, value in seen.items():
        data[index] = value
    return address, bytes(data), sorted(seen)


def replace(host, programs, events):
    address, data, known = image(events)
    host.clear()
    I2CMemory(host, 2, address, data, programs)
    return address, [(i, data[i]) for i in known]


def requests(mac, ip, peer, source):
    """Two exact 60-byte requests. Fixed echo with an 18-byte payload."""
    from eth_ping import _sum16
    if len(mac) != 6 or len(peer) != 6 or len(ip) != 4 or len(source) != 4:
        raise ValueError("need six-byte MACs and four-byte IPv4 addresses")
    arp = (b"\xff" * 6 + peer + b"\x08\x06\x00\x01\x08\x00\x06\x04\x00\x01"
           + peer + source + bytes(6) + ip + bytes(18))
    head = b"\x45\x00\x00\x2e\x00\x07\x40\x00\x40\x01\x00\x00" + source + ip
    head = head[:10] + _sum16(head).to_bytes(2, "big") + head[12:]
    msg = b"\x08\x00\x00\x00\x12\x34\x00\x01" + bytes(range(18))
    msg = msg[:2] + _sum16(msg).to_bytes(2, "big") + msg[4:]
    return arp, mac + peer + b"\x08\x00" + head + msg


def _store(host, start, words):
    host.bus.write(R.STORE_PTR, start)
    for word in words:
        host.bus.write(R.STORE_DATA, word)


def _words(data):
    return [data[i] | data[i + 1] << 8 for i in range(0, len(data), 2)]


def ethernet(host, programs, peer, source):
    """Call once on a freshly reset 40 MHz chip. No polling or rearming."""
    from eth_ping import answer, MAC, IP
    for index, req in enumerate(requests(MAC, IP, peer, source)):
        expected = _words(req + ethernet_fcs(req))
        if index:
            _store(host, 992, expected)
        else:
            _store(host, 0, reversed(expected))
        body = answer(req)
        body += bytes(60 - len(body))
        wire = b"\x55" * 7 + b"\xd5" + body + ethernet_fcs(body)
        bank = 4 + index
        _store(host, bank * 64, reversed(_words(wire)))
        for page, name in ((1 + index, "prepare"), (5 + index, "transmit")):
            p = programs[name]
            code = list(p.instructions)
            code[p.public["bank"]] = isa.encode_set(isa.SET_Y, bank)
            if name == "prepare":
                code[p.public["enter"]] += index << 9  # side 5 or 6
            _store(host, page * 32, code + [0] * (32 - len(code)))
    rx, match, beat = (programs[n] for n in ("receive", "compare", "heartbeat"))
    _store(host, 128, match.instructions)
    host.load_program(rx, 0)
    c = SMConfig.for_program(rx).set_in_pins(R.VPIN_CRC_OK).set_jmp_pin(R.VPIN_LINE)
    c.set_set_pins(R.VPIN_CRC_LSB, 1).set_coder().set_crc().set_watchdog(rx.public["end"], 3)
    c.set_in_shift(True, True, 16).set_out_shift(True, False, 32)
    host.sm_init(0, c.set_mov_status(False, 0).set_status_irq(5))
    host.put(0, 512)
    host.sm_exec(0, isa.encode_pull())
    host.sm_exec(0, isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_OSR))
    host.load_program(match, 1)
    c = SMConfig.for_program(programs["transmit"]).set_clkdiv(2).set_tx_link()
    c.set_sideset_pins(27).set_out_pins(4, 2).set_set_pins(4, 2).set_coder()
    c.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    c.set_jmp_pin(R.VPIN_IRQ_LSB + 7).set_mov_status(False, 0).set_status_irq(4)
    c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    host.sm_init(1, c)
    host.load_program(beat, 3)
    c = SMConfig.for_program(beat).set_clkdiv(2).set_set_pins(4, 2)
    host.sm_init(3, c.set_watchdog(beat.public["beat"], 18))
    for which in (0, 1):
        host.crc_config(which, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True, send_inverted=True)
    host.coder_config(nrzi=False, stuff=0, idle=0, pair=6, manchester=True)
    host.bus.write(R.STREAM_RX, (1 << 31) | (1 << R.STREAM_LOOK_LSB) | (1 << 28))
    host.set_enabled(0b1011)
