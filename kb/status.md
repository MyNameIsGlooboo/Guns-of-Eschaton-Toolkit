# Status (24 Dec 2026)

1.3.13 is built, not committed (Settings page follows the game's menu, five buttons for a picture that stays small, mod version 14; page checked in a browser, mod 14 and the buttons not tried in game).
1.3.14 (mod 15) removes a crash at game start; the owner started the game with the same change in a tracing copy of mod 14.
Latest build: 1.3.12 (turtle volume slider uses the same Save, Discard and Reset buttons as the other settings, docked at the bottom of Settings; checked in a browser). 1.3.11 (Settings page with a W7m turtle volume slider, mod version 13; the owner confirmed in game that the slider silences the turtle). 1.3.8 (mod version 12 sets window mode and size only at start, level load and Save, after a friend's Ctrl+Enter was undone; not tried in game). 1.3.7 (save times read from the save). 1.3.6 (save slots can be duplicated and deleted, category list beside the inventory, owned/not-owned buttons, unowned items shown by default, Steam manifests read; checked in a browser on copied saves; a duplicated slot is not tried in game). 1.3.5 (two-way graphics sync, not yet tried in game). 1.3.2 (mod version 8: screen 2560x1440 borderless, frame limit 165, VSync off and DLSS Balanced were read back live at game start, and the game saved them. `r.ScreenPercentage` stayed 50 with DLSS Balanced; whether DLSS mode changes the render scale in this game is not known). 1.3.1 (Graphics page, mod version 7; setting DLSS through the game's settings object was tried live and the game's menu showed it; the 1.3.1 mod at game start is not tried yet). 1.2.0 (items of every kind can be added, not only guns; only adding a gun is tried in game). 1.1.4 (asks for the game folder at start when it is not found; Skip works). 1.1.3 (finds the game from the running process, Windows, Steam, then the disks). 1.1.2 (guns no save has listed can be added: base guns from the game's table; a friend of the owner added one and it works in game). 1.1.1 (styles load whatever MIME types Windows has registered). 1.1.0 (update notice, gun pictures fixed).

## Verified

- 0.9.0: the owner tried flying in game and it works (mod version 5).
- 0.8.0: the owner saw the cheat bar in game and it works (mod version 4).
- 0.7.0: 29 tests; fill, compare and packing checked in a browser on copied saves.
- 0.6.0: 26 tests; all four pages checked in a browser at 1180x800, 1000x700 and 860x600, with and
  without art, on copied saves. The app window itself was not opened.
- 0.5.0: 23 tests; review, save, backup, restore and the simulated cheat states checked in a browser
  at 1180x800 and 860x600.
- 0.4.0: 18 tests in `tests/`; UI checked in a browser on copied saves.
- Unchanged saves rewrite byte for byte; edit, save and restore work on copies.
- In game: an edited Memory value loads correctly.
- Live, in game, by reading values back: memory, loot and weight switches and their restore;
  unlimited items (a spent bottle returned); toolkit commands reach the mod.
- Confirmed by the owner in play: stamina, powder, unlimited consumables, no weight limit, numpad keys,
  fast hero, and no crash with the game-thread loop (0.2.2).

- The open page follows the save: it reloads when the game writes it (tested on copies).

- Icons and theme extract from the game and show in the page (browser test and built exe).

## Not verified

- 0.7.0: a shared slot loading in game (on this PC or a friend's). Teleport mark and return (mod
  version 3). The file dialog for installing a shared save.
- Mod version 2 behaviour in play (endless items across slots, inventory refill, boost logging).
- Choose game folder dialog. The "unsaved changes" question when the app window is closed.
- God mode in combat.
- Memory x5 and loot x5 in play.
- Saved upgrade counts, gun levels and added items in game. Cheats in co-op.

## Open

- From Dragonwilds Toolkit, left out on purpose: world map and chests (no map data understood),
  unlocks page (abilities and story items are already in the inventory), in-game overlay (opens a
  window over the game), controlling co-op friends (needs a second player to test), adding items no save has listed (item table rows are not read reliably).
- Boosts may drop a bonus gained while on (see [live-cheats.md](live-cheats.md)).
- Checkpoint teleport in the save editor (planned, not built).
- About 110 of 262 items show internal names.
- No `.venv` of its own, no release zip, no git remote.
