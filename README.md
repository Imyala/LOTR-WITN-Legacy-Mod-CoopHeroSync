Bring Your Own Hero — Co-op Mod

Lets a joining player use their own character in a friend's game instead of taking over one of the host's heroes. Your hero, level, skills and gear come with you, and any progress you make is saved back to your own file — not the host's.

Please back up your saves before you start. I've tested it as much as I can, but there may be situations we haven't run into yet that could affect your saves or levelling.


Made by Imyala. MIT licence — fork it, improve it, ship it in a mod pack, but keep Imyala in the credits, link back to this guide, and if you release a modified version say what you changed.






The problem
War in the North runs the whole party on the host's machine. In vanilla co-op a joining player doesn't bring a character — they just take control of one of the host's three heroes. That hero lives in the host's save, so nothing you do carries back to your own game. Leave the session and your friend keeps the levels and loot; you go home with nothing.

The game also treats XP as party-wide: everyone shares a pool, and a catch-up pass keeps the lower-level heroes pulled up toward the highest one. Fine in solo play, but in co-op it means one player's progress quietly rewrites the other's heroes.

What the mod does
When you join, the mod sends your hero from your own save to the host, and the host lends you one slot — the hero you named in your text file. The other slot stays the host's own AI companion.

At every checkpoint the host reads your progress back, sends it to you to bank into your own save, and then restores its own hero before writing its file. Your character never ends up inside the host's save, and the host's characters never end up in yours.

In practice
You play your hero, at your level, with your gear.
XP, skill points and loot you earn go into your own save.
The host's heroes keep their own level and gear the whole way through.
Party-XP catch-up ignores the lent hero, so neither player's levels drag the other's around.
When you leave, both saves are exactly as they should be — yours with your progress, the host's with theirs.
Back up your saves first Edit
Do this before you install the mod. Both the host and the guest need to do it.

This mod reads and writes your save files every time a checkpoint is reached. It has been tested, but it's still a mod that works on your saves. If anything goes wrong, a backup is the only way to get your heroes back as they were.

Why the backup matters
I've tested this mod a lot with a friend across two machines, and it's been working well. But there are only so many situations two people can test. Different saves, levels, heroes and setups could still turn up issues we haven't run into yet.

Please back up your saves before you use it. If something unexpected happens, a backup means you lose nothing. And if you do hit a problem, let me know in the comments so I can fix it for everyone.
Things to know Edit
Playing with different levels
Shared party XP is still part of the game. The difference is that it no longer pulls the other player up to the host's level (or the higher player's level). Each player keeps their own level, but the level gap still changes how the game plays.

Higher level joining a lower level host
You'll be a lot stronger than the enemies.
You won't gain much XP, since the enemies are well below your level.

Lower level joining a higher level host
Enemies will be a lot harder to kill.
You'll level up much faster because of the pooled XP. For example, an enemy that gives you 12 XP at your own level might give you 56 XP in a higher level host's game.
Known issues Edit
AI companion loses its gear when a player leaves
After another player has joined your game and then leaves, your AI companion loses all the equipment and items it was holding. I'm working on a fix for this now.

Lobby shows your old level after co-op
If you level up in someone else's game and then go back to your own lobby, the lobby still shows your old level. This one has been hard to fix.

Workaround: play a bit of your own game until you reach a checkpoint. That forces a save, and the lobby will show your correct level.
In-game chat Edit
In-game chat included
This mod also re-enables the in-game co-op chat, and messages show players' Steam names. You don't need to install the separate Text Chat mod on top of this one.
Installation Edit
Both the host and the guest need the mod installed. It only works when both sides are running the same version.

Before you start: back up your saves
This mod reads and writes your save files, so take a copy first.
Open your save folder.
Copy the whole folder somewhere safe, for example your Desktop, and name it something like WITN_backup_pre-coop.
If you've already played vanilla co-op and your heroes picked up the wrong levels or gear, restore a backup from before that session before using the mod.

Install the mod
Download the latest version from the links below and extract the zip.
In Steam, right-click The Lord of the Rings: War in the North → Manage → Browse local files. This opens your game folder.
INSTALL STEP - click install-byoh.bat
Launch the game once to confirm it starts normally.

Playing
The host starts the game as normal and invites the guest.
The guest joins with their own hero, at their own level, with their own gear.
Progress is saved at every checkpoint: the guest's to the guest's save, the host's to the host's.
