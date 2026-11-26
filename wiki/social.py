"""Render social covers from the RGBA PNG sprites exported for tower icons."""
import struct
import zlib
from functools import cache, lru_cache


WIDTH, HEIGHT = 1200, 630
PNG = b"\x89PNG\r\n\x1a\n"
# Order of the 72 by 76 pixel cells in data/social/lettering.png.
LETTERS = ("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
           "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя .,-'’&!?:+()")


def paeth(left, up, corner):
    target = left + up - corner
    a, b, c = abs(left - target), abs(up - target), abs(corner - target)
    if a <= b and a <= c:
        return left
    return up if b <= c else corner


@cache
def read_sprite(path):
    # The dump names its tower icons .webp, but their bytes are RGBA PNG.
    data = path.read_bytes()
    if not data.startswith(PNG):
        return None
    width, height, depth, kind, compression, filtering, interlace = struct.unpack_from(">IIBBBBB", data, 16)
    if (depth, kind, compression, filtering, interlace) != (8, 6, 0, 0, 0):
        return None
    offset = len(PNG)
    parts = []
    while offset < len(data):
        length, kind = struct.unpack_from(">I4s", data, offset)
        if kind == b"IDAT":
            parts.append(data[offset + 8:offset + 8 + length])
        offset += length + 12
    stride = width * 4
    raw = zlib.decompress(b"".join(parts))
    previous = bytes(stride)
    rows = []
    for offset in range(0, len(raw), stride + 1):
        mode = raw[offset]
        row = bytearray(raw[offset + 1:offset + stride + 1])
        if mode:
            for i in range(stride):
                left = row[i - 4] if i >= 4 else 0
                up = previous[i]
                corner = previous[i - 4] if i >= 4 else 0
                predictor = paeth(left, up, corner) if mode == 4 else (0, left, up, (left + up) // 2)[mode]
                row[i] = (row[i] + predictor) & 255
        rows.append(row)
        previous = row
    return width, height, rows


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


@cache
def glyphs(path):
    _, _, rows = read_sprite(path)
    result = {}
    for i, letter in enumerate(LETTERS):
        x, y = (i % 16) * 72, (i // 16) * 76
        cell = [row[x * 4:(x + 72) * 4] for row in rows[y:y + 76]]
        width = max((j // 4 + 1 for row in cell for j in range(3, len(row), 4) if row[j]), default=16)
        result[letter] = (width, cell)
    return result


@cache
def background():
    return [
        b"".join(b"\x23\x3a\x30" if x % 36 == 0 or y % 36 == 0 else
                           b"\x20\x3e\x31" if (x - 932)**2 + (y - 315)**2 < 205**2 else b"\x10\x1f\x1b"
                           for x in range(WIDTH))
        for y in range(HEIGHT)
    ]


@lru_cache(maxsize=24)
def illustration(sources):
    for source in sources:
        sprite = read_sprite(source) if source.is_file() else None
        if sprite is not None:
            break
    else:
        return tuple(bytes(row) for row in background())
    width, height, pixels = sprite
    canvas = [bytearray(row) for row in background()]
    scale = 355 / max(width, height)
    art_width, art_height = round(width * scale), round(height * scale)
    columns = [int(x / scale) * 4 for x in range(art_width)]
    for y in range(art_height):
        row = pixels[int(y / scale)]
        output = canvas[315 - art_height // 2 + y]
        for x, offset in enumerate(columns, 932 - art_width // 2):
            alpha = row[offset + 3]
            if alpha:
                for channel in range(3):
                    index = x * 3 + channel
                    output[index] = (row[offset + channel] * alpha + output[index] * (255 - alpha)) // 255
    return tuple(bytes(row) for row in canvas)


def render_cover(sources, atlas, name, section, destination):
    canvas = [bytearray(row) for row in illustration(tuple(sources))]
    font = glyphs(atlas)

    def paint(x, y, color, alpha):
        if alpha == 255:
            canvas[y][x * 3:x * 3 + 3] = bytes(color)
        elif alpha:
            for channel, value in enumerate(color):
                index = x * 3 + channel
                canvas[y][index] = (value * alpha + canvas[y][index] * (255 - alpha)) // 255

    def text(value, x, y, size, color):
        for char in value:
            advance, cell = font.get(char, font["?"])
            for row in range(round(76 * size)):
                source_row = cell[int(row / size)]
                for column in range(round(advance * size)):
                    paint(x + column, y + row, color, source_row[int(column / size) * 4 + 3])
            x += round((advance + 4) * size)

    lines = []
    line = ""
    for word in name.split():
        candidate = f"{line} {word}".strip()
        if line and sum(font.get(char, font["?"])[0] + 4 for char in candidate) > 540:
            lines.append(line)
            line = word
        else:
            line = candidate
    lines.append(line)
    longest = max(sum(font.get(char, font["?"])[0] + 4 for char in line) for line in lines)
    size = min(1.15, 590 / max(longest, 1), 3.4 / len(lines))
    text("BTD6 TECH WIKI", 82, 108, .55, (255, 206, 97))
    top = 285 - round(len(lines) * 76 * size / 2)
    for row, line in enumerate(lines):
        text(line, 80, top + round(row * 76 * size), size, (244, 247, 233))
    text(section, 82, top + round(len(lines) * 76 * size) + 22, .63, (181, 209, 188))

    header = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)
    raw = b"".join(b"\0" + row for row in canvas)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(PNG + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
