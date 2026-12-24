# Save format

## Files

- `SaveGame_N_World.sav` holds everything. `SaveGame_N.sav` is the main menu preview (hero level).
- The game keeps `.bak1` and `.bak2` copies.

## Layout

- GVAS, UE5 package version 1017: properties carry a recursive type name and a flags byte
  (`goe/gvas.py`). One control byte precedes the root properties.
- Unknown values stay raw, so an unchanged save is rewritten byte for byte.
- World actors are in `SavedDataWithWorld` and `SavedDataWithoutWorld`. Each `ByteData` is one control
  byte, tagged properties, then custom binary data.

## Inventory (`BP_Inventory_C`)

After the properties: `int32 0`, `int32 count`, then per item:

`FString table, FString row, int32 amount, int32 extra, int32 n, n x (uint8 slot type, int32 index),
int32 m, m x FString tag`

- A non-empty slot list means the item is equipped.
- `AllItems` has one empty element per record. Add to both together.
- The bytes after the records refer to records by position. Never remove a record; set amount 0.

## Guns

- A gun is an inventory record. Mastery replaces the base: `W7m_*` with amount 1, `W7_*` with 0.
- The catalog takes the base guns from the game's `DT_Items_WeaponRange_Prod` (`icons.game_guns`).
  Pre-order and mastery guns appear only when a save has listed them.

## Items no save has listed

`icons.game_items` reads the row names of the `DT_Items_*` tables, `DT_ActiveAbilities` and the
gris-gris table. A row is offered when `DG.archive` names it, or `goe/itemlist.py` has it.

## World save values

`MemoryAmount` (currency), `HeroStats` (map), `WeaponLevel` (map), `WeaponsEnchantData`,
`KnownCheckPointRows`, `LastCheckPointRow`, `HeroSaveData` (location, attributes).

## Sharing a slot

`goe/share.py` zips the world and preview files. The preview names its slot in `TitleSlotName`
and `WorldSlotName`; installing rewrites both. The world file holds no slot number.
