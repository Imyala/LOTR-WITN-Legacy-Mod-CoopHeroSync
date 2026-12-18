#!/usr/bin/env python3
# ============================================================
#  War in the North - Bring Your Own Hero
#  Author:  Imyala
#  Version: 1.12.3
#  Licensed under MIT. Copyright (c) 2026 Imyala.
#  Keep this header intact in forks and redistributions.
# ============================================================
"""
Bring Your Own Hero - build the delta that byoh-apply.exe carries
=================================================================

byoh-apply.exe is the installer for machines that cannot run Python (an
Android handheld running the game through Winlator or GameHub).  It holds,
for every game build witn_byoh.py knows, a DELTA from the stock witn.exe to
the patched one: a list of "copy N bytes from offset X of the stock file"
and "insert these bytes" steps.  The package therefore contains only the
mod's own bytes - the game's code is copied from the player's own file -
and the result is byte-for-byte what witn_byoh.py would have written.

    python make_delta.py --stock witn.exe.original [--stock other.exe ...]

For each stock exe this runs witn_byoh.py on a temporary copy, diffs the
two, checks the delta reproduces the patched file exactly, and writes
byoh/delta_data.c for build-apply.py.
"""
__author__ = 'Imyala'
__license__ = 'MIT'
__credits__ = ['Imyala']
import argparse, os, shutil, struct, subprocess, sys, tempfile, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from witn_byoh import PE, identify_build   # noqa: E402

OP_COPY, OP_INS = 1, 2
MIN_COPY = 16


def diff(stock, patched):
    """ops reproducing `patched` from `stock`: aligned compare over the
    common prefix, then the appended section with the exception table's
    entries matched back into the stock .pdata."""
    ops = []
    n = min(len(stock), len(patched))
    i = 0
    while i < n:
        if stock[i] == patched[i]:
            j = i
            while j < n and stock[j] == patched[j]:
                j += 1
            if j - i >= MIN_COPY:
                ops.append((OP_COPY, i, j - i))
            else:
                ops.append((OP_INS, patched[i:j]))
            i = j
        else:
            j = i
            while j < n and stock[j] != patched[j]:
                j += 1
            ops.append((OP_INS, patched[i:j]))
            i = j
    # the appended part: find the exception table if it lives there
    pe_s, pe_p = PE(bytearray(stock)), PE(bytearray(patched))
    rva, size = pe_p.datadir(3)
    tab_off = pe_p.rva2off(rva)
    srva, ssize = pe_s.datadir(3)
    s_off = pe_s.rva2off(srva)
    where = {bytes(stock[s_off + k:s_off + k + 12]): s_off + k for k in range(0, ssize, 12)}
    pos = len(stock)
    if tab_off is not None and tab_off >= len(stock):
        ops.append((OP_INS, patched[pos:tab_off]))
        pos = tab_off
        end = tab_off + size
        while pos < end:
            e = bytes(patched[pos:pos + 12])
            src = where.get(e)
            if src is None:
                ops.append((OP_INS, e)); pos += 12; continue
            k = 12
            while pos + k < end and where.get(bytes(patched[pos + k:pos + k + 12])) == src + k:
                k += 12
            ops.append((OP_COPY, src, k)); pos += k
    ops.append((OP_INS, patched[pos:]))
    # merge neighbouring inserts, drop empties
    out = []
    for op in ops:
        if op[0] == OP_INS and not op[1]:
            continue
        if op[0] == OP_INS and out and out[-1][0] == OP_INS:
            out[-1] = (OP_INS, out[-1][1] + op[1])
        else:
            out.append(op)
    return out


def apply(stock, ops):
    out = bytearray()
    for op in ops:
        if op[0] == OP_COPY:
            out += stock[op[1]:op[1] + op[2]]
        else:
            out += op[1]
    return bytes(out)


def encode(ops):
    b = bytearray()
    for op in ops:
        if op[0] == OP_COPY:
            b += struct.pack('<BII', OP_COPY, op[2], op[1])
        else:
            b += struct.pack('<BI', OP_INS, len(op[1])) + op[1]
    return bytes(b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--stock', action='append', required=True, help='a stock witn.exe (one per game build)')
    ap.add_argument('--out', default=os.path.join(HERE, 'byoh', 'delta_data.c'))
    a = ap.parse_args()
    builds = []
    for sp in a.stock:
        stock = open(sp, 'rb').read()
        name = identify_build(PE(bytearray(stock)))['name']
        with tempfile.TemporaryDirectory() as td:
            tmp = os.path.join(td, 'witn.exe')
            shutil.copyfile(sp, tmp)
            subprocess.run([sys.executable, os.path.join(HERE, 'witn_byoh.py'), '--exe', tmp],
                           check=True, stdout=subprocess.DEVNULL)
            patched = open(tmp, 'rb').read()
        ops = diff(stock, patched)
        if apply(stock, ops) != patched:
            raise SystemExit(f'{sp}: the delta does not reproduce the patched file')
        enc = encode(ops)
        ins = sum(len(o[1]) for o in ops if o[0] == OP_INS)
        print(f'{name}: {len(ops)} steps, {ins} inserted bytes, {len(enc)} byte delta '
              f'(stock {len(stock)} crc {zlib.crc32(stock):08x} -> patched {len(patched)} crc {zlib.crc32(patched):08x})')
        builds.append((name, len(stock), zlib.crc32(stock), len(patched), zlib.crc32(patched), enc))
    # file: 'BYDL' u32 nbuilds, then per build: u32 stock_size, stock_crc, patched_size, patched_crc, delta_len, name[48]; then the deltas
    hdr = b'BYDL' + struct.pack('<I', len(builds))
    body = b''
    for name, ss, sc, ps, pc, enc in builds:
        hdr += struct.pack('<IIIII', ss, sc, ps, pc, len(enc)) + name.encode()[:47].ljust(48, b'\0')
        body += enc
    blob = hdr + body
    with open(a.out, 'w') as f:
        f.write('/* written by make_delta.py - Bring Your Own Hero by Imyala (MIT) */\n')
        f.write('const unsigned int byoh_delta_len = %d;\n' % len(blob))
        f.write('const unsigned char byoh_delta[] = {\n')
        for i in range(0, len(blob), 24):
            f.write('  ' + ','.join(str(c) for c in blob[i:i + 24]) + ',\n')
        f.write('};\n')
    print(f'wrote {a.out}: {len(blob)} bytes, {len(builds)} build(s)')


if __name__ == '__main__':
    main()
