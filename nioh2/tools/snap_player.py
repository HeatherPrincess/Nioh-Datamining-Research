"""Snapshot or diff the Nioh 2 player/save object (global pointer at RVA 1E66418) in the running game (read-only).

usage: python tools/snap_player.py snap <file>        write the object (first 0x1F0000 bytes) to <file>
       python tools/snap_player.py diff <a> <b>       list changed bytes, grouped into runs
"""
import ctypes
import struct
import subprocess
import sys

SIZE = 0x1F0000


def snap(path):
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    pid = int(subprocess.check_output(['powershell', '-c', '(Get-Process nioh2).Id']).strip())
    h = k.OpenProcess(0x410, False, pid)
    mods = (ctypes.c_void_p * 1024)()
    n = ctypes.c_ulong()
    ctypes.WinDLL('psapi').EnumProcessModulesEx(h, mods, ctypes.sizeof(mods), ctypes.byref(n), 3)

    def rd(a, s):
        b = ctypes.create_string_buffer(s)
        r = ctypes.c_size_t()
        if not k.ReadProcessMemory(h, ctypes.c_void_p(a), b, s, ctypes.byref(r)):
            raise SystemExit('read failed at %#x' % a)
        return b.raw

    player = struct.unpack('<Q', rd(mods[0] + 0x1E66418, 8))[0]
    open(path, 'wb').write(rd(player, SIZE))
    print('player object %#x, %#x bytes -> %s' % (player, SIZE, path))


def diff(a, b):
    x, y = open(a, 'rb').read(), open(b, 'rb').read()
    runs, i = [], 0
    while i < len(x):
        if x[i] != y[i]:
            j = i
            while j < len(x) and (x[j] != y[j] or (j + 1 < len(x) and x[j + 1] != y[j + 1])):
                j += 1
            runs.append((i, j))
            i = j
        i += 1
    for s, e in runs:
        print('+%#08x  %s  ->  %s' % (s, x[s:e + 1].hex(), y[s:e + 1].hex()))
    print(len(runs), 'changed runs')


if __name__ == '__main__':
    if sys.argv[1] == 'snap':
        snap(sys.argv[2])
    else:
        diff(sys.argv[2], sys.argv[3])
