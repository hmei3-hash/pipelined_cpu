"""armasm.py -- tiny assembler / disassembler for the EE469 LEGv8 subset.

Text syntax (one per line, '//' comments, labels end with ':'):
    ADDI Xd, Xn, #imm12     ADDS Xd, Xn, Xm     SUBS Xd, Xn, Xm
    LDUR Xt, [Xn, #imm9]    STUR Xt, [Xn, #imm9]
    B label   BL label   BR Xt   CBZ Xt, label   B.LT label   NOP
Course ISA quirks: 1 branch delay slot, BL link = PC+4, BR/CBZ register in bits[4:0].
"""
import re

NOP = 0x910003FF
HALT = 0x14000000
M64 = (1 << 64) - 1


def sx(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


def enc(op, *a):
    if op == 'ADDI':
        d, n, imm = a; return (0b1001000100 << 22) | ((imm & 0xFFF) << 10) | (n << 5) | d
    if op in ('ADDS', 'SUBS'):
        d, n, m = a
        opc = 0b10101011000 if op == 'ADDS' else 0b11101011000
        return (opc << 21) | (m << 16) | (n << 5) | d
    if op in ('LDUR', 'STUR'):
        t, n, imm = a
        opc = 0b11111000010 if op == 'LDUR' else 0b11111000000
        return (opc << 21) | ((imm & 0x1FF) << 12) | (n << 5) | t
    if op in ('B', 'BL'):
        (off,) = a
        return ((0b000101 if op == 'B' else 0b100101) << 26) | (off & 0x3FFFFFF)
    if op == 'BR':
        (t,) = a; return (0b11010110000 << 21) | t
    if op == 'CBZ':
        t, off = a; return (0b10110100 << 24) | ((off & 0x7FFFF) << 5) | t
    if op == 'B.LT':
        (off,) = a; return (0b01010100 << 24) | ((off & 0x7FFFF) << 5) | 0b01011
    if op == 'NOP':
        return NOP
    raise ValueError(op)


def dec(w):
    """Return (op, fields dict). Unknown encodings decode as 'NOP' (no effect)."""
    f = dict(d=w & 31, n=(w >> 5) & 31, m=(w >> 16) & 31)
    if (w >> 22) == 0b1001000100: return 'ADDI', dict(f, imm=(w >> 10) & 0xFFF)
    t = w >> 21
    if t == 0b10101011000: return 'ADDS', f
    if t == 0b11101011000: return 'SUBS', f
    if t == 0b11111000010: return 'LDUR', dict(f, imm=sx(w >> 12, 9))
    if t == 0b11111000000: return 'STUR', dict(f, imm=sx(w >> 12, 9))
    if t == 0b11010110000: return 'BR', f
    if (w >> 26) == 0b000101: return 'B', dict(f, off=sx(w, 26))
    if (w >> 26) == 0b100101: return 'BL', dict(f, off=sx(w, 26))
    if (w >> 24) == 0b10110100: return 'CBZ', dict(f, off=sx(w >> 5, 19))
    if (w >> 24) == 0b01010100 and (w & 31) == 0b01011: return 'B.LT', dict(f, off=sx(w >> 5, 19))
    return 'NOP', f


BRANCHES = ('B', 'BL', 'BR', 'CBZ', 'B.LT')


def is_branch(w):
    return dec(w)[0] in BRANCHES


def dis(w):
    op, f = dec(w)
    if w == NOP: return 'NOP'
    if op == 'ADDI': return f"ADDI X{f['d']}, X{f['n']}, #{f['imm']}"
    if op in ('ADDS', 'SUBS'): return f"{op} X{f['d']}, X{f['n']}, X{f['m']}"
    if op in ('LDUR', 'STUR'): return f"{op} X{f['d']}, [X{f['n']}, #{f['imm']}]"
    if op in ('B', 'BL', 'B.LT'): return f"{op} {f['off']:+d}"
    if op == 'CBZ': return f"CBZ X{f['d']}, {f['off']:+d}"
    if op == 'BR': return f"BR X{f['d']}"
    return f'.word {w:08x}'


def load_arm(path):
    """Load a course .arm file ($readmemb format with '_' separators)."""
    words = []
    for line in open(path, encoding='latin-1'):
        s = line.split('//')[0].strip().replace('_', '').replace(' ', '')
        if s and set(s) <= {'0', '1'}:
            assert len(s) == 32, (path, line)
            words.append(int(s, 2))
    return words


def write_hex(words, path):
    with open(path, 'w') as fh:
        for w in words:
            fh.write(f'{w:08x}\n')


_reg = lambda s: int(s.strip().upper().lstrip('X'))
_imm = lambda s: int(s.strip().lstrip('#'), 0)


def assemble(text):
    lines, labels = [], {}
    for raw in text.splitlines():
        s = raw.split('//')[0].strip()
        if not s: continue
        while ':' in s:
            lab, s = s.split(':', 1)
            labels[lab.strip()] = len(lines)
            s = s.strip()
        if s: lines.append(s)
    out = []
    for i, s in enumerate(lines):
        op, _, rest = s.partition(' ')
        op = op.upper()
        args = [x for x in re.split(r'[,\[\]\s]+', rest) if x]
        rel = lambda lab: labels[lab] - i
        if op == 'NOP': out.append(NOP)
        elif op == 'ADDI': out.append(enc(op, _reg(args[0]), _reg(args[1]), _imm(args[2])))
        elif op in ('ADDS', 'SUBS'): out.append(enc(op, _reg(args[0]), _reg(args[1]), _reg(args[2])))
        elif op in ('LDUR', 'STUR'): out.append(enc(op, _reg(args[0]), _reg(args[1]), _imm(args[2])))
        elif op == 'B' and args[0].startswith('#'): out.append(enc(op, _imm(args[0])))
        elif op in ('B', 'BL', 'B.LT'): out.append(enc(op, rel(args[0])))
        elif op == 'BR': out.append(enc(op, _reg(args[0])))
        elif op == 'CBZ': out.append(enc(op, _reg(args[0]), rel(args[1])))
        else: raise ValueError(s)
    return out


def strip_loaduse_nops(words, addr_fixups=()):
    """Remove compiler load-use NOPs (a NOP directly after an LDUR that is not a
    delay slot), re-linking PC-relative offsets. `addr_fixups` lists indices of
    ADDI instructions that materialise absolute code addresses (for BR)."""
    keep = []
    for i, w in enumerate(words):
        prev = words[i - 1] if i else None
        in_slot = prev is not None and is_branch(prev)
        if w == NOP and prev is not None and dec(prev)[0] == 'LDUR' and not in_slot:
            continue
        keep.append(i)
    newidx = {old: new for new, old in enumerate(keep)}

    def remap(old):
        # target may be a removed NOP: point at the next kept instruction
        while old not in newidx: old += 1
        return newidx[old]

    out = []
    for new, old in enumerate(keep):
        w = words[old]
        op, f = dec(w)
        if op in ('B', 'BL', 'B.LT', 'CBZ'):
            off = remap(old + f['off']) - new
            w = enc(op, off) if op != 'CBZ' else enc(op, f['d'], off)
        elif op == 'ADDI' and old in addr_fixups:
            w = enc('ADDI', f['d'], f['n'], 4 * remap(f['imm'] // 4))
        out.append(w)
    return out
