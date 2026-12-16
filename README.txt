============================================================
 War in the North - Co-op Hero Sync
 Author:  Imyala
 Version: 1.5.1
 Licensed under MIT. Copyright (c) 2026 Imyala.
 Keep this header intact in forks and redistributions.
============================================================

War in the North: Legacy Edition - Co-op Hero Sync
===================================================
For The Lord of the Rings: War in the North - Legacy Edition (Steam 2523770).

THE PROBLEM
  In co-op the host's save IS the game state.  The Fellowship Lobby lets you
  choose which of the three heroes you take, but the one you get is THEIRS,
  and everything you earn lands in THEIR file - which is why the gear you
  found last session is not there the next time.  There is no "bring my own
  character", and the engine has no channel to send one.  COOP-FINDINGS.txt
  shows how that was established out of the two executables.

WHAT THIS DOES
  Each player claims one of the three heroes - Farin the dwarf, Andriel the
  elf or Eradan the human - and always picks that one in the lobby.  A single
  small file per claimed hero lives in a folder both machines sync.  Before
  the host loads, your current hero is folded into a fresh save automatically,
  so the hero you pick IS your character, at your level, with your gear.
  After the session, your progressed hero is folded back into your own save.
  Neither of you ever opens the save folder or sends a save file.

  Two things it cannot change, because they are the game's design: cash is
  one pot for the whole party, and in co-op you can only change character
  between missions, not during one.

  What crosses is ~10 KB: your inventory and character record only.  Not your
  campaign, not your quests, not your position, not your other two heroes.

WHY A SHARED FOLDER IS NEEDED
  Your character has to physically get from your PC to his.  The game cannot
  carry it: its network protocol has no channel for character data at all -
  the host's save simply IS the game state, which is the whole reason this
  package exists.  So something outside the game has to move 10 KB between
  the two machines, and a folder you both already sync is the only option
  that needs no ports, no server and no thinking about it afterwards.

  This is ONE-TIME setup.  After the folder is picked, playing involves no
  input from either of you - start `watch`, play, done.

  Any of these work; pick whichever you already have:
    OneDrive     - already installed on Windows 10 and 11.  Make a folder,
                   right-click it, Share, send him the link.  Usually the
                   shortest path because neither of you installs anything.
    Dropbox      - same idea, shared folder.
    Google Drive - needs Drive for desktop so the folder exists on disk.
                   A browser-only Drive will NOT work; the script needs a
                   real folder it can read and write.
    Syncthing    - no cloud account, direct machine to machine.
    A LAN share  - only if you are on the same network.

  Whatever you use, it has to appear as a normal folder in Explorer with a
  drive letter or path.  That is the only requirement.

1.5.1 - INSTALLER HARDENING
  The hero sync and the save keys are byte-for-byte 1.5.  install.bat now
  checks that the "python" it found really is Python 3 (not the Microsoft
  Store placeholder), and the save-key patcher prints its version and the
  game build first and explains "the game is still running" in plain words.

1.5 - GAME UPDATE (Patch 2 / v1.000.004, 3 Nov 2026)
  The Patch 2 executable no longer imports GetKeyState, which the F5/F6 key
  stub polled through the import table, so the bundled patcher stopped with
  "GetKeyState is not imported by this executable" and the keys were gone.
  This package now ships witn_patch.py 1.9 (the same one as Ultrawide 1.9),
  which resolves GetKeyState at run time instead; the keys behave exactly as
  before and the save path it arms (CheckpointMgr::RequestSave) is unchanged
  in the new build.  The save tools: the container is unchanged (version 99,
  29 chunks, same writer); only the per-chunk format stamp moved again, to
  0x000885D8 (changelist 558552), and witn_save.py verify now accepts it.
  Saves played across the update mix stamps, and that is fine.  witn_save.py
  also picks up the sync-lobby command from the BYOH work (1.6).

1.4 - GAME UPDATE (Patch 1, 15 Sep 2026)
  Steam replaced witn.exe, which removes the F5/F6 keys until install.bat is
  run again; the bundled patcher (witn_patch.py 1.7.2) applies cleanly to the
  new build and recognises it, parking the stale witn.exe.original as
  witn.exe.original.build-<stamp>.  The save tools are unaffected: the save
  layout did not change.  The only visible difference is the per-chunk format
  stamp, which is the game's changelist number (0x0008172B now, 0x0007EE02
  before) - witn_save.py verify accepts both; a save played across the update
  mixes them and that is fine.  This package now ships the same witn_patch.py
  as Save Keys 1.4 (the 1.3 package still carried the old F5 wiring).

