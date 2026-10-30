# SPDX-License-Identifier: Apache-2.0
"""Independent Python reference model of the USB 1.1 bit layer (written from the USB 2.0 spec,
ch. 7/8, not from the RTL): CRC5/CRC16, packet assembly, bit stuffing, NRZI, and the inverse."""

def _crc(bits, width, poly):
    mask = (1 << width) - 1
    c = mask
    for b in bits:
        fb = ((c >> (width - 1)) & 1) ^ b
        c = ((c << 1) & mask) ^ (poly if fb else 0)
    return c

def lsb_bits(data, nbits=8):
    return [(d >> i) & 1 for d in data for i in range(nbits)]

def crc5(value, nbits=11):
    """USB CRC5 of an 11-bit field, returned as the 5 bits on the wire (first bit = bit 0)."""
    c = _crc([(value >> i) & 1 for i in range(nbits)], 5, 0x05) ^ 0x1F
    return int(f'{c:05b}'[::-1], 2)                   # MSB first on wire -> bit-reverse into LSB-first

def crc16(data):
    c = _crc(lsb_bits(data), 16, 0x8005) ^ 0xFFFF
    w = int(f'{c:016b}'[::-1], 2)                 # MSB first on wire
    return [w & 0xFF, w >> 8]

def residual_ok(data, crc_len):
    """Receiver check: CRC register after data+CRC equals the USB residual."""
    bits = lsb_bits(data)
    if crc_len == 5:
        return _crc(bits[:16], 5, 0x05) == 0b01100
    return _crc(bits, 16, 0x8005) == 0x800D

PID = dict(OUT=0x1, IN=0x9, SOF=0x5, SETUP=0xD, DATA0=0x3, DATA1=0xB, ACK=0x2, NAK=0xA, STALL=0xE)

def pid_byte(name):
    p = PID[name]
    return p | ((~p & 0xF) << 4)

def token(name, addr, ep=0):
    w = addr | (ep << 7)
    w |= crc5(w) << 11
    return [pid_byte(name), w & 0xFF, w >> 8]

def data(name, payload):
    return [pid_byte(name)] + list(payload) + crc16(payload)

def encode(pkt):
    """bytes -> list of line symbols 'J','K','0'(SE0) including SYNC, stuffing, NRZI, EOP."""
    bits = lsb_bits([0x80] + list(pkt))
    out, ones, level = [], 0, 'J'
    def emit(b):
        nonlocal level
        if b == 0:
            level = 'K' if level == 'J' else 'J'
        out.append(level)
    for b in bits:
        emit(b)
        ones = ones + 1 if b else 0
        if ones == 6:
            emit(0); ones = 0
    return out + ['0', '0', 'J']

def decode(symbols):
    """line symbols (one per bit, starting at the SYNC's first K) -> (bytes, stuff_error)"""
    bits, level, i = [], 'J', 0
    for s in symbols:
        if s == '0':
            break
        bits.append(1 if s == level else 0); level = s
    out, ones, err, clean = [], 0, False, []
    for b in bits:
        if ones == 6:
            if b: err = True
            ones = 0; continue
        clean.append(b); ones = ones + 1 if b else 0
    assert clean[:8] == [0] * 7 + [1], ('bad SYNC', clean[:8])
    clean = clean[8:]
    for k in range(0, len(clean) - 7, 8):
        out.append(sum(bit << j for j, bit in enumerate(clean[k:k + 8])))
    return out, err

if __name__ == '__main__':
    # known-answer vectors from real USB bus captures
    assert token('SETUP', 0, 0) == [0x2D, 0x00, 0x10], token('SETUP', 0, 0)
    assert data('DATA0', [0x80, 0x06, 0x00, 0x01, 0x00, 0x00, 0x40, 0x00])[-2:] == [0xDD, 0x94]
    assert crc16([]) == [0, 0]
    for t in (token('IN', 0x15, 0xE), token('OUT', 0x3A, 0x0A), token('SETUP', 1, 0)):
        assert residual_ok(t[1:], 5)
    assert residual_ok([1, 2, 3, 4, 5] + crc16([1, 2, 3, 4, 5]), 16)
    p = data('DATA1', [0xFF] * 8)
    assert decode(encode(p)[:-3]) == (p, False)
    print('usbref known-answer vectors OK')
