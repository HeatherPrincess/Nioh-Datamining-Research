"""Read-only dump of Nioh 2's id -> row hash maps (v1.28.8.0).

The drop code (RVA C45980) resolves ids through map objects held in globals near RVA 1E96A98:
  map+4  = u32 empty-key marker, map+8 = entries begin, map+0x10 = entries end; entry = (u32 id, u32 row).
This scans the globals in a window around that address for objects of that shape and writes each map's
entries to dumps/idmap_<rva>.bin, printing count and row range so maps can be paired with table slots.

usage: python tools/dump_idmaps.py [--lo 0x1E96000] [--hi 0x1E97800]
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dump_tables import find_pid, k32, psapi, PROCESS_QUERY_INFORMATION, PROCESS_VM_READ
import ctypes
import ctypes.wintypes as wt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--lo', type=lambda s: int(s, 0), default=0x1E96000)
    ap.add_argument('--hi', type=lambda s: int(s, 0), default=0x1E97800)
    ap.add_argument('--out', default='dumps')
    a = ap.parse_args()
    pid = find_pid()
    if pid is None:
        raise SystemExit('nioh2.exe is not running')
    h = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    mods = (ctypes.c_void_p * 1)()
    psapi.EnumProcessModules(h, mods, ctypes.sizeof(mods), ctypes.byref(wt.DWORD()))
    base = mods[0]

    def read(addr, n):
        buf = ctypes.create_string_buffer(n)
        got = ctypes.c_size_t()
        ok = k32.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, n, ctypes.byref(got))
        return buf.raw if ok else b''

    window = read(base + a.lo, a.hi - a.lo)
    os.makedirs(a.out, exist_ok=True)
    for off in range(0, len(window), 8):
        p = struct.unpack_from('<Q', window, off)[0]
        if p < 0x10000 or p > 0x7fffffffffff:
            continue
        hdr = read(p, 0x18)
        if len(hdr) < 0x18:
            continue
        empty, beg, end = struct.unpack_from('<IQQ', hdr, 4)
        if not (beg and end > beg and (end - beg) % 8 == 0 and (end - beg) < 64 << 20):
            continue
        raw = read(beg, end - beg)
        if not raw:
            continue
        ents = [struct.unpack_from('<II', raw, i) for i in range(0, len(raw), 8)]
        used = [(k, r) for k, r in ents if k != empty and r != 0xffffffff]
        if not used:
            continue
        rva = a.lo + off
        open(os.path.join(a.out, f'idmap_{rva:07X}.bin'), 'wb').write(raw)
        rows = [r for _, r in used]
        print(f'RVA {rva:#09x}: {len(used):5} ids (buckets {len(ents)}), empty={empty:#x}, '
              f'rows {min(rows)}..{max(rows)}, sample ids {[hex(k) for k, _ in used[:4]]}')
    k32.CloseHandle(h)


if __name__ == '__main__':
    main()
