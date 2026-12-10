"""Independent, deliberately narrow decoder for the reviewed QR fixture.

Reads actual PNG pixels, not the candidate encoder's matrix or payload. Only
the app's documented versions 1–3, level-L, mask-0 grayscale format is supported;
unsupported symbols fail rather than receiving a guessed payload.
"""
import struct
import zlib


def decode_png(raw):
    if not isinstance(raw, bytes) or len(raw) > 1024 * 1024 or raw[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('Expected a bounded PNG image.')
    offset, compressed, header = 8, [], None
    while offset < len(raw):
        if offset + 12 > len(raw):
            raise ValueError('Truncated PNG.')
        size, kind = struct.unpack_from('>I4s', raw, offset)
        end = offset + size + 12
        if end > len(raw):
            raise ValueError('Truncated PNG chunk.')
        data = raw[offset + 8:end - 4]
        if zlib.crc32(kind + data) != struct.unpack_from('>I', raw, end - 4)[0]:
            raise ValueError('PNG checksum mismatch.')
        if kind == b'IHDR':
            header = struct.unpack('>IIBBBBB', data)
        elif kind == b'IDAT':
            compressed.append(data)
        offset = end
        if kind == b'IEND':
            break
    if header not in {(size, size, 8, 0, 0, 0, 0) for size in (232, 264, 296)}:
        raise ValueError('Unsupported QR image geometry or pixel format.')
    width = header[0]
    stride, size = width + 1, width // 8 - 8
    version = (size - 17) // 4
    word_count, parity_count, max_bytes = {1: (26, 7, 17), 2: (44, 10, 32), 3: (70, 15, 53)}[version]
    decoder = zlib.decompressobj()
    pixels = decoder.decompress(b''.join(compressed), width * stride + 1)
    if len(pixels) != width * stride or not decoder.eof or decoder.unconsumed_tail:
        raise ValueError('Unsupported or oversized PNG pixel stream.')
    if any(pixels[y * stride] != 0 for y in range(width)):
        raise ValueError('Unsupported PNG row filter.')

    def dark(x, y):
        return pixels[(y * 8 + 36) * stride + x * 8 + 37] == 0

    near = [(8, y) for y in range(6)] + [(8, 7), (8, 8), (7, 8)]
    near += [(x, 8) for x in range(5, -1, -1)]
    if sum(int(dark(x, y)) << i for i, (x, y) in enumerate(near)) != 0x77C4:
        raise ValueError('Unsupported QR mask or error-correction format.')

    def reserved(x, y):
        return ((x < 9 and y < 9) or (x >= size - 8 and y < 9)
                or (x < 9 and y >= size - 8) or x == 6 or y == 6
                or (version > 1 and size - 9 <= x <= size - 5 and size - 9 <= y <= size - 5))

    bits, right, upwards = [], size - 1, True
    while right > 0:
        if right == 6:
            right -= 1
        for y in (range(size - 1, -1, -1) if upwards else range(size)):
            for x in (right, right - 1):
                if not reserved(x, y):
                    bits.append(str(int(dark(x, y) ^ ((x + y) % 2 == 0))))
        right -= 2
        upwards = not upwards
    stream = ''.join(bits)
    # Validate the versions 1–3/L single Reed–Solomon block independently. Reading
    # plausible payload bits alone is not proof that a QR scanner can decode it.
    codewords = [int(stream[i:i + 8], 2) for i in range(0, word_count * 8, 8)]
    exponent, logarithm, element = [], {}, 1
    for power in range(255):
        exponent.append(element)
        logarithm[element] = power
        element *= 2
        if element >= 256:
            element ^= 0x11D

    def multiply(left, right):
        return exponent[(logarithm[left] + logarithm[right]) % 255] if left and right else 0

    for power in range(parity_count):
        syndrome = 0
        for value in codewords:
            syndrome = multiply(syndrome, exponent[power]) ^ value
        if syndrome:
            raise ValueError('QR error-correction block is invalid.')
    if stream[:4] != '0100':
        raise ValueError('Unsupported QR data mode.')
    length = int(stream[4:12], 2)
    if not 1 <= length <= max_bytes or len(stream) < 12 + length * 8:
        raise ValueError('Unsupported QR byte count.')
    return bytes(int(stream[i:i + 8], 2) for i in range(12, 12 + length * 8, 8)).decode('ascii')
