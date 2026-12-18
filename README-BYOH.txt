============================================================
 War in the North - Bring Your Own Hero
 Author:  Imyala
 Version: 1.12.3
 Licensed under MIT. Copyright (c) 2026 Imyala.
 Keep this header intact in forks and redistributions.
============================================================

BRING YOUR OWN HERO - co-op with your own character
===================================================

WHAT IT IS
  In War in the North, when you join a friend's co-op game you play one of
  HIS three heroes, and everything you earn stays in HIS save.  This mod makes
  the game bring YOUR character into his session instead: you play your own
  hero, at your level, with your skills and gear, and the progress you make
  comes home to your own save.  Both of you can play solo and keep everything,
  then play co-op and keep everything, in either direction.

  It is the "inside the engine" version of the Co-op Hero Sync mod: the game
  itself carries the character over the network.  No shared folder, nobody
  editing saves by hand.


STEAM DECK / HANDHELDS - STILL A WORK IN PROGRESS
  The Windows PC version is the finished one.  The Steam Deck and handheld
  version (the separate -Handheld package: byoh-apply-deck and the .sh
  scripts) is still being worked on and may not install or behave properly
  on every device yet.  Use it only if you are happy to test it, back up
  your save folder first, and report what you find.


1.12.3 - TIDY-UP RELEASE (the mod itself works exactly as in 1.12.2)
  Nothing about how the mod plays has changed: same hooks, same network
  protocol, same hero bank files, so 1.12.3 is compatible with 1.12.2.
    * wording cleaned up throughout the files and the log, and the licence
      note updated;
    * the Steam Deck / handheld package is now clearly marked as a work in
      progress (see above).


