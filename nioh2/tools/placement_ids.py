"""Runtime ids of item placements (per map key), and the mission -> script link checked against them.

Found 2026-12-07 (same mechanism as Nioh 1, see nioh1/tools/placement_ids.py). Scripts name
item placements by id (Item::Placement, Gadget::GetPlacementItemPosition, Gadget::ResetPlacementItemGetFlag,
Item::IsAlreadyGetItem); the map files hold no ids. RVA 923120, a generated function, fills a stack table of
24-byte entries (u32 map key, u64 pointer to a u32 id array, u32 count) and the arrays themselves, mostly as
immediates; four arrays are copied from .rdata by small loops (RVA 15DDF70, 15DEDB0, 15DC160, 15DE2D0). id of
placement row r = array[r]. 344 map keys, all matching data/map_files.csv in key and record count.

The mission record has the script map key at +0x1DC (item placements +0x1E0). mission_scripts() checks it the way
Nioh 1 needed (there +0x1A8 pointed one script too far): the script whose placement ids lie in the mission's
own placement file wins, among the linked one and its neighbours; where checked it is the NEXT file.

usage: python tools/placement_ids.py   (prints a summary of the link check)
"""
import collections
import csv
import glob
import os
import struct
import sys

import capstone
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_OP_REG, X86_REG_RIP

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'nioh1', 'tools'))  # last: shared names
from mudscript import Script  # noqa: E402  (shared script reader, Nioh 1 project)

EXE = 'D:/ClaudeAiResources/GhidraProjects/Nioh2/input/nioh2_1.28.8.0_decrypted.exe'
FUNC, FUNC_END = 0x923138, 0x930AA6   # after the prologue's stack-probe call, up to the map building
PLACERS = ('Item::Placement', 'Gadget::GetPlacementItemPosition', 'Gadget::ResetPlacementItemGetFlag',
           'Item::IsAlreadyGetItem')


def placement_ids():
    """{map key: [runtime id of placement row 0, row 1, ...]}."""
    exe = open(EXE, 'rb').read()
    base = struct.unpack_from('<Q', exe, struct.unpack_from('<I', exe, 0x3C)[0] + 48)[0]
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    stack = 1 << 40
    rbp = stack + 0x100000
    mem, regs, copies = {}, {'rbp': rbp, 'rsp': stack}, {}

    def reg(r):
        n = md.reg_name(r) or ''
        if n.startswith('r') and n.endswith('d'):
            return n[:-1]
        return {'eax': 'rax', 'ebx': 'rbx', 'ecx': 'rcx', 'edx': 'rdx', 'esi': 'rsi', 'edi': 'rdi'}.get(n, n)

    def addr(op):
        m = op.mem
        if m.base == 0 or m.index != 0 or m.base == X86_REG_RIP:
            return None
        b = reg(m.base)
        return regs[b] + m.disp if regs.get(b) is not None else None

    def store(a, v, size):
        for i in range(size):
            mem[a + i] = None if v is None else (v >> (8 * i)) & 0xFF

    def load(a, size):
        bs = [mem.get(a + i) for i in range(size)]
        return None if None in bs else sum(b << (8 * i) for i, b in enumerate(bs))

    last_stack_lea = None
    for ins in md.disasm(exe[FUNC:FUNC_END], base + FUNC):
        rva = ins.address - base
        ops = ins.operands
        if ins.mnemonic == 'lea' and len(ops) == 2 and ops[1].type == X86_OP_MEM:
            if ops[1].mem.base == X86_REG_RIP:   # a copy loop: destination lea'd just before the source
                if last_stack_lea is not None:
                    copies[last_stack_lea] = rva + ins.size + ops[1].mem.disp
                regs[reg(ops[0].reg)] = None
            else:
                regs[reg(ops[0].reg)] = addr(ops[1])
                if ops[1].mem.base and ops[1].mem.index == 0 and reg(ops[1].mem.base) == 'rbp':
                    last_stack_lea = addr(ops[1])
            continue
        if ins.mnemonic in ('movups', 'movaps', 'movdqu', 'movdqa', 'mov') and len(ops) == 2:
            dst, src = ops
            size = 16 if ins.mnemonic != 'mov' else dst.size
            if src.type == X86_OP_IMM:
                val = src.imm & ((1 << (8 * src.size)) - 1)
            elif src.type == X86_OP_REG:
                val = regs.get(reg(src.reg))
                if val is not None and src.size == 4:
                    val &= 0xFFFFFFFF
            elif src.mem.base == X86_REG_RIP:
                a = rva + ins.size + src.mem.disp
                val = int.from_bytes(exe[a:a + src.size], 'little')
            else:
                a = addr(src)
                val = load(a, src.size) if a is not None else None
            if dst.type == X86_OP_REG:
                regs[reg(dst.reg)] = val
            elif addr(dst) is not None and regs.get(reg(dst.mem.base)) in (rbp, stack):
                store(addr(dst), val, size)   # only direct rbp/rsp stores; copy loops are replayed below
        elif ins.mnemonic == 'xor' and len(ops) == 2 and ops[0].type == X86_OP_REG and ops[0].reg == ops[1].reg:
            regs[reg(ops[0].reg)] = 0
    out = {}
    for a in range(rbp - 0x10000, rbp + 0x10000, 8):
        k, p, c = load(a, 4), load(a + 8, 8), load(a + 16, 4)
        if k is None or p is None or c is None or not (rbp - 0x10000 <= p < rbp + 0x10000) or not 0 < c < 5000:
            continue
        if (a - rbp) % 8:
            continue
        ids = [load(p + 4 * i, 4) for i in range(c)]
        if None in ids and p in copies:
            src = copies[p]
            ids = list(struct.unpack_from(f'<{c}I', exe, src))
        if None not in ids and 0x8000 < k < 0x20000:
            out[k] = ids
    return out


