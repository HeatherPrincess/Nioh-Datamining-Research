"""Convert Nioh 1 PS4 character files to the PC format.

Checked on Warrior of the West: Kabuto (IE_M_0006_CAP): all three converted files are byte-identical to PC's
(archive_01 entries 2378-2380).
- .pg1m (MDLRESPK model): identical to PC except the platform tag: 'PS4\0' -> 'DX11'.
- .g1t (GT1G0600 textures): platform 0x0B -> 0x0A, formats 0x62 -> 0x5B (BC3) and 0x60 -> 0x59 (BC1); every mip
  is stored PS4-tiled: tiles of 8x8 blocks, blocks in Morton order inside a tile, tiles row by row, each mip padded
  to whole tiles. Untiled, the data equals PC's.

usage: python tools/ps4_to_pc.py <ps4 character folder> <out folder>   (converts every .pg1m / .g1t inside)
"""
import os
import struct
import sys

FMT = {0x62: (0x5B, 16), 0x60: (0x59, 8)}   # PS4 tiled format -> (PC format, bytes per 4x4 block)
MORTON = [(sum(((i >> 2 * b) & 1) << b for b in range(3)), sum(((i >> 2 * b + 1) & 1) << b for b in range(3)))
          for i in range(64)]


def untile(src, wb, hb, bs):
    """PS4 tiled block surface -> linear rows; returns (data, bytes consumed)."""
    out = bytearray(wb * hb * bs)
    k = 0
    for ty in range((hb + 7) // 8):
        for tx in range((wb + 7) // 8):
            for x, y in MORTON:
                X, Y = tx * 8 + x, ty * 8 + y
                if X < wb and Y < hb:
                    d = (Y * wb + X) * bs
                    out[d:d + bs] = src[k:k + bs]
                k += bs
    return bytes(out), k


def convert_g1t(d):
    size, toff, n, plat = struct.unpack_from('<IIII', d, 8)
    if plat != 0x0B:
        raise ValueError(f'not a PS4 g1t (platform {plat:#x})')
    offs = list(struct.unpack_from(f'<{n}I', d, toff))
    ends = offs[1:] + [len(d) - toff]
    head = bytearray(d[:toff + 4 * n])
    struct.pack_into('<I', head, 0x14, 0x0A)
    body = bytearray()
    for i, (o, e) in enumerate(zip(offs, ends)):
        p = toff + o
        h = bytearray(d[p:p + 8])
        mips, fmt = h[0] >> 4, h[1]
        w, hh = 1 << (h[2] & 0xF), 1 << (h[2] >> 4)
        ext = struct.unpack_from('<I', d, p + 8)[0]
        if fmt not in FMT:
            raise ValueError(f'texture {i}: unknown PS4 format {fmt:#x}')
        h[1], bs = FMT[fmt]
        out = bytearray(h) + d[p + 8:p + 8 + ext]
        src = p + 8 + ext
        for m in range(mips):
            lin, used = untile(d[src:], max(1, (w >> m) // 4), max(1, (hh >> m) // 4), bs)
            out += lin
            src += used
        if src > toff + e:
            raise ValueError(f'texture {i}: ran past its data')
        struct.pack_into('<I', head, toff + 4 * i, 4 * n + len(body))
        body += out
    res = head + body
    struct.pack_into('<I', res, 8, len(res))
    return bytes(res)


def convert_model(d):
    if d.count(b'PS4\0') == 0:
        raise ValueError('no PS4 tag in model')
    return d.replace(b'PS4\0', b'DX11')


def main():
    src, dst = sys.argv[1], sys.argv[2]
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(src)):
        d = open(os.path.join(src, f), 'rb').read()
        if f.endswith('.pg1m'):
            out, name = convert_model(d), f[:-5] + '.g1m'
        elif f.endswith('.g1t'):
            out, name = convert_g1t(d), f
        else:
            continue
        open(os.path.join(dst, name), 'wb').write(out)
        print(f'{f} -> {name} ({len(d)} -> {len(out)} bytes)')


if __name__ == '__main__':
    main()
