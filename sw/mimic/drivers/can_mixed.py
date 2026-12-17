"""The optional two-machine CAN receiver. Assemble on the host, or
include both programs in the board's program table before calling CanNode.
"""

SOURCE = """
; One machine classifies the frame and the next takes the data.
; The first has the usual eight-bit-time idle watchdog, the second
; waits for its start signal (flag 3). Both sample each bit at tick 6
; and use the line coder to skip stuff bits. Only the second uses CRC.

.program can_format
    pull block               ; two constants for all frames
    mov y, osr               ; extended
    pull block               ; standard
.wrap_target
hunt:
    wait 0 pin 0
    jmp hunt
public idle:
    wait 0 pin 0             ; SOF, tick 0
    irq set 3       [4]      ; tick 1, the receiver sees the flag at tick 2
    set x, 11       [7]
prefix:
    in pins, 1      [3]      ; 11 base ID bits and RTR or SRR
    jmp x-- prefix  [3]
    in pins, 1               ; IDE, the thirteenth bit after SOF
    mov x, isr
    mov isr, null
    in x, 1
    mov x, isr
    jmp !x standard
    mov isr, y
    jmp send
standard:
    mov isr, osr
send:
    push block               ; one count and one instruction
.wrap

.program can_mixed_rx
.side_set 1 opt
.wrap_target
    wait 1 irq 3    [2]
    set y, 7
    set x, 12       side 1 [7]
first:
    in pins, 1      [3]
    jmp x-- first   [3]
    in pins, 1      [1]      ; bit 14
    pull block               ; the count is already waiting
    out x, 16
    out exec, 16             ; PUSH the 14 standard bits or wait for 32
    jmp x-- more    [1]      ; leave an extra turn for a stuff bit
more:
    in pins, 1      [3]      ; autopush after the first 32 bits if extended
    jmp x-- more    [3]
    in pins, 1               ; last DLC bit
    mov osr, isr
    out isr, 4
    in x, 3                  ; length * 8 plus 7
    mov x, isr
    in osr, 2                ; reserved bits. Keep 9 bits before the body
    jmp x-- body    [1]
body:
    in pins, 1      [3]
    jmp x-- body    [3]
tail:
    in pins, 1      [3]
    jmp y-- tail    [3]
    in pins, 1               ; delimiter
    jmp pin valid
    mov isr, !null
    jmp done
valid:
    set pindirs, 1  [7]      ; ACK for a frame received
    set pindirs, 0
    mov x, status
    in x, 1                  ; append an ownership bit (at most 26 bits)
done:
    push block      side 0
.wrap
"""


def programs():
    from ..asm import assemble
    return assemble(SOURCE)


def receive(rx):
    """Decode the two to four words the machines leave for each frame.

    Word one holds either 14 bits (base ID, RTR, IDE and r0) or 32
    (base ID, SRR, IDE, extension and RTR). The body starts with a
    nine-bit prefix, then data, CRC, delimiter and one ownership bit.
    The prefix holds the DLC in its top four bits. Only an empty frame
    ends before the first 32-bit boundary, so its DLC reads as zero too.
    A bad frame has all ones in its last word instead of the partial
    body. That cannot collide with a good word, at most 26 bits long.
    """
    out = []
    while len(rx._words) >= 2:
        first, second = rx._words[:2]
        ext = bool(first & (1 << 19))
        length = 0 if second == 0xFFFFFFFF else second >> 28
        bits = 9 + 8 * length + 16
        count = 2 + bits // 32
        if len(rx._words) < count:
            break
        body, rx._words = rx._words[1:count], rx._words[count:]
        if body[-1] == 0xFFFFFFFF:
            rx.bad += 1
            continue
        if body[-1] & 1:
            rx.own += 1
            continue
        stream = 0
        for word in body[:-1]:
            stream = (stream << 32) | word
        stream = (stream << (bits % 32)) | (body[-1] >> 1)
        reserved = (stream >> (bits - 9)) & 3 if ext else first & 1
        remote = bool(first & (1 if ext else 4))
        if reserved or length > 8 or (remote and length):
            rx.bad += 1
            continue
        ident = ((first >> 21) << 18) | ((first >> 1) & 0x3FFFF) if ext else first >> 3
        data = (stream >> 16) & ((1 << (8 * length)) - 1)
        out.append((ident, data.to_bytes(length, "big"), remote, ext))
    return out
