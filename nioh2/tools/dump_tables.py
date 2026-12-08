"""Read-only dump of Nioh 2's loaded data tables from the running game (v1.28.8.0).

The game keeps its data tables in a manager object (global at RVA 0x1E19C68, 81 slots). Each slot points
to a table object whose +0x428 is the table blob: u32 ?, u32 record_count, records... (e.g. slot 10 =
drop tables, 0x68-byte records; slot 15 = 0x5C-byte records; found from the drop code at RVA C45980).

For every slot this writes the first N bytes of the blob to dumps/table_NN.bin and prints a summary, so the
blobs can be matched against the extracted archive files. Nothing is written to the game.

usage: python tools/dump_tables.py [--bytes 262144]
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import os
import struct

MANAGER_RVA = 0x1E19C68
SLOTS = 81
BLOB_OFF = 0x428

k32 = ctypes.WinDLL('kernel32', use_last_error=True)
psapi = ctypes.WinDLL('psapi', use_last_error=True)
PROCESS_QUERY_INFORMATION, PROCESS_VM_READ = 0x0400, 0x0010


def find_pid(name='nioh2.exe'):
    arr = (wt.DWORD * 4096)()
    needed = wt.DWORD()
    psapi.EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(needed))
    for pid in arr[:needed.value // 4]:
        h = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
        if not h:
            continue
        buf = ctypes.create_unicode_buffer(260)
        psapi.GetModuleBaseNameW(h, None, buf, 260)
        k32.CloseHandle(h)
        if buf.value.lower() == name:
            return pid
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bytes', type=lambda s: int(s, 0), default=0x40000)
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
        if not k32.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, n, ctypes.byref(got)):
            return buf.raw[:got.value]
        return buf.raw

    def read_partial(addr, n):  # read page by page so a short blob near a region end still dumps
        out = bytearray()
        while len(out) < n:
            chunk = read(addr + len(out), min(0x1000, n - len(out)))
            if not chunk:
                break
            out += chunk
        return bytes(out)

    q = lambda addr: struct.unpack('<Q', read(addr, 8))[0]
    mgr = q(base + MANAGER_RVA)
    print(f'nioh2.exe pid {pid}, base {base:#x}, table manager {mgr:#x}')
    if not mgr:
        raise SystemExit('table manager not created yet: get to the title screen or load a save first')
    os.makedirs(a.out, exist_ok=True)
    for i in range(SLOTS):
        obj = q(mgr + 8 * i)
        if not obj:
            continue
        blob = q(obj + BLOB_OFF)
        if not blob:
            print(f'slot {i:2}: obj {obj:#x}, no blob')
            continue
        open(os.path.join(a.out, f'tableobj_{i:02d}.bin'), 'wb').write(read_partial(obj, 0x440))
        data = read_partial(blob, a.bytes)
        if len(data) < 8:
            print(f'slot {i:2}: blob {blob:#x} unreadable')
            continue
        u0, count = struct.unpack_from('<II', data, 0)
        open(os.path.join(a.out, f'table_{i:02d}.bin'), 'wb').write(data)
        print(f'slot {i:2}: blob {blob:#x} u32[0]={u0:#x} count={count} dumped {len(data)} bytes')
    k32.CloseHandle(h)


if __name__ == '__main__':
    main()
