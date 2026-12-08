"""Extract files from the Koei Tecmo "K300" archives used by Nioh and Nioh 2 (archive/archive_NN.lnk).

Archive layout (little-endian):
  0x00  "K300"            magic
  0x08  u32 file_count
  0x20  file_count * 32-byte entries: u64 offset, u64 size, u64 stored_size, u64 compressed_flag
File names live in lfm_order_NN.bin; most are SHA-256 hashes, a few are real paths.

Compressed files are a run of chunks of up to 16 KB of output each: a u32 header
(bits 0-14 = stored length, bit 15 = zlib-compressed), the data, then zero padding
to a 16-byte boundary.

By default graphics, models, terrain, collision, animation, effects, shaders and audio are skipped: only
data, text and script files are written. Pass --all to keep everything.

usage: python tools/lnk_extract.py --game "<game dir>" --out extracted [--archives 0,7,13,19] [--all]
"""
import argparse
import os
import re
import struct
import zlib

MEDIA_MAGICS = {b'GT1G', b'MDLT', b'G2A_', b'KTSR', b'EFFR', b'3SPK', b'M$w$', b'PBKT',
                b'TMG_', b'_N1G', b'KTBT', b'CPSM',
                b'MDLR', b'TRRR', b'DECA', b'GRAS', b'COLR', b'TRMD'}  # models, terrain, decals, grass, collision


def is_media(head, size):
    """head = first 32 bytes. Nioh 1 texture packs (archive_01) have no magic: 32 zero bytes, then a hash."""
    return head[:4] in MEDIA_MAGICS or (head[:32] == bytes(32) and size > 1 << 20)


def read_names(path):
    data = open(path, 'rb').read()
    return [m.group().decode('latin1') for m in re.finditer(rb'/[\x21-\x7e]{3,}', data)]


def read_entries(f):
    f.seek(0)
    if f.read(4) != b'K300':
        raise ValueError('not a K300 archive')
    f.seek(8)
    count = struct.unpack('<I', f.read(4))[0]
    f.seek(0x20)
    tab = f.read(count * 32)
    return [struct.unpack_from('<QQQQ', tab, i * 32) for i in range(count)]


def decompress(blob, out_size):
    """Chunks: u32 header (bits 0-14 = stored length, bit 15 = zlib-compressed), data,
    zero padding to 16 bytes. Each chunk expands to at most 16 KB."""
    out, p = bytearray(), 0
    while len(out) < out_size:
        if p + 4 > len(blob):
            raise ValueError(f'ran out of input at {len(out)}/{out_size} bytes')
        hdr = struct.unpack_from('<I', blob, p)[0]
        n = hdr & 0x7fff
        chunk = blob[p + 4:p + 4 + n]
        out += zlib.decompress(chunk) if hdr & 0x8000 else chunk
        p = (p + 4 + n + 15) & ~15
    if len(out) != out_size:
        raise ValueError(f'size mismatch: got {len(out)}, expected {out_size}')
    return bytes(out)


def extract(game, out, archives, keep_all):
    arc_dir = os.path.join(game, 'archive')
    for i in archives:
        names = read_names(os.path.join(arc_dir, f'lfm_order_{i:02d}.bin'))
        dest = os.path.join(out, f'archive_{i:02d}')
        os.makedirs(dest, exist_ok=True)
        kept = errors = 0
        with open(os.path.join(arc_dir, f'archive_{i:02d}.lnk'), 'rb') as f:
            entries = read_entries(f)
            for j, (off, size, stored, flag) in enumerate(entries):
                f.seek(off)
                if not flag and not keep_all and is_media(f.read(32), size):
                    continue
                f.seek(off)
                raw = f.read(stored)
                try:
                    data = decompress(raw, size) if flag else raw
                except Exception as e:
                    print(f'  archive_{i:02d} #{j}: {e}')
                    errors += 1
                    continue
                if not keep_all and is_media(data[:32], size):
                    continue
                name = names[j + 1].strip('/').replace('/', '_') if j + 1 < len(names) else 'noname'
                with open(os.path.join(dest, f'{j:05d}_{name[:40]}.bin'), 'wb') as o:
                    o.write(data)
                kept += 1
        print(f'archive_{i:02d}: wrote {kept} of {len(entries)} files, {errors} errors', flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--game', required=True, help='game install folder (contains archive/)')
    ap.add_argument('--out', required=True, help='output folder')
    ap.add_argument('--archives', default=','.join(str(i) for i in range(20)),
                    help='comma-separated archive numbers (default: all 20)')
    ap.add_argument('--all', action='store_true', help='also extract graphics/audio/models')
    a = ap.parse_args()
    extract(a.game, a.out, [int(x) for x in a.archives.split(',')], a.all)
