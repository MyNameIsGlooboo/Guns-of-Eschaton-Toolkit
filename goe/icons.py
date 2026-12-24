"""Item icons and theme art, taken from the player's own game into the app data folder.

Nothing from the game ships with the toolkit. An item row in a DT_* table points to a
material, and the material names a tile ("Id") in an atlas texture.
"""
import io
import json
import os
import re
import struct
from collections import Counter

from PIL import Image, ImageChops

from . import core, files, gamefiles
from .itemlist import KNOWN

CACHE_DIR = os.path.join(core.APP_DIR, "cache")
INDEX = os.path.join(CACHE_DIR, "index.json")
FORMAT = 4  # raise to rebuild everything after a change here
CONTENT = "DG/Content/"
# columns, rows of each atlas
GRIDS = {
    "T_Atlas_ActiveAbilities": (4, 4), "T_Atlas_Gloves": (8, 8), "T_Atlas_Hats": (8, 8),
    "T_Atlas_Outfits": (8, 4), "T_Atlas_Overcoats": (8, 4), "T_Atlas_Weapons": (4, 6),
    "T_Atlas_Weapons_Pre-order": (4, 3), "T_Atlas_WeaponIcons_pre-order_buffs": (8, 1),
    "T_IconsAmmo": (8, 9),
}
DEFAULT_GRID = (8, 8)
# tiles of these atlases are 1024x341 and shown large
LARGE = {"T_Atlas_Weapons", "T_Atlas_Weapons_Pre-order"}
# output name -> (texture, largest size, "crop" the empty margin / turn a mask "ember" red)
# Give a file a new name when its content changes, so a failed build never shows the old one.
THEME = {
    "logo.png": ("T_StartMenuLogo", (360, 380), ""),
    "scene.jpg": ("T_Loading_Hatchet_07", (1600, 900), ""),
    "card.png": ("T_WeaponSlot", (680, 224), "crop"),
    "card-hot.png": ("T_UI_WeaponSelecterd_Mask", (729, 266), "ember"),
    "button.png": ("T_WeaponUpgradeBtnNormal", (388, 72), ""),
    "panel.png": ("T_StatsWeaponBg", (1148, 402), ""),
    "nav.png": ("T_MenuBGBlack", (375, 962), ""),
    "glow.png": ("T_TopTabGlow", (352, 112), ""),
    "sparks.png": ("T_TopTabSparks", (308, 94), "crop"),
    "line.png": ("T_TitleLine", (494, 4), "crop"),
    "titlecard.png": ("T_TitleCard", (980, 32), ""),
    "stats.png": ("T_Atlas_Stats", (256, 256), ""),
    "cats.png": ("T_Atlas_InventoryCateogry", (256, 256), ""),
    "memory.png": ("T_Icon_Memory", (64, 64), ""),
    "level.png": ("T_MerkabaTitle", (96, 96), "crop"),
    "portrait.png": ("T_HC_Archetypes_PortretSheriff", (540, 936), ""),
    "head-hatchet.png": ("T_LoadGame_Hatchet", (1004, 248), ""),
    "head-neworlean.png": ("T_LoadGame_NewOrlean", (1004, 248), ""),
    "head-desert.png": ("T_LoadGame_Desert", (1004, 248), ""),
    "head-galveston.png": ("T_LoadGame_Galveston", (1004, 248), ""),
    "emblem.png": ("T_GunsOfEschaton_logo_Symbol", (256, 256), ""),
    "skull.png": ("T_AllIn_Skull", (102, 102), ""),
    "tick.png": ("T_CheckMarksIcon", (102, 102), ""),
}
FONTS = {"head.ttf": "Oswald-Medium.ufont", "text.ttf": "NotoSans-Regular.ufont",
         "text-medium.ttf": "NotoSans-Medium.ufont"}
EMBER = (232, 48, 28)


def _crop(image):
    """Trim the nearly transparent margin."""
    box = image.getchannel("A").point(lambda a: 255 if a > 20 else 0).getbbox()
    return image.crop(box) if box else image


def _ember(image):
    """The game's masks are channel data, not pictures: red is the frame, green its glow."""
    red, green = image.getchannel("R"), image.getchannel("G")
    out = Image.new("RGBA", image.size, EMBER + (0,))
    out.putalpha(ImageChops.lighter(red, green.point(lambda v: int(v * .55))))
    return out


def load():
    """What an earlier run extracted and is still on disk."""
    raw = core._load_json(INDEX, {})
    icons, theme = raw.get("icons"), raw.get("theme")

    def there(folder, name):
        return isinstance(name, str) and os.path.isfile(os.path.join(CACHE_DIR, folder, name))

    return {"stamp": raw.get("stamp"),
            "icons": {k: v for k, v in icons.items() if there("icons", v)} if isinstance(icons, dict) else {},
            "theme": [n for n in theme if (n in THEME or n in FONTS) and there("theme", n)]
            if isinstance(theme, list) else []}


