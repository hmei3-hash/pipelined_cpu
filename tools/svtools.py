"""Finds the newer Verilator (5.054, for covergroups) that get_verilator.sh installs."""
import os, sys
ENV = os.environ.get('SV_ENV', os.path.expanduser('~/.cache/sv-tools/root/envs/sv'))
def verilator_env():
    vl = os.path.join(ENV, 'bin', 'verilator')
    if not os.path.exists(vl): sys.exit('needs the newer Verilator. First: tools/get_verilator.sh')
    e = dict(os.environ); e['PATH'] = os.path.join(ENV, 'bin') + ':' + e['PATH']
    e.pop('VERILATOR_ROOT', None)
    # use the environment's own compiler
    e['CXX'] = e['LINK'] = os.path.join(ENV, 'bin', 'x86_64-conda-linux-gnu-g++')
    e['MAKEFLAGS'] = ' '.join(f'{k}={e["CXX"]}' for k in ('CXX', 'LINK'))
    e['OBJCACHE'] = 'ccache'          # rebuilds only what changed
    e['CCACHE_DIR'] = os.path.expanduser('~/.cache/sv-tools/ccache')
    return e, vl
