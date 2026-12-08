"""Runtime ids of map item placements, and which scripts switch each placement on.

Found 2026-12-07. Scripts place items with Item::Placement(id) (native RVA 89AD10) or
Function::ItemPlacementWithChimi(id). The id is looked up in a hash map (global RVA 18BAD38, lookup RVA 8AEC50)
that gives the row in table slot 5 (the loaded item-placement file, 0x144 records). The ids are NOT in the map
files: RVA 824C20, a generated function, stores one u32 array per placement file as immediates on the stack
(id of row r = array[r]) plus a table of (pointer, count) per file index, then fills the map from the array of
the file being loaded. 223 arrays, 2683 ids = every item-placement record.

Array order = the order of the placement files in the exe's map-key table (RVA 17BF3C0), except that the files
00034..00042 come after array 191; arrays are paired to files by record count along that order (longest common
subsequence, then that block). Check: 81 of 93 scripts whose ids fall in one array belong to a mission that uses
that file (the rest: maps used by no mission row, or shared by a main and a sub-mission).

2397 of the 2683 placements are switched on by script code that can run; no record field marks the other 286
as spawning by themselves, so they most likely never appear (not checked in game). Most are the one-record
template files (an Elixir chest) of sub-missions and Dojo maps.

Library use: placement_ids() -> {map file number: [id per row]}, switched_on() -> {id: [(script, function)]},
mission_scripts() -> {mission row: (archive_08 file number, how)} (the mission -> script link, corrected).
usage: python tools/placement_ids.py   (prints a summary)
"""
import collections
import glob
import os
import struct
import sys

import capstone
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_OP_REG

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import n1lib
from mudscript import Script

ROOT = n1lib.ROOT
EXE = 'D:/ClaudeAiResources/GhidraProjects/Nioh1/input/nioh_dump.exe'
KEY_TABLE_RVA = 0x17BF3C0
FUNC_RVA, FUNC_END = 0x824C20, 0x82C850   # straight-line part (mov / lea only) before the map is built
PLACERS = ('Item::Placement', 'Function::ItemPlacementWithChimi')


def _arrays(exe, start=FUNC_RVA, end=FUNC_END):
    """Run the mov/lea/movups code of a generated id-array function (Nioh 1 RVA 824C20, Nioh 2 RVA 923120)
    symbolically; return the id arrays in descriptor-table order. Also used by the Nioh 2 project."""
    base = struct.unpack_from('<Q', exe, struct.unpack_from('<I', exe, 0x3C)[0] + 48)[0]
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    stack = 1 << 40
    mem, regs = {}, {}

    def reg(r):
        n = md.reg_name(r)
        if n.startswith('r') and n.endswith('d'):
            return n[:-1]
        return {'eax': 'rax', 'ebx': 'rbx', 'ecx': 'rcx', 'edx': 'rdx', 'esi': 'rsi', 'edi': 'rdi',
                'ebp': 'rbp', 'esp': 'rsp'}.get(n, n)

    def addr(op):
        m = op.mem
        if m.base == 0 or m.index != 0:
            return None
        b = reg(m.base)
        if b in ('rsp', 'rbp'):
            return stack + (0 if b == 'rsp' else 0x100000) + m.disp
        return regs[b] + m.disp if regs.get(b) is not None else None

    def store(a, v, size):
        for i in range(size):
            mem[a + i] = None if v is None else (v >> (8 * i)) & 0xFF

    def load(a, size):
        bs = [mem.get(a + i) for i in range(size)]
        return None if None in bs else sum(b << (8 * i) for i, b in enumerate(bs))

    for ins in md.disasm(exe[start:end], base + start):
        ops = ins.operands
        if ins.mnemonic in ('movups', 'movaps', 'movdqu', 'movdqa') and len(ops) == 2:
            dst, src = ops
            if src.type == X86_OP_MEM and src.mem.base == capstone.x86.X86_REG_RIP:
                a = ins.address - base + ins.size + src.mem.disp
                val = int.from_bytes(exe[a:a + 16], 'little')
            elif src.type == X86_OP_MEM:
                a = addr(src)
                val = load(a, 16) if a is not None else None
            else:
                val = regs.get(md.reg_name(src.reg))
            if dst.type == X86_OP_REG:
                regs[md.reg_name(dst.reg)] = val
            elif addr(dst) is not None:
                store(addr(dst), val, 16)
            continue
        if ins.mnemonic == 'mov' and len(ops) == 2:
            dst, src = ops
            if src.type == X86_OP_IMM:
                val = src.imm & ((1 << (8 * src.size)) - 1)
            elif src.type == X86_OP_REG:
                val = regs.get(reg(src.reg))
                if val is not None and src.size == 4:
                    val &= 0xFFFFFFFF
            else:
                a = addr(src)
                val = load(a, src.size) if a is not None else None
            if dst.type == X86_OP_REG:
                regs[reg(dst.reg)] = val
            elif dst.type == X86_OP_MEM and addr(dst) is not None:
                store(addr(dst), val, dst.size)
        elif ins.mnemonic == 'lea' and len(ops) == 2 and ops[1].type == X86_OP_MEM:
            regs[reg(ops[0].reg)] = addr(ops[1])
        elif ins.mnemonic == 'xor' and len(ops) == 2 and ops[0].type == X86_OP_REG and ops[0].reg == ops[1].reg:
            regs[reg(ops[0].reg)] = 0
    desc = {}
    for a in sorted(mem):
        if (a - stack) % 8 == 0:
            p = load(a, 8)
            c = load(a + 8, 4)
            if p is not None and stack <= p < stack + 0x200000 and c is not None and 0 < c < 5000:
                desc[a] = (p, c)
    runs, cur = [], []
    for a in sorted(desc):
        if cur and a == cur[-1] + 16:
            cur.append(a)
        else:
            if cur:
                runs.append(cur)
            cur = [a]
    runs.append(cur)
    run = max(runs, key=len)
    return [[load(desc[a][0] + 4 * i, 4) for i in range(desc[a][1])] for a in run]


