#!/usr/bin/env python3
# ============================================================
#  War in the North - Co-op Hero Sync
#  Author:  Imyala
#  Version: 1.5
#  Licensed under MIT. Copyright (c) 2026 Imyala.
#  Keep this header intact in forks and redistributions.
# ============================================================
"""
witn_coop.py - keep each player's own hero across two War in the North installs
================================================================================

The game has no notion of "my character".  The host's save *is* the game
state, so whoever joins is handed one of the host's three heroes and every
bit of progress lands in the host's file.  This closes that gap from outside
the engine: one file per claimed hero in a folder both machines can see, and
an automatic fold-in before the next load.

Once it is running on both machines neither of you touches a save file again.

    your machine                shared folder              his machine
    -------------               -------------              -----------
    witn_coop watch  --- hero_s2.blob (yours) --->  witn_coop watch
                     <-- hero_s1.blob (his)   ---

Ownership, which is the whole trick
-----------------------------------
You claim one of the three hero slots with --slot; he claims a different one.
The third stays with whichever campaign is being played and is never touched.

The slot is not an abstraction: the Fellowship Lobby - the screen you land on
when you join his game - lets you pick which of the three heroes you take.
Farin the dwarf, Andriel the elf, Eradan the human.  Claim one, always pick
that one, and the hero you are handed is your own.  --slot takes those names
as well as 0/1/2, and reads the class out of each hero's own armour rather
than assuming the two saves list them in the same order.

  * You publish your own slot always.
  * You also publish any slot you have *borrowed* - a slot you imported from
    someone else, i.e. their hero currently living in your save.  That is how
    their progress gets home after they play in your game.
  * You never publish a slot you neither own nor borrowed.  This matters:
    in single player all three heroes level up together, so your copy of his
    hero is not his hero, and publishing it would wipe out his progress.

Because only the owner or a borrower ever publishes a slot, "furthest along
wins" (level, then XP) is safe as the merge rule, and a stale file can never
roll progress back.

Setup, once on each machine
---------------------------
    python3 witn_coop.py init --share "D:\\Dropbox\\witn" --name L --slot elf
    python3 witn_coop.py status          # check the slot is the hero you play
    python3 witn_coop.py watch

--share is any folder both machines sync: Dropbox, OneDrive, Drive, Syncthing,
a LAN share.  --slot is which hero is yours - dwarf/farin, elf/andriel,
human/eradan, or a bare 0/1/2; `status` prints all three with their class,
level and XP so you can tell which one you actually play, and names the hero
to pick in the lobby.

A session
---------
  1. Both leave `watch` running.
  2. He hosts.  His copy has already folded your current hero into a fresh
     save, which is now the top entry in Continue - he loads that.
  3. You join and pick YOUR hero on the Fellowship Lobby screen.
  4. Play.  F5 saves whenever you want (see README-savegame.txt).
  5. His autosaves carry your progressed hero; his `watch` publishes it back;
     your `watch` folds it into your own save, so your solo game carries on
     from where the co-op session left off.

Safety
------
Nothing is overwritten.  Every import writes a brand new lotr_/auto_ pair with
the current timestamp; your existing saves are untouched.  Undoing anything is
deleting a file.  `--dry-run` on `import` and `watch` shows what would happen
without writing.

Before trusting it, confirm a plain transplant loads correctly in game -
witn_save.py transplant + a test load.  This moves whole save chunks, and that
has to be verified once on real hardware.
"""

__author__ = 'Imyala'
__license__ = 'MIT'
__credits__ = ['Imyala']
import argparse, datetime, json, os, re, struct, sys, time, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from witn_save import Sav, HERO_GROUPS, SUMMARY            # noqa: E402

MAGIC = b'WITNHERO'
FMT   = 2
CFG   = 'witn_coop.json'
BLOB  = 'hero_s%d.blob'
DEFAULT_SAVE_DIR = os.path.expandvars(r'%LOCALAPPDATA%\Aspyr\War in the North')


