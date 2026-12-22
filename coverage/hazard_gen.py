"""Random programs that also use a register as an address right after ADDI wrote it."""
from gen_random import Gen

class HazardGen(Gen):
    def rand_op(self, flags_ok=True):
        r = self.r
        if r.random() > 0.1:
            return super().rand_op(flags_ok)
        a = r.randrange(25)
        self.code.append(('ADDI', a, 31, 8 * r.randrange(32)))
        self.code.append(('LDUR', r.randrange(25), a, 0))
