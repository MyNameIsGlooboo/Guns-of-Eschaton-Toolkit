# Guns of Eschaton Toolkit

<p>
  <a href="../../releases/latest"><img alt="Download the latest release" src="https://img.shields.io/badge/download-latest%20release-c22a1b"></a>
  <a href="../../releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/MyNameIsGlooboo/Guns-of-Eschaton-Toolkit/total?color=8c2a1b"></a>
  <img alt="Windows" src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6">
  <a href="LICENSE"><img alt="GPL-3.0 licence" src="https://img.shields.io/badge/licence-GPL--3.0-informational"></a>
</p>

**Edit your Guns of Eschaton save games and use cheats in your own solo and co-op games. Free, for
Windows.**

![Inventory](docs/screenshots/inventory.jpg)

> Unofficial fan project, not made or supported by the game's developers or publisher. No game files
> are included: the toolkit reads what it needs from your own copy of the game.

## Install

1. Download `Guns-of-Eschaton-Toolkit-vX.Y.Z.zip` from the **[Releases page](../../releases/latest)**.
2. Unzip it anywhere (right-click, *Extract All*).
3. Double-click `GunsOfEschatonToolkit-vX.Y.Z.exe`.

If Windows shows *"Windows protected your PC"*, click **More info**, then **Run anyway**. The exe is not
signed.

**You need:** Windows 10 or 11, the game installed, and to have played it once (so you have a save).

## What can I do with it?

| Menu | What it does |
|---|---|
| **Inventory** | Change amounts of bullets, consumables, throwables and materials; add guns, clothing, talismans and other items you do not have |
| **Character** | Memory (currency), hero level, health, stamina and powder upgrades, flasks, gun upgrade levels |
| **Backups** | Duplicate or delete save slots, see what changed, restore, or move a save to another PC |
| **Cheats** | While you play: god mode, endless stamina, powder and items, flying, teleport, a faster hero and more |
| **Settings** | Keep your graphics options between launches, and turn down the W7m turtle |

| Character | Gun upgrades |
|---|---|
| ![Character](docs/screenshots/character.jpg) | ![Gun upgrades](docs/screenshots/guns.jpg) |
| **Live cheats** | **Settings** |
| ![Live cheats](docs/screenshots/cheats.jpg) | ![Settings](docs/screenshots/settings.jpg) |
| **Save slots and backups** | **Review before saving** |
| ![Backups](docs/screenshots/backups.jpg) | ![Review changes](docs/screenshots/review.jpg) |

The toolkit finds the game by itself, also when Steam installed it. If it cannot, it asks you for the
folder on the first start. You can skip that and choose it later.

## Edit a save

1. Quit the game. Saving is blocked while it runs.
2. Start the toolkit and pick a save slot. Jump to a group with the list beside the inventory.
3. Change values, then click **Review & save** and confirm.
4. Start the game.

A backup is made before every save. The newest 30 and each slot's first are kept.

**Fill to 99** beside Bullets, Consumables and Throwables raises everything you own in that group.

Items you do not have are listed too, marked **Not owned**. Untick **Show items you don't have** to hide
them. Things you either have or not, such as guns and clothing, get an **Owned** button.

## Live cheats

1. Quit the game, open **Cheats** and click **Install cheats** (one time).
2. Start the game and load your save.
3. Flip switches in the toolkit, or use the numpad in game (Num Lock on, without Shift):

| Key | Cheat | Key | Cheat |
|---|---|---|---|
| Num 1 | God mode | Num 8 | Better loot chance x5 |
| Num 2 | Endless stamina | Num 9 | +10,000 Memory |
| Num 3 | Endless powder | Num 0 | Everything off |
| Num 4 | Endless bullets and consumables | Num + | Flying (Space up, C down) |
| Num 5 | Fast hero | Num / | Mark this place |
| Num 6 | Memory x5 | Num . | Go back to the marked place |
| Num 7 | No weight limit | Num * | Show or hide the bar at the top of the game |

A bar at the top of the game shows these keys and what is on. All cheats are off when the game starts.

**Uninstall cheats** removes the toolkit's files from the game folder. After a new toolkit version,
quit the game and click **Update cheats**.

## Settings

The game puts some graphics options back when it starts, DLSS for one. Choose them on the
**Settings** page instead: window mode, resolution, frame rate limit, DLSS, quality levels and camera
effects. The page shows what the game has, and **Save** keeps your changes: the cheat script sets them in
the running game. Changes made in the game's own menu show up on the page. **Reset to default** stops the
toolkit from setting anything.

The same page has a volume slider for the turtle of the W7m's Spiritual Guidance.

Both need the cheat script installed. No game file is edited. There is no exclusive full screen, because
the game runs on DirectX 12.

## Save slots

On **Backups** you can duplicate a slot into a free one, or delete it. A deleted slot is backed up first,
so you can restore it. Quit the game before you do either. Start a new character with **New Game** in the
game.

## Move a save to another PC

In co-op the host keeps the save. On **Backups**, **Pack this slot** puts a zip on your desktop. Your
friend picks that slot in the toolkit, clicks **Install a shared save…** and chooses the zip. Their slot
is backed up first.

## Updates

The toolkit tells you when a new version is out. It only asks GitHub for the latest release; nothing is
downloaded or installed. Turn it off on the **Backups** page.

## Please read

- Use cheats only in your own games, with friends who agree. You use this toolkit at your own risk.
- Adding or removing key items and story items can break quests.
- Keep your own copy of saves you care about.
- Not yet tried in game: a duplicated slot, installing a shared save, teleport, the turtle volume, graphics
  changes showing both ways, cheats in co-op.

## For developers

<details>
<summary>Build from source</summary>

Requires Python 3.12 or newer on Windows.

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python build.py
```

`build.py` downloads UE4SS (checked against a fixed SHA-256) and `pyooz` into `vendor\`, then writes the
exe and the release zip to `dist\`. To run from source, set `PYTHONPATH=vendor\pyooz` and run `app.py`.
`app.py --serve` serves the interface at http://127.0.0.1:8766. Run the tests with
`python -m unittest discover tests`; save tests need `GOE_TEST_SAVES` to name a folder with copied
`.sav` files.

See [kb/INDEX.md](kb/INDEX.md) for the save format, the cheat mod and the game assets.
</details>

## Licence

[GPL-3.0-or-later](LICENSE). Third-party software is listed in [THIRD_PARTY.md](THIRD_PARTY.md). Game
art visible in the screenshots belongs to the game's owners.