def _complete(index):
    raw = core._load_json(INDEX, {})
    return all(len(raw.get(k) or []) == len(index[k]) for k in ("icons", "theme"))


def _save_image(image, path):
    data = io.BytesIO()
    image.save(data, "JPEG" if path.endswith(".jpg") else "PNG")
    files.write_atomic(path, data.getvalue())


def _stamp(paks, catalog):
    utoc = os.stat(os.path.join(paks, "pakchunk0-Windows.utoc"))
    return f"{FORMAT}:{utoc.st_mtime_ns}:{utoc.st_size}:{len(catalog)}"


class _Game:
    def __init__(self, paks):
        self.store = gamefiles.IoStore(os.path.join(paks, "pakchunk0-Windows.utoc"))
        self.assets = {}
        for path in self.store.files:
            if path.startswith(CONTENT + "-DG/") and path.endswith(".uasset"):
                self.assets[path.rsplit("/", 1)[1][:-len(".uasset")]] = path
        self.atlases = [n for n in self.assets if n.startswith("T_") and "/UI/Inventory/" in self.assets[n]]
        self.materials = {n for n in self.assets if n.startswith(("M_", "MM_", "MI_")) and "/UI/" in self.assets[n]}

    def read(self, name):
        return self.store.read(self.assets[name])

    def atlas_of(self, material, seen=()):
        """The atlas a material, or one of its parents, shows."""
        words = set(re.findall(rb"/((?:T_|M_|MM_|MI_)[A-Za-z0-9_\-]+?)(?=Diffuse|[^A-Za-z0-9_\-]|$)",
                               self.read(material)))
        words = {w.decode() for w in words}
        for name in words:
            if name in self.atlases:
                return name
        for name in words & self.materials:
            if name != material and name not in seen:
                found = self.atlas_of(name, (*seen, material))
                if found:
                    return found
        return None

    def tile_of(self, material):
        """The "Id" scalar is the first scalar a material instance overrides."""
        match = re.search(rb"\x02\xff\xff\xff\xff", buf := self.read(material))
        if not match:
            return 0
        (value,) = struct.unpack_from("<f", buf, match.end())
        return int(value) if value == value and 0 <= value < 256 else 0

    def materials_of(self, table, rows):
        """row -> material name, from the order of the names in a DT_* table."""
        buf = self.read(table)
        names, start = gamefiles.package_names(buf)
        index = {name: i for i, name in enumerate(names)}
        starts = sorted((at, row) for row in rows if row in index
                        for at in [buf.find(struct.pack("<II", index[row], 0), start)] if at >= 0)
        refs = []
        for i, name in enumerate(names):
            if name.startswith("/Game/") and "/MI_" in name:
                for m in re.finditer(re.escape(struct.pack("<II", i, 0)), buf[start:]):
                    refs.append((start + m.start(), name.rsplit("/", 1)[1]))
        refs.sort()
        out = {}
        for n, (at, row) in enumerate(starts):
            end = starts[n + 1][0] if n + 1 < len(starts) else len(buf)
            material = next((name for pos, name in refs if at < pos < end), None)
            # weapon rows come in base and mastery pairs, so the next reference can be the pair's
            material = weapon_material(row, {name for _, name in refs} & self.materials) or material
            if material in self.materials:
                out[row] = material
        return out


def weapon_material(row, materials):
    """The material named after a gun row (W7_Winchester -> MI_Item_Weapon_W7), if the table has it."""
    family = re.match(r"(W\d+[mP]?)_", row)
    for name in (row, family.group(1)) if family else ():
        if f"MI_Item_Weapon_{name}" in materials:
            return f"MI_Item_Weapon_{name}"
    return None


GUN_TABLE = "DT_Items_WeaponRange_Prod"


def gun_rows(names, materials):
    """One base row per gun: the first name that has the family's material. Mastery (W7m) and
    pre-order (W7P) guns are left out: the game gives those itself."""
    rows = {}
    for name in names:
        family = re.match(r"(W\d+)_\w+$", name)
        if family and weapon_material(name, materials):
            rows.setdefault(family.group(1), name)
    return list(rows.values())


ITEM_TABLES = ("DT_ActiveAbilities", "DG_Items_GriGri_New")  # besides every DT_Items_*


def pick_rows(tables, names):
    """{table: rows} to offer, from {table: names in it}.

    A name is offered when the game has a text of its own for it, or a save is known to list it.
    Guns go by their picture instead. Pre-order tables are left to the saves."""
    found = []
    for table, rows in tables.items():
        known = {r.lower(): r for r in KNOWN.get(table, "").split()}
        for row in rows:
            if row.startswith("HardMemory_") and table != "DT_Items_HardMemory":
                continue  # a reward another table points to
            seen = known.get(row.lower())
            text = names.text(table, row)
            if seen or (text and re.fullmatch(r"[A-Za-z]\w*", row)):
                found.append((table, seen or row, text, bool(seen)))
    # Unfinished rows borrow another item's text (a syringe called "Whiskey"): leave those out.
    count = Counter(text for _, _, text, _ in found if text)
    out = {}
    for table, row, text, seen in found:
        if seen or count[text] == 1:
            out.setdefault(table, []).append(row)
    return out


