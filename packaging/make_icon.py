#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generuje assets/icon.png i assets/icon.ico (logo „</>”) czystym Pythonem – bez Pillow.

    python packaging/make_icon.py
"""
import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 24, 32, 48, 64, 128, 256)
BG, BORDER = (14, 17, 22), (46, 57, 70)       # graphite
BLUE, ORANGE = (76, 154, 255), (245, 165, 36)  # akcent / tryb edycji


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _rrect_sd(px, py, half, r):
    qx, qy = abs(px) - (half - r), abs(py) - (half - r)
    return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r


def render(size, ss=4):
    """RGBA bajty obrazu size×size (supersampling ss×ss)."""
    s = 1.0 / size                 # współrzędne 0..1
    w_line = 0.075
    strokes = [  # (kolor, [(x1,y1,x2,y2), ...])
        (BLUE, [(0.40, 0.34, 0.22, 0.50), (0.22, 0.50, 0.40, 0.66)]),
        (BLUE, [(0.60, 0.34, 0.78, 0.50), (0.78, 0.50, 0.60, 0.66)]),
        (ORANGE, [(0.545, 0.27, 0.455, 0.73)]),
    ]
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            acc = [0.0, 0.0, 0.0, 0.0]
            for j in range(ss):
                for i in range(ss):
                    u, v = (x + (i + .5) / ss) * s, (y + (j + .5) / ss) * s
                    d = _rrect_sd(u - .5, v - .5, .5, .2)
                    if d > 0:
                        continue
                    col = BORDER if d > -0.025 else BG
                    for c, segs in strokes:
                        if any(_seg_dist(u, v, *sg) < w_line / 2 for sg in segs):
                            col = c
                            break
                    acc[0] += col[0]; acc[1] += col[1]; acc[2] += col[2]; acc[3] += 1
            n = ss * ss
            if acc[3]:
                row += bytes([round(acc[0] / acc[3]), round(acc[1] / acc[3]),
                              round(acc[2] / acc[3]), round(255 * acc[3] / n)])
            else:
                row += b"\x00\x00\x00\x00"
        rows.append(bytes(row))
    return b"".join(rows)


def png(size):
    raw = render(size)

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def ico(images):
    head = struct.pack("<HHH", 0, 1, len(images))
    off = 6 + 16 * len(images)
    entries, blobs = b"", b""
    for size, data in images:
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), off + len(blobs))
        blobs += data
    return head + entries + blobs


def main():
    out = ROOT / "assets"
    out.mkdir(exist_ok=True)
    imgs = [(s, png(s)) for s in SIZES]
    (out / "icon.png").write_bytes(imgs[-1][1])
    (out / "icon.ico").write_bytes(ico(imgs))
    print("zapisano", out / "icon.png", "i", out / "icon.ico")


if __name__ == "__main__":
    main()
