"""Read-only dump of the running nioh.exe image (decrypted in memory; the file on disk is SteamStub-wrapped).

Copies the whole mapped image and rewrites the section headers so each section's file offset equals its RVA
(file offset == RVA, like the Nioh 2 dump), then sets ImageBase to the base the game was loaded at, so Ghidra
addresses match a live process at that base. Nothing is written to the game.

usage: python tools/dump_exe.py [--out D:/ClaudeAiResources/GhidraProjects/Nioh1/input/nioh_dump.exe]
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import os
import struct

k32 = ctypes.WinDLL('kernel32', use_last_error=True)
psapi = ctypes.WinDLL('psapi', use_last_error=True)
PROCESS_QUERY_INFORMATION, PROCESS_VM_READ = 0x0400, 0x0010


def find_pid(name='nioh.exe'):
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


def open_game():
    pid = find_pid()
    if pid is None:
        raise SystemExit('nioh.exe is not running')
    h = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    mods = (ctypes.c_void_p * 1)()
    psapi.EnumProcessModules(h, mods, ctypes.sizeof(mods), ctypes.byref(wt.DWORD()))
    return pid, h, mods[0]


def reader(h):
    def read(addr, n):
        buf = ctypes.create_string_buffer(n)
        got = ctypes.c_size_t()
        k32.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, n, ctypes.byref(got))
        return buf.raw[:got.value]
    return read


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='D:/ClaudeAiResources/GhidraProjects/Nioh1/input/nioh_dump.exe')
    a = ap.parse_args()
    pid, h, base = open_game()
    read = reader(h)
    hdr = read(base, 0x1000)
    pe = struct.unpack_from('<I', hdr, 0x3C)[0]
    nsec = struct.unpack_from('<H', hdr, pe + 6)[0]
    optsz = struct.unpack_from('<H', hdr, pe + 20)[0]
    size_of_image = struct.unpack_from('<I', hdr, pe + 24 + 56)[0]
    img = bytearray()
    for off in range(0, size_of_image, 0x1000):  # page by page: unreadable pages stay zero
        page = read(base + off, 0x1000)
        img += page + bytes(0x1000 - len(page))
    struct.pack_into('<Q', img, pe + 24 + 24, base)  # ImageBase = live base
    for i in range(nsec):
        o = pe + 24 + optsz + 40 * i
        vsize, va = struct.unpack_from('<2I', img, o + 8)
        struct.pack_into('<2I', img, o + 16, vsize, va)  # SizeOfRawData, PointerToRawData
        print(f"{img[o:o + 8].rstrip(b'\\0').decode(errors='replace'):10s} RVA {va:#x} size {vsize:#x}")
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    open(a.out, 'wb').write(img)
    print(f'nioh.exe pid {pid}, base {base:#x}, image {size_of_image:#x} bytes -> {a.out}')


if __name__ == '__main__':
    main()
