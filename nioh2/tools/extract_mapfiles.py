"""Extract and decode the per-map data files of Nioh 2 (item placements and more) from the archives.

Found 2026-12-05 by following the loaded file object of the running game (see docs/research-notes.md):
  - the file object holds the file's name, a SHA-256 hash listed in archive/lfm_order_NN.bin (one hash per
    entry of archive_NN.lnk, in entry order)
  - the entry is stored raw (flag 0) but scrambled: a 32-byte prefix PREFIX, then the file where every byte
    that is not 0 and not equal to the key byte is XORed with KEY[pos % 16]. Both constants are in the exe.
  - decoded file: 5 x (u32 record size, u32 section offset); each section = u32 ?, u32 count, records.
    Section 1 with record size 0x18C = item placements (table manager slot 5 while the map is loaded).

usage: python tools/extract_mapfiles.py [--all]  -> mapfiles/<archive>_<entry>.bin (decoded) + mapfiles/index.csv
       default: archive_03 only (415 files incl. the 344 map files, ~13 MB); --all also decodes the other 2827 scrambled
       files (archives 01/10/11/14/17/18, ~13 GB, mostly archive_01)
"""
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lnk_extract import read_entries

GAME = 'C:/Program Files (x86)/Steam/steamapps/common/Nioh2/archive'
PREFIX = b'M$w$U4mbUZVm$x6&Nk%6.zpS6(kCJYpn'
KEY = b'dqPXh2L2J5shiDV9'
OUT = 'mapfiles'


def unscramble(body):
    tab = [bytes((b ^ k) if b not in (0, k) else b for b in range(256)) for k in KEY]
    out = bytearray(body)
    for i in range(16):
        out[i::16] = out[i::16].translate(tab[i])
    return bytes(out)


def sections(data):
    hdr = struct.unpack_from('<10I', data, 0)
    out = []
    for i in range(5):
        size, off = hdr[2 * i], hdr[2 * i + 1]
        cnt = struct.unpack_from('<I', data, off + 4)[0] if off + 8 <= len(data) else 0
        out.append((size, off, cnt))
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = []
    archives = range(20) if '--all' in sys.argv else [3]
    for a in archives:
        path = f'{GAME}/archive_{a:02d}.lnk'
        names_path = f'{GAME}/lfm_order_{a:02d}.bin'
        names = []
        if os.path.exists(names_path):
            import re
            names = [m.group().decode() for m in re.finditer(rb'[0-9A-Fa-f]{64}', open(names_path, 'rb').read())]
        with open(path, 'rb') as f:
            for j, (off, size, stored, flag) in enumerate(read_entries(f)):
                if flag or size < 32 + 40:
                    continue
                f.seek(off)
                if f.read(32) != PREFIX:
                    continue
                data = unscramble(f.read(size - 32))
                secs = sections(data)
                name = f'{a:02d}_{j:04d}'
                open(os.path.join(OUT, name + '.bin'), 'wb').write(data)
                rows.append([name, a, j, names[j] if j < len(names) else '', size - 32] +
                            [f'{s:#x}/{c}' for s, _, c in secs])
        print(f'archive {a:02d}: {sum(1 for r in rows if r[1] == a)} scrambled files', flush=True)
    with open(os.path.join(OUT, 'index.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['file', 'archive', 'entry', 'hash', 'size'] + [f'section{i} recsize/count' for i in range(5)])
        w.writerows(rows)
    print(f'{len(rows)} files -> {OUT}/')


if __name__ == '__main__':
    main()