REQUIREMENTS
  Python 3 - https://www.python.org/downloads/
  Tick "Add python.exe to PATH" on the installer page.
  Both players need this package and a shared folder.

SETUP (once, on each machine)
  1  Copy these files into your game folder (the one with witn.exe).
  2  Double-click install.bat.  It patches in the F5 quicksave key and then
     asks for your shared folder, your name and which hero is yours.

  Or by hand:
     python witn_patch.py --no-res --no-gui        (quicksave key only)
     python witn_save.py info "%LOCALAPPDATA%\Aspyr\War in the North\<a save>.sav"
     python witn_coop.py init --share "D:\Dropbox\witn" --name YOURNAME --slot elf
     python witn_coop.py status
     python witn_coop.py watch

  --slot takes dwarf/farin, elf/andriel, human/eradan, or a bare 0/1/2.  Name
  it if you can: the two saves do not have to list their heroes in the same
  order, and the tool reads each hero's class out of his own armour rather
  than trusting the number.

  Run `status` before anything else - it lists all three heroes with their
  class, level and XP, and names the one to pick in the lobby.  You and your
  friend MUST claim different heroes.

A SESSION
  1  Both leave `witn_coop.py watch` running.
  2  He hosts.  His copy has already folded your hero into a fresh save, which
     is the newest entry in Continue - he loads that.
  3  You join and pick YOUR hero on the Fellowship Lobby screen.  Always the
     same one.  That is what makes it yours.
  4  Play.  F5 saves whenever you want.
  5  His autosaves carry your progressed hero, his watcher publishes it back,
     yours folds it home.  Your solo game carries on from there.

WHY OWNERSHIP MATTERS
  You publish your own slot, plus any slot you have borrowed - someone else's
  hero currently sitting in your save.  You never publish a slot you neither
  own nor borrowed.  That rule is load-bearing: in single player all three
  heroes level together, so your copy of his hero is not his hero, and
  publishing it would roll his progress back.  Because only the owner or a
  borrower ever publishes a slot, "furthest along wins" is a safe merge and a
  stale file can never undo anything.

SAFETY
  Nothing is ever overwritten.  Every import writes a NEW lotr_/auto_ pair
  with the current timestamp; existing saves are untouched.  Undo is deleting
  a file.  `--dry-run` on import and watch shows what would happen without
  writing anything.

  Back up your save folder once before you start, just on principle:
     %LOCALAPPDATA%\Aspyr\War in the North

THE SAVE FORMAT, IF YOU CARE
  version 99.  u32 version, u32 size[29], 512 bytes of UTF-16 summary, then 29
  bit-packed chunks back to back, zero-padded to 512 bytes.  Every chunk opens
  with u32be 0x60 (header bits), u32be 0x0007EE02 (format stamp) and
  u32be crc32 of its own payload - so a chunk lifts cleanly from one save into
  another and stays self-consistent.  Chunks 12/13/14 are the three hero
  records (level at +0x10, XP float at +0x14, unspent points, four attribute
  floats); 5/6/7 the inventories; 21 the level itself.

  witn_save.py exposes all of it:
     python witn_save.py info   SAVE.sav
     python witn_save.py chunks SAVE.sav
     python witn_save.py verify SAVE.sav
     python witn_save.py transplant --from A.sav --into B.sav --out NEW.sav
     python witn_save.py set SAVE.sav --out NEW.sav --hero 1 --level 12

TEST IT FIRST
  Before pointing this at anything you care about, make a transplant by hand
  and load it:
     python witn_save.py transplant --from MINE.sav --into MINE_OLD.sav ^
                                    --out "%LOCALAPPDATA%\Aspyr\War in the North\lotr_2026-01-01_12-00-00_0.sav"
  If it loads with the right party, the automation on top of it is sound.

This is a patcher and a save tool.  It edits your own installed copy, which is
why no game file is included here.
