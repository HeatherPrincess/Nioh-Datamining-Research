"""Guess each dumped table's record size (period of the zero / non-zero dword pattern) and show what its records
reference: item ids (slot 4 map), text ids (any group). Exploration helper; prints only."""
import re
import struct
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import n1lib


def sig(t, o, s):
    return tuple(struct.unpack_from('<I', t, o + i)[0] == 0 for i in range(0, s, 4))


def guess_size(t, cnt, maxrec):
    best, bs = 0, None
    for s in range(4, maxrec + 1, 4):
        k = min(cnt - 1, 30)
        if 8 + s * (k + 1) > len(t):
            break
        sc = sum(sig(t, 8 + s * i, s) == sig(t, 8 + s * (i + 1), s) for i in range(k)) / k
        if sc > best + 0.05:
            best, bs = sc, s
    return bs, best


def main():
    T = n1lib.Text()
    n, d = n1lib.table(4)
    items = {struct.unpack_from('<I', d, 8 + 0x130 * r)[0]: T(struct.unpack_from('<I', d, 8 + 0x130 * r + 8)[0])
             for r in range(n)}
    items.pop(0, None)
    summ = open(os.path.join(n1lib.ROOT, 'dumps', 'summary.txt')).read()
    for m in re.finditer(r'slot\s+(\d+) blob \S+ n\s+(\d+) gap\s+(0x[0-9a-f]+)', summ):
        slot, cnt, gap = int(m.group(1)), int(m.group(2)), int(m.group(3), 16)
        if slot in map(int, sys.argv[1:]) or len(sys.argv) == 1:
            _, t = n1lib.table(slot)
            t = t[:gap]
            s, sc = guess_size(t, cnt, min(gap // cnt, 0x800))
            print(f'== slot {slot}: {cnt} x {s and hex(s)} (score {sc:.2f})')
            for r in range(1, min(cnt, 4)):
                w = struct.unpack_from(f'<{s // 4}I', t, 8 + s * r) if s else ()
                refs = [f'+{i * 4:x}:{"item " + str(items[x]) if x in items else "text " + repr(T(x))}'
                        for i, x in enumerate(w) if x in items or (x >> 22 and T(x))]
                print('  ', ' '.join(f'{x:x}' for x in w[:24]), '|', '; '.join(refs)[:300])


if __name__ == '__main__':
    main()