def placement_ids():
    """{map file number ('00015'): [runtime id of row 0, row 1, ...]} for every item-placement file."""
    exe = open(EXE, 'rb').read()
    arrs = _arrays(exe)
    files = {}
    for f in glob.glob(os.path.join(ROOT, 'mapfiles', '*.bin')):
        d = open(f, 'rb').read()
        n = struct.unpack_from('<I', d, 4)[0]
        if n and (len(d) - 8) // 0x144 == n and len(d) - 8 - 0x144 * n < 0x144:
            files[os.path.basename(f)[6:46]] = (os.path.basename(f)[:5], n)
    base = struct.unpack_from('<Q', exe, struct.unpack_from('<I', exe, 0x3C)[0] + 48)[0]
    seq, t = [], KEY_TABLE_RVA
    while True:
        p, _ = struct.unpack_from('<QQ', exe, t)
        if not base < p < base + 0x3000000:
            break
        r = p - base + 0xA0
        name = exe[r:exe.index(b'\0', r)].decode('latin1')[:40]
        if name in files:
            seq.append(files[name])
        t += 16
    A, B = [len(a) for a in arrs], [n for _, n in seq]
    n, m = len(A), len(B)
    L = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            L[i][j] = L[i + 1][j + 1] + 1 if A[i] == B[j] else max(L[i + 1][j], L[i][j + 1])
    pair, i, j = {}, 0, 0
    while i < n and j < m:
        if A[i] == B[j] and L[i][j] == L[i + 1][j + 1] + 1:
            pair[i] = j
            i, j = i + 1, j + 1
        elif L[i + 1][j] >= L[i][j + 1]:
            i += 1
        else:
            j += 1
    block = [j for j in range(m) if 34 <= int(seq[j][0]) <= 42]   # this block follows array 191
    for i, j in zip(range(192, 192 + len(block)), block):
        if A[i] == B[j]:
            for k in [k for k, v in pair.items() if v == j]:
                del pair[k]
            pair[i] = j
    used = set(pair.values())
    for i, j in zip([i for i in range(n) if i not in pair], [j for j in range(m) if j not in used]):
        if A[i] == B[j]:
            pair[i] = j
    return {seq[j][0]: arrs[i] for i, j in pair.items()}


def switched_on():
    """{placement id: [(script tag, function)]} for placement natives called with a constant from live code."""
    out = collections.defaultdict(list)
    seen = set()
    for f in sorted(glob.glob(os.path.join(ROOT, 'extracted', 'archive_*', '*.bin'))):
        b = open(f, 'rb').read()
        if not b.startswith(b'\x182011') or os.path.basename(f)[6:46] in seen:
            continue
        seen.add(os.path.basename(f)[6:46])
        s = Script(b)
        body, live = s.live_calls()
        tag = os.path.basename(os.path.dirname(f))[-2:] + '/' + os.path.basename(f)[:5]
        for fn, cl in body.items():
            if fn not in live:
                continue
            for _, callee, args in cl:
                if callee in PLACERS and args and isinstance(args[0], int) and not isinstance(args[0], bool):
                    if (tag, fn) not in out[args[0]]:
                        out[args[0]].append((tag, fn))
    return out


