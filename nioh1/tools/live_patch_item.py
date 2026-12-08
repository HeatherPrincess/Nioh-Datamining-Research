"""TEST TOOL: overwrite one item's record in the running game's memory with a PS4 item record (e.g. to see whether
the PC game still has a cut item's model). Memory only: restarting the game undoes it; the save stores item ids.

  target: an item you own (its record is changed), source: an item id in the PS4 item_database.bin.
  Copied: every field except +0x00 (id) and +0x10 (icon name, an offset into the table's own string pool).
  The original record is saved to dumps/live_patch_backup_<target>.bin first; --restore writes it back.

usage: python tools/live_patch_item.py 0x68c4 0x4d4c          (Red Demon Armor (L): Kabuto <- Lucky Tanuki Kabuto)
       python tools/live_patch_item.py 0x68c4 0x4d4c --fields 0x8,0xc,0x30,0x34,0x38   (only these offsets)
       python tools/live_patch_item.py 0x68c4 --icon IE_X_5004_icon    (rename the icon string in place)
       python tools/live_patch_item.py 0x68c4 --set 0x98=0x6b1a4      (raw values at chosen offsets)
       python tools/live_patch_item.py 0x68c4 --restore
"""
import ctypes
import ctypes.wintypes as wt
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dump_exe import find_pid, k32, psapi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PS4_ITEMS = 'D:/ClaudeAiResources/Nioh1_PS4_1.23_Update/database/item_database.bin'
MANAGER_RVA, ITEM_SLOT, REC = 0x1871720, 4, 0x130
KEEP = {0x00, 0x10}
ACCESS = 0x0400 | 0x0010 | 0x0020 | 0x0008   # query, vm read, vm write, vm operation


def main():
    target = int(sys.argv[1], 16)
    pid = find_pid()
    if pid is None:
        raise SystemExit('nioh.exe is not running')
    h = k32.OpenProcess(ACCESS, False, pid)
    mods = (ctypes.c_void_p * 1)()
    psapi.EnumProcessModules(h, mods, ctypes.sizeof(mods), ctypes.byref(wt.DWORD()))
    base = mods[0]

    def read(addr, n):
        buf = ctypes.create_string_buffer(n)
        got = ctypes.c_size_t()
        k32.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, n, ctypes.byref(got))
        return buf.raw[:got.value]

    def write(addr, data):
        old = wt.DWORD()
        k32.VirtualProtectEx(h, ctypes.c_void_p(addr), len(data), 0x04, ctypes.byref(old))
        done = ctypes.c_size_t()
        ok = k32.WriteProcessMemory(h, ctypes.c_void_p(addr), data, len(data), ctypes.byref(done))
        k32.VirtualProtectEx(h, ctypes.c_void_p(addr), len(data), old.value, ctypes.byref(wt.DWORD()))
        return ok and done.value == len(data)

    q = lambda a: struct.unpack('<Q', read(a, 8))[0]  # noqa: E731
    mgr = q(base + MANAGER_RVA)
    blob = q(q(mgr + 8 * ITEM_SLOT) + 0x428)
    n = struct.unpack('<I', read(blob + 4, 4))[0]
    addr = next((blob + 8 + REC * r for r in range(n)
                 if struct.unpack('<I', read(blob + 8 + REC * r, 4))[0] == target), None)
    if addr is None:
        raise SystemExit(f'item {target:#x} not found in the loaded item table ({n} records)')
    backup = os.path.join(ROOT, 'dumps', f'live_patch_backup_{target:x}.bin')
    icon_at = addr + struct.unpack('<I', read(addr + 0x10, 4))[0]   # the item's icon name string
    icon_old = read(icon_at, 64).split(b'\0')[0]
    icon_backup = backup.replace('.bin', '_icon.bin')
    if '--restore' in sys.argv:
        ok = write(addr, open(backup, 'rb').read())
        if os.path.exists(icon_backup):
            ok = write(icon_at, open(icon_backup, 'rb').read()) and ok
        print('restored' if ok else 'WRITE FAILED')
        return
    if '--icon' in sys.argv:   # overwrite the icon name string in place (the new name must not be longer)
        name = sys.argv[sys.argv.index('--icon') + 1].encode()
        if len(name) > len(icon_old):
            raise SystemExit(f'{name} is longer than {icon_old}')
        if not os.path.exists(icon_backup):
            open(icon_backup, 'wb').write(icon_old + b'\0')
        ok = write(icon_at, name + b'\0' * (len(icon_old) - len(name) + 1))
        print(f'icon string {icon_old.decode()} -> {name.decode()}: {"written" if ok else "WRITE FAILED"}')
        if len(sys.argv) < 3 or sys.argv[2].startswith('--'):
            return
    if '--set' in sys.argv:   # write raw u32 values: --set 0x98=0x6b1a4,0x8=0xae34b1
        cur = read(addr, REC)
        if not os.path.exists(backup) or cur == open(backup, 'rb').read():
            open(backup, 'wb').write(cur)
        for pair in sys.argv[sys.argv.index('--set') + 1].split(','):
            k, v = (int(x, 16) for x in pair.split('='))
            print(f'+{k:#x}: {struct.unpack("<I", read(addr + k, 4))[0]:#x} -> {v:#x}',
                  'written' if write(addr + k, struct.pack('<I', v)) else 'WRITE FAILED')
        return
    source = int(sys.argv[2], 16)
    ps = open(PS4_ITEMS, 'rb').read()
    src = next(ps[8 + REC * r:8 + REC * (r + 1)] for r in range(struct.unpack_from('<I', ps, 4)[0])
               if struct.unpack_from('<I', ps, 8 + REC * r)[0] == source)
    cur = read(addr, REC)
    if os.path.exists(backup) and cur != open(backup, 'rb').read() and '--fields' not in sys.argv:
        print('note: record already differs from the backup (patched before?)')
    if not os.path.exists(backup) or cur == open(backup, 'rb').read():
        open(backup, 'wb').write(cur)
    new = bytearray(cur)
    changed = []
    only = None
    if '--fields' in sys.argv:
        only = {int(x, 16) for x in sys.argv[sys.argv.index('--fields') + 1].split(',')}
    for k in range(0, REC, 4):
        if k not in KEEP and (only is None or k in only) and src[k:k + 4] != cur[k:k + 4]:
            new[k:k + 4] = src[k:k + 4]
            changed.append(f'{k:#x}')
    ok = write(addr, bytes(new))
    print(f'item {target:#x} at {addr:#x}: {len(changed)} fields from PS4 item {source:#x} '
          f'({", ".join(changed)}) -> {"written" if ok else "WRITE FAILED"}; backup {backup}')


if __name__ == '__main__':
    main()
