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
    # the preview names the files it belongs to
    preview.props.prop("TitleSlotName").value = f"/SaveGame_{slot}"
    preview.props.prop("WorldSlotName").value = f"/SaveGame_{slot}_World"
    targets = [os.path.join(core.SAVE_DIR, n) for n in core._slot_files(slot)]
    if any(os.path.isfile(p) for p in targets):
        core.backup(slot, "before_import")
    os.makedirs(core.SAVE_DIR, exist_ok=True)
    try:
        files.replace_all([(targets[0], preview.dump(), None), (targets[1], world.dump(), None)])
    except files.RollbackError as e:
        raise SaveError(f"Installing failed and {e}. Restore the latest backup on the Backups tab.")
