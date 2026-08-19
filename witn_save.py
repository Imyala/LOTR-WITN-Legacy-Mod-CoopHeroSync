#!/usr/bin/env python3
"""
War in the North (Legacy Edition) - save file tool
==================================================

File layout (checkpoint / autosave .sav, version 99)
----------------------------------------------------
    0x000  u32   version                     always 99
    0x004  u32   size[29]                    byte length of each serialiser chunk
    0x078  wchar summary[256]                what the load menu shows
    0x278  ...   the 29 chunks, back to back, then zero padding to 512 bytes

The engine writes the first 0x13C0 bits (0x278 bytes) as one blob and then
loops over a 29-entry table of serialisers, asking each for its bit count and
its buffer.  Every chunk starts with the same 12-byte big-endian header:

    u32be  0x00000060      header length in bits (96)
    u32be  0x0007EE02      format stamp
    u32be  crc32(payload)  plain zlib CRC-32 of everything after these 12 bytes

so a chunk can be edited freely as long as the CRC is refreshed - which this
tool does for you.

What lives where
----------------
    0            session: world path, checkpoint name, class, display string
    1, 3         world / quest state
    5, 6, 7      the three heroes' inventories (equipment paths are readable)
    9, 11        small per-slot records
    12, 13, 14   the three heroes' character records  <- level, XP, attributes
    15, 16, 17   three fixed 49-byte records
    18, 19, 20   three 21-byte records (one float each)
    21           the level: entities, encounters, breakables (the big one)
    23, 24, 25   three larger per-hero records
    2,4,8,10,22,26,27,28   empty in single player

Hero record (chunk 12/13/14), big-endian, offsets from the start of the chunk
    +0x0C  u32   0x140
    +0x10  u32   level
    +0x14  f32   experience
    +0x18  u32   unspent points A
    +0x1C  u32   unspent points B
    +0x20  f32   attribute 1
    +0x24  f32   attribute 2
    +0x28  f32   attribute 3
    +0x2C  f32   attribute 4          (chunk 13 only has four; 12 and 14 differ
                                       in length because skills are variable)

Usage
    python3 witn_save.py info   SAVE.sav
    python3 witn_save.py chunks SAVE.sav                 hex map of every chunk
    python3 witn_save.py transplant --from MINE.sav --into THEIRS.sav --out NEW.sav
    python3 witn_save.py set --hero 0 --level 12 --xp 40000 SAVE.sav --out NEW.sav
    python3 witn_save.py verify SAVE.sav

Nothing is ever written in place: every command that changes something needs
--out and refuses to overwrite an existing file.
"""
import argparse, os, re, struct, sys, zlib

NCHUNK, SUMMARY = 29, 0x200
HDR = 4 + 4 * NCHUNK + SUMMARY          # 0x278
STAMP = 0x0007EE02

HERO_STATS = (12, 13, 14)
# every chunk that belongs to a hero, grouped so index 0/1/2 is the same hero
HERO_GROUPS = ((5, 6, 7), (12, 13, 14), (15, 16, 17), (18, 19, 20), (23, 24, 25))

LEVEL, XP, PTS_A, PTS_B, ATTRS = 0x10, 0x14, 0x18, 0x1C, 0x20


