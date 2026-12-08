"""Reader and disassembler for Nioh 1 compiled scripts ("mud" VM; archive_08 mission scripts etc.).

File layout (see docs/research-notes.md "Script bytecode format"):
  '\\x18' + version "2011-04-29T14:26:48+0900"
  u16 N, N x (u16 len, u32 hash, name, 0)          symbols (natives used + the script's own functions)
  u16 F, F x (u16 a, u16 sym, u16 1)                function table (a = an ordering key, not the call slot)
  five counted lists: (u16,u16) pairs, u16s, u16s (function slots), u16s (native slots), (u16,u16) pairs
  u16 S, S x (u16 len, text, 0)                      string table (opcode 0x2F pushes string i)
  u32 code length, code
Code starts with op 0x35 = global slot table: u16 count, count x (u32 value, u16 type, u16 line):
  type 5 = script function (value = file offset of its body), type 6 = native, type 2 = top level.
  Call 0x1B <slot>. Slot -> symbol: sort slots 1.. by their line field; rank r is symbol r+1
  (verified: Script::Create, Debug::PrintString, Stage::*, Mugen::IsFloorMoreEqual).

Interpreter: RVA 476DC0 (jump table RVA 478984, opcodes 1..0x52); loader RVA 463820.

usage: python tools/mudscript.py <script.bin> [function-name-substring]
"""
import struct
import sys

# operand layout per opcode: 'h' = u16, 'i' = u32, 'f' = float, 'H' = u16 count n then n x u32,
# 'P' = u16 count n then n x 8 bytes (frame / global slot table)
OPS = {
    0x01: 'h', 0x05: 'i', 0x11: 'i', 0x19: 'h', 0x1b: 'h', 0x1c: 'i', 0x1d: 'h', 0x1f: 'h',
    0x22: 'i', 0x23: 'i', 0x24: 'i', 0x29: 'i', 0x2c: 'H', 0x2d: 'f', 0x2e: 'H', 0x2f: 'h',
    0x30: 'i', 0x31: 'i', 0x35: 'P', 0x3a: 'h', 0x3b: 'h', 0x3c: 'i', 0x3d: 'hh', 0x3e: 'hh',
    0x3f: 'hh', 0x40: 'hh', 0x41: 'hh', 0x43: 'hh', 0x44: 'hh', 0x49: 'h', 0x4d: 'hh',   # 0x49 seen in Nioh 2 only
    0x50: 'h', 0x51: 'h',
}
NAMES = {
    0x03: 'args', 0x0a: 'eq', 0x0b: 'ne', 0x0c: 'lt', 0x0d: 'le', 0x0e: 'gt', 0x0f: 'ge', 0x11: 'or_jump',
    0x15: 'true', 0x16: 'false', 0x1b: 'call', 0x1f: 'call_s', 0x22: 'jump', 0x23: 'jump_t', 0x24: 'jump_f',
    0x27: 'return', 0x29: 'int', 0x2c: 'ints', 0x2d: 'float', 0x2e: 'floats', 0x2f: 'str', 0x35: 'frame',
    0x3b: 'func', 0x3d: 'store', 0x3e: 'load',
}


