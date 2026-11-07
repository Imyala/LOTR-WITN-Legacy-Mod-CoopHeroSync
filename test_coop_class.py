#!/usr/bin/env python3
# ============================================================
#  War in the North - Co-op Hero Sync
#  Author:  Imyala
#  Version: 1.3
#  Licensed under MIT. Copyright (c) 2026 Imyala.
#  Keep this header intact in forks and redistributions.
# ============================================================
"""Synthetic-save test for the class detector added in witn_coop 1.3.

Builds a version-99 save with the real chunk layout, puts class-locked armour
paths in the three inventory chunks (5/6/7) and real hero records in 12/13/14,
then checks hero_class / resolve_slot / describe and the import class guard.
No real save is needed, and none is touched.
"""

__author__ = 'Imyala'
__license__ = 'MIT'
__credits__ = ['Imyala']
import os, struct, sys, zlib, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from witn_save import Sav, NCHUNK, HDR, SUMMARY, STAMP
import witn_coop as C


def chunk(payload):
    c = bytearray(struct.pack('>III', 0x60, STAMP, 0) + payload)
    Sav.refresh(c)
    return bytes(c)


def build(order, levels, out):
    """order: three class prefixes in save-slot order, e.g. ['hm','ef','dw']"""
    chunks = [b''] * NCHUNK
    inv = (5, 6, 7)
    for i, pre in enumerate(order):
        gear = ('equipment\\armor\\%s_war_01\\body\0'
                'equipment\\armor\\%s_war_01\\hands\0'
                'equipment\\weapons\\1hw_sword_01-med_gen_1\0' % (pre, pre))
        chunks[inv[i]] = chunk(gear.encode('latin1'))
    for i, lvl in enumerate(levels):
        body = bytearray(0x40)
        struct.pack_into('>I', body, 0x0C - 12, 0x140)
        struct.pack_into('>I', body, 0x10 - 12, lvl)
        struct.pack_into('>f', body, 0x14 - 12, lvl * 1000.0)
        chunks[12 + i] = chunk(bytes(body))
    for i in (15, 16, 17, 18, 19, 20, 23, 24, 25):
        chunks[i] = chunk(b'\0' * 20)
    raw = bytearray(struct.pack('<I', 99))
    raw += struct.pack('<%dI' % NCHUNK, *[len(c) for c in chunks])
    summ = bytearray(('Level %d ranger  Bree  test' % max(levels)).encode('utf-16le'))
    summ += b'\0' * (SUMMARY - len(summ))
    raw += summ[:SUMMARY]
    for c in chunks:
        raw += c
    while len(raw) % 512:
        raw.append(0)
    open(out, 'wb').write(bytes(raw))
    return out


