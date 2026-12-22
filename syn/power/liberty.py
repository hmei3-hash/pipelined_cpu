"""liberty.py -- minimal Liberty parser for power estimation and cell-model generation.

Parses groups `name (args) { ... }`, simple attributes `key : value ;` and
complex attributes `key (args) ;`. Only what the power flow needs is interpreted:
cell area / leakage, pin direction / capacitance / function, internal_power
tables (1-D input-pin tables, 2-D output tables), and ff groups.
"""
import re, bisect, pickle, os


class Group:
    __slots__ = ('kind', 'args', 'attrs', 'subs')

    def __init__(self, kind, args):
        self.kind, self.args, self.attrs, self.subs = kind, args, {}, []

    def find(self, kind):
        return [g for g in self.subs if g.kind == kind]


_TOK = re.compile(r'\s*(?:(/\*.*?\*/)|("(?:[^"\\]|\\.)*")|([{}();:,])|(\\\n)|([^\s{}();:,"]+))', re.S)


def _tokens(text):
    for m in _TOK.finditer(text):
        if m.group(1) or m.group(4):
            continue
        yield m.group(2) or m.group(3) or m.group(5)


def parse(text):
    toks = list(_tokens(text))
    root = Group('root', [])
    stack = [root]
    i, n = 0, len(toks)
    while i < n:
        t = toks[i]
        if t == '}':
            stack.pop(); i += 1; continue
        name = t
        nxt = toks[i + 1] if i + 1 < n else None
        if nxt == ':':                      # simple attribute
            j = i + 2; val = []
            while toks[j] != ';':
                val.append(toks[j]); j += 1
            stack[-1].attrs[name] = ' '.join(val).strip('"')
            i = j + 1
        elif nxt == '(':
            j = i + 2; args = []
            while toks[j] != ')':
                if toks[j] != ',':
                    args.append(toks[j].strip('"'))
                j += 1
            j += 1
            if j < n and toks[j] == '{':
                g = Group(name, args)
                stack[-1].subs.append(g); stack.append(g)
                i = j + 1
            else:                           # complex attribute
                stack[-1].attrs.setdefault(name, []).append(args)
                i = j + 1 if j < n and toks[j] == ';' else j
        else:
            i += 1
    return root


def _floats(argstr):
    return [float(x) for x in argstr.replace('\\', '').split(',') if x.strip()]


class Table:
    """1-D or 2-D lookup table with clamped bilinear interpolation."""

    def __init__(self, g):
        a = g.attrs
        self.i1 = _floats(a['index_1'][0][0]) if 'index_1' in a else [0.0]
        self.i2 = _floats(a['index_2'][0][0]) if 'index_2' in a else None
        rows = [_floats(r) for r in a['values'][0]]
        self.v = rows

    @staticmethod
    def _pos(idx, x):
        if len(idx) == 1: return 0, 0, 0.0
        x = min(max(x, idx[0]), idx[-1])
        k = min(max(bisect.bisect_right(idx, x) - 1, 0), len(idx) - 2)
        return k, k + 1, (x - idx[k]) / (idx[k + 1] - idx[k])

    def at(self, x1, x2=0.0):
        a0, a1, fa = self._pos(self.i1, x1)
        if self.i2 is None:
            row = self.v[0]
            return row[a0] * (1 - fa) + row[a1] * fa
        b0, b1, fb = self._pos(self.i2, x2)
        v = self.v
        top = v[a0][b0] * (1 - fb) + v[a0][b1] * fb
        bot = v[a1][b0] * (1 - fb) + v[a1][b1] * fb
        return top * (1 - fa) + bot * fa