1.12.2 - WORKS ON PATCH 2 (the game's 3 November 2026 update, v1.000.004)
  Steam's Patch 2 replaced witn.exe, which removed the mod, and 1.12.1 then
  refused to go back in ("a game build BYOH does not know").  That refusal
  was the mod being careful, not broken saves - nothing of yours was
  touched.  1.12.2 knows the new build:

    * every engine address the mod uses was carried over to Patch 2 and
      cross-checked against the executable (the functions the mod calls are
      instruction-for-instruction the same as Patch 1; only addresses moved);
    * one of the twelve hooks sits on a function the update rebuilt, so that
      hook has a second flavour for Patch 2 and the installer picks the one
      that matches your game;
    * Patch 2 dropped a Windows keyboard call the mod kept as a fallback for
      the F7 sync key; the key has used a different call since 1.6, so
      nothing changes for you.

  The network protocol and the hero bank files are unchanged from 1.12 /
  1.12.1.  BOTH PLAYERS still need the mod, and both need to be on the same
  game version (Steam keeps you there).  The launch build and Patch 1 are
  still supported by the same package.

  Honest note: this release was checked against the game's executable byte
  by byte, and the unit tests pass, but a two-player session on Patch 2 had
  not been played when it was packaged.  Back up your save folder before the
  first session (you should anyway), and if something is off send byoh.log
  from both PCs.

  The installers also say which version they are and which game build they
  found as their first lines, and install-byoh.bat now checks that the
  "python" it found really is Python 3.


1.12.1 - STEAM DECK, LINUX AND ANDROID HANDHELDS
  A second package, BringYourOwnHero-v1.12.1-Handheld.zip, carries the same
  mod with shell scripts (install-byoh.sh etc.) in place of the .bat files
  and README-BYOH-handheld.txt with the Steam Deck / Retroid Pocket (Winlator,
  GameHub, Termux) steps and save-folder locations.  The code inside is
  identical; both packages also carry byoh-apply.exe, a no-Python installer
  (a delta against the stock exe, checked by CRC) - the only way to install
  on an Android handheld, and handy on a PC without Python.  In both
  packages witn_byoh.py now never needs a compiler (the
  built objects ship and are used as they are - clang only rebuilds them
  when a source is newer, or with --compile) and witn_save.py finds the save
  folder inside a Proton or Wine prefix by itself.  A Windows player and a
  Deck player can play together: the exe is the same exe.



  The friend's host log from 1.10 finally named the spare-hero path.  Every
  so often the game hands the spare companion an XP "item" worth the GUEST'S
  ENTIRE XP TOTAL (39075 in the log - my Andriel's XP to the point) and
  posts "<hero> gained a level" to the host.  That is the game's own "keep
  the companions level with the party" routine; in stock co-op it is
  invisible because every hero in the party is the host's own, and with a
  guest's hero in the party it is the whole bug.  1.9's fence swallowed the
  award (so the level never moved), but the notice was posted regardless -
  that was the popup, over and over, because the game kept trying.

  1.12 puts the same fence on the giver itself, before the award is made
  or the notice posted: a companion that is not on loan is not handed
  more than a level's worth of XP above the host's own party in one go.
  No award, no popup, no retry noise in the log; honest awards (kills,
  quests) pass as before.  The 1.9 fence stays as the backstop.


1.11 - WHAT CHANGED (the host asks the lobby; plain file names)
  The test with me hosting: my friend (level 2, no byoh_hero.txt on his PC)
  joined and got MY Farin at level 11.  His log-free machine could not say
  which hero he plays, mine lent nothing (the 1.9 rule), so the game gave
  him the host's own hero - which is stock co-op, and exactly the thing the
  mod exists to replace.  The 1.9 "the client works it out from the game"
  detection never fired on his side either (the entity that carries the
  guest's user id is not loaded through the path it watched).

  1.11 stops asking the client at all.  The one place the game itself says
  who plays what, BEFORE anything is loaded, is the Fellowship Lobby: every
  pick a guest makes reaches the host as a lobby message, and the host now
  reads it (a small hook on that message's handler - it only looks, nothing
  is changed) and lends that hero, and only that hero.  The lobby's word
  wins over byoh_hero.txt and over the client's own detection, because it is
  what the game is about to spawn.  byoh_hero.txt is still honoured when the
  lobby said nothing (it should not happen; the log will say if it does).
  The host log now says "lobby - user N picked hero slot S" and "hero known
  from the lobby".

  FILE NAMES.  The mod's files in your save folder no longer carry my
  handle - this mod is used by people who are not me:
      imyala_byoh.log      ->  byoh.log
      imyala_farin.bin     ->  byoh_farin.bin      (eradan / andriel likewise)
  Old bank files are still read if the new name is not there yet, and the
  next checkpoint writes the new name; the old ones can be deleted after
  that.  Old logs are simply left behind.  sync-lobby.bat reads both names.


1.10 - WHAT CHANGED (chat shows names, not Player1)
  The game's text chat (the Text Chat mod turns it on - press T) labels every
  line "PlayerN: ..." - N being the number the host handed you when you
  joined.  That is not a Steam thing and not an Epic thing: the engine builds
  the label itself, from the number, and never asks anyone for a name.  So
  the chat mod could not fix it from the data files, and the earlier attempt
  (witn_chatname.py, which redirected an EOS name lookup) was aimed at a
  different string and stayed unshipped.

  1.10 fixes it inside the executable, where the label is built:
    * your own name comes from   byoh_name.txt   in your save folder if you
      make one (any text, first line, up to 64 bytes) - or, without that
      file, from your STEAM PROFILE NAME (the game's own Steam link is asked,
      nothing new is loaded).  Epic / GOG / offline: use the file.
    * the names travel over Bring Your Own Hero's own message when players
      say hello (the same moment heroes are exchanged), so BOTH machines show
      both names.  With three or more, the host passes every name on.
    * anyone whose name is not known - a player on an older version, or on no
      mod at all - keeps showing as PlayerN.  Nothing else about chat changes.
  The name also shows in single player.  It is picked up once per session,
  so change byoh_name.txt before you host or join, not during.
  The log says "chat name: Steam persona name, bytes N" (or "byoh_name.txt")
  once per session and never the name itself.

  1.10.1: one log line ("banked <hero> ... -> C:\Users\...") still printed
  the full path of the bank file, i.e. the Windows user name.  It prints the
  file name only now, and the logger itself cuts any drive path down to its
  file name as a last line of defence, so no future line can leak one.
  Nothing else changed - 1.10 and 1.10.1 play together.


1.9 - WHAT CHANGED (the spare hero, and a log you can hand to anyone)
  The 1.8 test: the host's OWN hero stayed at his level (that path is closed),
  but his SPARE hero - the spare companion nobody plays - still jumped to the
  guest's level a few seconds after the join, and switching to that spare
  then pulled his other heroes up to it.  Something else levels a hero, and
  the host's log from that run does not show what (no line of 1.8's appears
  in it, so make sure the host is actually on 1.8 or later - the first host
  checkpoint should print "ignoring SaveStateMsg").

  1.9 does three things about it:
    * every path that can change a hero's level on the host is now LOGGED
      with the engine address it came from ("[byoh] trace addxp / apply-block
      / hero-record ...").  One more host log names the culprit outright.
    * a FENCE: while a hero is on loan, no hero that is NOT on loan can be
      pushed more than about a level's worth of XP above the rest of the
      host's own party in one step - the award or the block is swallowed and
      the log says "BLOCKED".  Honest play never does that (the game shares
      every award across the party), so the fence only ever bites the bug.
      The spare hero should now stay at the host's level during the session
      as well as after it.
    * the client works out which hero it controls FROM THE GAME (the entity
      whose user id is its own) the moment it spawns, writes byoh_hero.txt
      to match, and tells the host.  Without a declared hero the host now
      lends NOTHING (the old "lend every class the guest sent" fallback is
      how a guest's spare hero got into the host's party in earlier logs -
      the friend's log shows eradan lent alongside andriel twice).

  The log no longer contains your Windows user name (it used to print the
  full path of the save it read); it is safe to post.

  Also answered from the same test:
    * "the map shows what I unlocked": what the guest sees on the travel map
      is the host's world state (the host picks the destination; the client
      only mirrors it).  The screenshot shows Fornost lit because the host
      had just been given the Fornost quest ("New Quest: Fornost" a minute
      earlier).  If the host sees fewer lit nodes than the guest at the same
      moment, send both screenshots - that would be new.
    * "Imyala Lvl 11" on the character screen after a session where you were
      12: that line is the party summary the lobby reads from the save and it
      follows Farin, the hero that never went to co-op (sync-lobby folds the
      banks into the summary; farin has no bank, so it stays 11).  In game
      everything is 12, as you saw.  Cosmetic; run sync-lobby.bat after a
      session if it bothers you.


1.8 - WHAT CHANGED (the host's heroes no longer turn into the guest's level)
  The bug: you (level 12) join a friend's game (level 1), play your own hero,
  go home with your progress intact - and a while later HIS hero and his two
  spare heroes are all level 12 (and his items are gone).  1.5 through 1.7
  guarded the save chunks and it kept happening, so this time the engine was
  read end to end.  It is two stock behaviours that stock co-op never trips
  over, because in stock co-op every hero in the party is the host's and they
  are all the same level:

    1  Every time the JOINING player's game checkpoints (the host's
       checkpoint tells it to, and F6 does too), it packs its hero's whole
       persistent block - every stat including XP and level, and the item
       list - into a "SaveStateMsg" and sends it to the host.  The host's
       handler for that message does not look up whose hero it was.  It
       takes its own FIRST LOCAL PLAYER - the host's own controlled hero -
       and writes the guest's block straight into it.  With the host's own
       hero the guest's block is the same hero at the same level with the
       same shared bag, so nothing shows.  With YOUR hero it makes the
       host's hero level 12 with your stats and an item list that is not
       his - that is the "no items".
    2  Whenever the host's game loads a map or a save it reads the party XP
       stored in the save (which the host's OWN hero wrote at the last
       checkpoint) and raises every hero below it up to it.  That is how the
       game keeps all three heroes level.  After step 1 the host's hero IS
       level 12, so the next checkpoint writes level-12 party XP, and the
       next load lifts the spare heroes to match.  Play on for a bit, or come
       back solo, and the whole roster is your level.

  1.8 closes both on the HOST:
    * a SaveStateMsg from a client whose own hero is on loan is ignored
      (the host is already simulating that hero; the message carries nothing
      it does not have);
    * the XP catch-up skips a hero on loan, so a guest who is BELOW the
      host's level keeps their own level too, instead of being pulled up.
  The host's spare hero is still caught up to the HOST's level, exactly as in
  single player.  The guest's side is unchanged - it already worked.

  Who needs it: BOTH players install 1.8, but the fix runs on the host, so
  the friend who hosts MUST be on 1.8.  Anything that already happened is in
  his save for good (the game wrote it at its own checkpoints): he should go
  back to a save or backup from before the co-op session.  witn_save.py
  cannot safely de-level a hero (skill points, attributes and gear all hang
  off the level), so a backup is the only clean way back.
  The host's log now says "ignoring SaveStateMsg from user N" the first time
  it happens and "XP catch-up skipped for lent hero" on the first map load
  with a lent hero - if you do not see those lines on the host, the host is
  not on 1.8.


1.7 - WHAT CHANGED (the game's Patch 1 - install 1.7 or do not play co-op)
  Steam updated War in the North on 15 September 2026 (Patch 1, v1.000.003).
  The update replaces witn.exe with a new build, which does two things to
  this mod:

    * it REMOVES the mod: Steam writes a stock executable, so after the update
      nobody has BYOH (or the widescreen/save keys) until they reinstall.
    * it MOVES every engine address the mod relies on.  1.6 carried one fixed
      table of addresses for the launch build and would have written them into
      the new executable unchecked - a crash at best, a corrupted save at
      worst.  1.7 carries a table PER GAME BUILD, identifies the build first
      (from the executable's own link stamp), REFUSES a build it does not know,
      and cross-checks the chosen table against the executable by byte
      signature before writing anything.  Both the launch build and Patch 1 are
      in.

  What Patch 1 changed underneath: nothing in the save system this mod hooks.
  Every function BYOH calls or patches (the message registry, the stream
  reader/writer, SaveData's chunk store, the checkpoint save, the network
  manager and its vtable) is instruction-for-instruction identical in the new
  build - only its address moved.  The one visible change is that each chunk
  in a .sav now carries the new build's stamp (0x0008172B instead of
  0x0007EE02 - it is the game's changelist number); the engine writes it and
  the mod never looks at it.  Old bank files (byoh_*.bin) are fine.

  After ANY future game update: run install-byoh.bat again (and the widescreen
  installer first, if you use it).  If the installer says it does not know the
  build, do not force it - rebase_witn.py derives the new table, and
  the mod refuses until a table for that build has been added and checked.

  Housekeeping the installer now does for you: the witn.exe.byohbak from
  before the update is a copy of the OLD game and must never be restored over
  the new one, so it is kept aside as witn.exe.byohbak.build-<stamp> and a
  fresh backup is taken.  uninstall-byoh.bat likewise refuses to restore a
  backup from a different game build; Steam's "Verify integrity of game
  files" is the way back to stock in that case.


1.6 - WHAT CHANGED (F7 now actually works)
  The F7 "ask the host to save and send my hero back now" key had never fired
  for anyone - not once in any log.  The mod was reading the key through the
  Windows message queue (GetKeyState), and this engine takes its keyboard from
  raw input, so that queue never saw it.  1.6 reads the key state directly
  (GetAsyncKeyState).  The joining PC's log now shows "sync key pressed" and
  the host's shows "sync requested by user" when you press it.

  Known and being worked on: the game shares experience across the whole
  party, so while a level-12 guest is in the session the host's other heroes
  are levelled up to match by the game itself, and his checkpoint then keeps
  it.  That is the engine's rule, not a chunk the mod copies; the fix (keeping
  the host's heroes on their own progression) is the next thing, and it needs
  the host's before/after save files to be built against real data.


1.5 - WHAT CHANGED (read if a host's fresh save still got the guest's level)
  1.4's "only the hero you control" fix worked (the host log shows exactly one
  hero lent), yet a brand-new host save still came back with the guest's level
  and skill points - and an EMPTY inventory.  That odd mix was the clue: the
  engine keeps a seventh, "whole player" chunk per hero (chunks 1/2/3) that it
  writes at every checkpoint and prefers when loading, and the mod had never
  carried, snapshotted or restored it.  So the host's own inventory came back
  (restored) while the whole-player chunk kept the guest's stats.  1.5 treats
  that chunk as part of the hero everywhere: it travels with the guest, it is
  snapshotted and put back on the host at every checkpoint AND on leaving the
  session, and it is banked and folded into your own game - which also makes
  your own level show correctly in solo straight away.
  Both players must be on 1.5: the two sides now check they speak the same
  protocol and log a clear line if not, rather than swapping half a hero.
  Old bank files (byoh_*.bin) still load; they are upgraded the next time
  your hero comes back from a co-op game.

  If a host's save was hit by this: it is the game's own checkpoint that
  wrote it, so start that campaign again from a save made before the co-op
  session, or a new game, then play on 1.5.


1.4 - WHAT CHANGED (read if the spare hero took the guest's character)
  1.3 protected the host's save, but it still lent the guest's hero to BOTH of
  the host's non-played heroes - so the spare companion turned into a copy of
  the guest's character on screen.  1.4 lets each player say which ONE hero they
  actually play, so only that hero is carried across and the spare companion stays
  the host's own.

  >>> DO THIS ONCE:  put a small text file called   byoh_hero.txt   in your
  save folder (same place as the log), containing just the name of the hero you
  play in co-op - one word:

       farin        (the dwarf)
       eradan       (the human)
       andriel      (the elf)

  Both players should make one, each naming their own hero.  Without it, the
  mod falls back to the old behaviour (guest hero copied onto the spare
  companion too), so it's worth the ten seconds.  Change heroes later?  Edit
  the file.

  With it set, the host substitutes only your hero; the spare companion is the
  host's own character and now even keeps the experience it earns in co-op.

  Recovering a save an earlier version corrupted: the mod never writes .sav
  files itself, so load an autosave from before the co-op session (or a backup)
  to get your real characters back, then play on 1.4.


1.3 - WHAT CHANGED (read if 1.2 corrupted a host's other heroes)
  1.2 finally carried the hero across and let a guest play their own character.
  But it had a serious flaw: on the HOST, the guest's hero was dropped straight
  into the host's live save data, and the host's next checkpoint wrote that
  whole save data - guest hero included - into the HOST'S OWN save file.  So
  the host's other two characters came back wearing the guest's level and gear,
  and once a save was corrupted that way it would then carry the wrong hero
  into the next game.  Two fixes:
    * The host now takes a snapshot of its own hero for any slot it lends to a
      guest, and after every checkpoint - once the guest's progress has been
      read out and sent back to them - it puts its own hero back into the save
      data before the game writes the file.  The host's played character still
      saves normally; the lent slots never touch the host's save again.  A map
      change mid-session re-lends the guest's latest copy, so nobody reverts.
    * Your own hero now also picks up your banked co-op progress when you HOST,
      not only when you play solo.  Before this, hosting loaded your character
      straight from the save file and ignored a higher level you had reached as
      a guest; now the newer of {save, bank} wins in both cases.

  Recovering a save 1.2 corrupted: the mod never writes .sav files itself, so a
  corrupted host save came from the game's own checkpoint.  Load an autosave
  from before the co-op session (the game keeps timestamped ones), or restore a
  backup.  Your banked heroes (byoh_*.bin) are your true progress and are
  safe.


1.2 - WHAT CHANGED (read if 1.1 crashed you on join)
  1.1's log proved the crash was not timing - the last line was always
  "calling SendTo", the moment the game serialises the hero message onto the
  wire.  Reading the disassembly turned up two real faults in how 1.1 built
  that message, both now fixed:
    * The message carried only an 11-entry method table.  Real network
      messages in this engine expose 83 methods, and the send path calls some
      of the higher ones (which channel, how reliable, ...).  1.1's message
      ran off the end of its own table into neighbouring data and jumped to
      garbage - the crash.  1.2 gives the message the engine's full 83-entry
      table and overrides only the handful it needs, exactly the way the
      game's own messages are built.
    * The hero payload was attached with the wrong field descriptor (a plain
      "integer" one), so only four bytes would ever have gone across even if
      it had not crashed.  1.2 uses the same stream descriptor the game's own
      save-state message uses, so the whole hero travels.
  1.2 also logs, right before the send, the network connection it resolved
  and the exact engine function the send will jump into - so if anything is
  still wrong the log names it precisely.


1.1 - WHAT CHANGED (read if 1.0 crashed you on join)
  1.0 crashed the JOINING player the instant it tried to contact the host,
  because it sent before the network link to the host was actually built.
  1.1 does two things: it WAITS until that link is up before sending, and it
  writes a running breadcrumb to the log ("[byoh] . ...") before each step,
  so if anything still goes wrong the LAST line in the log names the exact
  spot.  If it crashes again, the single most useful thing you can send me is
  byoh.log from the joining PC - the last line is the answer.

  Optional isolation switch: create an empty file called  byoh_nosend.txt
  in your save folder (same place as the log).  With it there, the mod still
  loads and registers but sends nothing - so if the game then joins WITHOUT
  crashing, we know the crash is in the send, not the load.  Delete the file
  to go back to normal.


BOTH PLAYERS MUST INSTALL IT
  The host's game has to be told to load your hero, and your game has to send
  it.  A stock game can do neither.  If only one side has the mod, nothing
  breaks - you simply get normal co-op (host's heroes), and the log says why.


INSTALL
  Put every file from the package into your game folder - the one with
  witn.exe - and double-click:

     install-byoh.bat

  If it does nothing, you do not have Python installed: get it from
  python.org, tick "Add Python to PATH" during setup, then run it again.
  (The code itself is prebuilt; you do not need a compiler.)

  Already had the probe build from before?  Run install-byoh.bat again - it
  upgrades in place.

  NO PYTHON?  Double-click  byoh-apply.exe  in the game folder instead.  It
  is a tiny program that carries the mod as a delta against the stock
  witn.exe (it copies the game's own bytes from your file and adds the
  mod's), checks the result and writes it - the same file the .bat makes,
  byte for byte.  It only accepts a stock witn.exe of a game build it
  knows, and leaves anything else alone.  To remove:  byoh-apply.exe revert
  from a command prompt, or copy witn.exe.byohbak over witn.exe.  (It is
  also how the mod installs on Android handhelds; the handheld package has
  a native Steam Deck twin, byoh-apply-deck, built from the same source.)


HOW TO PLAY
  1  He hosts as usual - Continue his campaign, Fellowship Lobby.
  2  You join and pick YOUR hero on the Fellowship Lobby screen.  Pick the one
     you actually play in your own game; the mod sends all three of yours and
     the host applies the one you choose.  (You and he must pick different
     heroes, as always.)
  3  Play.  You are on your own character at your own level.
  4  Progress comes back to you every time the host's game saves (any
     checkpoint, or his F5 if he has the save-keys mod).  If you want to force
     one - say before you leave - press F7: it asks the host to save, and your
     hero is sent back straight away.
  5  Next time you play solo, your own campaign picks up that hero exactly
     where the co-op session left it.

  You will see nothing on screen; the whole thing is silent by design.  The
  proof is the level number on your hero in the lobby and in the log below.


THE LOG - how to tell it worked
  %LOCALAPPDATA%\Aspyr\War in the North\byoh.log
  (usually C:\Users\<you>\AppData\Local\Aspyr\War in the North)

  On the JOINING player's PC, a good run looks like:
      [byoh] client: hello to host user 0
      [byoh] client: host runs the mod, sending heroes to user 0
      [byoh] client: read C:\...\lotr_....sav
      [byoh] client: sent andriel level 11 to host 0
      ...later, after a host save or F7...
      [byoh] banked andriel level 11 -> ...\byoh_andriel.bin

  On the HOST's PC:
      [byoh] host: hello from user 1
      [byoh] host: received andriel level 11 from user 1
      [byoh] applied andriel into SaveData (client's own hero)
      [byoh] host: user 1 now plays their own hero, slot 2
      [byoh] host: sent andriel level 11 back to user 1

  If a line you expect is missing, send me both logs - they say exactly which
  step did not happen.


CHAT NAMES (1.10)
  Needs the Text Chat mod for the chat itself (T opens it).  With Bring Your
  Own Hero 1.10 on both PCs, each line is labelled with the player's name:

     Steam         nothing to do - your Steam profile name is used.
     Epic / GOG    put a text file called   byoh_name.txt   in your save
                   folder (same place as byoh_hero.txt and the log:
                   %LOCALAPPDATA%\Aspyr\War in the North\) with the name you
                   want on its first line.  Works on Steam too, if you would
                   rather chat under a different name.

  A player without 1.10 still shows as PlayerN to everyone, and sees
  everyone as PlayerN - the name has to be sent by the mod on their side.
  Names are read once per session; edit the file between games.


WHERE YOUR PROGRESS LIVES
  byoh_farin.bin / byoh_eradan.bin / byoh_andriel.bin in your save
  folder - one per hero, written every time the host's game saves.  When you
  next play solo the game folds the newer of {your save, that file} in, so a
  stale copy can never roll you back.  No existing .sav is ever modified.
  Back up your save folder once before you start anyway.


MAKING THE LOBBY / SAVE LIST SHOW THE RIGHT LEVEL
  The character-select lobby and the save-load list read the level from a short
  summary baked into the save FILE, not from your live game.  The mod updates
  your live game, so after you play one mission (any checkpoint) the game
  rewrites that summary and the lobby shows the right level from then on.
  If you want it right BEFORE you play - straight after a co-op session - run:

     sync-lobby.bat

  It folds your banked co-op progress into your newest campaign save (records,
  gear, and the summary line), keeps a .bak, and checks every chunk before it
  writes.  This is the one thing here that edits a .sav, so it backs it up
  first; if you ever want the old one, rename the .bak.


IF YOU ALSO USE THE WIDESCREEN / SAVE-KEYS MOD
  They work together, in either install order.  If you ever RE-RUN the
  widescreen patcher (witn_patch.py) afterwards, run install-byoh.bat once
  more: the widescreen patcher rebuilds witn.exe from its own clean copy and
  would leave this off that rebuild.


AFTER A GAME UPDATE
  Steam replaces witn.exe, so every exe mod is gone until reinstalled.  Order:
  widescreen/save keys first (install.bat or APPLY-1.5.bat), then
  install-byoh.bat.  Both installers recognise the new build, park the old
  backups under a build-tagged name and start clean; if either says the build
  is unknown, stop and wait for an updated mod rather than forcing it.
  Supported builds right now: the launch build, Patch 1 (v1.000.003,
  15 Sep 2026) and Patch 2 (v1.000.004, 3 Nov 2026 - needs mod 1.12.2 or
  later).


UNINSTALL
  uninstall-byoh.bat   - puts witn.exe back exactly as it was (witn.exe.byohbak).
  Upgrading from an earlier version: just run install-byoh.bat, it replaces
  the old build in place.
  Steam's "Verify integrity of game files" also works.


IF THE GAME CRASHES
  Run uninstall-byoh.bat, send me byoh.log from both PCs and say what
  you were doing (lobby, joining, first checkpoint...).  This is native code
  injected into a shipped executable; it was built from the disassembly and
  confirmed against a live session (see BYOH-FINDINGS.txt), but the join path
  is only ever exercised with two real machines, and the log is written to make
  that first real run diagnosable.


WHAT IT CANNOT DO
  Same design facts as any co-op in this game: cash is one pot for the whole
  party, and you can only change character between missions, not during one.
  Those are the engine's rules, not limits of the mod.


THE DEEP VERSION
  BYOH-FINDINGS.txt - how the save streams, the join path and the message
  system were read out of the executable, what the probe confirmed, and
  exactly what the full build does.  Sources (byoh.c, stubs.S, probe.S,
  test_byoh.c) are all included under MIT.