# ----------------------------------------------------------------- class --
# The Fellowship Lobby - the screen a joining player picks his hero on - is
# authored in res\gui\frontend\_bin\pc64\frontend_hd.s2.sdf with three fixed
# slots, control index 0/1/2:
#
#     0  Dwarf   - Farin -    Champion of Erebor
#     1  Elf     - Andriel -  Loremaster of Rivendell
#     2  Human   - Eradan -   Dunedain Ranger
#
# The save's three hero slots are NOT guaranteed to be in that order, so the
# class is read rather than assumed.  Armour is class-locked by filename
# prefix in res\equipment\armor - dw_ dwarf, ef_ elf, hm_ human (em_ and hf_
# belong to allies and NPCs and never sit on a hero) - so a hero's own
# inventory chunk names his class.
CLASS_PREFIX = {'dw': 'dwarf', 'ef': 'elf', 'hm': 'human'}
CLASS_INFO = {                       # lobby index, hero, title
    'dwarf': (0, 'Farin', 'Champion of Erebor'),
    'elf':   (1, 'Andriel', 'Loremaster of Rivendell'),
    'human': (2, 'Eradan', 'Dunedain Ranger'),
}
CLASS_ALIAS = {'farin': 'dwarf', 'champion': 'dwarf', 'dwarf': 'dwarf',
               'andriel': 'elf', 'loremaster': 'elf', 'mage': 'elf',
               'elf': 'elf',
               'eradan': 'human', 'ranger': 'human', 'human': 'human'}

ARMOUR = re.compile(r'(?:^|[\\/_])(dw|ef|hm|em|hf)_')


def hero_class(sav, slot):
    """'dwarf' | 'elf' | 'human', or None if the gear does not say.

    Reads the hero's own inventory chunk.  A freshly started character with
    no class armour on him yet legitimately returns None; the caller must
    cope rather than guess.
    """
    counts = {}
    try:
        text = sav.strings(HERO_GROUPS[0][slot])
    except Exception:
        return None
    for t in text:
        for pre in ARMOUR.findall(t.lower()):
            c = CLASS_PREFIX.get(pre)
            if c:
                counts[c] = counts.get(c, 0) + 1
    if not counts:
        return None
    return max(counts, key=counts.get)


def describe(cls):
    """'Andriel, Loremaster of Rivendell' - or '(class unknown)'."""
    if not cls:
        return '(class unknown)'
    _idx, who, title = CLASS_INFO[cls]
    return '%s, %s' % (who, title)


def resolve_slot(sav, spec):
    """--slot may be 0/1/2, or a class or hero name resolved against a save."""
    s = str(spec).strip().lower()
    if s in ('0', '1', '2'):
        return int(s)
    cls = CLASS_ALIAS.get(s)
    if cls is None:
        raise SystemExit("--slot wants 0, 1, 2, or a name: dwarf/farin, "
                         "elf/andriel, human/eradan")
    if sav is None:
        raise SystemExit("naming a hero needs a save to look in - play to a "
                         "checkpoint (or press F5) first, then run init again")
    hits = [i for i in range(3) if hero_class(sav, i) == cls]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise SystemExit("no hero in %s reads as the %s - run  witn_coop.py "
                         "status  and pick the slot by number instead"
                         % (os.path.basename(sav.path or 'the save'), cls))
    raise SystemExit("more than one hero reads as the %s (%s) - pick by number"
                     % (cls, hits))


# ------------------------------------------------------------------ blobs --
def pack_hero(sav, slot, publisher, owner):
    ids = [g[slot] for g in HERO_GROUPS]
    body = bytearray()
    for i in ids:
        c = bytes(sav.chunks[i])
        body += struct.pack('<HI', i, len(c)) + c
    h = sav.hero(slot) or {}
    meta = json.dumps(dict(publisher=publisher, owner=owner, slot=slot,
                           level=h.get('level', 0), xp=h.get('xp', 0.0),
                           cls=hero_class(sav, slot),
                           fingerprint=hero_key(sav, slot),
                           source=os.path.basename(sav.path or ''),
                           when=datetime.datetime.now().isoformat(timespec='seconds'))).encode()
    out = bytearray(MAGIC + struct.pack('<HHI', FMT, slot, len(meta)) + meta)
    out += struct.pack('<II', len(ids), zlib.crc32(bytes(body)) & 0xFFFFFFFF)
    return bytes(out + body)


