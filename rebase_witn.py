#!/usr/bin/env python3
# ============================================================
#  War in the North - Mod Tools
#  Author:  Imyala
#  Version: 1.3
#  Licensed under MIT. Copyright (c) 2026 Imyala.
#  Keep this header intact in forks and redistributions.
# ============================================================
"""
War in the North (Legacy Edition) - carry engine addresses to a new game build
=============================================================================

Steam replaces witn.exe on every game update and every hard-coded RVA in
Bring Your Own Hero moves.  This tool maps the whole address table of a KNOWN
build (BUILDS in witn_byoh.py) onto a NEW stock witn.exe and prints a
ready-to-paste BUILDS entry, telling you for every function whether its body
is still instruction-for-instruction identical (only its address moved) or
has actually changed (go and read it before trusting the mod on it).

How it works: both executables are disassembled with objdump; every
instruction is normalised (rel32 call/jmp targets, RIP-relative operands and
image-base-relative displacements become placeholders), and a function is
found in the new build by the unique match of its normalised opening
sequence.  A DATA address is carried over by mapping the instructions that
reference it and reading their new targets (majority vote).

    python rebase_witn.py --old witn.exe.original.build-1784922545 --new witn.exe

Needs objdump on PATH (binutils - MSYS2 / WSL / mingw; llvm-objdump works
with --objdump llvm-objdump).  Both inputs must be STOCK executables (no
.wsave / .byoh section); the widescreen mod's --revert or Steam's "Verify
integrity" gives you one.
"""
__author__ = 'Imyala'
__license__ = 'MIT'
__credits__ = ['Imyala']

import argparse, bisect, collections, os, re, shutil, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from witn_byoh import BUILDS      # noqa: E402

BASE = 0x140000000
LINE = re.compile(r'^\s*([0-9a-f]+):\t([0-9a-f ]+)\t(.*)$')
ADDR = re.compile(r'0x14[0-9a-f]{7}')
RIP = re.compile(r'\[rip[+-]0x[0-9a-f]+\]')
BIG = re.compile(r'\+0x[0-9a-f]{5,}\]')          # image-base-relative tables