class Cell:
    def __init__(self, g):
        self.name = g.args[0]
        self.area = float(g.attrs.get('area', 0))
        self.leak_nw = float(g.attrs.get('cell_leakage_power', 0))
        self.pins = {}
        for p in g.find('pin'):
            pa = p.attrs
            d = dict(dir=pa.get('direction'), cap=float(pa.get('capacitance', 0)),
                     func=pa.get('function'), clock=pa.get('clock') == 'true', ip=[])
            for ip in p.find('internal_power'):
                rp = ip.attrs.get('related_pin')
                rise = [Table(t) for t in ip.find('rise_power')]
                fall = [Table(t) for t in ip.find('fall_power')]
                d['ip'].append((rp, rise[0] if rise else None, fall[0] if fall else None))
            self.pins[p.args[0]] = d
        ffs = g.find('ff')
        self.ff = None
        if ffs:
            fa = ffs[0].attrs
            self.ff = dict(state=ffs[0].args[0], clocked_on=fa.get('clocked_on'),
                           next_state=fa.get('next_state'), clear=fa.get('clear'),
                           preset=fa.get('preset'))

    # energy per transition (pJ); average of rise and fall so the CV^2 split in
    # sky130's output tables cancels and only internal energy remains
    def out_internal(self, pin, slew, cload):
        vals = []
        for rp, r, f in self.pins[pin]['ip']:
            e = [t.at(slew, cload) for t in (r, f) if t is not None]
            if e: vals.append(sum(e) / len(e))
        return sum(vals) / len(vals) if vals else 0.0

    def in_internal(self, pin, slew):
        vals = []
        for rp, r, f in self.pins[pin]['ip']:
            e = [t.at(slew) for t in (r, f) if t is not None]
            if e: vals.append(sum(e) / len(e))
        return sum(vals) / len(vals) if vals else 0.0


def load(path, cache=True):
    pk = path + '.pkl'
    if cache and os.path.exists(pk) and os.path.getmtime(pk) > os.path.getmtime(path):
        return pickle.load(open(pk, 'rb'))
    root = parse(open(path).read())
    lib = root.subs[0]
    cells = {c.args[0]: Cell(c) for c in lib.find('cell')}
    if cache:
        pickle.dump(cells, open(pk, 'wb'))
    return cells


# ---------------------------------------------------------------------------
# Verilog model generation (functional, zero delay, with per-cell toggle counter)
# ---------------------------------------------------------------------------
def _vexpr(f):
    """Liberty boolean function -> Verilog expression."""
    s = f.replace('!', '~')
    # implicit AND between adjacent operands: "A B" -> "A & B"
    s = re.sub(r'([A-Za-z0-9_\)])\s+(?=[A-Za-z0-9_\(~])', r'\1 & ', s)
    s = s.replace("'", '')   # postfix complement not used by sky130 hd functions
    return s


def verilog_model(c):
    ins = [p for p, d in c.pins.items() if d['dir'] == 'input']
    outs = [p for p, d in c.pins.items() if d['dir'] == 'output']
    ports = ', '.join([f'input {p}' for p in ins] + [f'output {p}' for p in outs])
    body = []
    if c.ff:
        ff = c.ff
        clk = ff['clocked_on']
        body.append(f'  reg {ff["state"]} = 1\'b0;')
        body.append(f'  always @(posedge {clk}) {ff["state"]} <= {_vexpr(ff["next_state"])};')
        for o in outs:
            fn = c.pins[o]['func'].replace(ff['state'], ff['state'])
            body.append(f'  assign {o} = {_vexpr(fn)};')
    else:
        for o in outs:
            body.append(f'  assign {o} = {_vexpr(c.pins[o]["func"])};')
    # toggle counter: settled value sampled once per cycle (zero-delay activity)
    o = outs[0]
    body.append('`ifdef TOGGLE_COUNT')
    body.append(f'  logic prev_ = 1\'b0; int unsigned tog_ = 0;')
    body.append(f'  always @(negedge tb_gls.clk) begin if ({o} !== prev_) tog_ <= tog_ + 1; prev_ <= {o}; end')
    body.append(f'  final $display("TOG %m %0d", tog_);')
    body.append('`endif')
    return f'module {c.name} ({ports});\n' + '\n'.join(body) + '\nendmodule\n'