def _script_ids():
    """{archive_08 file number: placement ids its live code uses}."""
    out = {}
    for f in sorted(glob.glob(os.path.join('extracted', 'archive_08', '*.bin'))):
        b = open(f, 'rb').read()
        if not b.startswith(b'\x182011'):
            continue
        s = Script(b)
        body, live = s.live_calls()
        out[int(os.path.basename(f)[:5])] = {a[0] for fn, cl in body.items() if fn in live for _, c, a in cl
                                            if c in PLACERS and a and isinstance(a[0], int)
                                            and not isinstance(a[0], bool)}
    return out


def mission_scripts():
    """{mission row: (archive_08 file number, how)}. 'ids' = confirmed by placement ids; 'neighbour' = the
    offset of the nearest confirmed mission. Found 2026-12-07: where checked (8 scripts, files 42..139) the script a
    mission runs is the file AFTER the one +0x1DC names (Nioh 1: the one before)."""
    from map_keys import key_hashes
    h = key_hashes()
    num = {os.path.basename(f)[6:46].upper(): int(os.path.basename(f)[:5])
           for f in glob.glob(os.path.join('extracted', 'archive_08', '*.bin'))}
    ids = {k: set(v) for k, v in placement_ids().items()}
    sids = _script_ids()
    mis = open('dumps/table_00.bin', 'rb').read()
    out, confirmed = {}, {}
    for r in range(struct.unpack_from('<I', mis, 4)[0]):
        o = 8 + r * 0x294
        ks, kp = struct.unpack_from('<I', mis, o + 0x1DC)[0], struct.unpack_from('<I', mis, o + 0x1E0)[0]
        if ks not in h or h[ks][:40].upper() not in num:
            continue
        n = num[h[ks][:40].upper()]
        best = None
        for off in (0, -1, 1, -2, 2):
            v = sids.get(n + off)
            if v and kp in ids:
                share = len(v & ids[kp]) / len(v)
                if share >= 0.5 and (best is None or share > best[0]):
                    best = (share, off)
        out[r] = (n + best[1], 'ids') if best else (n, 'link')
        if best:
            confirmed[n] = best[1]
    # missions with nothing to check: the offset of the nearest confirmed mission (+1 wherever it was checked)
    for r, (n, how) in list(out.items()):
        if how == 'link' and confirmed:
            near = min(confirmed, key=lambda c: (abs(c - n), confirmed[c] != 1))
            out[r] = (n + confirmed[near], 'neighbour')
    return out


def script_missions():
    """{archive_08 file number: [mission row, ...]} from mission_scripts()."""
    out = collections.defaultdict(list)
    for r, (n, _) in sorted(mission_scripts().items()):
        out[n].append(r)
    return out


if __name__ == '__main__':
    pid = placement_ids()
    mf = {int(r['map_key'], 16): int(r['placements']) for r in csv.DictReader(open('data/map_files.csv'))}
    print(len(pid), 'map keys with ids;', sum(1 for k, v in pid.items() if mf.get(k) == len(v)), 'match map_files')
    ms = mission_scripts()
    print('mission rows:', collections.Counter(how for _, how in ms.values()))