class Script:
    def __init__(self, data):
        self.b = b = data
        assert b[:1] == b'\x18', 'not a compiled script'
        self.version = b[1:0x19].decode('latin1')
        o = 0x19
        n = struct.unpack_from('<H', b, o)[0]
        o += 2
        self.syms = []
        for _ in range(n):
            ln, h = struct.unpack_from('<HI', b, o)
            self.syms.append((b[o + 6:o + 6 + ln].decode('latin1'), h))
            o += 6 + ln + 1
        f = struct.unpack_from('<H', b, o)[0]
        o += 2
        self.ftable = [struct.unpack_from('<3H', b, o + 6 * i) for i in range(f)]
        o += 6 * f
        # five lists, read in this order by the loader (RVA 463820): pairs, u16s, u16s, u16s, pairs
        self.lists = []
        for kind in (2, 1, 1, 1, 2):
            c = struct.unpack_from('<H', b, o)[0]
            o += 2
            self.lists.append([struct.unpack_from(f'<{kind}H', b, o + 2 * kind * i) for i in range(c)])
            o += 2 * kind * c
        s = struct.unpack_from('<H', b, o)[0]
        o += 2
        self.strings = []
        for _ in range(s):
            ln = struct.unpack_from('<H', b, o)[0]
            self.strings.append(b[o + 2:o + 2 + ln].decode('latin1'))
            o += 2 + ln + 1
        self.code_len = struct.unpack_from('<I', b, o)[0]
        self.code = (o + 5) & ~1   # the loader pads the code to an even file offset
        self.tail = len(b) - (self.code + self.code_len)   # 0 for mission scripts
        assert struct.unpack_from('<H', b, self.code)[0] == 0x35
        g = struct.unpack_from('<H', b, self.code + 2)[0]
        self.slots = [struct.unpack_from('<IHH', b, self.code + 4 + 8 * i) for i in range(g)]
        order = sorted(range(1, g), key=lambda i: self.slots[i][2])
        self.slot_name = {sl: (self.syms[r][0] if r < len(self.syms) else f'slot{sl:x}') for r, sl in enumerate(order)}
        self.slot_name[0] = '<none>'

    def functions(self):
        """(name, start, end) of every script function body, by file offset."""
        fs = sorted((v, sl) for sl, (v, t, x) in enumerate(self.slots) if t == 5)
        out = []
        for k, (v, sl) in enumerate(fs):
            end = fs[k + 1][0] - 4 if k + 1 < len(fs) else len(self.b)   # next body is preceded by 3b 00 <slot>
            out.append((self.slot_name[sl], v, end))
        return out

    def disasm(self, start, end):
        """yield (offset, opcode, operands) from start to end."""
        b, p = self.b, start
        while p < end:
            op = struct.unpack_from('<H', b, p)[0]
            q = p + 2
            args = []
            for k in OPS.get(op, ''):
                if k == 'h':
                    args.append(struct.unpack_from('<H', b, q)[0]); q += 2
                elif k == 'i':
                    args.append(struct.unpack_from('<I', b, q)[0]); q += 4
                elif k == 'f':
                    args.append(struct.unpack_from('<f', b, q)[0]); q += 4
                elif k == 'H':
                    n = struct.unpack_from('<H', b, q)[0]; q += 2
                    args.append(list(struct.unpack_from(f'<{n}I', b, q))); q += 4 * n
                elif k == 'P':
                    n = struct.unpack_from('<H', b, q)[0]; q += 2 + 8 * n
                    args.append(n)
            yield p, op, args
            p = q

    def text(self, op, args):
        nm = NAMES.get(op, f'op{op:02x}')
        if op in (0x1b, 0x1f, 0x3b):
            return f'{nm} {self.slot_name.get(args[0], hex(args[0]))}'
        if op == 0x2f:
            return f'{nm} {self.strings[args[0]]!r}' if args[0] < len(self.strings) else f'{nm} #{args[0]}'
        if op in (0x29, 0x2c, 0x2e):
            a = args[0]
            return f'{nm} ' + (', '.join(hex(x) for x in a) if isinstance(a, list) else hex(a))
        return nm + ('' if not args else ' ' + ' '.join(str(a) if isinstance(a, float) else hex(a) for a in args))

    def live_calls(self):
        """{function name: [(offset, callee, args)]} and the set of functions that can run."""
        funcs = self.functions()
        body = {n: list(calls(self, a, e)) for n, a, e in funcs}
        graph = {n: [c for _, c, _ in cl] for n, cl in body.items()}
        return body, live_functions(self, funcs, graph)


# ---- call extraction (used by build_scripts.py and placement_ids.py)
BINOPS = {0x04, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x0e, 0x0f}
GENERIC = {'script_main', 'change_status', 'collision_create', 'item_interact', 'set_mujina_against'}  # not names


def calls(s, a, e):
    """yield (offset, callee, constant args) for each call in s[a:e]; non-constant args are strings."""
    stack = [[]]
    for p, op, args in s.disasm(a, e):
        top = stack[-1]
        if op == 0x03:
            stack.append([])
        elif op == 0x29:
            top.append(args[0])
        elif op == 0x2c:
            top.append(tuple(args[0]))
        elif op == 0x2d:
            top.append(round(args[0], 3))
        elif op == 0x2e:
            top.append('vec')
        elif op == 0x2f:
            top.append(s.strings[args[0]] if args[0] < len(s.strings) else '#str')
        elif op in (0x15, 0x16):
            top.append(op == 0x15)
        elif op == 0x3e:
            top.append('var')
        elif op in BINOPS and len(top) >= 2:
            top.pop()
            top[-1] = 'expr'
        elif op in (0x1b, 0x1f):
            name = s.slot_name.get(args[0], hex(args[0]))
            got = stack.pop() if len(stack) > 1 else []
            yield p, name, got
            stack[-1].append('ret')


def live_functions(s, funcs, graph):
    """Functions that can run: the script's own (not the Function:: library compiled into every script),
    functions named in strings (Script::Create), and everything they call."""
    roots = [n for n, _, _ in funcs if not n.startswith('Function::')] + [x for x in s.strings if x in graph]
    live, todo = set(), list(roots)
    while todo:
        n = todo.pop()
        if n not in live:
            live.add(n)
            todo += [c for c in graph.get(n, []) if c in graph]
    return live


if __name__ == '__main__':
    s = Script(open(sys.argv[1], 'rb').read())
    want = sys.argv[2] if len(sys.argv) > 2 else None
    print(s.version, len(s.syms), 'symbols', len(s.slots), 'slots', len(s.strings), 'strings')
    for name, a, e in s.functions():
        if want and want not in name:
            continue
        print(f'\n== {name}  [{a:#x}..{e:#x}]')
        for p, op, args in s.disasm(a, e):
            print(f'  {p:06x}  {s.text(op, args)}')
