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

### The game's Graphics menu (read on screen, 25 Dec 2026)

- Video: Monitor (3 here), Window mode, Display resolution, Vertical sync, Frame rate limit (30, 60,
  120, 144, 160, 165, 180, 200, 240, 360, Unlimited), Gamma (own screen, 11 steps).
- Camera Effects: Field of view (75 to 100, step 1), On-screen weapon position (0 to 100 %, step 10),
  Depth of field. No Bloom or Lens flare.
- Graphics Quality: Auto-detect, preset (Low to Epic, sets the rows), Textures, Shadows, Shading,
  Effects, Foliage, Post-processing, Reflections, Global illumination, Screen percentage (50, 75, 100).
  No View distance or Anti-aliasing quality.
- Advanced Graphics: Anti-aliasing (TSR, locked in both upscaling states), Upscaling (Off, DLSS),
  NVidia DLSS (DLAA, Quality, Balanced, Performance, Ultra performance; locked when Upscaling is Off),
  NVidia Reflex (Off, On, Boost).
- Resolution is locked in borderless, Vertical sync in a window. Choices wrap around.
- Changes wait for Apply; Back asks Apply or Discard. A previewed resolution is already in the
  settings object, so the mod once took it as the player's choice. Mod 14 skips a dirty size or mode
  (not tried in game).
- The menu showed DLSS Quality while `GetDLSSMode()` read 0.

Mod 14 also sets screen percentage with `SetResolutionScaleValueEx` (not tried in game), and writes
`DG.Setting.Graphics.Upscaling`, `AntiAliasing`, `Gamma` and `DG.Setting.Gameplay.Weapon.Offset` to
`game.txt` without setting them. Read them there next to the menu to learn their values, then add
Upscaling, Gamma and weapon position to the page. The exe also has `SetUpscalingMethod`,
`SetAntiAliasingMode`, `SetCVarSetting_WeaponVerticalOffset` and `SetDisplayGamma`.

### Picture stays small (a friend, 1920x1080 chosen on a 1440p monitor)

Cause not confirmed. Likely: mods before 12 wrote the kept size on a borderless window and set it
again after Alt+Enter. A window of 1920x1080 is also small by design. Mod 14 has five repairs on
the Settings page (`window<TAB>method` in `commands.txt`): borderless at monitor size, window then
borderless, `r.SetRes` borderless, and full screen (mode 0) at 1920x1080 or monitor size. None is
tried in game. The report shows as `window: mode, size, monitor`; ask which button helped.

### Crash at game start (fixed in mod 15, 25 Dec 2026)

`DG_AutoSettings_ConsoleUtils:DG_SetFloatCVar`, called from the mod's Lua while the game starts,
ends in EXCEPTION_ACCESS_VIOLATION or a hang on the logo. Traced by writing one line before each call:
the last line was the Reflex set, then on a second run the Bloom set. Without the call the game starts.
It was in mods from 1.3.7 and ran only when a camera option or Reflex was kept. Never call it.

Seen in mod 14 at the same time: screen percentage (`SetResolutionScaleValueEx`) does not crash, and
`game.txt` showed `Upscaling=1.0` (menu: DLSS), `AntiAliasing=4.0` (menu: TSR), `Gamma=0.0` and
`Weapon.Offset=0.0` (menu: 0 %). Reflex set by console command may not stay; not solved.
