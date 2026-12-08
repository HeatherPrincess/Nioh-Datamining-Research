"""Extract UI textures (item icons etc.) from Nioh 1 TLSK texture packs (same TLSK3100 format as Nioh 2;
  copied from the Nioh 2 project) (extracted/archive_13).

TLSK layout (little-endian):
  0x00 "TLSK3100"  0x08 u32 count  0x0C u32 file size  0x10 u32 table_base
  table at table_base + 0x40: count entries of 0x14 bytes, first u32 = offset of the texture header
  right after the table: count NUL-terminated names, in texture order (e.g. "IT_FIRE_BALL_icon")
  (the table is not always in offset order)
  texture: 0x48-byte header (u32 format, u16 width, u16 height, 5 x u32, u32 data size, u32 row pitch, ...)
           then the pixel data. Format 3 = BC3 (DXT5, 12967 textures incl. all item icons), 0 = RGBA8 (248).

Everything is written as PNG (decoded here, no extra libraries):
  icons/<name>.png              item / equipment icons (IT_, IW_, IE_, IC_, tama_ prefixes); the names match
                                the icon column of data/items.csv (Soul Cores use tama_NN = tama_NN_A/B/C)
  ui_textures/<pack>/<name>.png all other UI textures (menus, skills, kamon, loading screens, ...)
  icons/index.csv               icon -> item ids / names using it (needs data/items.csv)
Identical duplicates across packs are skipped; a different texture with an already used name gets
__<pack> appended. Takes ~10 minutes (pure Python).

usage: python tools/tlsk_extract.py [--icons-only]
"""
import argparse
import glob
import hashlib
import os
import struct
import zlib

BC3 = 3


