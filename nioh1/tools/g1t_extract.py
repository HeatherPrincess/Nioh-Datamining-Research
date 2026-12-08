"""Extract the G1T texture packs of Nioh 1 (model / world textures) as preview PNGs, straight from the archives.

archive_01's big files have no magic: a zeroed 32-byte prefix, then the file scrambled like archive_03 (every byte that
is not 0 and not the key byte is XORed with KEY[pos % 16], KEY = u2ms9b6c954lz0hy). Underneath they are G1T packs
('GT1G0600'), model files ('MDLR') and a few others. Other archives (02, 10, 11, 17, 18) store G1T packs unscrambled.

G1T (version 0600): 'GT1G' '0600' u32 size, u32 table offset, u32 count, ...; at the table: count u32 offsets
(relative to the table). Texture: u8 (mip count << 4), u8 format, u8 (log2 h << 4 | log2 w), 5 bytes, then an
optional extended header whose u32 size follows (0xC seen), then the mips. Formats seen: 0x59 BC1, 0x5B BC3.

Only one mip per texture is decoded (pure Python, no libraries): the first whose larger side is <= --max (512),
so the PNGs are previews; --max 0 decodes the full size.

usage: python tools/g1t_extract.py --archives 1,2 [--max 512] [--min 64]
writes textures/archive_NN/<entry>/<index>_<w>x<h>.png and textures/index.csv
"""
import argparse
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lnk_extract import read_entries, decompress
from tlsk_extract import png_bytes, decode_bc3, c565

GAME = 'C:/Program Files (x86)/Steam/steamapps/common/Nioh/archive'
KEY = b'u2ms9b6c954lz0hy'
TAB = [bytes((x ^ k) if x not in (0, k) else x for x in range(256)) for k in KEY]
BC1, BC3 = 0x59, 0x5B
BLOCK = {BC1: 8, BC3: 16}


def descramble(b):
    out = bytearray(b)
    for j in range(16):
        out[j::16] = out[j::16].translate(TAB[j])
    return bytes(out)


def decode_bc1(data, w, h):
    bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
    pw = bw * 4
    out = bytearray(pw * bh * 4 * 4)
    stride = pw * 4
    for by in range(bh):
        for bx in range(bw):
            o = (by * bw + bx) * 8
            c0, c1, bits = struct.unpack_from('<HHI', data, o)
            p0, p1 = c565(c0), c565(c1)
            if c0 > c1:
                pal = (p0 + (255,), p1 + (255,),
                       tuple((2 * a + b) // 3 for a, b in zip(p0, p1)) + (255,),
                       tuple((a + 2 * b) // 3 for a, b in zip(p0, p1)) + (255,))
            else:
                pal = (p0 + (255,), p1 + (255,), tuple((a + b) // 2 for a, b in zip(p0, p1)) + (255,), (0, 0, 0, 0))
            pal = [bytes(p) for p in pal]
            for y in range(4):
                row = b''.join(pal[(bits >> (2 * (4 * y + x))) & 3] for x in range(4))
                p = (by * 4 + y) * stride + bx * 16
                out[p:p + 16] = row
    if pw == w and bh * 4 == h:
        return bytes(out)
    return b''.join(bytes(out[y * stride:y * stride + w * 4]) for y in range(h))


def textures(d):
    """yield (index, fmt, w, h, mips, data_offset) for a G1T blob."""
    _, _, _, toff, cnt = struct.unpack_from('<4s4s3I', d, 0)
    for i, o in enumerate(struct.unpack_from(f'<{cnt}I', d, toff)):
        p = toff + o
        b0, fmt, dims = d[p], d[p + 1], d[p + 2]
        w, h = 1 << (dims & 15), 1 << (dims >> 4)
        ext = struct.unpack_from('<I', d, p + 8)[0]
        start = p + 8 + (ext if ext in (0xC, 0x10, 0x14, 0x18, 0x1C) else 0)
        yield i, fmt, w, h, max(1, b0 >> 4), start


def save(d, entry_dir, max_side, min_side, rows, tag):
    n = 0
    for i, fmt, w, h, mips, p in textures(d):
        if fmt not in BLOCK or max(w, h) < min_side:
            rows.append([tag, i, f'{fmt:#x}', w, h, '', 'skipped'])
            continue
        mw, mh, level = w, h, 0
        while max_side and max(mw, mh) > max_side and level + 1 < mips:
            p += max(1, (mw + 3) // 4) * max(1, (mh + 3) // 4) * BLOCK[fmt]
            mw, mh, level = max(1, mw // 2), max(1, mh // 2), level + 1
        size = max(1, (mw + 3) // 4) * max(1, (mh + 3) // 4) * BLOCK[fmt]
        if p + size > len(d):
            rows.append([tag, i, f'{fmt:#x}', w, h, '', 'truncated'])
            continue
        rgba = (decode_bc1 if fmt == BC1 else decode_bc3)(d[p:p + size], mw, mh)
        os.makedirs(entry_dir, exist_ok=True)
        name = f'{i:02d}_{w}x{h}.png'
        open(os.path.join(entry_dir, name), 'wb').write(png_bytes(mw, mh, rgba))
        rows.append([tag, i, f'{fmt:#x}', w, h, f'{mw}x{mh}', os.path.relpath(os.path.join(entry_dir, name))])
        n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--archives', default='1,2')
    ap.add_argument('--max', type=int, default=512)
    ap.add_argument('--min', type=int, default=64)
    ap.add_argument('--out', default='textures')
    a = ap.parse_args()
    rows = []
    for arc in (int(x) for x in a.archives.split(',')):
        total = packs = 0
        with open(os.path.join(GAME, f'archive_{arc:02d}.lnk'), 'rb') as f:
            for j, (off, size, stored, flag) in enumerate(read_entries(f)):
                f.seek(off)
                head = f.read(min(stored, 64))
                if not flag and head[:32] == bytes(32):
                    if descramble(head[32:36]) != b'GT1G':
                        continue
                    f.seek(off)
                    d = descramble(f.read(stored)[32:])
                elif head[:4] == b'GT1G' or flag:
                    f.seek(off)
                    raw = f.read(stored)
                    d = decompress(raw, size) if flag else raw
                    if d[:32] == bytes(32):
                        d = descramble(d[32:])
                    if d[:4] != b'GT1G':
                        continue
                else:
                    continue
                try:
                    total += save(d, os.path.join(a.out, f'archive_{arc:02d}', f'{j:05d}'), a.max, a.min, rows,
                                  f'{arc:02d}/{j:05d}')
                    packs += 1
                except Exception as e:  # keep going: one odd pack should not stop the run
                    rows.append([f'{arc:02d}/{j:05d}', '', '', '', '', '', f'error {e}'])
                if packs % 100 == 0:
                    print(f'archive_{arc:02d}: {packs} packs, {total} textures', flush=True)
        print(f'archive_{arc:02d}: {packs} packs, {total} textures written', flush=True)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'index.csv'), 'a', newline='', encoding='utf-8') as fo:
        csv.writer(fo).writerows([['pack', 'texture', 'format', 'width', 'height', 'preview', 'file']] + rows)


if __name__ == '__main__':
    main()