def pe_info(path):
    d = open(path, 'rb').read()
    pe = struct.unpack_from('<I', d, 0x3C)[0]
    ts = struct.unpack_from('<I', d, pe + 8)[0]
    nsec = struct.unpack_from('<H', d, pe + 6)[0]
    optsz = struct.unpack_from('<H', d, pe + 20)[0]
    opt = pe + 24
    secs = {}
    for i in range(nsec):
        e = opt + optsz + i * 40
        name = d[e:e + 8].rstrip(b'\0').decode()
        vs, va, rs, rp = struct.unpack_from('<IIII', d, e + 8)
        secs[name] = (vs, va, rs, rp)
    rva, size = struct.unpack_from('<II', d, opt + 112 + 3 * 8)
    def r2o(r):
        for vs, va, rs, rp in secs.values():
            if va <= r < va + max(vs, rs):
                return rp + r - va
    pdata = []
    off = r2o(rva)
    for i in range(size // 12):
        s, e, u = struct.unpack_from('<III', d, off + i * 12)
        if s:
            pdata.append((BASE + s, BASE + e))
    pdata.sort()
    return d, ts, secs, pdata, r2o


class Dis:
    def __init__(self, exe, objdump):
        self.d, self.ts, self.secs, self.pdata, self.r2o = pe_info(exe)
        if any(n in self.secs for n in ('.wsave', '.byoh')):
            raise SystemExit(f'{exe} is not a stock executable (it carries a mod section)')
        txt = subprocess.run([objdump, '-d', '-M', 'intel', '-j', '.text', exe],
                             capture_output=True, text=True, errors='replace', check=True).stdout
        self.addrs, self.norm, self.refs, self.tgt = [], [], collections.defaultdict(list), {}
        for ln in txt.splitlines():
            m = LINE.match(ln)
            if not m or not m.group(3).strip():
                continue
            a = int(m.group(1), 16)
            t = m.group(3)
            if '#' in t:
                try:
                    tg = int(t.split('#')[1].strip().split()[0], 16)
                    self.tgt[a] = tg
                    self.refs[tg].append(a)
                except ValueError:
                    pass
            n = t.split('#')[0].strip()
            n = RIP.sub('[rip+X]', n)
            n = ADDR.sub('T', n)
            n = BIG.sub('+BIG]', n)
            self.addrs.append(a)
            self.norm.append(re.sub(r'\s+', ' ', n))
        self.index = {a: i for i, a in enumerate(self.addrs)}
        self.pstarts = [s for s, e in self.pdata]

    def func_of(self, a):
        i = bisect.bisect_right(self.pstarts, a) - 1
        if i >= 0 and self.pdata[i][0] <= a < self.pdata[i][1]:
            return self.pdata[i]
        return None

    def u64(self, rva):
        return struct.unpack_from('<Q', self.d, self.r2o(rva))[0]


def find_seq(D, seq):
    first, n, hits = seq[0], len(seq), []
    for i, s in enumerate(D.norm):
        if s == first and D.norm[i:i + n] == seq:
            hits.append(i)
            if len(hits) > 50:
                break
    return hits


class Mapper:
    def __init__(self, old, new):
        self.old, self.new, self.cache = old, new, {}

    def map_func(self, start):
        if start in self.cache:
            return self.cache[start]
        i0 = self.old.index[start]
        for n in (8, 16, 32, 64, 128, 256):
            hits = find_seq(self.new, self.old.norm[i0:i0 + n])
            if len(hits) == 1:
                self.cache[start] = self.new.addrs[hits[0]]
                return self.cache[start]
            if not hits:
                raise LookupError(f'0x{start:x}: no match ({n}-instruction signature)')
        raise LookupError(f'0x{start:x}: ambiguous ({len(hits)} matches)')

    def map_code(self, a):
        f = self.old.func_of(a)
        if not f or f[0] == a:
            return self.map_func(a)
        ns = self.map_func(f[0])
        ni = self.new.index[ns] + (self.old.index[a] - self.old.index[f[0]])
        if self.new.norm[ni] != self.old.norm[self.old.index[a]]:
            seq = self.old.norm[self.old.index[a]:self.old.index[a] + 6]
            hits = [h for h in find_seq(self.new, seq) if abs(h - ni) < 400]
            if len(hits) != 1:
                raise LookupError(f'0x{a:x}: cannot align inside 0x{f[0]:x}')
            ni = hits[0]
        return self.new.addrs[ni]

    def map_data(self, a, maxrefs=8):
        votes = collections.Counter()
        for r in self.old.refs.get(a, [])[:maxrefs]:
            try:
                t = self.new.tgt.get(self.map_code(r))
                if t is not None:
                    votes[t] += 1
            except LookupError:
                pass
        if not votes:
            raise LookupError(f'0x{a:x}: no mappable reference')
        t, v = votes.most_common(1)[0]
        return t, v, sum(votes.values())

    def identical(self, o, n, o_end=None):
        """normalised bodies equal?  Uses .pdata extents unless o_end given."""
        if o_end is None:
            fo, fn = self.old.func_of(o), self.new.func_of(n)
            if not fo or not fn:
                return None
            so = self.old.norm[self.old.index[fo[0]]:self.old.index.get(fo[1], None)]
            sn = self.new.norm[self.new.index[fn[0]]:self.new.index.get(fn[1], None)]
        else:
            so = self.old.norm[self.old.index[o]:self.old.index.get(o_end, None)]
            sn = self.new.norm[self.new.index[n]:self.new.index.get(n + (o_end - o), None)]
        return so == sn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--old', required=True, help='stock witn.exe of a build already in BUILDS')
    ap.add_argument('--new', required=True, help='stock witn.exe of the new game build')
    ap.add_argument('--objdump', default=shutil.which('objdump') or shutil.which('llvm-objdump'))
    a = ap.parse_args()
    if not a.objdump:
        raise SystemExit('objdump not found - install binutils (MSYS2/WSL) or pass --objdump')
    old = Dis(a.old, a.objdump)
    new = Dis(a.new, a.objdump)
    src = BUILDS.get(old.ts)
    if src is None or src['text_vsize'] != old.secs['.text'][0]:
        raise SystemExit(f'--old is not a build witn_byoh.py knows (timestamp {old.ts})')
    if new.ts in BUILDS and BUILDS[new.ts]['text_vsize'] == new.secs['.text'][0]:
        print(f'note: --new is already in BUILDS ({BUILDS[new.ts]["name"]}); re-deriving anyway')
    M = Mapper(old, new)
    print(f'old: {src["name"]}   new: PE timestamp {new.ts}, .text 0x{new.secs[".text"][0]:x}')
    eng, notes, bad = {}, [], 0
    for k, rva in src['eng'].items():
        o = BASE + rva
        try:
            if o < BASE + old.secs['.rdata'][1]:              # code
                n = M.map_code(o)
                same = M.identical(o, n)
                st = {True: 'identical', False: 'CHANGED - read it', None: 'no .pdata extent (leaf) - mapped by signature'}[same]
                if same is False:
                    bad += 1
            else:                                              # data
                n, v, tot = M.map_data(o)
                st = f'data, {v}/{tot} referencing sites agree'
            eng[k] = n - BASE
            notes.append(f'{k:20s} 0x{rva:07x} -> 0x{n - BASE:07x}  {st}')
        except LookupError as e:
            bad += 1
            notes.append(f'{k:20s} 0x{rva:07x} -> FAILED: {e}')
    sf = []
    for lo, hi in src['store_funcs']:
        try:
            nlo = M.map_code(BASE + lo)
            d = nlo - (BASE + lo)
            same = M.identical(BASE + lo, nlo, BASE + hi)
            if same is False:
                bad += 1
            sf.append((nlo - BASE, hi + d))
            notes.append(f'store 0x{lo:x}-0x{hi:x} -> 0x{nlo - BASE:x}-0x{hi + d:x}  '
                         f'{"identical" if same else "CHANGED - re-derive the extent by hand"}')
        except LookupError as e:
            bad += 1
            notes.append(f'store 0x{lo:x}-0x{hi:x} -> FAILED: {e}')
    # vtable sanity
    for name, slots in (('streamprop_vtable', 8), ('msg_vtable_base', 83)):
        if name in eng:
            mism = 0
            for s in range(slots):
                vo, vn = old.u64(src['eng'][name] + 8 * s), new.u64(eng[name] + 8 * s)
                try:
                    if M.map_code(vo) != vn:
                        mism += 1
                except LookupError:
                    pass
            notes.append(f'{name}: {mism} of {slots} slots disagree with the mapping'
                         + ('' if mism == 0 else '  <-- CHECK'))
            bad += mism
    print('\n'.join('  ' + n for n in notes))
    print()
    print('# ---- paste into BUILDS in witn_byoh.py --------------------------------')
    print(f'    {new.ts}: {{')
    print(f"        'name': 'NEW BUILD (linked PE timestamp {new.ts}) - name it',")
    print(f"        'text_vsize': 0x{new.secs['.text'][0]:x},")
    print("        'eng': {")
    for k, v in eng.items():
        print(f"            {repr(k) + ':':<22s} 0x{v:07x},")
    print('        },')
    print("        'store_funcs': [")
    for lo, hi in sf:
        print(f'            (0x{lo:x}, 0x{hi:x}),')
    print('        ],')
    print('    },')
    print()
    if bad:
        print(f'{bad} entries need a human: do not ship the table until each CHANGED/FAILED '
              f'line has been read in a disassembler.')
    else:
        print('every entry mapped and every function body is unchanged - the table is safe '
              'to add.  verify_build() in witn_byoh.py will still cross-check it at install.')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