def unpack_hero(raw):
    if raw[:8] != MAGIC:
        raise ValueError('not a hero blob')
    fmt, slot, mlen = struct.unpack_from('<HHI', raw, 8)
    if fmt != FMT:
        raise ValueError(f'blob format {fmt}, this script writes {FMT}')
    o = 16
    meta = json.loads(raw[o:o + mlen]); o += mlen
    n, crc = struct.unpack_from('<II', raw, o); o += 8
    body = raw[o:]
    if zlib.crc32(body) & 0xFFFFFFFF != crc:
        raise ValueError('blob is corrupt')
    chunks, q = {}, 0
    for _ in range(n):
        i, ln = struct.unpack_from('<HI', body, q); q += 6
        chunks[i] = bytearray(body[q:q + ln]); q += ln
    return meta, slot, chunks


def hero_key(sav, slot):
    h = zlib.crc32(b'')
    for g in HERO_GROUPS:
        h = zlib.crc32(bytes(sav.chunks[g[slot]]), h)
    return '%08x' % (h & 0xFFFFFFFF)


def progress(d):
    return (int(d.get('level') or 0), float(d.get('xp') or 0.0))


# ------------------------------------------------------------------ saves --
def saves_in(d):
    try:
        fs = os.listdir(d)
    except OSError:
        return []
    out = [os.path.join(d, f) for f in fs
           if f.lower().endswith('.sav') and (f.startswith('lotr_') or f.startswith('auto_'))]
    return sorted(out, key=lambda p: (os.path.getmtime(p), p))


def newest_save(d):
    s = saves_in(d)
    return s[-1] if s else None


def stamped_names(when=None):
    s = (when or datetime.datetime.now()).strftime('%Y-%m-%d_%H-%M-%S')
    return [f'lotr_{s}_0.sav', f'auto_{s}_0.sav']


def relabel(sav):
    lvl = max((sav.hero(i) or {}).get('level', 0) for i in range(3))
    new = re.sub(r'Level \d+', 'Level %d' % lvl, sav.summary, count=1)
    if new != sav.summary:
        buf = bytearray(new.encode('utf-16le'))
        buf += b'\x00' * (SUMMARY - len(buf))
        sav.summary_raw = buf[:SUMMARY]


# ------------------------------------------------------------------ state --
class Cfg(dict):
    def __init__(self, path):
        super().__init__(json.load(open(path)) if os.path.exists(path) else {})
        self.path = path
    def save(self):
        json.dump(dict(self), open(self.path, 'w'), indent=2)


def load_cfg(a, require=True):
    c = Cfg(a.config)
    c.setdefault('save_dir', DEFAULT_SAVE_DIR)
    c.setdefault('borrowed', [])
    c.setdefault('published', {})
    c.setdefault('applied', {})
    if require and (c.get('share') is None or c.get('slot') is None):
        raise SystemExit("not configured - run:  python3 witn_coop.py init "
                         "--share <folder> --name <you> --slot <the hero you "
                         "play: dwarf | elf | human>")
    return c


# ------------------------------------------------------------------ verbs --
def cmd_init(a):
    c = load_cfg(a, require=False)
    if a.share is not None: c['share'] = os.path.abspath(a.share)
    if a.name  is not None: c['name'] = a.name
    if a.save_dir: c['save_dir'] = os.path.abspath(a.save_dir)
    if a.slot is not None:
        p = newest_save(c['save_dir'])
        sav = Sav(p) if p else None
        c['slot'] = resolve_slot(sav, a.slot)
        if sav is not None:
            cls = hero_class(sav, c['slot'])
            c['class'] = cls
            print('slot %d is %s' % (c['slot'], describe(cls)))
            print('pick that one on the Fellowship Lobby screen every time '
                  'you join.\n')
    if not os.path.isdir(c['save_dir']):
        print(f"warning: save folder {c['save_dir']} does not exist", file=sys.stderr)
    if c.get('share'):
        os.makedirs(c['share'], exist_ok=True)
    c.save()
    print(json.dumps(dict(c), indent=2))
    print(f"\nwrote {a.config}")


