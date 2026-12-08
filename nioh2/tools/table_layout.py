"""Infer record sizes of the dumped tables (dumps/).

The record size is the stride at which the data lines up into columns (see guess_stride); the space before
the next blob (blobs are allocated back to back) bounds it. Reads dumps/summary.txt (dump_tables.py output)
and writes dumps/layout.csv (slot, count, record_size, score).
usage: python tools/table_layout.py [--show SLOT [--rows N]]
"""
import argparse
import re
import struct


def load(summary='dumps/summary.txt'):
    rows = []
    for line in open(summary):
        m = re.match(r'slot\s+(\d+): blob (0x[0-9a-f]+) u32\[0\]=\S+ count=(\d+)', line)
        if m:
            rows.append((int(m[1]), int(m[2], 16), int(m[3])))
    rows.sort(key=lambda r: r[1])
    out = {}
    for (slot, blob, count), nxt in zip(rows, rows[1:] + [None]):
        gap = (nxt[1] - blob - 8) if nxt else 0x200000
        data = open(f'dumps/table_{slot:02d}.bin', 'rb').read()
        rs, score = guess_stride(data, count, gap)
        out[slot] = (blob, count, rs, score)
    return out


def guess_stride(data, count, gap):
    """Record size = the stride whose byte columns are most repetitive (fewest distinct values per column),
    compared with the same measure at a misaligned stride. Limited by the space before the next blob."""
    n = min(count, 256)
    best, best_score = None, 0.0
    for rs in range(4, 0x1000, 4):
        if rs * count > gap or 8 + rs * n > len(data):
            break
        recs = [data[8 + i * rs: 8 + (i + 1) * rs] for i in range(n)]
        distinct = sum(len({r[c] for r in recs}) for c in range(rs)) / rs
        shifted = [data[8 + i * (rs + 4): 8 + i * (rs + 4) + rs] for i in range(n)]
        if len(shifted[-1]) < rs:
            continue
        base = sum(len({r[c] for r in shifted}) for c in range(rs)) / rs
        score = base / max(distinct, 1.0)
        if score > best_score * 1.02:  # prefer the smallest stride among near-equal scores
            best, best_score = rs, score
    return best, round(best_score, 2)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--show', type=int)
    ap.add_argument('--rows', type=int, default=6)
    a = ap.parse_args()
    lay = load()
    if a.show is None:
        with open('dumps/layout.csv', 'w') as f:
            f.write('slot,count,record_size,slack\n')
            for s in sorted(lay):
                blob, count, rs, slack = lay[s]
                f.write(f'{s},{count},{rs if rs is None else hex(rs)},{slack}\n')
                print(f'slot {s:2} count {count:5} record {rs if rs is None else hex(rs)}')
    else:
        blob, count, rs, _ = lay[a.show]
        d = open(f'dumps/table_{a.show:02d}.bin', 'rb').read()
        print(f'slot {a.show}: count {count}, record size {rs:#x}')
        for r in range(a.rows):
            rec = d[8 + r * rs: 8 + (r + 1) * rs]
            print(f'#{r}', ' '.join(f'{v}' for v in struct.unpack(f'<{rs // 2}h', rec)))
