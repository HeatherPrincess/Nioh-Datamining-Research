"""Read-only dump of Nioh 1's loaded data tables from the running game.

Table manager = global at RVA 0x1871720 (found by counting code that loads a global and then reads +0x428 from a
table object: 1319 such sites, like Nioh 2's RVA 1E19C68). It points to 57 slots; each slot object's +0x428 is the
table blob: u32 ?, u32 record_count, records...

Writes dumps/table_NN.bin (up to --bytes per table) and prints count and a guessed record size.
Nothing is written to the game.

usage: python tools/dump_tables.py [--bytes 0x400000]
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dump_exe import open_game, reader

MANAGER_RVA = 0x1871720
SLOTS = 57
BLOB_OFF = 0x428


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bytes', type=lambda s: int(s, 0), default=0x400000)
    ap.add_argument('--out', default='dumps')
    a = ap.parse_args()
    pid, h, base = open_game()
    read = reader(h)
    q = lambda addr: struct.unpack('<Q', read(addr, 8))[0]

    def read_partial(addr, n):  # page by page so a blob near a region end still dumps
        out = bytearray()
        while len(out) < n:
            chunk = read(addr + len(out), min(0x1000, n - len(out)))
            if not chunk:
                break
            out += chunk
        return bytes(out)

    mgr = q(base + MANAGER_RVA)
    print(f'nioh.exe pid {pid}, base {base:#x}, table manager {mgr:#x}')
    os.makedirs(a.out, exist_ok=True)
    for i in range(SLOTS):
        obj = q(mgr + 8 * i)
        blob = q(obj + BLOB_OFF) if obj else 0
        if not blob or blob < 0x10000:
            print(f'slot {i:2d}: empty')
            continue
        data = read_partial(blob, a.bytes)
        n = struct.unpack_from('<I', data, 4)[0]
        open(os.path.join(a.out, f'table_{i:02d}.bin'), 'wb').write(data)
        print(f'slot {i:2d}: {n:5d} records, {len(data):#x} bytes dumped')


if __name__ == '__main__':
    main()