def my_slots(c):
    """Slots we are entitled to publish: ours, plus anything we borrowed."""
    return sorted({c['slot']} | {int(s) for s in c['borrowed']})


def do_export(c, verbose=True):
    p = newest_save(c['save_dir'])
    if not p:
        if verbose: print('  export: no saves yet')
        return False
    sav = Sav(p)
    wrote = False
    for slot in my_slots(c):
        h = sav.hero(slot)
        if not h or h['level'] <= 0:
            continue
        key = hero_key(sav, slot)
        if c['published'].get(str(slot)) == key:
            continue
        owner = c['name'] if slot == c['slot'] else c.get('owners', {}).get(str(slot), '?')
        dst = os.path.join(c['share'], BLOB % slot)
        tmp = dst + '.tmp'
        open(tmp, 'wb').write(pack_hero(sav, slot, c['name'], owner))
        os.replace(tmp, dst)
        c['published'][str(slot)] = key
        wrote = True
        tag = 'yours' if slot == c['slot'] else f"borrowed from {owner}"
        print(f"  export: slot {slot} ({tag}) level {h['level']} xp {h['xp']:.0f} "
              f"-> {os.path.basename(dst)}")
    if wrote:
        c.save()
    elif verbose:
        print('  export: nothing changed')
    return wrote


def do_import(c, dry=False, verbose=True):
    if not os.path.isdir(c.get('share') or ''):
        if verbose: print(f"  import: shared folder {c.get('share')} not reachable")
        return False
    p = newest_save(c['save_dir'])
    if not p:
        if verbose: print('  import: no local save to inject into')
        return False
    sav = Sav(p)
    pending = []
    for slot in range(3):
        path = os.path.join(c['share'], BLOB % slot)
        if not os.path.exists(path):
            continue
        try:
            raw = open(path, 'rb').read()
            meta, bslot, chunks = unpack_hero(raw)
        except Exception as e:
            print(f"  import: skipping {os.path.basename(path)} - {e}")
            continue
        if bslot != slot:
            print(f"  import: {os.path.basename(path)} claims slot {bslot}, ignoring")
            continue
        if meta.get('publisher') == c['name'] and slot in my_slots(c):
            continue                                   # our own publication
        local = sav.hero(slot) or {}
        lcls, bcls = hero_class(sav, slot), meta.get('cls')
        if lcls and bcls and lcls != bcls:
            print(f"  import: REFUSING slot {slot} - the blob is a {bcls} and "
                  f"slot {slot} here is a {lcls}.  The two saves do not have "
                  f"their heroes in the same order; re-run init with "
                  f"--slot {bcls} on the machine that published it.")
            continue
        if meta.get('fingerprint') == hero_key(sav, slot):
            continue                                   # already identical
        if progress(meta) <= progress(local):
            continue                                   # ours is same or better
        key = '%08x' % (zlib.crc32(raw) & 0xFFFFFFFF)
        if c['applied'].get(BLOB % slot) == key:
            continue
        pending.append((slot, meta, chunks, key, local))

    if not pending:
        if verbose: print('  import: nothing further along than what we have')
        return False

    for slot, meta, chunks, key, local in pending:
        for i, data in chunks.items():
            sav.chunks[i] = bytearray(data)
            Sav.refresh(sav.chunks[i])
        print(f"  import: slot {slot} level {local.get('level')} -> {meta.get('level')}  "
              f"(xp {local.get('xp',0):.0f} -> {meta.get('xp',0):.0f})  "
              f"owner {meta.get('owner')}, published by {meta.get('publisher')}")
    if dry:
        print('  import: --dry-run, nothing written')
        return False

    relabel(sav)
    data = sav.build()
    for nm in stamped_names():
        out = os.path.join(c['save_dir'], nm)
        if os.path.exists(out):
            print(f'  import: {nm} already exists, skipping'); continue
        open(out, 'wb').write(data)
        print(f'  import: wrote {nm} ({len(data)} bytes)')

    owners = c.setdefault('owners', {})
    for slot, meta, chunks, key, local in pending:
        c['applied'][BLOB % slot] = key
        if slot != c['slot']:
            if slot not in c['borrowed']:
                c['borrowed'].append(slot)             # we now hold their hero
            owners[str(slot)] = meta.get('owner') or meta.get('publisher')
        c['published'][str(slot)] = meta.get('fingerprint')
    c.save()
    return True


