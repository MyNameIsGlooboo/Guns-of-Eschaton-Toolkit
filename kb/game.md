# The game

- Steam app id 3734220.
- Unreal Engine 5.6, project name `DG`. No EasyAntiCheat or BattlEye files.
- Processes: `GunsOfEschaton.exe` (launcher) and `GunsOfEschaton-Win64-Shipping.exe`. Match exact
  names: a prefix match also finds the toolkit's own exe (bug in 0.1.0).
- Saves: `%LOCALAPPDATA%\DG\Saved\SaveGames`.
- Paks: `DG\Content\Paks`, not encrypted, Oodle compressed. The toolkit reads them for icons and theme art ([assets.md](assets.md)).
- English text: `DG\Content\Localization\DG\en-US\DG.archive`, plain JSON. Item names come from the
  `ST_Item`, `ST_Weapon` and `ST_Ability` namespaces.
