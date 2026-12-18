# War in the North: Legacy Edition - Bring Your Own Hero

**Version 1.12.3** · by Imyala · MIT licence

In War in the North, when you join a friend's co-op game you play one of **his** three heroes, and everything you earn stays in **his** save. This mod makes the game bring **your** character into his session instead.

> **Steam Deck / handhelds:** still a work in progress. The Windows PC version is the finished one. The handheld package may not install or behave properly on every device yet, so only use it if you are happy to test, and back up your saves first.

## What it does

- You play your own hero in a friend's game, at your level, with your skills and gear.
- The progress you make comes home to your own save.
- Play solo and keep everything, then play co-op and keep everything, in either direction.
- The host's own heroes and save are left as they were.
- Nothing to set up between you: no shared folder, no sending save files.
- With the Text Chat mod installed, chat lines show player names instead of "Player1".

## How to play

1. The host starts as usual: Continue campaign, Fellowship Lobby.
2. You join and pick **your** hero in the lobby, the one you play in your own game. You and the host must pick different heroes.
3. Play. You are on your own character.
4. Your progress is sent back every time the host's game saves. Press **F7** to force it, for example before you leave.
5. Next time you play solo, your hero is exactly where the co-op session left it.

## Install

**Both players must install it.**

1. Download `BringYourOwnHero-v1.12.3.zip`.
2. Extract every file into the game folder, the one that contains `witn.exe`.
3. Run `install-byoh.bat` (needs Python 3), or run `byoh-apply.exe` if you don't have Python.
4. Back up your save folder once before your first session.

To remove it, run `uninstall-byoh.bat`.

## Good to know

- Works on the launch build, Patch 1 and Patch 2. After a game update, run the installer again.
- Works together with the Widescreen mod. Install Widescreen first, then this.
- If only one player has the mod, nothing breaks. You just get normal co-op.
- The lobby can show your old level straight after a co-op session. Play to one checkpoint in your own game, or run `sync-lobby.bat`, and it corrects itself.
- Cash is shared by the whole party and you can only change hero between missions. Those are the game's rules.

## Known issues

- The spare companion can lose its gear when a joined player leaves.

## Licence

MIT. Fork it, improve it, ship it in your mod pack - just keep my name in the credits and link back to the original and/or my GitHub page. If you release a modified version, say what you changed so people know which parts are yours and which are mine.

This is an unofficial fan mod. It patches your own installed copy of the game and includes no game files.
