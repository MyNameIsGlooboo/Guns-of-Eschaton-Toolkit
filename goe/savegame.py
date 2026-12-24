"""One save slot: hero stats, weapons and inventory, read and written safely.

A slot is SaveGame_N_World.sav (everything) plus SaveGame_N.sav (main menu
preview). The inventory lives inside the BP_Inventory actor blob: a tagged
property list followed by the item records in the game's own binary layout.
Records are never removed, because equipped slots refer to them by position;
"removing" an item means an amount of 0, which is what the game itself does.
"""
import hashlib
import os
import struct

from . import files, gvas
from .gvas import Reader, fstr

NOTICED_TAG = "Inventory.Item.Property.NoticedInInventory"
ACTOR_LISTS = ("SavedDataWithoutWorld", "SavedDataWithWorld")

# key -> (label shown to the player, lowest, highest)
STATS = {
    "HeroLevel": ("Hero level", 1, 999),
    "HP": ("Health upgrades", 0, 99),
    "Stamina": ("Stamina upgrades", 0, 99),
    "Powder": ("Powder upgrades", 0, 99),
    "EstusLevel": ("Flask level", 0, 30),
    "EstusHP": ("Health flask charges", 0, 30),
    "EstusPowder": ("Powder flask charges", 0, 30),
}
STAT_PREFIX = "EDG_HeroStatName::"
MAX_MEMORY = 9_999_999
MAX_AMOUNT = 9999
MAX_WEAPON_LEVEL = 30


class SaveError(Exception):
    pass


class Item:
    def __init__(self, table, row, amount, extra, slots, tags):
        self.table, self.row, self.amount, self.extra = table, row, amount, extra
        self.slots, self.tags = slots, tags  # slots: equipped (slot type, index)

    @property
    def id(self):
        return f"{self.table.rsplit('.', 1)[-1]}:{self.row}"

    def pack(self):
        out = [fstr(self.table), fstr(self.row), struct.pack("<iii", self.amount, self.extra, len(self.slots))]
        out += [struct.pack("<Bi", *s) for s in self.slots]
        out.append(struct.pack("<i", len(self.tags)))
        out += [fstr(t) for t in self.tags]
        return b"".join(out)


def _parse_items(tail):
    """(items, unread remainder) of the bytes that follow the inventory properties."""
    r = Reader(tail)
    if r.num("<i") != 0:
        raise SaveError("Unknown inventory layout.")
    items = []
    for _ in range(r.num("<i")):
        table, row = r.fstr(), r.fstr()
        amount, extra, n = r.num("<i"), r.num("<i"), r.num("<i")
        if not 0 <= n <= 64:
            raise SaveError("Unknown inventory layout.")
        slots = [(r.num("<B"), r.num("<i")) for _ in range(n)]
        n = r.num("<i")
        if not 0 <= n <= 64:
            raise SaveError("Unknown inventory layout.")
        items.append(Item(table, row, amount, extra, slots, [r.fstr() for _ in range(n)]))
    return items, tail[r.p:]


def _pack_items(items, rest):
    return struct.pack("<ii", 0, len(items)) + b"".join(i.pack() for i in items) + rest


