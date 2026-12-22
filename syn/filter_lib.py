"""filter_lib.py -- drop cells ABC's mapper can't emit (multi-output adders,
low-power/probe/clock-gate specials) from the sky130 liberty file."""
import re, sys
src, dst = sys.argv[1], sys.argv[2]
DROP = re.compile(r'sky130_fd_sc_hd__(fa|fah|fahcin|fahcon|ha|lpflow|probe|dlclkp|sdlclkp|macro|conb|tap|decap|fill|diode)')
txt = open(src).read()
out, i, n_drop = [], 0, 0
for m in re.finditer(r'\n\s*cell\s*\(\s*"?([\w]+)"?\s*\)\s*\{', txt):
    pass
pos = 0
pat = re.compile(r'\n(\s*)cell\s*\(\s*"?([\w]+)"?\s*\)\s*\{')
while True:
    m = pat.search(txt, pos)
    if not m:
        out.append(txt[pos:]); break
    # find matching brace
    depth, j = 0, m.end() - 1
    while True:
        c = txt[j]
        if c == '{': depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0: break
        j += 1
    if DROP.match(m.group(2)):
        out.append(txt[pos:m.start()]); n_drop += 1
    else:
        out.append(txt[pos:j + 1])
    pos = j + 1
open(dst, 'w').write(''.join(out))
print(f'dropped {n_drop} cells')
