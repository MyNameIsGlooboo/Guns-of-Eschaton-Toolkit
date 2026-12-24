"""Paths, settings, game detection, item catalog and backups."""
import datetime
import glob
import json
import os
import re
import shutil

import psutil

from . import files, gvas
from .savegame import Slot, SaveError

LOCAL = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
APP_DIR = os.environ.get("GOE_APP_DIR") or os.path.join(LOCAL, "GunsOfEschatonToolkit")
SAVE_DIR = os.environ.get("GOE_SAVE_DIR") or os.path.join(LOCAL, "DG", "Saved", "SaveGames")
BACKUP_DIR = os.path.join(APP_DIR, "backups")
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")
CATALOG_FILE = os.path.join(APP_DIR, "catalog.json")
GAME_FOLDER = "Guns of Eschaton"
# Exact names: a prefix match would also find this toolkit's own exe.
GAME_PROCESSES = {"gunsofeschaton.exe", "gunsofeschaton-win64-shipping.exe"}
MAX_AUTO_BACKUPS = 30


def _load_json(path, default):
    """The file's content, or `default` if it is unreadable or of another type."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return default
    return data if isinstance(data, type(default)) else default


def _save_json(path, data):
    files.write_atomic(path, json.dumps(data, indent=1).encode("utf-8"))


def load_settings():
    return _load_json(SETTINGS_FILE, {})


def save_settings(s):
    _save_json(SETTINGS_FILE, s)


def game_running():
    if os.environ.get("GOE_IGNORE_GAME") == "1":  # developer testing on copied saves
        return False
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info["name"] or "").lower() in GAME_PROCESSES:
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return False


def is_game_dir(path):
    return isinstance(path, str) and bool(path) and os.path.isfile(os.path.join(path, "DG", "Content", "Paks", "pakchunk0-Windows.utoc"))


def find_game():
    """Steam libraries first, then Games folders at the root of each drive."""
    saved = load_settings().get("gameDir")
    if is_game_dir(saved):
        return saved
    roots = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            steam = winreg.QueryValueEx(k, "SteamPath")[0]
        roots.append(steam)
        with open(os.path.join(steam, "steamapps", "libraryfolders.vdf"), encoding="utf-8") as f:
            roots += [m.replace("\\\\", "\\") for m in re.findall(r'"path"\s+"([^"]+)"', f.read())]
    except (ImportError, OSError, ValueError):
        pass
    candidates = [os.path.join(r, "steamapps", "common", GAME_FOLDER) for r in roots]
    for drive in "CDEFGH":
        try:
            for name in os.listdir(f"{drive}:\\"):
                if re.match(r"(?i)^games?\d*$", name):
                    candidates.append(f"{drive}:\\{name}\\{GAME_FOLDER}")
        except OSError:
            pass
    return next((c for c in candidates if is_game_dir(c)), None)


def list_slots():
    out = []
    for path in glob.glob(os.path.join(SAVE_DIR, "SaveGame_*_World.sav")):
        m = re.fullmatch(r"SaveGame_(\d+)_World\.sav", os.path.basename(path))
        if m:
            when = datetime.datetime.fromtimestamp(os.path.getmtime(path))
            slot = int(m.group(1))
            preview = os.path.join(SAVE_DIR, f"SaveGame_{slot}.sav")
            stamp = [os.stat(p).st_mtime_ns for p in (path, preview) if os.path.isfile(p)]
            out.append({"slot": slot, "modified": when.strftime("%Y-%m-%d %H:%M"),
                        "stamp": "-".join(map(str, stamp))})
    return sorted(out, key=lambda s: s["slot"])


_scanned = {}  # world save path -> modification time already in the catalog


def build_catalog():
    """Every item any of the player's saves has ever listed: {id: [table, row]}.

    Kept between runs, so items stay addable after a save is deleted.
    """
    catalog = {k: v for k, v in _load_json(CATALOG_FILE, {}).items()
               if isinstance(v, list) and len(v) == 2 and all(isinstance(x, str) for x in v)}
    before = len(catalog)
    for s in list_slots():
        path = os.path.join(SAVE_DIR, f"SaveGame_{s['slot']}_World.sav")
        try:
            stamp = os.path.getmtime(path)
            if _scanned.get(path) == stamp and catalog:
                continue
            for item in Slot(SAVE_DIR, s["slot"]).items:
                catalog.setdefault(item.id, [item.table, item.row])
            _scanned[path] = stamp
        except (SaveError, OSError, ValueError):
            pass
    if len(catalog) != before:
        _save_json(CATALOG_FILE, catalog)
    return catalog


# ------------------------------------------------------------------ backups
def _slot_files(slot):
    return (f"SaveGame_{int(slot)}.sav", f"SaveGame_{int(slot)}_World.sav")


def _stamps(paths):
    return [(os.stat(p).st_mtime_ns, os.stat(p).st_size) if os.path.isfile(p) else None for p in paths]


def _prune():
    """Keep the newest automatic backups, and the first one of every slot."""
    autos = sorted(glob.glob(os.path.join(BACKUP_DIR, "*_auto")))
    first = {}
    for folder in autos:
        m = re.search(r"_slot(\d+)_auto$", folder)
        if m:
            first.setdefault(m.group(1), folder)
    for old in autos[:-MAX_AUTO_BACKUPS]:
        if old not in first.values():
            shutil.rmtree(old, ignore_errors=True)


def backup(slot, reason="auto"):
    names = _slot_files(slot)
    sources = [os.path.join(SAVE_DIR, n) for n in names]
    # before a restore, keep whatever is there, even a lone preview
    needed = sources if reason.startswith("before_") else sources[1:]
    if not any(os.path.isfile(p) for p in needed):
        raise SaveError("This slot has no save to back up.")
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder = os.path.join(BACKUP_DIR, f"{stamp}_slot{int(slot)}_{reason}")
    partial = folder + ".partial"
    try:
        for _ in range(3):
            shutil.rmtree(partial, ignore_errors=True)
            os.makedirs(partial)
            before = _stamps(sources)
            for name, source in zip(names, sources):
                if os.path.isfile(source):
                    shutil.copy2(source, os.path.join(partial, name))
            if _stamps(sources) == before:
                break
        else:
            raise SaveError("The game keeps writing this save. Try again in a moment.")
        os.rename(partial, folder)
    finally:
        shutil.rmtree(partial, ignore_errors=True)
    _prune()
    return folder


def list_backups():
    out = []
    for folder in sorted(glob.glob(os.path.join(BACKUP_DIR, "*_slot*")), reverse=True):
        m = re.fullmatch(r"(\d{8}-\d{6})-\d+_slot(\d+)_(\w+)", os.path.basename(folder))
        if m:
            when = datetime.datetime.strptime(m.group(1), "%Y%m%d-%H%M%S")
            out.append({"id": os.path.basename(folder), "slot": int(m.group(2)), "kind": m.group(3),
                        "when": when.strftime("%Y-%m-%d %H:%M:%S")})
    return out


def restore(backup_id):
    entry = next((b for b in list_backups() if b["id"] == backup_id), None)
    if not entry:
        raise SaveError("That backup no longer exists.")
    folder = os.path.join(BACKUP_DIR, entry["id"])
    names = _slot_files(entry["slot"])
    writes = []
    for name in names:
        source = os.path.join(folder, name)
        if not os.path.isfile(source):
            continue
        with open(source, "rb") as f:
            data = f.read()
        try:
            gvas.SaveFile(data)
        except gvas.GvasError:
            raise SaveError("That backup is damaged, so nothing was changed.")
        writes.append((os.path.join(SAVE_DIR, name), data, os.path.getmtime(source)))
    if not os.path.isfile(os.path.join(folder, names[1])):
        raise SaveError("That backup has no save in it, so nothing was changed.")
    if any(os.path.isfile(os.path.join(SAVE_DIR, n)) for n in names):
        backup(entry["slot"], "before_restore")
    os.makedirs(SAVE_DIR, exist_ok=True)
    try:
        files.replace_all(writes)
    except files.RollbackError as e:
        raise SaveError(f"Restoring failed and {e}. Restore the latest backup again.")
    return entry["slot"]
