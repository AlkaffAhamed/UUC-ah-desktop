"""Colour and cache the instrument's raster textures for Tk canvases."""

import tkinter as tk
from collections import OrderedDict
from math import ceil
from pathlib import Path

_MATERIAL_DIRECTORY = Path(__file__).resolve().parents[1] / "assets" / "materials"
_MATERIAL_NAMES = frozenset(("graphite", "glass", "paint"))
_SAMPLE_SIZE = 192
MAX_TEXTURE_PIXELS = 180_000
_CACHE_PIXELS = 800_000
_CACHE_ENTRIES = 96


class _MaterialCache:
    def __init__(self, root):
        self.root = root
        self.samples = {}
        self.images = OrderedDict()
        self.pixel_count = 0

    def _sample(self, name):
        if name not in self.samples:
            path = _MATERIAL_DIRECTORY / f"{name}.png"
            try:
                source = tk.PhotoImage(master=self.root, file=path)
                source = source.subsample(max(1, ceil(source.width() / _SAMPLE_SIZE)),
                                          max(1, ceil(source.height() / _SAMPLE_SIZE)))
            except (OSError, tk.TclError):
                self.samples[name] = None
            else:
                rows = [
                    [_luminance(source.get(x, y)) for x in range(source.width())]
                    for y in range(source.height())
                ]
                levels = sorted(level for row in rows for level in row)
                median = levels[len(levels) // 2]
                low = levels[len(levels) // 20]
                high = levels[len(levels) - 1 - len(levels) // 20]
                scale = max(4, median - low, high - median)
                self.samples[name] = [
                    [max(-1, min(1, (value - median) / scale)) for value in row]
                    for row in rows
                ]
        return self.samples[name]

    def image(self, name, width, height, base, strength, sheen, origin, chamfer):
        key = name, width, height, base, strength, sheen, origin, chamfer
        if key in self.images:
            self.images.move_to_end(key)
            return self.images[key][0]
        sample = self._sample(name)
        if sample is None:
            return None
        data = _render(sample, width, height, base, strength, sheen, origin)
        image = tk.PhotoImage(master=self.root, data=data, format="PPM")
        if chamfer is not None:
            _mask_corners(image, origin[1], *chamfer)
        area = width * height
        self.images[key] = image, area
        self.pixel_count += area
        while self.pixel_count > _CACHE_PIXELS or len(self.images) > _CACHE_ENTRIES:
            _, (_, evicted_area) = self.images.popitem(last=False)
            self.pixel_count -= evicted_area
        return image


def _mask_corners(image, top, height, corner):
    """Clear the corner pixels of a chamfered panel, including on tiled surfaces."""
    right = image.width() - 1
    for row in range(image.height()):
        edge = min(top + row, height - 1 - top - row)
        for x in range(corner - edge):
            image.transparency_set(x, row, True)
            image.transparency_set(right - x, row, True)


def _luminance(rgb):
    red, green, blue = rgb
    return (54 * red + 183 * green + 19 * blue) // 256


def _grain_coordinate(pixel, size, scale):
    period = max(1, 2 * (size - 1))
    position = (pixel / scale) % period
    return min(position, period - position, size - 1)


def _render(sample, width, height, base, strength, sheen, origin):
    channels = bytes.fromhex(base.removeprefix("#"))
    variation = ceil(abs(strength) + abs(sheen))
    colours = [bytes(max(0, min(255, value + step)) for value in channels)
               for step in range(-variation, variation + 1)]
    sample_width = len(sample[0])
    sample_height = len(sample)
    origin_x, origin_y = origin
    # Keep the brush marks at a consistent scale on small controls and wide
    # sections. Mirroring the samples and interpolating between them avoids
    # both hard tile seams and broad blocks of repeated pixels.
    xs = []
    for x in range(width):
        position = _grain_coordinate(origin_x + x, sample_width, 2.0)
        start = int(position)
        xs.append((start, min(start + 1, sample_width - 1), position - start))
    rows = []
    for y in range(height):
        position = _grain_coordinate(origin_y + y, sample_height, 1.25)
        start = int(position)
        fraction = position - start
        first, second = sample[start], sample[min(start + 1, sample_height - 1)]
        row = [a + (b - a) * fraction for a, b in zip(first, second)]
        light = sheen * (1 - (2 * y + 1) / height)
        rows.append(b"".join(colours[round((row[a] + (row[b] - row[a]) * weight) * strength + light)
                                     + variation] for a, b, weight in xs))
    return f"P6\n{width} {height}\n255\n".encode("ascii") + b"".join(rows)


def draw_material(canvas, name, x, y, width, height, base, *, strength=12, sheen=0,
                  origin=(0, 0), chamfer=None):
    """Paint a material at its top-left pixel, returning its Canvas item ID.

    Each texture is centred around the supplied base colour. Strength controls
    the maximum texture variation per RGB channel, and sheen adds a vertical
    light gradient. Set the origin to continue the grain across adjacent strips.
    """
    width, height = int(width), int(height)
    if name not in _MATERIAL_NAMES or width <= 0 or height <= 0 or width * height > MAX_TEXTURE_PIXELS:
        return None
    root = canvas._root()
    cache = getattr(root, "_uuc_material_cache", None)
    if cache is None:
        cache = root._uuc_material_cache = _MaterialCache(root)
    image = cache.image(name, width, height, base, strength, sheen, origin, chamfer)
    if image is None:
        return None

    # Tk Canvas items keep the Tcl image name rather than the Python reference.
    # Release references for erased items while retaining live evicted variants.
    references = getattr(canvas, "_uuc_material_images", {})
    if references:
        active = set(canvas.find_all())
        references = {item: photo for item, photo in references.items() if item in active}
    item = canvas.create_image(x, y, anchor="nw", image=image)
    references[item] = image
    canvas._uuc_material_images = references
    return item


def draw_material_area(canvas, name, width, height, base, *, strength=12, sheen=0, corner=0):
    """Cover a panel in continuous grain, staying within the per-image cache limit."""
    inset = int(corner > 0)
    width, height = width - 2 * inset, height - 2 * inset
    chamfer = (height, corner) if corner else None
    if width * height <= MAX_TEXTURE_PIXELS:
        item = draw_material(canvas, name, inset, inset, width, height, base,
                             strength=strength, sheen=sheen, chamfer=chamfer)
        return [] if item is None else [item]

    items = []
    strip_height = max(1, min(96, MAX_TEXTURE_PIXELS // width))
    for top in range(0, height, strip_height):
        item = draw_material(canvas, name, inset, inset + top, width, min(strip_height, height - top),
                             base, strength=strength, origin=(0, top), chamfer=chamfer)
        if item is not None:
            items.append(item)
    return items
