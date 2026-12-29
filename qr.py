"""Make a QR code without any packages.

It always makes the same size (version 15, low error correction), which holds 520 bytes.
That is plenty for a login link and keeps the code short.
"""
SIZE = 77
BLOCKS = [87] * 5 + [88]  # bytes of data in each block
EXTRA = 22                # error correction bytes for each block
MARKS = (6, 26, 48, 70)   # where the small alignment squares are

EXP, LOG = [1] * 512, [0] * 256
for i in range(1, 512):  # multiplication tables for the error correction
    EXP[i] = EXP[i - 1] << 1 ^ (0x11D if EXP[i - 1] & 128 else 0)
for i in range(255):
    LOG[EXP[i]] = i


def error_correction(data):
    """Reed-Solomon: extra bytes that let the camera fix small mistakes."""
    generator = [1]
    for i in range(EXTRA):
        product = generator + [0]
        for j, value in enumerate(generator):
            product[j + 1] ^= EXP[LOG[value] + i]
        generator = product
    rest = list(data) + [0] * EXTRA
    for i in range(len(data)):
        if rest[i]:
            shift = LOG[rest[i]]
            for j, value in enumerate(generator):
                rest[i + j] ^= EXP[LOG[value] + shift]
    return rest[len(data):]


def to_bytes(text):
    """The text with its length in front and filler after it, split into blocks and mixed."""
    raw = text.encode()
    room = sum(BLOCKS)
    if len(raw) > room - 3:
        raise ValueError("The text is too long for this QR code.")
    bits = "0100" + f"{len(raw):016b}" + "".join(f"{b:08b}" for b in raw) + "0000"
    data = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    data += [(0xEC, 0x11)[i % 2] for i in range(room - len(data))]
    blocks, start = [], 0
    for length in BLOCKS:
        blocks.append(data[start:start + length])
        start += length
    extra = [error_correction(block) for block in blocks]
    return ([b[i] for i in range(max(BLOCKS)) for b in blocks if i < len(b)]
            + [e[i] for i in range(EXTRA) for e in extra])


def checked(value, length, polynomial):
    """Add the check bits that belong to the format and version numbers."""
    rest = value << length
    for i in range(rest.bit_length() - 1, length - 1, -1):
        if rest >> i & 1:
            rest ^= polynomial << (i - length)
    return value << length | rest


def make(text):
    """Return the QR code as rows of True (dark) and False (light)."""
    grid = [[None] * SIZE for _ in range(SIZE)]

    def square(row, column, reach, dark):
        for r in range(max(0, row - reach), min(SIZE, row + reach + 1)):
            for c in range(max(0, column - reach), min(SIZE, column + reach + 1)):
                grid[r][c] = dark(max(abs(r - row), abs(c - column)))

    for row, column in ((3, 3), (3, SIZE - 4), (SIZE - 4, 3)):
        square(row, column, 4, lambda ring: ring not in (2, 4))
    for row in MARKS:
        for column in MARKS:
            if grid[row][column] is None:
                square(row, column, 2, lambda ring: ring != 1)
    for i in range(SIZE):
        for row, column in ((6, i), (i, 6)):
            if grid[row][column] is None:
                grid[row][column] = i % 2 == 0

    version = checked(15, 12, 0x1F25)
    for i in range(18):
        near, far = i // 3, SIZE - 11 + i % 3
        grid[near][far] = grid[far][near] = bool(version >> i & 1)

    style = checked(0b01000, 10, 0x537) ^ 0x5412  # low error correction, mask 0
    first = [(8, c) for c in (0, 1, 2, 3, 4, 5, 7, 8)] + [(r, 8) for r in (7, 5, 4, 3, 2, 1, 0)]
    second = [(SIZE - 1 - i, 8) for i in range(7)] + [(8, SIZE - 8 + i) for i in range(8)]
    for places in (first, second):
        for i, (row, column) in enumerate(places):
            grid[row][column] = bool(style >> (14 - i) & 1)
    grid[SIZE - 8][8] = True

    bits = "".join(f"{b:08b}" for b in to_bytes(text))
    position, up = 0, True
    for right in (*range(SIZE - 1, 6, -2), 5, 3, 1):  # zigzag in columns of two, skipping column 6
        for row in (range(SIZE - 1, -1, -1) if up else range(SIZE)):
            for column in (right, right - 1):
                if grid[row][column] is None:
                    bit = position < len(bits) and bits[position] == "1"
                    grid[row][column] = bit ^ ((row + column) % 2 == 0)
                    position += 1
        up = not up
    return grid