def game_items(game_dir, names):
    """{id: [table, row]} of the items in the installed game, owned by any save or not."""
    game = _Game(os.path.join(game_dir, "DG", "Content", "Paks"))
    tables = {t: gamefiles.package_names(game.read(t))[0] for t in game.assets
              if (t.startswith("DT_Items_") or t in ITEM_TABLES) and "Preorder" not in t}
    guns = gun_rows(tables.pop(GUN_TABLE, []), game.materials)
    picked = pick_rows(tables, names)
    if guns:
        picked[GUN_TABLE] = guns
    out = {}
    for table, rows in picked.items():
        package = "/Game/" + game.assets[table][len(CONTENT):-len(".uasset")]
        out.update({f"{table}:{row}": [f"{package}.{table}", row] for row in rows})
    return out


def _icons(game, catalog, out_dir, errors):
    tables = {}
    for key, (table, row) in catalog.items():
        tables.setdefault(table.rsplit(".", 1)[-1], {})[row] = key
    images, done = {}, {}
    for table, rows in tables.items():
        if table not in game.assets:
            continue
        try:
            materials = game.materials_of(table, rows)
        except Exception as e:
            errors.append(e)
            continue
        for row, material in materials.items():
            try:
                atlas = game.atlas_of(material)
                if not atlas:
                    continue
                if atlas not in images:
                    images[atlas] = gamefiles.texture(game.store, game.assets[atlas])
                image = images[atlas]
                if image is None:
                    continue
                columns, lines = GRIDS.get(atlas, DEFAULT_GRID)
                tile = game.tile_of(material)
                if tile >= columns * lines:
                    continue
                w, h = image.width / columns, image.height / lines
                x, y = tile % columns * w, tile // columns * h
                icon = image.crop((round(x), round(y), round(x + w), round(y + h)))
                box = icon.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
                if not box:
                    continue
                icon = icon.crop(box)
                icon.thumbnail((640, 220) if atlas in LARGE else (192, 128), Image.LANCZOS)
                name = re.sub(r"[^A-Za-z0-9_\-]", "_", rows[row]) + ".png"
                _save_image(icon, os.path.join(out_dir, name))
                done[rows[row]] = name
            except Exception as e:
                errors.append(e)
    return done


def _theme(game, paks, out_dir, errors):
    done = []
    for name, (texture, size, treatment) in THEME.items():
        try:
            if texture not in game.assets:
                continue
            image = gamefiles.texture(game.store, game.assets[texture])
            if image is None:
                continue
            if treatment == "crop":
                image = _crop(image)
            elif treatment == "ember":
                image = _ember(image)
            image.thumbnail(size, Image.LANCZOS)
            if name.endswith(".jpg"):
                image = image.convert("RGB")
            _save_image(image, os.path.join(out_dir, name))
            done.append(name)
        except Exception as e:
            errors.append(e)
    try:
        pak = gamefiles.Pak(os.path.join(paks, "pakchunk0-Windows.pak"))
    except Exception as e:
        errors.append(e)
        return done
    for name, source in FONTS.items():
        try:
            path = next((p for p in pak.files if p.startswith(CONTENT + "-DG/Fonts/") and p.endswith("/" + source)), None)
            if path:
                data = pak.read(path)
                (length,) = struct.unpack_from("<i", data)  # the font file is stored as a byte array
                files.write_atomic(os.path.join(out_dir, name), data[4:4 + length])
                done.append(name)
        except Exception as e:
            errors.append(e)
    return done


def build(game_dir, catalog):
    """Extract what is missing or out of date. What can't be read keeps its cached copy."""
    old = load()
    if not game_dir:
        return old
    try:
        paks = os.path.join(game_dir, "DG", "Content", "Paks")
        stamp = _stamp(paks, catalog)
        if old["stamp"] == stamp and _complete(old):
            return old
        for folder in ("icons", "theme"):
            os.makedirs(os.path.join(CACHE_DIR, folder), exist_ok=True)
        game = _Game(paks)
    except Exception as e:
        return dict(old, warning=f"Game art could not be updated: {e}")
    errors = []
    icons = {**old["icons"], **_icons(game, catalog, os.path.join(CACHE_DIR, "icons"), errors)}
    theme = _theme(game, paks, os.path.join(CACHE_DIR, "theme"), errors)
    if errors:
        stamp = None  # try again next time
    index = {"stamp": stamp, "icons": icons, "theme": sorted(set(old["theme"]) | set(theme))}
    core._save_json(INDEX, index)
    if errors:
        return dict(index, warning=f"Some game art could not be read: {errors[0]}")
    return index