def main():
    d = tempfile.mkdtemp()
    fails = []

    def check(name, got, want):
        ok = got == want
        shown = repr(got)
        if len(shown) > 60:
            shown = shown[:57] + '...'
        print('  %-46s %s  %s' % (name, 'ok  ' if ok else 'FAIL', shown))
        if not ok:
            fails.append((name, got, want))

    # 1. heroes in lobby order (dwarf, elf, human)
    p = build(['dw', 'ef', 'hm'], [7, 9, 4], os.path.join(d, 'lobby_order.sav'))
    s = Sav(p)
    print('save with heroes in lobby order:')
    check('hero 0 class', C.hero_class(s, 0), 'dwarf')
    check('hero 1 class', C.hero_class(s, 1), 'elf')
    check('hero 2 class', C.hero_class(s, 2), 'human')
    check('resolve_slot("elf")', C.resolve_slot(s, 'elf'), 1)
    check('resolve_slot("andriel")', C.resolve_slot(s, 'andriel'), 1)
    check('resolve_slot("Farin")', C.resolve_slot(s, 'Farin'), 0)
    check('resolve_slot("2")', C.resolve_slot(s, '2'), 2)
    check('describe(elf)', C.describe('elf'), 'Andriel, Loremaster of Rivendell')
    check('hero levels read back', [s.hero(i)['level'] for i in range(3)], [7, 9, 4])

    # 2. a save whose heroes are in a DIFFERENT order - the case the guard exists for
    q = build(['hm', 'dw', 'ef'], [5, 5, 5], os.path.join(d, 'other_order.sav'))
    t = Sav(q)
    print('save with heroes in a different order:')
    check('hero 0 class', C.hero_class(t, 0), 'human')
    check('resolve_slot("elf") moves', C.resolve_slot(t, 'elf'), 2)

    # 3. no armour at all -> None, and naming must not silently guess
    r = build(['zz', 'zz', 'zz'], [1, 1, 1], os.path.join(d, 'bare.sav'))
    u = Sav(r)
    print('save with no class armour:')
    check('hero 0 class', C.hero_class(u, 0), None)
    check('describe(None)', C.describe(None), '(class unknown)')
    try:
        C.resolve_slot(u, 'elf')
        check('resolve_slot refuses to guess', 'returned', 'SystemExit')
    except SystemExit:
        check('resolve_slot refuses to guess', 'SystemExit', 'SystemExit')
    check('bare number still works', C.resolve_slot(u, '1'), 1)

    # 4. the blob carries the class, and packing round-trips
    print('blob round trip:')
    blob = C.pack_hero(s, 1, 'L', 'L')
    meta, slot, chunks = C.unpack_hero(blob)
    check('blob slot', slot, 1)
    check('blob class', meta.get('cls'), 'elf')
    check('blob level', meta.get('level'), 9)
    check('blob chunk ids', sorted(chunks), [6, 13, 16, 19, 24])
    check('blob chunk 13 identical', bytes(chunks[13]), bytes(s.chunks[13]))

    # 5. corruption is caught
    bad = bytearray(blob); bad[-1] ^= 0xFF
    try:
        C.unpack_hero(bytes(bad))
        check('corrupt blob rejected', 'accepted', 'ValueError')
    except ValueError:
        check('corrupt blob rejected', 'ValueError', 'ValueError')

    # 6. save round-trips byte for byte through Sav.build
    check('save round trips', Sav(p).build()[:len(open(p, 'rb').read())],
          open(p, 'rb').read())

    # 7. end to end: two machines whose saves list the heroes in a different
    #    order.  His elf must not be folded into a slot that holds a human.
    print('export / import across mismatched saves:')
    import io, contextlib
    share = os.path.join(d, 'share'); os.makedirs(share, exist_ok=True)
    his = os.path.join(d, 'his'); os.makedirs(his, exist_ok=True)
    mine = os.path.join(d, 'mine'); os.makedirs(mine, exist_ok=True)
    # real saves are always lotr_<date>_<time>_0.sav, so name them that way -
    # newest_save breaks an mtime tie on the name, and on a mount with coarse
    # timestamps a name like 'lotr_a_0.sav' would sort after today's.
    old = 'lotr_2020-01-01_00-00-00_0.sav'
    build(['dw', 'ef', 'hm'], [7, 12, 4], os.path.join(his, old))
    build(['hm', 'dw', 'ef'], [5, 5, 5], os.path.join(mine, old))

    him = dict(save_dir=his, share=share, name='him', slot=1,
               borrowed=[], published={}, applied={})
    him = type('C', (dict,), {'save': lambda self: None})(him)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        C.do_export(him)
    check('he published slot 1', os.path.isfile(os.path.join(share, 'hero_s1.blob')), True)

    me = dict(save_dir=mine, share=share, name='me', slot=0,
              borrowed=[], published={}, applied={})
    me = type('C', (dict,), {'save': lambda self: None})(me)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        wrote = C.do_import(me)
    text = out.getvalue()
    check('import refused', wrote, False)
    check('refusal names both classes',
          ('elf' in text and 'dwarf' in text and 'REFUSING' in text), True)
    check('no new save written', sorted(os.listdir(mine)), [old])

    # and the same blob into a save that DOES have the elf in slot 1
    ok_dir = os.path.join(d, 'ok'); os.makedirs(ok_dir, exist_ok=True)
    build(['dw', 'ef', 'hm'], [3, 3, 3], os.path.join(ok_dir, old))
    you = dict(save_dir=ok_dir, share=share, name='me', slot=0,
               borrowed=[], published={}, applied={})
    you = type('C', (dict,), {'save': lambda self: None})(you)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        wrote = C.do_import(you)
    check('matching class imports', wrote, True)
    written = sorted(f for f in os.listdir(ok_dir) if f != old)
    check('wrote a new lotr_/auto_ pair', len(written), 2)
    check('newest save is one of the new pair',
          os.path.basename(C.newest_save(ok_dir)) in written, True)
    new = Sav(C.newest_save(ok_dir))
    check('slot 1 now level 12', new.hero(1)['level'], 12)
    check('slot 0 untouched', new.hero(0)['level'], 3)
    check('slot 2 untouched', new.hero(2)['level'], 3)
    check('slot 1 chunks are his, byte for byte',
          [bytes(new.chunks[i]) for i in (6, 13, 16, 19, 24)],
          [bytes(Sav(os.path.join(his, old)).chunks[i]) for i in (6, 13, 16, 19, 24)])
    check('original save untouched', open(os.path.join(ok_dir, old), 'rb').read(),
          Sav(os.path.join(ok_dir, old)).raw)

    print()
    if fails:
        print('%d FAILED' % len(fails))
        return 1
    print('all checks passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