def png_bytes(w, h, rgba):
    raw = b''.join(b'\0' + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def c565(c):
    r, g, b = (c >> 11) & 31, (c >> 5) & 63, c & 31
    return (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2)


def decode_bc3(data, w, h):
    """BC3 (DXT5) -> RGBA bytes. Builds each 4x4 block as a 64-byte tile, then copies its rows."""
    bw, bh = (w + 3) // 4, (h + 3) // 4
    pw = bw * 4  # padded width; cropped at the end
    out = bytearray(pw * bh * 4 * 4)
    unpack = struct.unpack_from
    stride = pw * 4
    for by in range(bh):
        for bx in range(bw):
            o = (by * bw + bx) * 16
            a0, a1 = data[o], data[o + 1]
            if a0 > a1:
                al = (a0, a1, (6 * a0 + a1) // 7, (5 * a0 + 2 * a1) // 7, (4 * a0 + 3 * a1) // 7,
                      (3 * a0 + 4 * a1) // 7, (2 * a0 + 5 * a1) // 7, (a0 + 6 * a1) // 7)
            else:
                al = (a0, a1, (4 * a0 + a1) // 5, (3 * a0 + 2 * a1) // 5, (2 * a0 + 3 * a1) // 5,
                      (a0 + 4 * a1) // 5, 0, 255)
            abits = int.from_bytes(data[o + 2:o + 8], 'little')
            c0, c1, cbits = unpack('<HHI', data, o + 8)
            p0, p1 = c565(c0), c565(c1)
            cols = (p0, p1, tuple((2 * x + y) // 3 for x, y in zip(p0, p1)),
                    tuple((x + 2 * y) // 3 for x, y in zip(p0, p1)))
            tile = bytearray(64)
            for k in range(16):
                r, g, b = cols[(cbits >> (2 * k)) & 3]
                tile[4 * k:4 * k + 4] = (r, g, b, al[(abits >> (3 * k)) & 7])
            base = by * 4 * stride + bx * 16
            for py in range(4):
                out[base + py * stride:base + py * stride + 16] = tile[16 * py:16 * py + 16]
    if pw == w and bh * 4 == h:
        return bytes(out)
    return b''.join(bytes(out[y * stride:y * stride + w * 4]) for y in range(h))


def dds_bytes(w, h, fmt, data):
    fourcc = b'DXT5' if fmt == BC3 else b'\0\0\0\0'
    hdr = struct.pack('<4sI6I44x2I4s5I5I', b'DDS ', 124, 0x81007, h, w, len(data), 0, 1,
                      32, 4, fourcc, 0, 0, 0, 0, 0, 0x1000, 0, 0, 0, 0)
    return hdr + data


def textures(path):
    d = open(path, 'rb').read()
    n, _, base = struct.unpack_from('<3I', d, 8)
    tab = base + 0x40
    offs = [struct.unpack_from('<I', d, tab + i * 0x14)[0] for i in range(n)]
    # offsets are not always in increasing order; check each header points at a plausible texture instead
    for o in offs:
        if o + 0x48 > len(d) or o + 0x48 + struct.unpack_from('<I', d, o + 0x1C)[0] > len(d):
            raise ValueError(f'bad texture offset {o:#x}')
    p = tab + n * 0x14
    while d[p] == 0:
        p += 1
    names = []
    for _ in range(n):
        e = d.index(b'\0', p)
        names.append(d[p:e].decode('latin1'))
        p = e + 1
    for name, o in zip(names, offs):
        fmt, w, h = struct.unpack_from('<I2H', d, o)
        size = struct.unpack_from('<I', d, o + 0x1C)[0]
        yield name, fmt, w, h, d[o + 0x48:o + 0x48 + size]


ICON_PREFIXES = ('IT_', 'IW_', 'IE_', 'IC_', 'tama_')  # tama_ = Soul Core art


def to_png(fmt, w, h, data):
    if fmt == BC3 and len(data) >= ((w + 3) // 4) * ((h + 3) // 4) * 16:
        return png_bytes(w, h, decode_bc3(data, w, h))
    if fmt == 0 and len(data) >= w * h * 4:
        return png_bytes(w, h, data[:w * h * 4])
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--icons-only', action='store_true', help='only the item / equipment icons')
    a = ap.parse_args()
    seen = {}
    counts = {'icons': 0, 'ui textures': 0, 'duplicates': 0, 'unknown format (dds)': 0}
    failed = []
    for path in sorted(glob.glob('extracted/archive_13/*.bin')):
        if open(path, 'rb').read(4) != b'TLSK':
            continue
        pack = os.path.basename(path)[:5]
        try:
            texs = list(textures(path))
        except Exception as e:
            failed.append((pack, str(e)))
            continue
        for name, fmt, w, h, data in texs:
            is_icon = name.startswith(ICON_PREFIXES)
            if a.icons_only and not is_icon:
                continue
            digest = hashlib.sha1(data).digest()
            if seen.get(name) == digest:
                counts['duplicates'] += 1
                continue
            out_name = name if name not in seen else f'{name}__{pack}'
            seen.setdefault(name, digest)
            folder = 'icons' if is_icon else os.path.join('ui_textures', pack)
            os.makedirs(folder, exist_ok=True)
            png = to_png(fmt, w, h, data) if w and h else None
            if png is None:
                open(os.path.join(folder, out_name + '.dds'), 'wb').write(dds_bytes(w, h, fmt, data))
                counts['unknown format (dds)'] += 1
                continue
            open(os.path.join(folder, out_name + '.png'), 'wb').write(png)
            counts['icons' if is_icon else 'ui textures'] += 1
    print(counts, f'{len(failed)} packs not parsed', failed[:5])
    write_index()


def write_index():
    if not os.path.exists('data/items.csv'):
        return
    import csv
    users = {}
    for r in csv.DictReader(open('data/items.csv', encoding='utf-8')):
        if r['icon']:
            users.setdefault(r['icon'], []).append(r)
    files = sorted(f[:-4] for f in os.listdir('icons') if f.endswith('.png'))
    with open('icons/index.csv', 'w', newline='', encoding='utf-8') as f:
        wr = csv.writer(f)
        wr.writerow(['icon_file', 'item_ids', 'item_names', 'categories'])
        for name in files:
            key = name.split('__')[0]
            us = users.get(key) or users.get(key.rsplit('_', 1)[0], [])  # tama_14_A -> tama_14
            wr.writerow([name + '.png', ' '.join(u['item_id'] for u in us), '; '.join(u['name'] for u in us),
                         '; '.join(sorted({u['category'] for u in us}))])
    have = {n.split('__')[0] for n in files}
    have |= {n.rsplit('_', 1)[0] for n in have}
    with open('data/items_missing_icon.csv', 'w', newline='', encoding='utf-8') as f:
        wr = csv.writer(f)
        wr.writerow(['item_id', 'category', 'name', 'icon'])
        wr.writerows([u['item_id'], u['category'], u['name'], u['icon']] for icon in sorted(set(users) - have)
                     for u in users[icon])
    missing = sorted(set(users) - have)
    used = sum(1 for n in files if n.split('__')[0] in users or n.split('__')[0].rsplit('_', 1)[0] in users)
    print(f'icons/index.csv: {len(files)} icons, {used} used by items; {len(missing)} item icon names not found in the packs: {missing[:10]}')


if __name__ == '__main__':
    main()
