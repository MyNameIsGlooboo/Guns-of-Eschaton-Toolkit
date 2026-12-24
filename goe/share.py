"""Pack one save slot into a zip and put it into a slot again, so a friend can host the game."""
import json
import os
import time
import zipfile

from . import core, files, gvas
from .savegame import SaveError

WORLD, PREVIEW, INFO = "world.sav", "preview.sav", "goe-slot.json"
MAX_SIZE = 64 * 1024 * 1024  # a real world save is about 1 MB


def desktop():
    home = os.path.expanduser("~")
    candidates = [os.environ.get("GOE_EXPORT_DIR"), os.path.join(home, "OneDrive", "Desktop"),
                  os.path.join(home, "Desktop")]
    return next((c for c in candidates if c and os.path.isdir(c)), home)


def export(slot):
    """Write the slot's two files into a zip on the desktop. Returns its path."""
    preview, world = (os.path.join(core.SAVE_DIR, n) for n in core._slot_files(slot))
    if not (os.path.isfile(world) and os.path.isfile(preview)):
        raise SaveError("This slot has no complete save to share.")
    for _ in range(3):
        before = core._stamps([world, preview])
        data = {}
        for name, path in ((WORLD, world), (PREVIEW, preview)):
            with open(path, "rb") as f:
                data[name] = f.read()
        if core._stamps([world, preview]) == before:
            break
    else:
        raise SaveError("The game keeps writing this save. Try again in a moment.")
    out = os.path.join(desktop(), f"Guns of Eschaton slot {int(slot) + 1} - {time.strftime('%Y-%m-%d %H%M%S')}.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in data.items():
            z.writestr(name, content)
        z.writestr(INFO, json.dumps({"format": 1}))
    return out


def read(path):
    """(world, preview) of a shared zip, checked to be readable saves."""
    parsed = []
    try:
        with zipfile.ZipFile(path) as z:
            for name in (WORLD, PREVIEW):
                if z.getinfo(name).file_size > MAX_SIZE:
                    raise SaveError("That zip is too large to be a save.")
                parsed.append(gvas.SaveFile(z.read(name)))
    except (OSError, KeyError, zipfile.BadZipFile, gvas.GvasError):
        raise SaveError("That file is not a save shared by this toolkit.")
    world, preview = parsed
    if not (preview.props.prop("TitleSlotName") and preview.props.prop("WorldSlotName")):
        raise SaveError("That file is not a save shared by this toolkit.")
    return world, preview


def describe(path):
    world, preview = read(path)
    return {"name": os.path.basename(path), "level": preview.props.get("HeroLevel"),
            "checkpoint": str(preview.props.get("LastCheckPointRow") or ""), "memory": world.props.get("MemoryAmount", 0)}


def install(path, slot):
    """Put a shared save into a slot. What was there is backed up first."""
    slot = int(slot)
    if not 0 <= slot <= 99:
        raise SaveError("No such slot.")
    if core.game_running():
        raise SaveError("Quit the game first.")
    world, preview = read(path)
    _put(world, preview, slot, "before_import", "Installing")


def _put(world, preview, slot, reason, doing):
    """Write a world and its preview into a slot, backing up what was there."""
    # the preview names the files it belongs to
    preview.props.prop("TitleSlotName").value = f"/SaveGame_{slot}"
    preview.props.prop("WorldSlotName").value = f"/SaveGame_{slot}_World"
    targets = [os.path.join(core.SAVE_DIR, n) for n in core._slot_files(slot)]
    if any(os.path.isfile(p) for p in targets):
        core.backup(slot, reason)
    os.makedirs(core.SAVE_DIR, exist_ok=True)
    try:
        files.replace_all([(targets[0], preview.dump(), None), (targets[1], world.dump(), None)])
    except files.RollbackError as e:
        raise SaveError(f"{doing} failed and {e}. Restore the latest backup on the Backups tab.")


def _existing(slot):
    preview, world = (os.path.join(core.SAVE_DIR, n) for n in core._slot_files(slot))
    if not os.path.isfile(world):
        raise SaveError("That slot has no save.")
    return preview, world


def duplicate(slot):
    """Copy a slot into the lowest free one. Returns its number."""
    if core.game_running():
        raise SaveError("Quit the game first.")
    paths = _existing(slot)
    if not os.path.isfile(paths[0]):
        raise SaveError("This slot has no complete save to copy.")
    parsed = []
    for path in paths:
        with open(path, "rb") as f:
            try:
                parsed.append(gvas.SaveFile(f.read()))
            except gvas.GvasError:
                raise SaveError("This save could not be read, so it was not copied.")
    preview, world = parsed
    if not (preview.props.prop("TitleSlotName") and preview.props.prop("WorldSlotName")):
        raise SaveError("This save could not be read, so it was not copied.")
    free = next((n for n in range(100)
                 if not any(os.path.isfile(os.path.join(core.SAVE_DIR, f)) for f in core._slot_files(n))), None)
    if free is None:
        raise SaveError("No free save slot.")
    _put(world, preview, free, "before_import", "Copying")
    return free


def delete(slot):
    """Remove a slot after backing it up, so it can be restored."""
    if core.game_running():
        raise SaveError("Quit the game first.")
    preview, world = _existing(slot)
    core.backup(slot, "before_delete")
    # the game's own spare copies first, so that it cannot bring the save back from them
    spares = [f"{path[:-len('.sav')]}.bak{n}.sav" for path in (preview, world) for n in (1, 2)]
    for path in spares + [preview, world]:
        try:
            files.retry(lambda: os.remove(path))
        except FileNotFoundError:
            pass
