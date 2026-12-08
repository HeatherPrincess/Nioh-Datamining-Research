"""Dump the item placements (corpses, chests, pickups) of the mission that is loaded right now. Read-only.

Found from the script function Item::AllItemPlacement (RVA 9E0BB0) -> RVA A376B0 -> lookup RVA A1C370:
  table manager (RVA 1E19C68) slot 5 object -> u64 blob; blob = u32 ?, u32 count, count * 0x18C-byte records
  id map at RVA 1E96DD8 (placement id -> row), only filled while a mission is loaded.
Record fields seen in RVA A376B0: +0x18/+0x1C/+0x20 position (f32), +0x24 id looked up in table slot 19,
+0x28, +0x2C, +0x30, +0x3C chance /10000, +0x40 flags, +0x80/+0x90/+0xA0/+0xB0 more ids.

usage (game running, inside a mission): python tools/dump_placements.py --out dumps/<name>
writes <out>/placements.bin (blob header + records)
"""
import argparse
import ctypes
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dump_tables import MANAGER_RVA, find_pid, k32, psapi, PROCESS_QUERY_INFORMATION, PROCESS_VM_READ
import ctypes.wintypes as wt

REC = 0x18C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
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
        k32.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, n, ctypes.byref(got))
        return buf.raw[:got.value]

    q = lambda addr: struct.unpack('<Q', read(addr, 8))[0]
    mgr = q(base + MANAGER_RVA)
    obj = q(mgr + 8 * 5)
    blob = q(obj) if obj else 0
    if not blob:
        raise SystemExit('no placement table: load into a mission first')
    count = struct.unpack('<I', read(blob + 4, 4))[0]
    data = read(blob, 8 + count * REC)
    os.makedirs(a.out, exist_ok=True)
    open(os.path.join(a.out, 'placements.bin'), 'wb').write(data)
    print(f'{count} placements -> {a.out}/placements.bin ({len(data)} bytes)')


if __name__ == '__main__':
    main()
