# Live cheats

## Setup

- UE4SS `v3.0.1-1176-g1ba38db4` (experimental), in `vendor/` (not committed). Loads through `dwmapi.dll`.
- `goe/cheats.py` installs, removes and talks to the mod. Manifest:
  `%LOCALAPPDATA%\GunsOfEschatonToolkit\cheats-install.json`: `win64` and `files` (path: SHA-256).
  Uninstall removes only listed files with a matching hash, plus the whole `Mods\GoeCheats` folder.
  Manifests from 0.3.0 and earlier have only `win64`; their hashes come from the bundled 1176 zip, so
  keep those available if UE4SS is upgraded.
- Mod: `goe/cheatmod/Scripts/main.lua`, installed to `DG\Binaries\Win64\ue4ss\Mods\GoeCheats`.
  The game reads it only at start.
- Toolkit to game: `commands.txt`. Game to toolkit: `status.txt`.

## What the game exposes

- Hero pawn class contains `Hero`; menus and loading screens use other pawns.
- `pawn.AttributeSetHero`: health, stamina, powder, status build-ups, multipliers, weight.
  `CurrentValue` includes bonuses that `BaseValue` does not, so save and restore both.
- `pawn.Inventory`: `AllItems` (`Data.RowName`, `Amount`), `AddOrRemoveItem(Data, delta, save, notify)`.
- Memory: `DG_SaveGameSubsystem.WorldSaveGameObject.MemoryAmount`.
- Speed: writing `CharacterMovement.MaxWalkSpeed` or the `WalkSpeed`/`SprintSpeed` attributes does not
  change how fast the hero moves. The mod uses `CustomTimeDilation` on the hero.
- Never use `LoopAsync` for game work: Lua then runs on two threads. A development probe that did
  this crashed the game (access violation in UE4SS). Use `LoopInGameThreadWithDelay`.
- No damage multiplier was found.

## Open question

A boost (Memory, loot, weight) is restored to the value recorded at switch-on. A bonus gained while it
is on may be lost until the game recalculates. Mod version 2 logs `changed by the game` to
`UE4SS.log` when this happens. Decide from that log before changing the behaviour.

## Numpad keys

- The game shows no message, so the toolkit beeps when a switch changes.
- Shift + numpad sends End, arrows and so on in Windows, so the key bind does not fire.
- A second press within 0.5 s is ignored.

## Developing

To explore without restarting, put a loader (built on `LoopInGameThreadWithDelay`) in the installed `main.lua` that runs a `cmd.lua`
file whenever it changes. Never ship it.

## Removing by hand

Delete `dwmapi.dll` and the `ue4ss` folder from `DG\Binaries\Win64`.

Mod version 3: numpad `/` marks the hero's place, numpad `.` returns there (`K2_TeleportTo`). The
mark belongs to one world object and is refused elsewhere. Far marks may not be streamed in yet.

## Top bar

Mod version 4 builds a UMG `UserWidget` (outer: the game instance) on the game thread while a hero
exists, and rebuilds it after a level change. Numpad `*` hides it; `bar.txt` in the mod folder keeps
the choice. After three errors it stops trying (`top bar:` lines in `UE4SS.log`).

## Flying

Mod version 5, numpad `+`. A second game thread loop (16 ms) keeps `MovementMode` at flying and moves
the hero up (Space) or down (C) with a swept offset. Switching off lowers the hero until the sweep stops,
then sets walking, so the game never sees a fall.

## Graphics options

- The game sets `DG.Setting.NVidia.DLSSMode` from 6 (Performance) back to 4 (Quality) in
  `GameUserSettings.ini` about a minute after start (seen 25 Dec 2026). The owner says other
  graphics options come back too.
- `goe/graphics.py` writes `graphics.txt` (name=value) to the mod folder. Mod version 6 reads it
  every 2 s, runs the console command, and runs it again when the value differs or the level changes.
  Values that do not read back are listed in `status.txt` as `graphics=`.
- `DG.Setting.Graphics.Upscaling` and `AntiAliasing` are left out: the meaning of their values is not known.
- DLSS: the cvar is only a mirror. The game's value is `DG_SettingsLocal:GetDLSSMode()`; set it with
  `SetDLSSMode(mode)` then `ApplyNvidiaSettings()` (mod version 7; the calls were run live and read back).
- Mod version 8 sets screen, frame limit, VSync, quality and DLSS through `DG_SettingsLocal`
  (GameUserSettings functions), then saves. Console variables alone left the game's own values as
  they were (frame limit 165 chosen, ini kept 144). Camera options are still console variables.
- The page has the game's two lists, `screen.mode` (1 borderless, 2 windowed) and `screen.size`
  (mod version 10). The 21 sizes come from `DG_SettingValueDiscrete_Resolution:GetDiscreteOptions()`
  on a 2560x1440 monitor; whether other monitors get another list is not checked. Borderless always
  uses the desktop resolution, so the size is locked there.
- Turtle volume (mod 13): `sound.txt` `turtle=0..100`, set with `AkComponent:SetOutputBusVolume` on\n  `BP_W7_SpiritualGuidence_Actor_C` (`DG_Ak` and its other Ak components). Wing media are\n  `Turtle_Wing_01..04` of `Play_WP_W7m_Ability_SpiritualGuidance_Wing`. Confirmed in game by the owner
  on 25 Dec 2026: the sound stops.\n- Two-way sync (mod version 11, not yet tried): the mod writes the game's values to `game.txt`
  every second. The window mode and size are set only at game start, level load and Save (mod 12), so that Ctrl+Enter is not undone. A kept value that differs while the settings screen is activated (and 3 s after)
  is taken into `graphics.txt`; otherwise it is set again. Detection uses `IsActivated` on
  `WBP_SettingsScreen_C` / `WBP_Settings3-1_C`.
