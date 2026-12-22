"""iss.py -- golden instruction-set simulator (architectural reference model).

Produces the same commit trace format as tb_top.sv so RTL can be checked
instruction-by-instruction at commit, plus final register/memory state.
"""
from armasm import dec, M64, HALT, BRANCHES, sx


class ISS:
    def __init__(self, words):
        self.imem = list(words) + [0x910003FF] * (256 - len(words))
        self.x = [0] * 32
        self.mem = [0] * 128
        self.N = self.Z = self.C = self.V = 0
        self.pc = 0
        self.trace = []

    def rd(self, r):
        return 0 if r == 31 else self.x[r]

    def wr(self, r, v):
        if r != 31:
            self.x[r] = v & M64
            return True
        return False

    def run(self, max_instr=200000):
        pending = None           # branch target to apply after the delay slot
        for _ in range(max_instr):
            pc = self.pc
            w = self.imem[pc // 4] if pc < 1024 else 0x910003FF
            op, f = dec(w)
            next_pc = pc + 4
            we, wd, st, sa, sdv = 0, 0, 0, 0, 0
            if op == 'ADDI':
                v = self.rd(f['n']) + f['imm']
                we = self.wr(f['d'], v); wd = v & M64
            elif op in ('ADDS', 'SUBS'):
                a, b = self.rd(f['n']), self.rd(f['m'])
                if op == 'ADDS':
                    full = a + b
                    r = full & M64
                    self.C = int(full > M64)
                    self.V = int((a >> 63) == (b >> 63) and (r >> 63) != (a >> 63))
                else:
                    r = (a - b) & M64
                    self.C = int(a >= b)
                    self.V = int((a >> 63) != (b >> 63) and (r >> 63) != (a >> 63))
                self.N, self.Z = r >> 63, int(r == 0)
                we = self.wr(f['d'], r); wd = r
            elif op in ('LDUR', 'STUR'):
                addr = (self.rd(f['n']) + f['imm']) & M64
                assert addr % 8 == 0 and addr < 1024, f'bad addr {addr:#x} at pc {pc:#x}'
                if op == 'LDUR':
                    v = self.mem[addr // 8]
                    we = self.wr(f['d'], v); wd = v
                else:
                    st, sa, sdv = 1, addr, self.rd(f['d'])
                    self.mem[addr // 8] = sdv
            elif op in BRANCHES:
                assert pending is None, f'branch in delay slot at pc {pc:#x}'
                taken, tgt = False, None
                if op in ('B', 'BL'):
                    taken, tgt = True, (pc + 4 * f['off']) & M64
                    if op == 'BL':
                        we = self.wr(30, pc + 4); wd = pc + 4
                elif op == 'BR':
                    taken, tgt = True, self.rd(f['d'])
                elif op == 'CBZ':
                    taken, tgt = self.rd(f['d']) == 0, (pc + 4 * f['off']) & M64
                elif op == 'B.LT':
                    taken, tgt = self.N != self.V, (pc + 4 * f['off']) & M64
                self.trace.append((pc, w, int(we), f['d'] if not op == 'BL' else 30, wd, 0, 0, 0))
                self.pc = pc + 4
                pending = tgt if taken else (pc + 8)
                if w == HALT:
                    return True
                continue
            rdn = f['d']
            self.trace.append((pc, w, int(we), rdn if we else 0, wd if we else 0, st, sa, sdv))
            if pending is not None:
                next_pc, pending = pending, None
            self.pc = next_pc
        return False

    def trace_lines(self):
        out = []
        for pc, w, we, rd, wd, st, sa, sd in self.trace:
            out.append(f'{pc:016x} {w:08x} {we} {rd if we else 0:02d} {wd if we else 0:016x} '
                       f'{st} {sa:016x} {sd:016x}')
        return out

    def state_lines(self):
        return [f'X{r} {self.x[r]:016x}' for r in range(31)] + \
               [f'M{m*8} {self.mem[m]:016x}' for m in range(128)]