class Sav:
    def __init__(self, path=None, raw=None):
        self.path = path
        self.raw = raw if raw is not None else open(path, 'rb').read()
        if len(self.raw) < HDR:
            raise SystemExit(f"{path}: too small to be a save")
        self.version = struct.unpack_from('<I', self.raw, 0)[0]
        if self.version != 99:
            print(f"warning: version {self.version}, expected 99", file=sys.stderr)
        sizes = struct.unpack_from('<%dI' % NCHUNK, self.raw, 4)
        self.summary_raw = bytearray(self.raw[4 + 4 * NCHUNK:HDR])
        self.chunks, o = [], HDR
        for s in sizes:
            self.chunks.append(bytearray(self.raw[o:o + s]))
            o += s
        self.end = o
        if o > len(self.raw):
            raise SystemExit(f"{path}: chunk table runs past the end of the file")

    # -- chunk header ---------------------------------------------------------
    @staticmethod
    def crc_ok(c):
        return len(c) >= 12 and struct.unpack_from('>I', c, 8)[0] == zlib.crc32(bytes(c[12:])) & 0xFFFFFFFF

    @staticmethod
    def refresh(c):
        if len(c) >= 12:
            struct.pack_into('>I', c, 8, zlib.crc32(bytes(c[12:])) & 0xFFFFFFFF)

    @property
    def summary(self):
        return self.summary_raw.decode('utf-16le', 'replace').split('\0')[0]

    def build(self):
        out = bytearray(struct.pack('<I', self.version))
        out += struct.pack('<%dI' % NCHUNK, *[len(c) for c in self.chunks])
        out += self.summary_raw
        for c in self.chunks:
            out += c
        while len(out) % 512:
            out.append(0)
        return bytes(out)

    # -- hero helpers ---------------------------------------------------------
    def hero(self, i):
        c = self.chunks[HERO_STATS[i]]
        if len(c) < ATTRS + 16:
            return None
        d = dict(level=struct.unpack_from('>I', c, LEVEL)[0],
                 xp=struct.unpack_from('>f', c, XP)[0],
                 pts_a=struct.unpack_from('>I', c, PTS_A)[0],
                 pts_b=struct.unpack_from('>I', c, PTS_B)[0],
                 attrs=[struct.unpack_from('>f', c, ATTRS + 4 * k)[0] for k in range(4)])
        return d

    def strings(self, i):
        c = bytes(self.chunks[i])
        out = [m.group().decode('latin1') for m in re.finditer(rb'[\x20-\x7e]{6,}', c)]
        return [s for s in out if sum(ch.isalnum() or ch in '\\_/-' for ch in s) >= len(s) * 0.9]


# ---------------------------------------------------------------- commands --
def cmd_info(a):
    s = Sav(a.sav)
    print(f"{os.path.basename(a.sav)}")
    print(f"  version   {s.version}")
    print(f"  summary   {s.summary}")
    print(f"  chunks    {s.end - HDR} bytes of payload, file {len(s.raw)}")
    for i in (0, 1, 3, 21):
        for t in s.strings(i)[:3]:
            if '\\' in t or t.startswith('checkpoint') or t.startswith('startpoint'):
                print(f"  chunk {i:<2}  {t}")
                break
    print("  heroes")
    for i in range(3):
        h = s.hero(i)
        if not h:
            print(f"    {i}: (record too short)")
            continue
        gear = [t for t in s.strings(HERO_GROUPS[0][i]) if t.startswith('equipment')]
        print(f"    {i}: level {h['level']:<3} xp {h['xp']:>10.1f}  "
              f"points {h['pts_a']}/{h['pts_b']}  "
              f"attrs {'/'.join('%g' % v for v in h['attrs'])}")
        for g in gear[:4]:
            print(f"         {g}")
    bad = [i for i, c in enumerate(s.chunks) if c and not Sav.crc_ok(c)]
    print("  crc       " + ("all 29 chunks OK" if not bad else f"BAD in chunks {bad}"))


DEFAULT_SAVE_DIR = os.path.expandvars(r'%LOCALAPPDATA%\Aspyr\War in the North')


def cmd_latest(a):
    """info on the newest save in the default folder - what install.bat calls."""
    d = a.dir or DEFAULT_SAVE_DIR
    if not os.path.isdir(d):
        print(f"save folder not found: {d}")
        return 1
    saves = [os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith('.sav')]
    if not saves:
        print(f"no saves yet in {d}")
        print("play until the first checkpoint, or press F5 in game, then try again")
        return 1
    a.sav = max(saves, key=os.path.getmtime)
    return cmd_info(a)


def cmd_chunks(a):
    s = Sav(a.sav)
    print(" idx   bytes  stamp     crc       first payload bytes")
    for i, c in enumerate(s.chunks):
        if not c:
            print(f" {i:>3}       0  -")
            continue
        _, stamp, crc = struct.unpack_from('>III', c, 0)
        flag = '' if Sav.crc_ok(c) else '  <-- CRC MISMATCH'
        print(f" {i:>3}  {len(c):>6}  {stamp:08x}  {crc:08x}  {bytes(c[12:32]).hex(' ')}{flag}")


def cmd_verify(a):
    s = Sav(a.sav)
    ok = True
    for i, c in enumerate(s.chunks):
        if c and not Sav.crc_ok(c):
            print(f"  chunk {i}: CRC mismatch"); ok = False
        if c and struct.unpack_from('>I', c, 4)[0] != STAMP:
            print(f"  chunk {i}: unexpected format stamp"); ok = False
    if s.build()[:len(s.raw)] != s.raw:
        print("  file does not round-trip"); ok = False
    print("OK" if ok else "PROBLEMS FOUND")
    return 0 if ok else 1


