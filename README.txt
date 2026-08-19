War in the North: Legacy Edition - Co-op Hero Sync
===================================================
For The Lord of the Rings: War in the North - Legacy Edition (Steam 2523770).

THE PROBLEM
  In co-op the host's save IS the game state.  Join someone and you are handed
  one of THEIR three heroes, and everything you earn lands in THEIR file.
  There is no "bring my own character".

WHAT THIS DOES
  Each player claims one of the three hero slots.  A single small file per
  claimed hero lives in a folder both machines sync - Dropbox, OneDrive,
  Google Drive, Syncthing, a LAN share, anything.  Before the host loads, your
  current hero is folded into a fresh save automatically.  After the session,
  your progressed hero is folded back into your own save.  Neither of you ever
  opens the save folder or sends a save file.

  What crosses is ~10 KB: your inventory and character record only.  Not your
  campaign, not your quests, not your position, not your other two heroes.

REQUIREMENTS
  Python 3 - https://www.python.org/downloads/
  Tick "Add python.exe to PATH" on the installer page.
  Both players need this package and a shared folder.

SETUP (once, on each machine)
  1  Copy these files into your game folder (the one with witn.exe).
  2  Double-click install.bat.  It patches in the F5 quicksave key and then
     asks for your shared folder, your name and your hero slot.

  Or by hand:
     python witn_patch.py --no-res --no-gui        (quicksave key only)
     python witn_save.py info "%LOCALAPPDATA%\Aspyr\War in the North\<a save>.sav"
     python witn_coop.py init --share "D:\Dropbox\witn" --name YOURNAME --slot 2
     python witn_coop.py status
     python witn_coop.py watch

  Run `status` before anything else - it lists all three heroes with their
  levels so you can see which slot is the one you actually play.  You and your
  friend MUST pick different slots.

A SESSION
  1  Both leave `witn_coop.py watch` running.
  2  He hosts.  His copy has already folded your hero into a fresh save, which
     is the newest entry in Continue - he loads that.
  3  You join and take your hero.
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
