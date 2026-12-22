"""gen_random.py -- constrained-random program generator.

Constraints (keep programs legal & terminating):
  * no branch in a delay slot; delay slots get a random non-branch op
  * forward branches only, except bounded loops (X26 counter, X25 bound)
  * leaf functions placed after HALT, called with BL, return with BR X30
  * memory via base X31 (0..248) or X27 (=256, -256..248), 8-byte aligned
Bias knobs: dependency distance 1-3 (hazard density), load-use pairs,
flag-set immediately before B.LT, LDUR X30 immediately before BR X30.
"""
import random
from armasm import enc, NOP, HALT

POOL = list(range(0, 25)) + [28, 29]      # random destinations
RES_BASE, RES_CNT, RES_BOUND, LR = 27, 26, 25, 30


class Gen:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.code = []            # list of [op, args...] or ('LABEL', name)
        self.recent = []
        self.nlab = 0

    def lab(self):
        self.nlab += 1; return f'L{self.nlab}'

    def src(self):
        r = self.r
        if self.recent and r.random() < 0.65:
            return r.choice(self.recent[-3:])
        return r.choice(POOL + [31])

    def dst(self):
        d = 31 if self.r.random() < 0.05 else self.r.choice(POOL)
        self.recent.append(d); self.recent = self.recent[-4:]
        return d

    def memref(self):
        r = self.r
        if r.random() < 0.5:
            return 31, 8 * r.randrange(0, 32)
        return RES_BASE, 8 * r.randrange(-32, 32)

    def rand_op(self, flags_ok=True):
        r = self.r
        k = r.random()
        if k < 0.30:
            n = self.src(); self.code.append(('ADDI', self.dst(), n, r.choice([0, 1, 2, 7, 255, 4095, r.randrange(4096)])))
        elif k < 0.55 and flags_ok:
            n, m = self.src(), self.src()
            self.code.append((r.choice(['ADDS', 'SUBS']), self.dst(), n, m))
        elif k < 0.78:
            b, off = self.memref(); self.code.append(('LDUR', self.dst(), b, off))
            if r.random() < 0.5:                 # immediate consumer -> load-use
                d = self.recent[-1]
                self.code.append(('ADDI', self.dst(), d, 1) if r.random() < 0.5 or not flags_ok
                                 else ('SUBS', self.dst(), d, self.src()))
        else:
            b, off = self.memref(); self.code.append(('STUR', self.src(), b, off))

    def slot(self):
        self.rand_op()

    def fwd_branch(self):
        r = self.r
        t = r.random()
        L = self.lab()
        if t < 0.35:
            if r.random() < 0.5:
                self.code.append(('SUBS', 31, self.src(), self.src()))
            if r.random() < 0.3:
                self.rand_op(flags_ok=False)
            self.code.append(('B.LT', L))
        elif t < 0.75:
            reg = self.src()
            if r.random() < 0.3:
                self.code.append(('ADDI', reg if reg != 31 else 0, 31, 0))
                reg = reg if reg != 31 else 0
            self.code.append(('CBZ', reg, L))
        else:
            self.code.append(('B', L))
        self.slot()
        for _ in range(r.randrange(0, 5)):
            self.rand_op()
        self.code.append(('LABEL', L))

    def loop(self):
        r = self.r
        self.code.append(('ADDI', RES_CNT, 31, 0))
        L = self.lab(); self.code.append(('LABEL', L))
        for _ in range(r.randrange(2, 8)):
            if r.random() < 0.2: self.fwd_branch()
            else: self.rand_op()
        self.code.append(('ADDI', RES_CNT, RES_CNT, 1))
        self.code.append(('SUBS', 31, RES_CNT, RES_BOUND))
        if r.random() < 0.3: self.rand_op(flags_ok=False)
        self.code.append(('B.LT', L))
        self.slot()

    def call(self, fname):
        self.code.append(('BL', fname)); self.slot()

    def function(self, fname):
        r = self.r
        self.code.append(('LABEL', fname))
        for _ in range(r.randrange(1, 6)):
            self.rand_op()
        if r.random() < 0.5:   # spill/fill LR, then return through a load-use on BR
            off = 8 * r.randrange(0, 32)
            self.code.append(('STUR', LR, 31, off))
            self.code.append(('LDUR', LR, 31, off))
        self.code.append(('BR', LR)); self.slot()

    def program(self):
        r = self.r
        for i in POOL:
            self.code.append(('ADDI', i, 31, r.choice([0, 1, 5, 100, 4095, r.randrange(4096)])))
        self.code.append(('SUBS', 1, 31, 2))        # a negative value
        self.code.append(('ADDI', RES_BASE, 31, 256))
        self.code.append(('ADDI', RES_BOUND, 31, r.randrange(1, 5)))
        nfun = r.randrange(1, 3)
        for _ in range(r.randrange(10, 16)):
            k = r.random()
            if k < 0.35:
                for _ in range(r.randrange(2, 7)): self.rand_op()
            elif k < 0.65: self.fwd_branch()
            elif k < 0.85: self.loop()
            else: self.call(f'F{r.randrange(nfun)}')
        self.code.append(('HALTW',))     # B #0 (HALT) + its delay slot
        self.code.append(('NOPW',))
        for f in range(nfun):
            self.function(f'F{f}')
        return self.link()

    def link(self):
        labels, idx = {}, 0
        for c in self.code:
            if c[0] == 'LABEL': labels[c[1]] = idx
            else: idx += 1
        out = []
        for c in self.code:
            op = c[0]
            if op == 'LABEL': continue
            i = len(out)
            if op == 'HALTW': out.append(HALT)
            elif op == 'NOPW': out.append(NOP)
            elif op in ('B', 'BL', 'B.LT'): out.append(enc(op, labels[c[1]] - i))
            elif op == 'CBZ': out.append(enc(op, c[1], labels[c[2]] - i))
            else: out.append(enc(*c))
        return out


def gen_program(seed):
    for attempt in range(20):
        w = Gen(seed * 100 + attempt).program()
        if len(w) <= 256:
            return w
    raise RuntimeError('program too long')


if __name__ == '__main__':
    import sys
    from armasm import dis
    for i, w in enumerate(gen_program(int(sys.argv[1]) if len(sys.argv) > 1 else 1)):
        print(f'{4*i:4d}: {w:08x}  {dis(w)}')
