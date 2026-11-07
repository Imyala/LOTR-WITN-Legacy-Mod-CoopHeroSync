#!/usr/bin/env python3
# ============================================================
#  War in the North - Save Keys
#  Author:  Imyala
#  Version: 1.6
#  Licensed under MIT. Copyright (c) 2026 Imyala.
#  Keep this header intact in forks and redistributions.
# ============================================================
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
    1, 2, 3      the three heroes' "whole player" state (only the ones ever played are non-empty)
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
    python3 witn_save.py sync-lobby                       fold BYOH banks into newest save

Most commands never write in place: they need --out and refuse to overwrite.
The one exception is 'sync-lobby', which updates your newest campaign save so
the lobby/save-list level is right without playing first - it keeps a .bak and
verifies every chunk's CRC before writing (pass --out to write a copy instead).
"""

__author__ = 'Imyala'
__license__ = 'MIT'
__credits__ = ['Imyala']
import argparse, os, re, struct, sys, zlib

NCHUNK, SUMMARY = 29, 0x200
HDR = 4 + 4 * NCHUNK + SUMMARY          # 0x278
# Per-chunk format stamp = the Steam changelist of the game build that wrote
# the chunk (the engine's build-info constructor stores it; Patch 1 moved it
# from 519682 to 530219, Patch 2 to 558552).  A save can legitimately mix stamps once the game
# has been updated mid-playthrough, so verify() only flags stamps it has never
# seen.  Never rewrite a stamp: the engine wrote it, leave it.
STAMPS = {
    0x0007EE02: 'launch build (changelist 519682)',
    0x0008172B: 'Patch 1 / v1.000.003 (changelist 530219)',
    0x000885D8: 'Patch 2 / v1.000.004 (changelist 558552)',
}
STAMP = 0x0007EE02          # kept for older scripts that import it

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


def find_save_dir():
    """The game's save folder.  Windows: %LOCALAPPDATA%\Aspyr\War in the North.
    Linux (Steam Deck, Steam on Linux): the same path inside the game's Proton
    prefix - steamapps/compatdata/2523770/pfx/drive_c/users/steamuser/... -
    looked for beside the game folder first (that follows an SD-card install),
    then in the usual Steam library spots.  Anything else (Winlator, GameHub,
    a plain Wine prefix): the first drive_c/users/*/AppData/... that exists
    under ~/.wine, or --dir."""
    if os.name == 'nt':
        return os.path.expandvars(r'%LOCALAPPDATA%\Aspyr\War in the North')
    tail = 'pfx/drive_c/users/steamuser/AppData/Local/Aspyr/War in the North'
    cands = []
    here = os.path.abspath(os.getcwd()).replace('\\', '/')
    i = here.lower().rfind('/steamapps/')
    if i >= 0:
        cands.append(here[:i] + '/steamapps/compatdata/2523770/' + tail)
    home = os.path.expanduser('~')
    for lib in (home + '/.local/share/Steam', home + '/.steam/steam', home + '/.var/app/com.valvesoftware.Steam/.local/share/Steam'):
        cands.append(lib + '/steamapps/compatdata/2523770/' + tail)
    import glob as _g
    cands += _g.glob('/run/media/*/steamapps/compatdata/2523770/' + tail)
    cands += _g.glob('/run/media/*/*/steamapps/compatdata/2523770/' + tail)
    cands += _g.glob(home + '/.wine/drive_c/users/*/AppData/Local/Aspyr/War in the North')
    for c in cands:
        if os.path.isdir(c):
            return c
    return cands[0] if cands else home + '/Aspyr/War in the North'


DEFAULT_SAVE_DIR = find_save_dir()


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
    seen = {struct.unpack_from('>I', c, 4)[0] for c in s.chunks if c}
    for st in sorted(seen):
        print(f" stamp {st:08x} = {STAMPS.get(st, 'unknown build')}")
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
        if c and struct.unpack_from('>I', c, 4)[0] not in STAMPS:
            print(f"  chunk {i}: unknown format stamp "
                  f"{struct.unpack_from('>I', c, 4)[0]:08x} (a newer game build?)"); ok = False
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


