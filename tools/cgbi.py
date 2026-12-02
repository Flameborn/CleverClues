"""Convert Apple iOS "CgBI" optimised PNGs into standard PNGs.

CgBI PNGs (produced by Xcode's pngcrush) differ from standard PNGs:
  * an extra ``CgBI`` chunk precedes IHDR,
  * IDAT data is raw deflate (no zlib header/checksum),
  * pixels are stored BGRA with premultiplied alpha.
"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

PNG_SIG = b"\x89PNG\r\n\x1a\n"


def _chunks(data: bytes):
    pos = 8
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        ctype = data[pos + 4 : pos + 8]
        body = data[pos + 8 : pos + 8 + length]
        yield ctype, body
        pos += 12 + length


def _chunk(ctype: bytes, body: bytes) -> bytes:
    crc = zlib.crc32(ctype + body) & 0xFFFFFFFF
    return struct.pack(">I", len(body)) + ctype + body + struct.pack(">I", crc)


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _unfilter(raw: bytes, width: int, height: int, bpp: int) -> bytearray:
    stride = width * bpp
    out = bytearray(height * stride)
    prev = bytearray(stride)
    pos = 0
    for y in range(height):
        ftype = raw[pos]
        line = bytearray(raw[pos + 1 : pos + 1 + stride])
        pos += 1 + stride
        if ftype == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                up_left = prev[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + _paeth(left, prev[i], up_left)) & 0xFF
        out[y * stride : (y + 1) * stride] = line
        prev = line
    return out


def is_cgbi(data: bytes) -> bool:
    return data[:8] == PNG_SIG and data[12:16] == b"CgBI"


def convert(data: bytes) -> bytes:
    """Return standard PNG bytes for CgBI ``data`` (or ``data`` unchanged)."""
    if not is_cgbi(data):
        return data
    ihdr = b""
    idat = bytearray()
    for ctype, body in _chunks(data):
        if ctype == b"IHDR":
            ihdr = body
        elif ctype == b"IDAT":
            idat += body
        elif ctype == b"IEND":
            break
    width, height, depth, color = struct.unpack(">IIBB", ihdr[:10])
    if depth != 8 or color not in (2, 6):
        raise ValueError(f"unsupported CgBI format depth={depth} color={color}")
    bpp = 4 if color == 6 else 3
    raw = zlib.decompress(bytes(idat), -15)
    px = _unfilter(raw, width, height, bpp)
    # BGR(A) -> RGB(A), un-premultiply alpha.
    if bpp == 4:
        for i in range(0, len(px), 4):
            b, g, r, a = px[i], px[i + 1], px[i + 2], px[i + 3]
            if a and a != 255:
                r = min(255, r * 255 // a)
                g = min(255, g * 255 // a)
                b = min(255, b * 255 // a)
            px[i], px[i + 1], px[i + 2] = r, g, b
    else:
        for i in range(0, len(px), 3):
            px[i], px[i + 2] = px[i + 2], px[i]
    stride = width * bpp
    filtered = b"".join(
        b"\x00" + bytes(px[y * stride : (y + 1) * stride]) for y in range(height)
    )
    return (
        PNG_SIG
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(filtered, 9))
        + _chunk(b"IEND", b"")
    )


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: cgbi.py IN.png OUT.png", file=sys.stderr)
        return 2
    Path(argv[2]).write_bytes(convert(Path(argv[1]).read_bytes()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