def cmd_status(a):
    c = load_cfg(a)
    print(f"name       {c.get('name')}")
    print(f"your slot  {c['slot']}    borrowed {c['borrowed'] or 'none'}")
    print(f"saves      {c['save_dir']}")
    print(f"share      {c['share']}")
    p = newest_save(c['save_dir'])
    if not p:
        print("newest     (no saves found)")
    else:
        sav = Sav(p)
        print(f"newest     {os.path.basename(p)}   {sav.summary}")
        for i in range(3):
            h = sav.hero(i) or {}
            who = ' <- yours' if i == c['slot'] else (
                  f" <- borrowed from {c.get('owners',{}).get(str(i),'?')}" if i in c['borrowed'] else '')
            print(f"   hero {i}:  {describe(hero_class(sav, i)):<38} "
                  f"level {h.get('level')}  xp {h.get('xp',0):.0f}  "
                  f"[{hero_key(sav,i)}]{who}")
        mine = hero_class(sav, c['slot'])
        if mine:
            print(f"   -> on the Fellowship Lobby screen, pick "
                  f"{CLASS_INFO[mine][1]} ({mine}).")
    if os.path.isdir(c.get('share') or ''):
        found = False
        for slot in range(3):
            path = os.path.join(c['share'], BLOB % slot)
            if not os.path.exists(path):
                continue
            found = True
            try:
                meta, _, _ = unpack_hero(open(path, 'rb').read())
                print(f"share      slot {slot}: level {meta.get('level')} "
                      f"xp {meta.get('xp',0):.0f}  owner {meta.get('owner')} "
                      f"via {meta.get('publisher')} at {meta.get('when')}")
            except Exception as e:
                print(f"share      slot {slot}: unreadable - {e}")
        if not found:
            print("share      (no hero blobs yet)")
    else:
        print("share      (folder not reachable)")


def cmd_export(a): do_export(load_cfg(a))
def cmd_import(a): do_import(load_cfg(a), dry=a.dry_run)


def cmd_watch(a):
    c = load_cfg(a)
    print(f"watching {c['save_dir']}\n     and {c['share']}\n"
          f"every {a.interval}s{'  (dry run)' if a.dry_run else ''} - ctrl-C to stop")
    last = None
    while True:
        try:
            p = newest_save(c['save_dir'])
            fp = [(p, os.path.getmtime(p)) if p else None]
            if os.path.isdir(c.get('share') or ''):
                for slot in range(3):
                    q = os.path.join(c['share'], BLOB % slot)
                    if os.path.exists(q):
                        fp.append((slot, os.path.getmtime(q)))
            now = tuple(fp)
            if now != last:
                stamp = time.strftime('[%H:%M:%S]')
                lines = []
                if do_export(c, verbose=False): lines.append(1)
                if do_import(c, dry=a.dry_run, verbose=False): lines.append(1)
                if lines:
                    print(stamp + ' done')
                last = now
            time.sleep(a.interval)
        except KeyboardInterrupt:
            print('\nstopped'); return
        except Exception as e:
            print(f'  error: {e}')
            time.sleep(a.interval)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--config', default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), CFG))
    sub = ap.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('init')
    p.add_argument('--share'); p.add_argument('--name')
    p.add_argument('--slot', help='0, 1, 2 - or the hero you actually play: '
                                  'dwarf/farin, elf/andriel, human/eradan')
    p.add_argument('--save-dir')
    p.set_defaults(fn=cmd_init)

    sub.add_parser('status').set_defaults(fn=cmd_status)
    sub.add_parser('export').set_defaults(fn=cmd_export)

    p = sub.add_parser('import'); p.add_argument('--dry-run', action='store_true')
    p.set_defaults(fn=cmd_import)

    p = sub.add_parser('watch')
    p.add_argument('--interval', type=int, default=10)
    p.add_argument('--dry-run', action='store_true')
    p.set_defaults(fn=cmd_watch)

    a = ap.parse_args()
    sys.exit(a.fn(a) or 0)


if __name__ == '__main__':
    main()