# ----------------------------------------------------- Bring Your Own Hero --
# Fold the BYOH bank files (byoh_<hero>.bin, written by the co-op mod; older
# builds wrote imyala_<hero>.bin, still read) into a
# campaign .sav so the SAVE-SELECT LIST and lobby show the hero's real level
# straight away, without having to play a mission first.  The bank holds the
# same six save chunks per hero the mod ships over the wire; each is a whole
# .sav chunk (12-byte header + payload), so it drops straight into the file.
BANK_MAGIC = 0x42594D49           # 'IMYB'
BANK_GROUP_BASE = (1, 5, 9, 12, 15, 18, 23)   # must match GROUP_BASE in byoh.c (1 = whole-player chunk, absent in v1 banks)
BYOH_SLOT_NAME = ('farin', 'eradan', 'andriel')   # slot 0/1/2 = dwarf/human/elf


def parse_bank(path):
    """-> (slot, {chunk_base: bytes}) or None if not a valid bank.
    Groups are tagged by chunk base, so v1 banks (no whole-player group)
    and v2 banks both parse; whatever is absent is simply not in the dict."""
    d = open(path, 'rb').read()
    if len(d) < 12 or struct.unpack_from('<I', d, 0)[0] != BANK_MAGIC:
        return None
    ver, slot = struct.unpack_from('<II', d, 4)
    if ver not in (1, 2):
        return None
    groups, q = {}, 12
    while q + 8 <= len(d):
        base, ln = struct.unpack_from('<II', d, q); q += 8
        if base not in BANK_GROUP_BASE or q + ln > len(d):
            return None
        groups[base] = bytes(d[q:q + ln]); q += ln
    if 12 not in groups:
        return None
    return slot, groups


def _rec_level_xp(chunk):
    """(level, xp) from a hero record chunk, or None if it doesn't look like one."""
    if len(chunk) < 0x18 or struct.unpack_from('>I', chunk, 0x0c)[0] != 0x140:
        return None
    return struct.unpack_from('>I', chunk, LEVEL)[0], struct.unpack_from('>f', chunk, XP)[0]


def _further(bl, bx, sl, sx):
    """True if (bl,bx) is further along than (sl,sx) - higher level, then higher xp."""
    return bl > sl or (bl == sl and bx > sx)


