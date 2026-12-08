"""Write data/resource_factories.csv: every resource the exe registers in code.

Each factory function calls RVA 0xE84450 with a resource number (edx) and up to five file keys on the stack
([rsp+20h..40h], 0xFFFF = none), then RVA 0xE84670 loads those keys through the key lookup (RVA 0xFA3220).
Found while tracing helmet model loads (2026-12-07); what the resource numbers stand for is not known yet.

usage: python tools/list_factories.py
"""
import csv
import os
import re
import struct

import capstone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = 'D:/ClaudeAiResources/GhidraProjects/Nioh1/input/nioh_dump.exe'
REGISTER = 0xE84450
SLOTS = ('0x20', '0x28', '0x30', '0x38', '0x40')


def main():
    exe = open(EXE, 'rb').read()
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    rows = []
    for m in re.finditer(rb'\xE8', exe[0x1000:0x1400000]):
        p = m.start() + 0x1000
        if p + 5 + struct.unpack_from('<i', exe, p + 1)[0] != REGISTER:
            continue
        ins = None
        for back in range(60, 100):   # find a decode that lands exactly on the call
            d = list(md.disasm(exe[p - back:p + 5], p - back))
            if d and d[-1].address == p:
                ins = d
                break
        if not ins:
            continue
        st = {}
        for i in ins[:-1]:
            mm = re.match(r'mov (edx|dword ptr \[rsp \+ (0x[0-9a-f]+)\]), (0x[0-9a-f]+)$', f'{i.mnemonic} {i.op_str}')
            if mm:
                st[mm.group(2) or 'edx'] = int(mm.group(3), 16)
        keys = [st.get(o) for o in SLOTS]
        rows.append([f'{p:#x}', f'{st["edx"]:#x}' if 'edx' in st else ''] +
                    [f'{k:#x}' if k is not None and k != 0xFFFF else '' for k in keys])
    path = os.path.join(ROOT, 'data', 'resource_factories.csv')
    with open(path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['call_rva', 'resource', 'key1', 'key2', 'key3', 'key4', 'key5'])
        w.writerows(rows)
    print(path, len(rows))


if __name__ == '__main__':
    main()
