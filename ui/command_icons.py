"""Small, antialiased glyphs for the four command buttons."""

import struct
import tkinter as tk
import zlib
from functools import cache
from math import ceil, cos, floor, radians, sin


SIZE = 22
SAMPLES = 4
STROKE_RADIUS = 0.92


def _recover_arc():
    return tuple((11.15 + 7.3 * cos(radians(angle)), 11.55 + 7.3 * sin(radians(angle)))
                 for angle in range(203, 507, 6))


_PATHS = {
    "convert": (
        ((3.25, 7.25), (18.75, 7.25)),
        ((14.75, 3.25), (18.75, 7.25), (14.75, 11.25)),
        ((18.75, 14.75), (3.25, 14.75)),
        ((7.25, 10.75), (3.25, 14.75), (7.25, 18.75)),
    ),
    "validate": (
        ((11, 2.9), (14.25, 4.5), (18.2, 5.7), (18, 10.4), (17.55, 12.9),
         (16.4, 15.1), (14.55, 17), (11, 19.15), (7.45, 17), (5.6, 15.1),
         (4.45, 12.9), (4, 10.4), (3.8, 5.7), (7.75, 4.5), (11, 2.9)),
        ((7.65, 10.8), (10, 13.15), (14.55, 8.65)),
    ),
    "recover": (
        _recover_arc(),
        ((4.43, 3.75), (4.43, 8.7), (9.4, 8.7)),
    ),
    "save": (
        ((3.45, 3.45), (14.6, 3.45), (18.55, 7.4), (18.55, 18.55),
         (3.45, 18.55), (3.45, 3.45)),
        ((7, 3.45), (7, 9.1), (14, 9.1), (14, 3.45)),
        ((11.35, 5.5), (11.35, 7.15)),
        ((6.9, 18.55), (6.9, 12.65), (15.1, 12.65), (15.1, 18.55)),
    ),
}


def _stroke(samples, stride, start, end):
    x1, y1 = (coordinate * SAMPLES for coordinate in start)
    x2, y2 = (coordinate * SAMPLES for coordinate in end)
    dx, dy = x2 - x1, y2 - y1
    length_squared = dx * dx + dy * dy
    radius = STROKE_RADIUS * SAMPLES
    left = max(0, floor(min(x1, x2) - radius))
    right = min(stride, ceil(max(x1, x2) + radius))
    top = max(0, floor(min(y1, y2) - radius))
    bottom = min(stride, ceil(max(y1, y2) + radius))
    for y in range(top, bottom):
        offset_y = y + 0.5 - y1
        for x in range(left, right):
            offset_x = x + 0.5 - x1
            fraction = max(0, min(1, (offset_x * dx + offset_y * dy) / length_squared))
            if (offset_x - fraction * dx) ** 2 + (offset_y - fraction * dy) ** 2 <= radius ** 2:
                samples[y * stride + x] = 1


@cache
def _coverage(name):
    stride = SIZE * SAMPLES
    samples = bytearray(stride ** 2)
    for path in _PATHS[name]:
        for start, end in zip(path, path[1:]):
            _stroke(samples, stride, start, end)

    # Count covered subpixels to soften each stroke edge against the tinted glass.
    rows = []
    for y in range(0, stride, SAMPLES):
        row = []
        for x in range(0, stride, SAMPLES):
            covered = sum(sum(samples[pos:pos + SAMPLES])
                          for pos in range(y * stride + x, (y + SAMPLES) * stride + x, stride))
            row.append(round(255 * covered / SAMPLES ** 2))
        rows.append(row)
    return rows


def _chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def _rgba_png(name, ink):
    colour = bytes.fromhex(ink.removeprefix("#"))
    rows = [b"\x00" + b"".join(colour + bytes((alpha,)) for alpha in row)
            for row in _coverage(name)]
    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header)
            + _chunk(b"IDAT", zlib.compress(b"".join(rows))) + _chunk(b"IEND", b""))


def command_icon(widget, name, ink):
    if name not in _PATHS:
        return None
    root = widget._root()
    images = getattr(root, "_uuc_command_icons", None)
    if images is None:
        images = root._uuc_command_icons = {}
    key = name, ink
    if key not in images:
        images[key] = tk.PhotoImage(master=root, data=_rgba_png(name, ink), format="png")
    return images[key]
