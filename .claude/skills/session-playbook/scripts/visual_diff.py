#!/usr/bin/env python3
"""Compare a built screenshot with a reference image. Standard library only.

usage: visual_diff.py REFERENCE.png BUILT.png [--max-diff 2.0] [--tolerance 16] [--out diff.png]

Reads 8-bit PNGs (grey, grey+alpha, RGB, RGBA; not interlaced). If the sizes differ, it
says so and exits 2: screenshot the build at the reference size first. Prints the share of
pixels whose largest channel difference is above --tolerance, and the bounding box of the
changed area. Exit 0 when the share is at or below --max-diff percent, 1 when above.
--out writes a PNG with changed pixels in red over a faded copy of the build.
"""
import argparse
import struct
import sys
import zlib

CHANNELS = {0: 1, 4: 2, 2: 3, 6: 4}


def read_png(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        sys.exit(f"{path}: not a PNG")
    pos, idat, w = 8, b"", None
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if kind == b"IHDR":
            w, h, depth, ctype, _, _, inter = struct.unpack(">IIBBBBB", body)
            if depth != 8 or ctype not in CHANNELS or inter:
                sys.exit(f"{path}: only 8-bit, non-interlaced grey/RGB/RGBA PNGs (got depth {depth}, type {ctype}, interlace {inter})")
            ch = CHANNELS[ctype]
        elif kind == b"IDAT":
            idat += body
        elif kind == b"IEND":
            break
    if w is None:
        sys.exit(f"{path}: no IHDR")
    raw = zlib.decompress(idat)
    stride = w * ch
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(h):
        ft = raw[i]
        line = bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - ch] if x >= ch else 0
            b = prev[x]
            c = prev[x - ch] if x >= ch else 0
            if ft == 1:
                line[x] = (line[x] + a) & 255
            elif ft == 2:
                line[x] = (line[x] + b) & 255
            elif ft == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif ft == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    rgb = []
    for line in rows:
        out = []
        for x in range(w):
            px = line[x * ch:(x + 1) * ch]
            out.append((px[0],) * 3 if ch <= 2 else tuple(px[:3]))
        rgb.append(out)
    return w, h, rgb


def write_png(path, w, h, rgb):
    raw = b"".join(b"\x00" + bytes(v for px in row for v in px) for row in rgb)

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("reference")
    ap.add_argument("built")
    ap.add_argument("--max-diff", type=float, default=2.0, help="percent of pixels allowed to differ")
    ap.add_argument("--tolerance", type=int, default=16, help="per-channel difference ignored (0-255)")
    ap.add_argument("--out", help="write a diff PNG here")
    a = ap.parse_args()
    rw, rh, ref = read_png(a.reference)
    bw, bh, built = read_png(a.built)
    if (rw, rh) != (bw, bh):
        print(f"size differs: reference {rw}x{rh}, built {bw}x{bh}. Screenshot the build at the reference size.")
        return 2
    changed, box, diff = 0, [rw, rh, -1, -1], []
    for y in range(rh):
        row = []
        for x in range(rw):
            r, b = ref[y][x], built[y][x]
            if max(abs(r[k] - b[k]) for k in range(3)) > a.tolerance:
                changed += 1
                box = [min(box[0], x), min(box[1], y), max(box[2], x), max(box[3], y)]
                row.append((255, 0, 0))
            else:
                row.append(tuple(200 + v // 5 for v in b))
        diff.append(row)
    share = 100.0 * changed / (rw * rh)
    where = f"changed area x {box[0]}-{box[2]}, y {box[1]}-{box[3]}" if changed else "no changed pixels"
    print(f"{share:.2f}% of pixels differ (tolerance {a.tolerance}, limit {a.max_diff}%), {where}")
    if a.out:
        write_png(a.out, rw, rh, diff)
        print(f"diff image: {a.out}")
    return 0 if share <= a.max_diff else 1


if __name__ == "__main__":
    sys.exit(main())
