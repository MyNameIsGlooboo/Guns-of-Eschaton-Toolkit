# Game assets (icons and theme)

- Containers: `pakchunk0-Windows.utoc/.ucas` (assets) and `.pak` (fonts). Unencrypted, Oodle
  compressed; decompressed with `pyooz` (GPLv3, which is why the toolkit is GPLv3).
- `goe/gamefiles.py` reads them, `goe/icons.py` extracts into `APP_DIR\cache`.
- Item icon: `DT_*` item table row, then the next `MI_*` soft reference, then the material's parent
  chain gives the atlas, and the first scalar override (`Id`) gives the tile, row by row.
- Atlas grids are not stored in a readable way; they are listed in `icons.GRIDS`.
- Fonts in the pak are a 4 byte length followed by the TTF.
- 239 of 262 catalog items have an icon (24 Dec 2026). Missing: memory photos, vendor access
  items, a few weapons.
- Look (0.6.0): `ui/style.css` is complete without art. `ui/art.css` adds the game's art; the page sets
  `<html data-art="card.png nav.png ...">` and each rule is gated on its file.
- Theme files are listed in `icons.THEME` and `icons.FONTS`. When a file's content changes, raise
  `icons.FORMAT` and give the file a new name, so a failed build never shows the old one.
- UI masks (`T_*Mask`) are channel data: red is the frame, green the glow (`icons._ember`).
- Never commit or ship extracted art.