def _synclobby_one(target, d, out, force):
    """Fold the banks in `d` into one save file. Returns True if it wrote."""
    s = Sav(target)
    print(f"target save: {os.path.basename(target)}")
    changed, applied = False, []
    for slot in range(3):
        bank = os.path.join(d, f"byoh_{BYOH_SLOT_NAME[slot]}.bin")
        if not os.path.isfile(bank):
            bank = os.path.join(d, f"imyala_{BYOH_SLOT_NAME[slot]}.bin")   # BYOH 1.10 and earlier
        if not os.path.isfile(bank):
            continue
        parsed = parse_bank(bank)
        if not parsed or parsed[0] != slot:
            print(f"  {BYOH_SLOT_NAME[slot]}: bank unreadable, skipped"); continue
        _, groups = parsed
        # only fold in a hero the bank has carried further than the save
        rec = groups.get(12)
        cur = s.chunks[12 + slot]
        bl = _rec_level_xp(rec) if rec else None
        sl = _rec_level_xp(bytes(cur)) if cur else None
        if bl is None:
            print(f"  {BYOH_SLOT_NAME[slot]}: bank has no record, skipped"); continue
        if sl and not _further(bl[0], bl[1], sl[0], sl[1]):
            print(f"  {BYOH_SLOT_NAME[slot]}: save (lvl {sl[0]}) already >= bank (lvl {bl[0]}), skipped")
            continue
        for gb, data in groups.items():
            idx = gb + slot
            s.chunks[idx] = bytearray(data)
            Sav.refresh(s.chunks[idx])
        applied.append((slot, bl[0]))
        changed = True
        print(f"  {BYOH_SLOT_NAME[slot]}: folded bank level {bl[0]} into the save")
    if not changed:
        print("  nothing to do - this save is already up to date.")
        return False
    # refresh the header summary string so the SAVE LIST shows the new level
    maxlvl = 0
    for slot in range(3):
        r = _rec_level_xp(bytes(s.chunks[12 + slot]))
        if r:
            maxlvl = max(maxlvl, r[0])
    if maxlvl:
        txt = s.summary_raw.decode('utf-16le', 'replace').split('\0')[0]
        new = re.sub(r'(Level\s+)\d+', lambda m: m.group(1) + str(maxlvl), txt, count=1)
        enc = new.encode('utf-16le') + b'\0\0'
        if len(enc) <= len(s.summary_raw):
            s.summary_raw = bytearray(enc + b'\0' * (len(s.summary_raw) - len(enc)))
            print(f"  summary now reads: {new}")
        else:
            print("  summary too long to rewrite - leaving it (refreshes on your next in-game save)")
    # safety: rebuild, re-parse, confirm every chunk's CRC before writing
    rebuilt = s.build()
    chk = Sav(raw=rebuilt)
    bad = [i for i, c in enumerate(chk.chunks) if c and not Sav.crc_ok(c)]
    if bad:
        print(f"  ABORT: rebuilt save has bad CRC in chunks {bad}, this file left untouched")
        return False
    if out:
        _out(out, rebuilt, force)
    else:
        bak = target + '.bak'
        if not os.path.exists(bak):
            open(bak, 'wb').write(s.raw)
            print(f"  backup: {os.path.basename(bak)}")
        open(target, 'wb').write(rebuilt)
        print(f"  wrote {os.path.basename(target)} - "
              f"folded {', '.join('%s lvl %d' % (BYOH_SLOT_NAME[sl], lv) for sl, lv in applied)}")
    return True


def cmd_synclobby(a):
    d = a.dir or DEFAULT_SAVE_DIR
    if a.sav:
        return 0 if _synclobby_one(a.sav, d, a.out, a.force) else 0
    if not os.path.isdir(d):
        print(f"save folder not found: {d}"); return 1
    saves = [os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith('.sav')]
    if not saves:
        print(f"no saves in {d}"); return 1
    # The character-select "Continue" loads the newest MANUAL save (lotr_*.sav);
    # the save list shows the newest AUTOsave (auto_*.sav).  Fold into both so
    # the level is right wherever it's read.  --out only makes sense for one, so
    # it forces single-target (the newest overall).
    if a.out:
        return 0 if _synclobby_one(max(saves, key=os.path.getmtime), d, a.out, a.force) else 0
    def newest(prefix):
        m = [p for p in saves if os.path.basename(p).lower().startswith(prefix)]
        return max(m, key=os.path.getmtime) if m else None
    targets = []
    for pfx in ('lotr_', 'auto_'):
        t = newest(pfx)
        if t and t not in targets:
            targets.append(t)
    if not targets:                       # oddly-named saves: fall back to newest
        targets = [max(saves, key=os.path.getmtime)]
    any_written = False
    for t in targets:
        any_written |= _synclobby_one(t, d, None, a.force)
    if not any_written:
        print("all current saves were already up to date.")
    return 0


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
    p = sub.add_parser('sync-lobby',
                       help='fold the BYOH bank files into your newest campaign save so the '
                            'save list / lobby show the right level without playing first')
    p.add_argument('sav', nargs='?', help='a specific .sav (default: newest in the save folder)')
    p.add_argument('--dir', help='save folder (default: the game\'s own - %%LOCALAPPDATA%%\\Aspyr\\War in the North, or the Proton/Wine prefix equivalent on Linux)')
    p.add_argument('--out', help='write here instead of overwriting in place (in-place keeps a .bak)')
    p.add_argument('--force', action='store_true')
    p.set_defaults(fn=cmd_synclobby)

    a = ap.parse_args()
    sys.exit(a.fn(a) or 0)


if __name__ == '__main__':
    main()