def _out(path, data, force):
    if os.path.exists(path) and not force:
        raise SystemExit(f"{path} already exists - pick another name (or pass --force)")
    open(path, 'wb').write(data)
    print(f"wrote {path} ({len(data)} bytes)")


def cmd_transplant(a):
    src, dst = Sav(a.src), Sav(a.dst)
    groups = HERO_GROUPS if a.groups == 'all' else \
        tuple(g for g in HERO_GROUPS if str(g[0]) in a.groups.split(','))
    heroes = range(3) if a.hero is None else [a.hero]
    moved = []
    for g in groups:
        for h in heroes:
            i = g[h]
            dst.chunks[i] = bytearray(src.chunks[i])
            moved.append(i)
    for i in moved:
        Sav.refresh(dst.chunks[i])
    if not a.no_relabel:
        lvl = max((dst.hero(h) or {}).get('level', 0) for h in range(3))
        txt = dst.summary
        new = re.sub(r'Level \d+', 'Level %d' % lvl, txt, count=1)
        if new != txt:
            buf = bytearray(new.encode('utf-16le'))
            buf += b'\x00' * (SUMMARY - len(buf))
            dst.summary_raw = buf[:SUMMARY]
    print(f"copied chunks {sorted(moved)} from {os.path.basename(a.src)} "
          f"into {os.path.basename(a.dst)}")
    for i in range(3):
        h = dst.hero(i)
        if h:
            print(f"    hero {i}: level {h['level']} xp {h['xp']:.0f}")
    _out(a.out, dst.build(), a.force)


def cmd_set(a):
    s = Sav(a.sav)
    c = s.chunks[HERO_STATS[a.hero]]
    if len(c) < ATTRS + 16:
        raise SystemExit("that hero's record is too short to edit")
    if a.level is not None:
        struct.pack_into('>I', c, LEVEL, a.level)
    if a.xp is not None:
        struct.pack_into('>f', c, XP, a.xp)
    if a.points is not None:
        pa, pb = (int(x) for x in a.points.split(','))
        struct.pack_into('>I', c, PTS_A, pa)
        struct.pack_into('>I', c, PTS_B, pb)
    if a.attrs is not None:
        for k, v in enumerate(float(x) for x in a.attrs.split(',')):
            struct.pack_into('>f', c, ATTRS + 4 * k, v)
    Sav.refresh(c)
    h = s.hero(a.hero)
    print(f"hero {a.hero}: level {h['level']} xp {h['xp']:.0f} points "
          f"{h['pts_a']}/{h['pts_b']} attrs {'/'.join('%g' % v for v in h['attrs'])}")
    _out(a.out, s.build(), a.force)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('info');   p.add_argument('sav'); p.set_defaults(fn=cmd_info)
    p = sub.add_parser('latest'); p.add_argument('--dir'); p.set_defaults(fn=cmd_latest)
    p = sub.add_parser('chunks'); p.add_argument('sav'); p.set_defaults(fn=cmd_chunks)
    p = sub.add_parser('verify'); p.add_argument('sav'); p.set_defaults(fn=cmd_verify)

    p = sub.add_parser('transplant')
    p.add_argument('--from', dest='src', required=True, help='save to take heroes FROM')
    p.add_argument('--into', dest='dst', required=True, help='save to put them INTO')
    p.add_argument('--out', required=True)
    p.add_argument('--hero', type=int, choices=[0, 1, 2],
                   help='only move one hero (default: all three)')
    p.add_argument('--groups', default='all',
                   help="comma-separated first-chunk ids to move, e.g. '12,23'; "
                        "default moves 5/6/7, 12/13/14, 15/16/17, 18/19/20, 23/24/25")
    p.add_argument('--no-relabel', action='store_true',
                   help='leave the load-menu label alone (it says "Level N")')
    p.add_argument('--force', action='store_true')
    p.set_defaults(fn=cmd_transplant)

    p = sub.add_parser('set')
    p.add_argument('sav'); p.add_argument('--out', required=True)
    p.add_argument('--hero', type=int, choices=[0, 1, 2], required=True)
    p.add_argument('--level', type=int)
    p.add_argument('--xp', type=float)
    p.add_argument('--points', help='"A,B" unspent point counters')
    p.add_argument('--attrs', help='up to four comma-separated attribute values')
    p.add_argument('--force', action='store_true')
    p.set_defaults(fn=cmd_set)

    a = ap.parse_args()
    sys.exit(a.fn(a) or 0)


if __name__ == '__main__':
    main()