def _digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class Slot:
    def __init__(self, save_dir, index):
        self.index = int(index)
        self.world_path = os.path.join(save_dir, f"SaveGame_{self.index}_World.sav")
        self.preview_path = os.path.join(save_dir, f"SaveGame_{self.index}.sav")
        self.world, self.world_hash = self._open(self.world_path)
        self.preview, self.preview_hash = (None, None)
        if os.path.isfile(self.preview_path):
            self.preview, self.preview_hash = self._open(self.preview_path)
        self._load_inventory()

    @staticmethod
    def _open(path):
        try:
            with open(path, "rb") as f:
                data = f.read()
            return gvas.SaveFile(data), hashlib.sha256(data).hexdigest()
        except gvas.GvasError as e:
            raise SaveError(f"{os.path.basename(path)}: {e}")

    def _load_inventory(self):
        self.inv_entry = None
        for name in ACTOR_LISTS:
            for actor in self.world.props.get(name) or []:
                if actor.get("ClassName") == "BP_Inventory_C":
                    self.inv_entry = actor
        if self.inv_entry is None:
            self.items, self.inv_props = [], None
            return
        blob = bytes(self.inv_entry.get("ByteData"))
        r = Reader(blob, 1)
        self.inv_props = gvas.read_props(r)
        self.inv_control, tail = blob[:1], blob[r.p:]
        self.items, self.inv_rest = _parse_items(tail)
        if self._pack_inventory() != blob:
            raise SaveError("The inventory layout is not fully understood, so this save can't be edited.")

    def _pack_inventory(self):
        return self.inv_control + gvas.write_props(self.inv_props) + _pack_items(self.items, self.inv_rest)

    # ---------------------------------------------------------------- views
    def stats(self):
        return {k[len(STAT_PREFIX):]: v for k, v in self.world.props.get("HeroStats") or []}

    def weapons(self):
        return {k.get("TagName"): v for k, v in self.world.props.get("WeaponLevel") or []}

    def memory(self):
        return self.world.props.get("MemoryAmount", 0)

    # ---------------------------------------------------------------- edits
    def apply(self, changes):
        """Apply changes in memory. Returns human readable lines, one per change."""
        lines = []

        def number(v, low, high, what):
            v = int(v)
            if not low <= v <= high:
                raise SaveError(f"{what} must be between {low} and {high}.")
            return v

        if changes.get("memory") is not None:
            new = number(changes["memory"], 0, MAX_MEMORY, "Memory")
            p = self.world.props.prop("MemoryAmount")
            if p is None:
                raise SaveError("This save has no Memory value yet. Earn some in game first.")
            if new != p.value:
                lines.append(("Memory", p.value, new))
                p.value = new

        for key, value in (changes.get("stats") or {}).items():
            if key not in STATS:
                raise SaveError(f"{key} is not a value this toolkit edits.")
            label, low, high = STATS[key]
            pair = next((x for x in self.world.props.get("HeroStats") or [] if x[0] == STAT_PREFIX + key), None)
            if pair is None:
                raise SaveError(f"{label} is not in this save yet. Raise it once in game first.")
            new = number(value, low, high, label)
            if new != pair[1]:
                lines.append((label, pair[1], new))
                pair[1] = new
                if key == "HeroLevel" and self.preview and self.preview.props.prop("HeroLevel"):
                    self.preview.props.prop("HeroLevel").value = new

        for tag, value in (changes.get("weapons") or {}).items():
            pair = next((x for x in self.world.props.get("WeaponLevel") or [] if x[0].get("TagName") == tag), None)
            if pair is None:
                raise SaveError(f"No upgrade level for {tag} in this save.")
            new = number(value, 0, MAX_WEAPON_LEVEL, "Weapon level")
            if new != pair[1]:
                lines.append((f"Weapon level {tag}", pair[1], new))
                pair[1] = new

        by_id = {i.id: i for i in self.items}
        item_changes = changes.get("items") or {}
        added = changes.get("add") or []
        if (item_changes or added) and self.inv_props is None:
            raise SaveError("This save has no inventory yet.")
        for item_id, value in item_changes.items():
            item = by_id.get(item_id)
            if item is None:
                raise SaveError(f"{item_id} is no longer in this save. Reload it first.")
            new = number(value, 0, MAX_AMOUNT, "Amount")
            if new == 0 and item.slots:
                raise SaveError(f"{item.row} is equipped. Unequip it in game before setting it to 0.")
            if new != item.amount:
                lines.append((item_id, item.amount, new))
                item.amount = new
        for entry in added:
            table, row = entry["table"], entry["row"]
            item = Item(table, row, number(entry["amount"], 1, MAX_AMOUNT, "Amount"), 0, [], [NOTICED_TAG])
            if item.id in by_id:
                raise SaveError(f"{row} is already in this inventory.")
            by_id[item.id] = item
            self.items.append(item)
            self.inv_props.get("AllItems").append(gvas.Props())
            lines.append((item.id, None, item.amount))
        if item_changes or added:
            self.inv_entry.prop("ByteData").value = bytearray(self._pack_inventory())
        return lines

    # ---------------------------------------------------------------- write
    def changed_on_disk(self):
        if _digest(self.world_path) != self.world_hash:
            return True
        return bool(self.preview_hash) and _digest(self.preview_path) != self.preview_hash

    def write(self):
        if self.changed_on_disk():
            raise SaveError("The game changed this save after it was opened. Reload it first.")
        outputs = [(self.world_path, self.world)]
        if self.preview:
            outputs.append((self.preview_path, self.preview))
        rendered = []
        for path, save in outputs:
            data = save.dump()
            gvas.SaveFile(data)  # must still parse
            if _digest(path) != hashlib.sha256(data).hexdigest():
                rendered.append((path, data, None))

        def unchanged():
            if self.changed_on_disk():
                raise SaveError("The game changed this save while it was being written. Nothing was changed.")

        try:
            files.replace_all(rendered, unchanged)
        except files.RollbackError as e:
            raise SaveError(f"Saving failed and {e}. Restore the latest backup on the Backups tab.")