def _script_placement_ids():
    """{archive_08 file number: set of placement ids its live code switches on}."""
    out = {}
    for f in sorted(glob.glob(os.path.join(ROOT, 'extracted', 'archive_08', '*.bin'))):
        b = open(f, 'rb').read()
        if not b.startswith(b'2011'):
            continue
        s = Script(b)
        body, live = s.live_calls()
        out[int(os.path.basename(f)[:5])] = {args[0] for fn, cl in body.items() if fn in live for _, c, args in cl
                                            if c in PLACERS and args and isinstance(args[0], int)
                                            and not isinstance(args[0], bool)}
    return out


def mission_scripts():
    """{mission row (table slot 0): (archive_08 file number, 'ids' | 'neighbour' | 'link')} = the script a
    mission really runs.

    Mission +0x1A8 is the map key of its script, but through the key table -> extracted file names it points one
    file too far for most missions (found 2026-12-07; the item-placement link +0x1B4 is right). So: among the
    linked file and its neighbours (-2..+2) take the script whose placement ids lie in the mission's own
    placement file ('ids'); a mission whose candidates switch nothing on takes the offset of the nearest
    confirmed mission ('neighbour'); 'link' = no placement file to check against (offset -1, the usual one)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('n1_bp_keys', os.path.join(ROOT, 'tools', 'build_placements.py'))
    bp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bp)
    keys = bp.key_files()
    num = {os.path.basename(f)[6:46]: int(os.path.basename(f)[:5])
           for f in glob.glob(os.path.join(ROOT, 'extracted', 'archive_08', '*.bin'))}
    pfile = {os.path.basename(f)[6:46]: os.path.basename(f)[:5] for f in glob.glob(os.path.join(ROOT, 'mapfiles', '*'))}
    arr = {k: set(v) for k, v in placement_ids().items()}
    sids = _script_placement_ids()
    nm, tm = n1lib.table(0)
    rows, confirmed = {}, {}
    for r in range(nm):
        o = 8 + 0x23C * r
        ks, kp = struct.unpack_from('<I', tm, o + 0x1A8)[0], struct.unpack_from('<I', tm, o + 0x1B4)[0]
        if ks not in keys or keys[ks] not in num:
            continue
        n = num[keys[ks]]
        ids = arr.get(pfile.get(keys.get(kp, ''), ''))
        best = None
        if ids:
            for off in (-1, 0, 1, -2, 2):
                v = sids.get(n + off)
                if v:
                    share = len(v & ids) / len(v)
                    if share >= 0.5 and (best is None or share > best[0]):
                        best = (share, off)
        if best:
            rows[r] = (n + best[1], 'ids')
            confirmed[n] = best[1]
        else:
            rows[r] = (n, 'link' if not ids else 'neighbour')
    for r, (n, how) in list(rows.items()):
        if how == 'ids':
            continue
        if confirmed:
            near = min(confirmed, key=lambda c: (abs(c - n), confirmed[c] != -1))
            rows[r] = (n + confirmed[near], how)
        else:
            rows[r] = (n - 1, how)
    return rows


def script_missions():
    """{archive_08 file sha (as in extracted names): [mission row, ...]} from mission_scripts()."""
    sha = {int(os.path.basename(f)[:5]): os.path.basename(f)[6:46]
           for f in glob.glob(os.path.join(ROOT, 'extracted', 'archive_08', '*.bin'))}
    out = collections.defaultdict(list)
    for r, (n, _) in sorted(mission_scripts().items()):
        if n in sha:
            out[sha[n]].append(r)
    return out


if __name__ == '__main__':
    ids = placement_ids()
    on = switched_on()
    total = sum(len(v) for v in ids.values())
    never = sum(1 for v in ids.values() for x in v if x not in on)
    print(f'{len(ids)} placement files, {total} placements, {total - never} switched on by a script, {never} never')
    ms = mission_scripts()
    print('mission -> script:', collections.Counter(how for _, how in ms.values()))
